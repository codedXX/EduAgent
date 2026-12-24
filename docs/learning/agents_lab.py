"""由 debug_eduagent.py 启动。沿用业务图和节点，只替换文件解析、数据库和模型。"""

from unittest.mock import AsyncMock, MagicMock, patch

from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.messages import HumanMessage
from langgraph.types import Command


def _database(questions=()):
    """试卷题库返回固定行，其他查询返回空集。写操作只记录在 mock 中。"""
    def execute(statement, params):
        rows = list(questions) if "FROM questions" in str(statement) else []
        result = MagicMock()
        result.mappings.return_value.all.return_value = rows
        result.mappings.return_value.fetchone.return_value = None
        return result

    factory = MagicMock()
    session = MagicMock()  # begin() 同步返回异步上下文管理器
    factory.return_value.__aenter__.return_value = session
    session.execute = AsyncMock(side_effect=execute)
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    return factory


def _model(response):
    model = AsyncMock()
    model.ainvoke.return_value = response
    return model


async def _resume():
    from backend.agents.resume import nodes
    from backend.agents.resume.graph import build_resume_graph
    from backend.agents.resume.state import DimensionScore, IssueList, ResumeSummary

    pdf = {
        "page_count": 1,
        "raw_text": (
            "小林，求职方向为 Python 后端开发。熟悉 FastAPI、Redis 和 PostgreSQL。"
            "项目经历：在课程平台负责课程详情接口，发现热门课程被频繁重复查询。"
            "按课程编号缓存热点数据，更新资料时删除旧缓存，读取失败时回源数据库。"
            "为区分空值和缓存未命中，约定专门的空值标记，设置较短的有效期。"
            "使用相同的并发量和数据集对比上线前后的接口响应时间，观察慢查询日志。"
            "补充了缓存过期、课程下架和并发访问同一课程时的接口测试。"
        ),
    }
    model = FakeListChatModel(responses=[
        '{"name":"小林","target_position":"Python 后端开发","skills_list":["Redis","FastAPI"]}',
        "项目有实现细节，可补充压测数据。",
    ])

    def structured_model(agent, schema):
        if schema is DimensionScore:
            # 通过提示词辨认维度，避免依赖六个并发任务的完成顺序。
            def score(messages):
                project = "【项目深度】" in messages[-1].content
                return DimensionScore(score=90 if project else 80)

            model = AsyncMock()
            model.ainvoke.side_effect = score
            return model
        if schema is IssueList:
            return _model(IssueList(items=[]))
        assert schema is ResumeSummary
        summary = ResumeSummary(highlights=["说明了缓存失效策略"], core_improvements=["补充压测数据"],
                                overall_comment="实现细节清晰。", fit_assessment="符合后端岗位方向。")
        return _model(summary)

    # 空路径还会跳过 save_results_node 中的临时文件清理。
    state = {"student_id": "student1", "review_id": "r1", "pdf_local_path": ""}
    with (
        patch.object(nodes, "_sync_extract_text", return_value=pdf),
        patch.object(nodes, "AsyncSessionLocal", _database()),
        patch.object(nodes, "get_llm", return_value=model),
        patch.object(nodes, "get_structured_llm", side_effect=structured_model),
    ):
        result = await build_resume_graph().ainvoke(state)
    scores = [item["score"] for item in result["dimension_scores"]]
    print("简历", result["structured"]["name"], scores, "加权分", result["weighted_score"])
    assert scores == [90, 80, 80, 80, 80, 80]
    assert result["structured_output"]["weighted_score"] == 83


async def _exam():
    from backend.agents.exam import nodes
    from backend.agents.exam.graph import build_exam_graph
    from backend.agents.exam.state import SubjectiveReviewResult, WeakPointsReport

    # 模拟 Word 中的三条作答和数据库中的三道题。节点自己按题号合并。
    answers = ["b, a", "减少重复查询，降低数据库负载。", "return a + b"]
    parsed = [{"question_no": i, "student_answer": answer} for i, answer in enumerate(answers, 1)]
    questions = [
        dict(id="q1", question_no=1, question_type="multi_choice", score=5,
             content="哪些是 Python 容器？A 列表 B 字典", correct_answer="AB", knowledge_tag="容器"),
        dict(id="q2", question_no=2, question_type="short_answer", score=10,
             content="缓存有什么作用？", correct_answer="减少回源、降低延迟", knowledge_tag="缓存"),
        dict(id="q3", question_no=3, question_type="code", score=10,
             content="写出求和函数的返回语句", correct_answer="return a + b", knowledge_tag="函数"),
    ]
    models = {
        "exam_subjective": FakeListChatModel(responses=["提到了数据库负载。"]),
        "exam_code": FakeListChatModel(responses=['{"feedback":["正确"],"score":10,"confidence":1}']),
    }
    responses = {
        SubjectiveReviewResult: SubjectiveReviewResult(
            question_id="q2", student_answer=answers[1], total_score=5, full_score=10,
            confidence=0.6, point_results=[], overall_comment="未说明延迟。"),
        WeakPointsReport: WeakPointsReport(weak_points=[], overall_summary="复习缓存的作用。"),
    }

    def structured_model(agent, schema):
        return _model(responses[schema])

    state = {"student_id": "student1", "submission_id": "sub1", "exam_id": "e1", "word_file_path": ""}
    config = {"configurable": {"thread_id": "lab-exam"}}
    with (
        patch.object(nodes, "_sync_parse_word", return_value=parsed),
        patch.object(nodes, "AsyncSessionLocal", _database(questions)),
        patch.object(nodes, "get_llm", side_effect=lambda agent, **kwargs: models[agent]),
        patch.object(nodes, "get_structured_llm", side_effect=structured_model),
    ):
        graph = build_exam_graph()
        paused = await graph.ainvoke(state, config)
        preview = paused["__interrupt__"][0].value["pre_review_summary"]
        print("等待教师复核", preview["total_score"], "待复核题数", preview["needs_review_count"])
        assert preview["total_score"] == 20 and preview["needs_review_count"] == 1

        # 使用同一 thread_id 恢复。teacher_review_node 会从头再执行一次。
        decision = {"action": "modify", "teacher_id": "t1",
                    "modifications": [{"question_id": "q2", "new_score": 8, "comment": "酌情加分"}]}
        final = await graph.ainvoke(Command(resume=decision), config)
    print("复核后总分", final["structured_output"]["final_score"], "模拟发布", final["published"])
    assert final["published"] and final["structured_output"]["final_score"] == 23


async def _interview():
    from backend.agents.interview import nodes
    from backend.agents.interview.graph import build_interview_graph
    from backend.agents.interview.state import DimensionEval, InterviewReport
    from backend.core.memory import build_config

    model = FakeListChatModel(responses=[
        '[{"content":"为什么使用缓存？"}]', "请介绍自己。",   # 出题、开场
        "提到了 Redis。", "adequate", "为什么使用缓存？",  # 评估自我介绍、提第一题
        "说明了原因。", "excellent", "如何处理缓存失效？",  # 评估回答、追问
    ])
    report = InterviewReport(
        dimensions=[DimensionEval(dimension=name, score=82, comment="示例评语")
                    for name in ("技术深度", "项目经验", "表达逻辑", "抗压反应", "整体印象")],
        overall_score=82, strengths=["回答简明"], improvements=["展开实现细节"],
        overall_comment="能说清缓存的作用。", recommended_topics=["缓存失效"],
        next_step_advice="用项目实例说明如何处理缓存失效。",
    )
    state = {"student_id": "student1", "session_id": "lab-interview", "tenant_id": "lab",
             "target_position": "Python 后端开发"}
    config = build_config(state["student_id"], state["session_id"])
    with (
        patch.object(nodes, "AsyncSessionLocal", _database()),
        patch.object(nodes, "get_llm", return_value=model),
        patch.object(nodes, "get_structured_llm", return_value=_model(report)),
        patch.object(nodes, "compress_to_summary", return_value="模拟摘要"),
    ):
        graph = build_interview_graph()
        for answer in ("开始", "我用过 Redis。", "缓存能减少数据库查询，降低延迟。", "结束面试"):
            # 每轮只追加当前输入。计数、题库和历史消息均从检查点恢复。
            state["messages"] = [HumanMessage(content=answer)]
            result = await graph.ainvoke(state, config)
            stage = result["current_stage"]
            print(answer, stage, "消息", len(result["messages"]), "追问", result["followup_count"])
    print("报告分数", result["report"]["overall_score"])
    assert stage == "finished" and len(result["messages"]) == 8
    assert result["followup_count"] == 1 and result["report"]["overall_score"] == 82


async def run_agent(case):
    """每个练习单独持有内存检查点，支持同一进程反复调试。"""
    exercises = {"resume_full": _resume, "exam_full": _exam, "interview_full": _interview}
    with patch("backend.core.memory._memory_savers", {}):
        await exercises[case]()

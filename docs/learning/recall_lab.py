"""用 memory_compare 和 summary_update 对照 QA 的模型输入。仅在练习进程内使用替身。"""

from unittest.mock import AsyncMock, MagicMock, patch

from langchain_core.messages import AIMessage

from backend.agents.qa.nodes import save_memory_node
from backend.core import memory
from backend.core.reranker import RankedDocument
from docs.learning.memory_lab import ask


OLD_SUMMARY = "学员已掌握 Redis 的基础用途。"
NEW_SUMMARY = OLD_SUMMARY + "还想弄清 TTL 到期后如何读取缓存。"


async def compare_prompts(qa):
    """固定学生、追问、检索结果与回答，只有第二次追问换了会话。"""
    question = "课程里的 Redis 缓存有什么用？"
    follow_up = "课程里说的它何时失效？"
    first = await ask("A", question)
    second = await ask("A", follow_up)
    same = qa.ainvoke.await_args.args[0]
    other = await ask("B", follow_up)
    fresh = qa.ainvoke.await_args.args[0]

    print("A 追问的消息角色", [m.type for m in same])
    print("A 携带的历史", [m.content for m in same[1:-1]])
    print("B 追问的消息角色", [m.type for m in fresh])
    print("B 携带的历史", [m.content for m in fresh[1:-1]])
    print("末条检索提示词相同", same[-1].content == fresh[-1].content)
    assert [len(s["messages"]) for s in (first, second, other)] == [2, 4, 2]
    assert [m.type for m in same] == ["system", "human", "ai", "human"]
    assert [m.type for m in fresh] == ["system", "human"]
    assert [m.content for m in same[1:-1]] == [question, first["answer"]]
    assert same[-1].content == fresh[-1].content and follow_up in same[-1].content


async def update_summary(qa, summarizer, summaries):
    """预置前 10 轮的摘要，手动补做第 20 轮的更新，再用空检查点读回。"""
    key = memory.build_thread_id("s1", "A")
    summaries[key] = OLD_SUMMARY
    question = "课程里的 Redis 缓存 TTL 到期后还能读到原值吗？"
    result = await ask("A", question, seed_rounds=19)
    print("图跑完时", len(result["messages"]), result["should_summarize"], summaries)
    assert result["existing_summary"] == OLD_SUMMARY and summaries[key] == OLD_SUMMARY
    assert not result["should_summarize"] and summarizer.ainvoke.await_count == 0

    # 教学对照。图已结束，以下调用由脚本主动发起，未改动图内的触发逻辑。
    after_reply = memory.should_trigger_summary(result["messages"])
    print("手动重算后", after_reply)
    await save_memory_node({**result, "should_summarize": after_reply})
    prompt = summarizer.ainvoke.await_args.args[0][0].content
    print("手动更新后的摘要", summaries)
    assert OLD_SUMMARY in prompt and question in prompt
    assert "第10问" not in prompt and "第11问" in prompt
    assert summaries == {key: NEW_SUMMARY}

    with patch.object(memory, "_memory_savers", {}):
        follow_up = "课程里的缓存过期策略是什么？"
        restored = await ask("A", follow_up)
        system_a = qa.ainvoke.await_args.args[0][0].content
        other = await ask("B", follow_up)
        system_b = qa.ainvoke.await_args.args[0][0].content
        print("更新后的摘要进入系统消息", "A", NEW_SUMMARY in system_a, "B", NEW_SUMMARY in system_b)
        assert len(restored["messages"]) == 2 and restored["existing_summary"] == NEW_SUMMARY
        assert NEW_SUMMARY in system_a and other["existing_summary"] is None
        assert OLD_SUMMARY not in system_b


async def run_recall(case):
    """保留 QA 图、窗口、摘要提示词和 SQL 构造，字典只模拟按 thread_id 存取摘要。"""
    summaries = {}

    async def execute(statement, params):
        sql = str(statement).strip()
        if sql.startswith("SELECT summary FROM qa_sessions"):
            value = summaries.get(params["tid"])
            row = MagicMock()
            row.fetchone.return_value = (value,) if value else None
            return row
        if sql.startswith("INSERT INTO qa_sessions"):
            summaries[params["thread_id"]] = params["summary"]
            return
        raise AssertionError(sql)

    db = MagicMock()
    db.execute = execute
    qa = AsyncMock()
    qa.ainvoke.side_effect = lambda _: AIMessage(content="模拟回答，缓存可设置有效期。")
    summarizer = AsyncMock()
    summarizer.ainvoke.return_value = AIMessage(content=NEW_SUMMARY)
    chunk = RankedDocument("缓存可设置有效期。", 0.92, 0, {"source_name": "缓存讲义"})
    with (
        patch.object(memory, "_memory_savers", {}),
        patch("backend.dependencies.AsyncSessionLocal") as session,
        patch("backend.agents.qa.nodes.get_llm", return_value=qa),
        patch("backend.core.llm_factory.get_llm", return_value=summarizer),
        patch("backend.core.reranker.retrieve", return_value=([chunk], chunk.score)),
        patch("backend.mcp.client.call_mcp_tool", return_value=[]),
    ):
        session.return_value.__aenter__.return_value = db
        if case == "memory_compare":
            await compare_prompts(qa)
        elif case == "summary_update":
            await update_summary(qa, summarizer, summaries)
        else:
            raise ValueError(case)

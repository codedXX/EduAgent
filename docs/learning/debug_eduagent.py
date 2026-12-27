"""PyCharm 可直接 Debug。默认从统一聊天的意图识别开始，其他参数见 --help。"""

import argparse
import asyncio
import json
import runpy
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langsmith import tracing_context


def build_index():
    """在内存里准备两节讲义，执行真实分块、稀疏向量生成与入库数据组装。"""
    from langchain_core.documents import Document
    from scripts.build_knowledge_base import split_documents, embed_chunks
    from backend.core.knowledge_base import KnowledgeBaseClient

    doc = Document(page_content="# 缓存\nRedis 可以缓存查询结果。\n\n# 过期\n使用 TTL 控制有效期。",
                   metadata={"source": "数据库.md"})
    parts = split_documents([doc], "数据库.md")
    vectors = [[1.0] + [0.0] * 1023, [0.0, 1.0] + [0.0] * 1022]
    with (
        patch("backend.core.dashscope.embed", return_value=vectors) as embed,
        patch.object(KnowledgeBaseClient, "_client") as client,
    ):
        chunks = embed_chunks(parts, "redis", "doc1", tenant_id="lab")
        embed.assert_called_once_with([part.page_content for part in parts], "document")
        KnowledgeBaseClient().upsert_chunks(chunks)
        rows = client.upsert.call_args.kwargs["data"]
        assert len(rows) == 2
        for row in rows:
            print(row["source_name"], len(row["embedding"]), len(row["sparse_embedding"]))


async def score_resume():
    """单独运行六维评分节点，六个模拟分数均为 80。"""
    from backend.agents.resume.nodes import run_six_dimensions_node
    from backend.agents.resume.state import DimensionScore

    model = AsyncMock()
    model.ainvoke.return_value = DimensionScore(score=80)
    with patch("backend.agents.resume.nodes.get_structured_llm", return_value=model):
        result = await run_six_dimensions_node({"raw_text": "熟悉 Redis 缓存。"})
        print("维度数与加权分", len(result["dimension_scores"]), result["weighted_score"])


async def run_qa(case):
    """保留接口函数、LangGraph 和节点逻辑，替换模型、检索、数据库与联网工具。"""
    from backend.api.v1.qa import ChatRequest, chat, chat_stream
    from backend.core.reranker import RankedDocument

    user = {"user_id": "student1", "tenant_id": "lab"}
    question = "课程里的 Redis 是什么？"
    score = 0.74 if case in ("low", "web") else 0.75
    chunk = RankedDocument("Redis 可以用作缓存。", score, 0, {"source_name": "缓存讲义"})
    search = [{"title": "示例", "url": "https://example.invalid", "snippet": "模拟搜索结果"}]
    db = MagicMock()
    db.execute = AsyncMock(return_value=MagicMock())
    db.execute.return_value.fetchone.return_value = None
    model = FakeListChatModel(responses=["离线回答"])

    with (
        patch("backend.dependencies.AsyncSessionLocal") as session,
        patch("backend.agents.qa.nodes.get_llm", return_value=model),
        patch("backend.core.reranker.retrieve", return_value=([chunk], score)),
        patch("backend.mcp.client.call_mcp_tool", return_value=search),
    ):
        session.return_value.__aenter__.return_value = db
        request = ChatRequest(
            session_id=case,
            message="你好" if case in ("general", "general_web") else question,
            enable_web_search=case in ("web", "general_web"),
        )
        if case == "stream":
            response = await chat_stream(request, user)
            async for frame in response.body_iterator:
                event = json.loads(frame["data"])
                print(event)
                if event["type"] == "error":
                    raise RuntimeError(event["message"])
            return

        result = await chat(request, user)
        print("本轮结果", result.answer_mode, result.confidence, result.sources)
        expected = {"rag": "rag", "low": "llm_direct", "web": "web_augmented",
                    "general": "general", "general_web": "web_augmented"}
        if case in expected:
            assert result.answer_mode == expected[case], (case, result.answer_mode)
        if case == "memory":
            # 只改变会话 ID。在 qa.py 的返回处比较两次问候的 result。
            for session_id in ("memory", "fresh"):
                greeting = ChatRequest(session_id=session_id, message="你好")
                reply = await chat(greeting, user)
                print(session_id, reply.answer_mode, reply.confidence)


async def run_pipeline(failure=False):
    """只模拟两个 Agent 的返回值，让编排器自己判断是否执行第二步。"""
    from backend.core.orchestrator import AgentRequest, AgentResponse, AgentType, Orchestrator

    request = AgentRequest(student_id="student1", session_id="lab", agent_type=AgentType.RESUME,
                           user_message="求职准备", pipeline_mode=True)
    if failure:
        # 第一次让简历步骤失败，第二次让面试步骤失败，观察保留的成果。
        for first_ok in (False, True):
            first = AgentResponse(success=first_ok, agent_type=AgentType.RESUME,
                                  structured={"weighted_score": 80, "review_id": "r1"} if first_ok else None,
                                  error_msg=None if first_ok else "模拟简历审查失败")
            second = AgentResponse(success=False, agent_type=AgentType.INTERVIEW, error_msg="模拟面试失败")
            orchestrator = Orchestrator()
            with patch.object(orchestrator, "_run_single_agent", side_effect=[first, second]) as run:
                result = await orchestrator.handle(request)
                statuses = [s["success"] for s in result.structured.values()]
                print("各步状态", statuses, "聚合结果", result.success)
                assert statuses == ([True, False] if first_ok else [False])
                assert run.await_count == len(statuses) and result.success == first_ok
        return
    for score in (59, 60):
        orchestrator = Orchestrator()
        responses = [
            AgentResponse(success=True, agent_type=AgentType.RESUME,
                          structured={"weighted_score": score, "review_id": "r1"}),
            AgentResponse(success=True, agent_type=AgentType.INTERVIEW),
        ]
        with patch.object(orchestrator, "_run_single_agent", side_effect=responses):
            result = await orchestrator.handle(request)
            print(score, list(result.structured))


if __name__ == "__main__":
    cases = ("intent_qa", "intent_rule", "intent_exam", "intent_resume", "intent_interview",
             "intent_plan", "intent_clarify", "intent_error",
             "rag", "resume_full", "exam_full", "interview_full", "index", "hybrid",
             "short", "long", "general", "low", "web", "memory", "stream", "pipeline",
             "demo", "resume", "exam", "interview", "general_web", "pipeline_failure",
             "intent_misfire", "intent_invalid", "intent_timeout",
             "hyde", "multi_query", "empty", "rerank_error", "memory_compare", "summary_update")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", nargs="?", choices=cases, default="intent_qa")
    selected = parser.parse_args().case
    root = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(root))
    # dependencies 导入时会创建连接池。导入业务模块前先提供本地占位配置。
    settings = SimpleNamespace(
        database_url="postgresql+asyncpg://demo@127.0.0.1/lab",
        web_search_mcp_url="https://example.invalid",
    )
    with tracing_context(enabled=False), patch("backend.config.get_settings", return_value=settings):
        if selected in ("intent_misfire", "intent_invalid", "intent_timeout"):
            from docs.learning.routing_lab import run_routing
            asyncio.run(run_routing(selected))
        elif selected.startswith("intent_"):
            from docs.learning.intent_lab import run_intent
            asyncio.run(run_intent(selected))
        elif selected in ("hyde", "multi_query", "empty", "rerank_error"):
            from docs.learning.strategy_lab import run_strategy
            asyncio.run(run_strategy(selected))
        elif selected in ("memory_compare", "summary_update"):
            from docs.learning.recall_lab import run_recall
            asyncio.run(run_recall(selected))
        elif selected in ("resume_full", "exam_full", "interview_full"):
            from docs.learning.agents_lab import run_agent
            asyncio.run(run_agent(selected))
        elif selected == "index":
            build_index()
        elif selected == "hybrid":
            from docs.learning.hybrid_lab import run_hybrid
            asyncio.run(run_hybrid())
        elif selected in ("short", "long"):
            from docs.learning.memory_lab import run_memory
            asyncio.run(run_memory(selected))
        elif selected == "demo":
            runpy.run_path(str(root / "review/demo5_langgraph.py"), run_name="__main__")
        elif selected == "resume":
            runpy.run_module("backend.agents.resume.graph", run_name="__main__")
            asyncio.run(score_resume())
        elif selected == "exam":
            runpy.run_module("backend.agents.exam.review_hitl", run_name="__main__")
        elif selected == "interview":
            folder = root / "backend/agents/interview/manual_tests"
            sys.path.insert(0, str(folder))  # 原脚本从同级目录导入 itv_fixtures
            runpy.run_path(str(folder / "itv_07_05_check_stage.py"), run_name="__main__")
        elif selected in ("pipeline", "pipeline_failure"):
            asyncio.run(run_pipeline(failure=selected == "pipeline_failure"))
        else:
            asyncio.run(run_qa(selected))

"""从 debug_eduagent.py 练习 HyDE、多查询、空召回与精排异常。"""

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
from fastapi import HTTPException
from langchain_core.language_models.fake_chat_models import FakeListChatModel

from docs.learning import hybrid_lab


HYPOTHESIS = "Redis 将常用查询结果保存在内存中，应用先查缓存，未命中时再查数据库。"
REWRITE = """1. Redis 如何保存查询结果？
2. 缓存未命中时怎么办？
3. 怎样设置缓存过期时间？
4. 如何选择淘汰策略？"""
QUESTIONS = {
    "hyde": "讲讲课程缓存",
    "multi_query": "梳理课程里的 Redis 缓存",
    "empty": "梳理课程里的 Redis 缓存",
    "rerank_error": "课程里的 Redis 是什么？",
}


async def run_strategy(case: str):
    """直接调非流式 chat 接口函数，保留真实分类、图调度、向量请求与分数校验。"""
    from backend.api.v1.qa import ChatRequest, chat

    question = QUESTIONS[case]
    broad = case in ("multi_query", "empty")
    request = ChatRequest(session_id=case, course_id="redis", message=question)
    user = {"user_id": "student1", "tenant_id": "lab"}
    # 由课程关键词和问题长度触发真实分类规则。模拟模型只负责生成内容。
    replies = [REWRITE] if broad else [HYPOTHESIS] if case == "hyde" else []
    replies.append("Redis 可以缓存常用的查询结果。")
    model = FakeListChatModel(responses=replies)
    db = MagicMock()
    db.execute = AsyncMock(return_value=MagicMock())
    db.execute.return_value.fetchone.return_value = None

    # 复用 hybrid 的 HTTP 替身，只对异常练习注入越界的相关度分数。
    respond = hybrid_lab._mock_bailian
    rerank_calls = []

    def transport(req: httpx.Request) -> httpx.Response:
        if req.url.path.endswith("/rerank/text-rerank/text-rerank"):
            rerank_calls.append(req.url.path)
            if case == "rerank_error":
                bad_row = {"index": 1, "relevance_score": 1.2}
                return httpx.Response(200, json={"output": {"results": [bad_row]}})
        return respond(req)

    with (
        patch.object(hybrid_lab, "_mock_bailian", transport),
        hybrid_lab.offline_retrieval() as milvus,
        patch("backend.dependencies.AsyncSessionLocal") as session,
        patch("backend.agents.qa.nodes.get_llm", return_value=model),
    ):
        session.return_value.__aenter__.return_value = db
        if case == "empty":
            # 一次请求查询一个向量，保留最外层的结果批次。
            milvus.hybrid_search.side_effect = None
            milvus.hybrid_search.return_value = [[]]

        print("用户输入", question)
        try:
            result = await chat(request, user)
        except HTTPException as exc:
            expected = {"code": "AGENT_ERROR", "message": "百炼 offline-rerank 返回的相关度分数异常"}
            if case != "rerank_error" or exc.status_code != 500 or exc.detail != expected:
                raise
            print("捕获预期的精排校验错误", exc.status_code, exc.detail)
            return exc

        assert case != "rerank_error", "应在精排校验处抛出异常"
        assert milvus.hybrid_search.call_count == (3 if broad else 1)
        print("混合检索次数", milvus.hybrid_search.call_count, "精排次数", len(rerank_calls))
        if case == "empty":
            assert not rerank_calls
            assert (result.answer_mode, result.confidence, result.sources) == ("llm_direct", 0.0, [])
            assert "knowledge_pending_queue" in str(db.execute.await_args.args[0])
            print("已模拟提交待补充问题", db.execute.await_args.args[1]["question"])
        else:
            assert len(rerank_calls) == milvus.hybrid_search.call_count
            assert (result.answer_mode, result.confidence) == ("rag", 0.92)
            assert result.sources == ["缓存讲义", "Redis 入门", "数据库概论"]
        print("本轮结果", result.answer_mode, result.confidence, result.sources)
        return result

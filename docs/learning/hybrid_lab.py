"""由 debug_eduagent.py hybrid 和统一入口调用。观察两路检索请求和精排。"""
from contextlib import contextmanager
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
from langchain_core.language_models.fake_chat_models import FakeListChatModel


def _mock_milvus(*, reqs, ranker, limit, **kwargs):
    """检查真实的客户端请求，直接返回预设候选。这里没有执行 Milvus 检索或融合。"""
    dense, sparse = reqs
    print("两路请求", [(req.anns_field, req.param["metric_type"], req.limit) for req in reqs])
    print("稠密向量维数", len(dense.data[0]), "稀疏向量非零项数", len(sparse.data[0]))
    print("过滤条件", dense.expr, "两路一致", dense.expr == sparse.expr)
    print("请求中的融合权重", ranker.dict()["params"]["weights"], "候选上限", limit)
    # 每项依次是模拟融合分数、来源、正文。观察第 2 条如何在精排后升到第 1 位。
    hits = [
        (0.88, "数据库概论", "数据库可以持久保存数据。"),
        (0.81, "缓存讲义", "Redis 可以用作缓存。"),
        (0.70, "Redis 入门", "Redis 是内存数据存储系统。"),
        (0.62, "网络基础", "HTTP 是应用层协议。"),
    ]
    print("模拟 Milvus 候选", [(source, score) for score, source, _ in hits])
    return [[
        {"distance": score, "entity": {"source_name": source, "content": text, "course_id": "redis"}}
        for score, source, text in hits[:limit]
    ]]


def _mock_bailian(request: httpx.Request) -> httpx.Response:
    """只替换 HTTP 响应，保留项目里的请求构造、向量检查、索引映射和排序。"""
    body = json.loads(request.content)
    if request.url.path.endswith("/embeddings/text-embedding/text-embedding"):
        print("向量化请求", body["input"]["texts"], body["parameters"])
        vector = [1.0] + [0.0] * 1023
        output = {"embeddings": [{"text_index": 0, "embedding": vector}]}
    elif request.url.path.endswith("/rerank/text-rerank/text-rerank"):
        print("精排候选数", len(body["input"]["documents"]), "保留数", body["parameters"]["top_n"])
        # index 从 0 开始，指向上面模拟召回的原始位置。故意不按分数排序。
        output = {"results": [
            {"index": 0, "relevance_score": 0.12},
            {"index": 1, "relevance_score": 0.92},
            {"index": 2, "relevance_score": 0.68},
        ]}
        print("模拟精排响应", output["results"])
    else:
        raise AssertionError(f"未预期的离线请求 {request.url.path}")
    return httpx.Response(200, json={"output": output})


@contextmanager
def offline_retrieval():
    """两个入口共用外部服务替身，保留真实 retrieve 和精排代码。"""
    from backend.core import dashscope
    from backend.core.knowledge_base import KnowledgeBaseClient

    settings = SimpleNamespace(
        dashscope_base_url="https://bailian.invalid/api/v1",
        dashscope_api_key="offline",
        dashscope_embedding_model="offline-embedding",
        dashscope_rerank_model="offline-rerank",
    )
    milvus = MagicMock()
    milvus.hybrid_search.side_effect = _mock_milvus
    with (
        httpx.Client(transport=httpx.MockTransport(_mock_bailian), trust_env=False) as client,
        patch.object(dashscope, "get_settings", return_value=settings),
        patch.object(dashscope, "_client", client),
        patch.object(KnowledgeBaseClient, "_client", milvus),
        patch.object(KnowledgeBaseClient, "_loaded", False),
    ):
        yield milvus


async def run_hybrid():
    from backend.api.v1.qa import ChatRequest, chat

    db = MagicMock()
    db.execute = AsyncMock(return_value=MagicMock())
    db.execute.return_value.fetchone.return_value = None
    model = FakeListChatModel(responses=["Redis 可以用作缓存。"])
    user = {"user_id": "student1", "tenant_id": "lab"}
    request = ChatRequest(session_id="hybrid", course_id="redis", message="课程里的 Redis 是什么？")

    with (
        offline_retrieval() as milvus,
        patch("backend.dependencies.AsyncSessionLocal") as session,
        patch("backend.agents.qa.nodes.get_llm", return_value=model),
    ):
        session.return_value.__aenter__.return_value = db
        result = await chat(request, user)
        milvus.hybrid_search.assert_called_once()
        print("精排后的来源顺序", result.sources)
        print("本轮结果", result.answer_mode, result.confidence)

"""离线验证两个服务的请求格式和知识库路径，不使用真实密钥。"""

import json
from unittest.mock import Mock

import httpx
import pytest
from langchain_core.documents import Document
from pydantic import BaseModel

from backend.agents.qa.nodes import _determine_rag_strategy
from backend.config import Settings
from backend.core import dashscope, llm_factory, reranker
from backend.core.knowledge_base import COLLECTION_NAME, KnowledgeBaseClient, keyword_vector
from scripts import init_milvus
from scripts.build_knowledge_base import embed_chunks


@pytest.fixture
def config(monkeypatch):
    settings = Settings(
        _env_file=None, db_user="test", db_password="", jwt_secret_key="test",
        openai_model="claude-sonnet-5", openai_api_key="relay-test",
        openai_base_url="http://relay.test/v1",
        dashscope_base_url="https://bailian.test/api/v1", dashscope_api_key="bailian-test",
        dashscope_embedding_model="qwen3.7-text-embedding-flash",
        dashscope_rerank_model="qwen3.7-text-rerank",
    )
    monkeypatch.setattr(llm_factory, "get_settings", lambda: settings)
    monkeypatch.setattr(dashscope, "get_settings", lambda: settings)
    llm_factory.LLMFactory.clear_cache()
    yield settings
    llm_factory.LLMFactory.clear_cache()


def test_empty_keys(config):
    config.openai_api_key = config.dashscope_api_key = ""
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        llm_factory.get_llm("qa")
    with pytest.raises(ValueError, match="DASHSCOPE_API_KEY"):
        dashscope.embed(["doc"], "document")
    with pytest.raises(ValueError, match="DASHSCOPE_API_KEY"):
        dashscope.rerank("query", ["doc"], 1)


@pytest.mark.asyncio
async def test_relay_classification_and_streaming(config, monkeypatch):
    def respond(request):
        assert str(request.url) == "http://relay.test/v1/chat/completions"
        assert request.headers["authorization"] == "Bearer relay-test"
        body = json.loads(request.content)
        assert body["model"] == "claude-sonnet-5" and "thinking" not in body
        if body.get("stream"):
            chunk = {"choices": [{"index": 0, "delta": {"role": "assistant", "content": "OK"}}]}
            return httpx.Response(200, headers={"content-type": "text/event-stream"},
                                  text=f"data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n")
        return httpx.Response(200, json={"choices": [
            {"index": 0, "message": {"role": "assistant", "content": "GENERAL"}}
        ]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        monkeypatch.setattr(llm_factory, "_HTTP_ASYNC_CLIENT", client)
        assert await _determine_rag_strategy("今天适合散步吗") == "GENERAL"
        for agent in ["qa", "exam_subjective", "exam_code", "resume", "interview", "summarize"]:
            assert llm_factory.get_llm(agent).model_name == config.openai_model
        model = llm_factory.get_llm("qa", streaming=True)
        assert "".join([chunk.content async for chunk in model.astream("Hello")]) == "OK"


def test_ingestion_and_retrieval(config, monkeypatch):
    batches = []

    def respond(request):
        assert request.url.host == "bailian.test"
        assert request.headers["authorization"] == "Bearer bailian-test"
        body = json.loads(request.content)
        if request.url.path == "/api/v1/services/embeddings/text-embedding/text-embedding":
            assert body["model"] == config.dashscope_embedding_model
            texts = body["input"]["texts"]
            batches.append((body["parameters"]["text_type"], len(texts)))
            assert body["parameters"]["dimension"] == 1024
            rows = [{"text_index": i, "embedding": [float(i + 1)] * 1024}
                    for i in reversed(range(len(texts)))]
            return httpx.Response(200, json={"output": {"embeddings": rows}})
        assert request.url.path == "/api/v1/services/rerank/text-rerank/text-rerank"
        assert body["model"] == config.dashscope_rerank_model
        assert body["input"] == {"query": "Redis", "documents": ["Python", "Redis 缓存"]}
        assert body["parameters"] == {"top_n": 2}
        return httpx.Response(200, json={"output": {"results": [
            {"index": 1, "relevance_score": 0.92}, {"index": 0, "relevance_score": 0.12}
        ]}})

    db = Mock()
    monkeypatch.setattr(KnowledgeBaseClient, "_client", db)
    db.hybrid_search.return_value = [[
        {"entity": {"content": "Python", "source_name": "a"}},
        {"entity": {"content": "Redis 缓存", "source_name": "b"}},
    ]]
    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        monkeypatch.setattr(dashscope, "_client", client)
        docs = [Document(page_content=f"Redis 缓存 {i}") for i in range(21)]
        chunks = embed_chunks(docs, "course", "doc", tenant_id="tenant")
        assert chunks[1].embedding[0] == 2
        assert keyword_vector("redis").keys() <= chunks[0].sparse_embedding.keys()
        KnowledgeBaseClient().upsert_chunks(chunks)
        ranked, confidence = reranker.retrieve("Redis", "tenant", "course")
    assert batches == [("document", 20), ("document", 1), ("query", 1)]
    assert (ranked[0].metadata["source_name"], confidence) == ("b", 0.92)
    assert db.upsert.call_args.kwargs["collection_name"] == COLLECTION_NAME != "knowledge_domain"
    search = db.hybrid_search.call_args.kwargs
    assert search["collection_name"] == COLLECTION_NAME
    assert all(req.expr == 'tenant_id == "tenant" and course_id == "course"' for req in search["reqs"])


def test_reject_bad_vectors(config, monkeypatch):
    monkeypatch.setattr(dashscope, "_request", lambda *args: {
        "embeddings": [{"index": 0, "embedding": [1.0]}],
    })
    with pytest.raises(ValueError, match="1024"):
        dashscope.embed(["doc"], "document")


def test_init_preserves_existing_collection(monkeypatch, config):
    monkeypatch.setattr(init_milvus, "get_settings", lambda: config)
    db = Mock()
    db.has_collection.return_value = True
    monkeypatch.setattr(init_milvus, "MilvusClient", lambda **kwargs: db)
    init_milvus.main()
    db.has_collection.assert_called_once_with(COLLECTION_NAME)
    db.drop_collection.assert_not_called()
    db.create_collection.assert_not_called()


def test_structured_relay_response(config, monkeypatch):
    class Grade(BaseModel):
        score: int

    def respond(request):
        body = json.loads(request.content)
        assert body["tools"][0]["function"]["name"] == "Grade"
        assert body["model"] == config.openai_model
        return httpx.Response(200, json={"choices": [{
            "index": 0, "finish_reason": "tool_calls",
            "message": {"role": "assistant", "content": None, "tool_calls": [{
                "type": "function", "id": "call_1",
                "function": {"name": "Grade", "arguments": '{"score": 90}'},
            }]},
        }]})

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        monkeypatch.setattr(llm_factory, "_HTTP_SYNC_CLIENT", client)
        model = llm_factory.get_structured_llm("exam_subjective", Grade)
        assert model.invoke("Grade the answer").score == 90

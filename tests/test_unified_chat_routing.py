"""直接消费统一聊天接口的 SSE 事件，离线验证路由和检索分数各自的含义。"""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from langchain_core.messages import AIMessage

from backend import config
from backend.core.orchestrator import Orchestrator

pytestmark = pytest.mark.asyncio


@pytest.fixture
def intent(monkeypatch):
    # 认证依赖在导入时读取配置，离线测试无需本地 .env.local。
    settings = config.Settings(
        _env_file=None, db_user="test", db_password="", jwt_secret_key="test",
        openai_model="test", openai_base_url="http://relay.test/v1",
    )
    monkeypatch.setattr(config, "get_settings", lambda: settings)
    from backend.api.v1 import unified_chat

    invoke = AsyncMock()
    monkeypatch.setattr(unified_chat, "get_llm", lambda *args, **kwargs: SimpleNamespace(ainvoke=invoke))

    async def graph_events(*args, **kwargs):
        yield {
            "event": "on_chain_end", "metadata": {"langgraph_node": "generate_rag"},
            "data": {"output": {"answer_mode": "rag", "structured_output": {"confidence": 0.913}}},
        }

    graph = SimpleNamespace(astream_events=graph_events)
    monkeypatch.setattr(Orchestrator, "_get_agent_graph", lambda self, agent: graph)
    return invoke


async def events_for(message):
    from backend.api.v1.unified_chat import UnifiedChatRequest, unified_chat_stream

    request = UnifiedChatRequest(session_id="test", message=message)
    response = await unified_chat_stream(request, {"user_id": "student", "tenant_id": "test"})
    return [json.loads(event["data"]) async for event in response.body_iterator]


@pytest.mark.parametrize("message,label,mode,display,next_event", [
    ("Redis 是什么？", "qa", "single", "智能问答", "meta"),
    ("我要交试卷", "exam", "single", "试卷批改", "guidance"),
    ("帮我审查简历", "resume", "single", "简历审查", "guidance"),
    ("我想模拟面试", "interview", "single", "模拟面试", "guidance"),
    ("帮我准备简历和面试", "multi_agent", "pipeline", "综合求职准备", "pipeline_plan"),
    ("帮我处理一下", "clarify", "clarify", "意图待确认", "guidance"),
])
async def test_routing_decision(intent, message, label, mode, display, next_event):
    intent.return_value = AIMessage(content=json.dumps({"label": label, "reason": "判断依据"}))
    route, result, done = await events_for(message)

    assert route["type"] == "routing_decision"
    assert route["label"] == label
    assert route["agent_type"] == (label if mode == "single" else None)
    assert route["agent_display"] == display
    assert route["execution_mode"] == mode
    assert route["reason"] == "判断依据"
    assert route["fallback_used"] is False
    assert "confidence" not in route
    assert result["type"] == next_event and done["type"] == "done"
    if label == "qa":
        assert result["answer_mode"] == "rag" and result["confidence"] == 0.913


@pytest.mark.parametrize("output", [
    TimeoutError("internal detail"), "invalid JSON", "[]", "{}", '{"label": null}',
    '{"label": "unknown", "reason": "internal detail"}',
])
async def test_invalid_route_falls_back_to_qa(intent, output):
    if isinstance(output, Exception):
        intent.side_effect = output
    else:
        intent.return_value = AIMessage(content=output)

    route, meta, done = await events_for("帮我看看简历")
    intent.assert_awaited_once()
    assert route["type"] == "routing_decision" and route["fallback_used"] is True
    assert route["label"] == route["agent_type"] == "qa"
    assert route["execution_mode"] == "single"
    assert route["reason"] and "internal detail" not in route["reason"]
    assert "confidence" not in route
    assert meta["type"] == "meta" and meta["confidence"] == 0.913
    assert done["type"] == "done"


async def test_missing_reason_preserves_valid_label(intent):
    intent.return_value = AIMessage(content='{"label":" Resume ", "confidence":0.99, "fallback_used":true}')
    route, guidance, _ = await events_for("帮我看看简历")
    assert "confidence" not in route and route["fallback_used"] is False
    assert route["reason"] == "模型未提供判断依据"
    assert route["label"] == "resume" and guidance["action_url"] == "/resume"


async def test_greeting_bypasses_routing(intent):
    events = await events_for("你好！")
    intent.assert_not_awaited()
    assert [event["type"] for event in events] == ["token", "done"]

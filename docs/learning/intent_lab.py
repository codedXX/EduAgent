"""通过 debug_eduagent.py intent_qa 等参数，观察统一入口如何分发一条消息。"""

import json
from itertools import groupby
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
from fastapi import FastAPI
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from docs.learning.hybrid_lab import offline_retrieval


# 每行依次是用户输入、模拟路由模型的标签和理由。应用自己解析标签、选择分支。
CASES = {
    "intent_rule": ("你好！", None, None),
    "intent_qa": ("Redis 是什么？", "qa", "技术知识问答"),
    "intent_resume": ("帮我看看简历", "resume", "需要审查简历"),
    "intent_exam": ("帮我批改试卷", "exam", "需要批改试卷"),
    "intent_interview": ("我要模拟面试", "interview", "需要模拟面试"),
    "intent_plan": ("先改简历，再练面试", "multi_agent", "同时需要简历审查和模拟面试"),
    "intent_clarify": ("帮我弄一下", "clarify", "需求不明确"),
    "intent_error": ("Redis 是什么？", None, None),
}


async def run_intent(case):
    from backend.api.v1 import unified_chat

    message, label, reason = CASES[case]
    payload = {"session_id": case, "message": message}
    user = {"user_id": "student1", "tenant_id": "lab"}
    # 只挂载统一聊天路由，实际校验请求体。离线提供身份，不触发主应用的数据库迁移。
    app = FastAPI()
    app.include_router(unified_chat.router, prefix="/api/v1/chat")
    app.dependency_overrides[unified_chat.get_current_user] = lambda: user
    print("用户输入", message)

    # 规则命中时根本不会调用模型。异常用例让 json.loads 收到截断的响应。
    raw = json.dumps({"label": label, "reason": reason}, ensure_ascii=False)
    if case == "intent_error":
        raw = "{"
    router = FakeListChatModel(responses=[raw])

    # QA 内部另有一次查询分类。只模拟外部返回值，保留图、条件边和事件生成器。
    models = {
        "intent": FakeListChatModel(responses=["PRECISE"]),
        "qa": FakeListChatModel(responses=["Redis 可以用作缓存。"]),
    }
    db = MagicMock()
    db.execute = AsyncMock(return_value=MagicMock())
    db.execute.return_value.fetchone.return_value = None
    events = []
    with (
        patch.object(unified_chat, "get_llm", return_value=router) as route_model,
        patch("backend.agents.qa.nodes.get_llm", side_effect=lambda role, **kw: models[role]) as qa_model,
        offline_retrieval() as milvus,
        patch("backend.dependencies.AsyncSessionLocal") as session,
        patch("backend.mcp.client.call_mcp_tool", return_value=[]),
    ):
        session.return_value.__aenter__.return_value = db
        # 在进程内走 FastAPI 与 SSE 序列化。ASGITransport 收齐正文后才交给下方解析。
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://lab") as client:
            response = await client.post("/api/v1/chat/stream", json=payload)
            response.raise_for_status()
            for line in response.iter_lines():
                if line.startswith("data:"):
                    event = json.loads(line[5:])
                    print(event)
                    events.append(event)

    roles = [call.args[0] for call in qa_model.call_args_list]
    print("外层取模型次数", route_model.call_count, "QA 内层取模型顺序", roles)
    kinds = (event["type"] for event in events)
    print("合并连续同类事件后", " → ".join(kind for kind, _ in groupby(kinds)))
    if not events or events[-1]["type"] != "done" or any(e["type"] == "error" for e in events):
        raise RuntimeError("统一入口流未正常完成，请检查以上事件和日志。")
    print("调用混合检索次数", milvus.hybrid_search.call_count)
    return events

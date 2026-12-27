"""统一入口的误拦截、未知标签和模型超时练习。由 debug_eduagent.py 调用。"""

from unittest.mock import patch

from langchain_core.language_models.fake_chat_models import FakeListChatModel

from docs.learning import intent_lab


class _TimeoutRouter:
    async def ainvoke(self, messages):
        # 直接模拟模型调用抛错，既不发网络请求，也不等待计时器。
        raise TimeoutError("模拟外层路由模型超时")


def _timeout_model(*, responses):
    # intent_lab 只给外层路由模型配置 JSON，内层策略和回答仍用原来的假模型。
    if responses[0].startswith("{"):
        return _TimeoutRouter()
    return FakeListChatModel(responses=responses)


async def _request(case, message, label=None, reason=None):
    # 仅本次请求添加样例。沿用原有的 FastAPI 路由、SSE 解析与离线检索配置。
    with patch.dict(intent_lab.CASES, {case: (message, label, reason)}):
        return await intent_lab.run_intent(case)


async def run_routing(case):
    from backend.api.v1 import unified_chat

    if case == "intent_misfire":
        examples = [
            ("介绍一下 Redis", unified_chat._REPLY_IDENTITY),
            ("怎么用 Redis 做缓存？", unified_chat._REPLY_CAPABILITY),
            ("你能帮我批改试卷吗？", unified_chat._REPLY_CAPABILITY),
        ]
        for message, template in examples:
            events = await _request(case, message)
            assert [e["type"] for e in events] == ["token", "done"]
            assert events[0]["content"] == template
        print("三条业务问题均被规则提前拦截。可对照 intent_qa 和 intent_exam。")
        return

    question = "Redis 是什么？"
    if case == "intent_invalid":
        expected_reason = "需要查阅技术资料"
        events = await _request(case, question, "knowledge_lookup", expected_reason)
    elif case == "intent_timeout":
        expected_reason = "路由判断异常，默认转入智能问答"
        with patch.object(intent_lab, "FakeListChatModel", _timeout_model):
            events = await _request(case, question)
    else:
        raise ValueError(f"未知路由练习 {case}")

    decision, meta = events[0], events[-2]
    assert decision["type"] == "routing_decision" and decision["agent_type"] == "qa"
    assert decision["reason"] == expected_reason
    assert meta["type"] == "meta" and meta["answer_mode"] == "rag"
    print("降级后仍完成问答", decision["reason"], meta["answer_mode"])

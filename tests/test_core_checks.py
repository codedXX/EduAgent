"""验证异常、日志、对话记忆、重试和编排逻辑。测试不访问外部服务。"""

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from backend.core import retry
from backend.core.exceptions import EduAgentBaseError, InvalidInputError, LLMAPIError
from backend.core.logger import get_logger
from backend.core.memory import build_config, should_trigger_summary, trim_messages_to_window
from backend.core.orchestrator import (
    AgentRequest,
    AgentResponse,
    AgentType,
    Orchestrator,
    PipelineResult,
    get_orchestrator,
)


def test_error_context_survives_base_class_catch():
    with pytest.raises(EduAgentBaseError, match="中转站超时") as caught:
        raise LLMAPIError("中转站超时", agent_type="qa", details={"timeout": 30})
    assert caught.value.agent_type == "qa"
    assert caught.value.details == {"timeout": 30}


def test_structured_log_preserves_exception(caplog):
    log = get_logger(__name__)
    try:
        1 / 0
    except ZeroDivisionError:
        log.error("计算错误", operation="divide", exc_info=True)

    record = caplog.records[-1]
    assert record.getMessage() == "计算错误 | operation='divide'"
    assert record.exc_info[0] is ZeroDivisionError


def test_dialogue_window_and_summary_threshold():
    system = SystemMessage(content="你是教学助手")
    messages = [system]
    for i in range(1, 7):
        messages.extend([HumanMessage(content=f"问题{i}"), AIMessage(content=f"回答{i}")])

    assert trim_messages_to_window(messages, window_size=3) == [system, *messages[-6:]]
    assert not should_trigger_summary(messages[:-1], threshold=3)
    assert should_trigger_summary(messages, threshold=3)
    assert not should_trigger_summary(messages)


@pytest.mark.asyncio
@pytest.mark.parametrize("failures", [0, 2])
async def test_retry_returns_success(monkeypatch, failures):
    monkeypatch.setattr(retry, "RETRY_DELAYS", [0.0, 0.0])
    calls = 0

    @retry.with_retry(agent_type="qa")
    async def run():
        nonlocal calls
        calls += 1
        if calls <= failures:
            raise LLMAPIError("网络抖动")
        return "success"

    assert await run() == "success"
    assert calls == failures + 1


@pytest.mark.asyncio
async def test_invalid_input_stops_immediately():
    calls = 0

    @retry.with_retry(agent_type="qa")
    async def run():
        nonlocal calls
        calls += 1
        raise InvalidInputError("输入非法")

    with pytest.raises(InvalidInputError):
        await run()
    assert calls == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("agent,system_fallback", [("qa", False), ("", True)])
async def test_exhausted_retries_use_correct_fallback(monkeypatch, agent, system_fallback):
    monkeypatch.setattr(retry, "RETRY_DELAYS", [0.0, 0.0])
    calls = 0

    @retry.with_retry(agent_type=agent)
    async def run():
        nonlocal calls
        calls += 1
        raise LLMAPIError("连接超时")

    result = await run()
    assert calls == 3
    assert result["fallback_used"]
    assert result.get("system_fallback", False) is system_fallback
    assert result["content"]


def test_request_and_response_defaults():
    req = AgentRequest(
        student_id="stu-001", session_id="sess-abc", agent_type=AgentType.QA, user_message="什么是AI？"
    )
    assert req.tenant_id == "tenant_default"
    assert not req.pipeline_mode
    assert req.context == {}
    assert req.thread_id == "student_stu-001_session_sess-abc"
    assert build_config(req.student_id, req.session_id)["configurable"]["thread_id"] == req.thread_id

    response = AgentResponse(success=True, agent_type=AgentType.QA, content="回答")
    assert not response.fallback_used
    assert response.structured is None
    assert response.error_msg is None
    assert response.content == "回答"


def test_orchestrator_singleton_and_lazy_graph_cache():
    assert get_orchestrator() is get_orchestrator()
    orch = Orchestrator()
    assert not orch._agent_graphs
    graph = orch._get_agent_graph(AgentType.QA)
    assert orch._get_agent_graph(AgentType.QA) is graph


@pytest.mark.parametrize("score,fallback", [(78, False), (45, False), (70, True)])
def test_pipeline_aggregates_completed_steps(score, fallback):
    req = AgentRequest(
        student_id="stu-001", session_id="sess-abc", agent_type=AgentType.RESUME,
        user_message="帮我准备求职", pipeline_mode=True,
    )
    steps = [
        AgentResponse(
            success=True, agent_type=AgentType.RESUME, content="简历",
            structured={"weighted_score": score}, fallback_used=fallback,
        )
    ]
    if score >= 60:
        steps.append(AgentResponse(success=True, agent_type=AgentType.INTERVIEW, content="面试"))
    result = Orchestrator()._aggregate_pipeline(PipelineResult(steps=steps), req)
    assert result.success
    assert result.fallback_used is fallback
    assert result.structured["step_1"]["structured"] == {"weighted_score": score}
    assert ("step_2" in result.structured) == (len(steps) == 2)
    assert result.content == ("简历\n\n---\n\n面试" if len(steps) == 2 else "简历")

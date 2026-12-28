"""验证聊天问候规则和问答记忆节点。运行 python -m tests.self_checks.qa_nodes。"""

import asyncio
from uuid import uuid4

from langchain_core.messages import AIMessage, HumanMessage

from backend.agents.qa.nodes import save_memory_node
from backend.api.v1.unified_chat import _REPLY_HELLO, _pre_filter
from backend.config import get_settings


async def main():
    for message in ("你好", "你好.", "你好！"):
        assert _pre_filter(message) == _REPLY_HELLO
    assert _pre_filter("你好，Redis 是什么？") is None
    print("问候词命中模板，带技术问题的消息交给意图识别。")

    state = {
        "messages": [
            HumanMessage(content="模型训练的时候是怎么计算梯度的"),
            AIMessage(content="反向传播的算法"),
        ],
        "student_id": str(uuid4()),
        "tenant_id": get_settings().default_tenant_id,
        "session_id": str(uuid4()),
        "existing_summary": "已学习反向传播",
        "should_summarize": False,
    }
    result = await save_memory_node(state)
    assert result == {}
    print("当前轮次未触发摘要，记忆节点没有向图返回状态更新。")


if __name__ == "__main__":
    asyncio.run(main())

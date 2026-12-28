"""手动调用问答图或对话摘要，会使用项目配置的模型，问答还可能写入数据库。"""

import argparse
import asyncio
from uuid import UUID, uuid4

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from backend.config import get_settings
from backend.core.memory import compress_to_summary, should_trigger_summary
from backend.core.orchestrator import AgentRequest, AgentType, Orchestrator


async def check_qa(student_id: UUID):
    request = AgentRequest(
        student_id=str(student_id), session_id=str(uuid4()), tenant_id=get_settings().default_tenant_id,
        agent_type=AgentType.QA, user_message="什么是AI？",
    )
    response = await Orchestrator().handle(request)
    if not response.success:
        raise RuntimeError(response.error_msg or response.content)
    print(response.content)


async def check_summary():
    messages = [SystemMessage(content="你是教学助手")]
    for i in range(1, 7):
        messages.extend([HumanMessage(content=f"问题{i}"), AIMessage(content=f"回答{i}")])
    assert should_trigger_summary(messages, threshold=3)
    summary = await compress_to_summary(messages)
    assert summary
    print(summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    checks = parser.add_subparsers(dest="check", required=True)
    qa = checks.add_parser("qa", help="使用开发库的学员账号运行问答图")
    qa.add_argument("--student-id", type=UUID, required=True, help="默认租户中已有的开发学员 UUID")
    checks.add_parser("summary", help="检查摘要生成")
    args = parser.parse_args()
    asyncio.run(check_qa(args.student_id) if args.check == "qa" else check_summary())

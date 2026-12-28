"""先启动加法服务，再从项目根目录运行 python -m learning.mcp.check_hello。"""

import asyncio

from backend.mcp.client import call_mcp_tool, list_mcp_tools


async def main():
    base = "http://127.0.0.1:8009"
    print("已注册工具：", [t["name"] for t in await list_mcp_tools(base)])
    # 项目客户端用列表返回 MCP 消息，加法工具只有一个结果。
    (result,) = await call_mcp_tool(base, "add", {"a": 3, "b": 5})
    print("add(3, 5) =", result)      # 预期：8


if __name__ == "__main__":
    asyncio.run(main())

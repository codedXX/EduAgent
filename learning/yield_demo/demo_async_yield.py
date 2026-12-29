"""async def + yield 的最小示例。"""

import asyncio


async def async_numbers():
    """异步生成器：每隔一小段时间交出一个数字。"""
    for number in range(1, 4):
        await asyncio.sleep(0.2)
        yield number


async def main():
    print("开始消费异步生成器")

    async for number in async_numbers():
        print(f"收到: {number}")

    print("消费结束")


if __name__ == "__main__":
    asyncio.run(main())

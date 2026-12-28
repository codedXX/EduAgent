"""读取本地配置并通过真实数据库依赖检查连接，全程只执行查询。"""

import asyncio

from sqlalchemy import text

from backend.config import get_settings
from backend.dependencies import engine, get_db


async def main():
    settings = get_settings()
    # 避免把含密码的连接串输出到控制台。
    assert engine.url.database == settings.db_name
    assert engine.url.username == settings.db_user
    try:
        async for db in get_db():
            result = await db.execute(text(
                "SELECT current_database(), count(*) "
                "FROM information_schema.tables WHERE table_schema = 'public'"
            ))
            name, table_count = result.one()
            assert name == settings.db_name
            print(f"已连接 {name}，public 下有 {table_count} 张表。")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())

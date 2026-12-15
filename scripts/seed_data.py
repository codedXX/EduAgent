# scripts/seed_data.py
# 执行：python -m scripts.seed_data
# 用途：灌入本地开发测试账号

import asyncio
import uuid
import asyncpg                       # PostgreSQL 异步驱动（脚本直接用它，简单直接）
from passlib.context import CryptContext
from backend.config import get_settings
# 兼容性补丁：同 auth.py，让 passlib 能读到 bcrypt 版本
import bcrypt as _b, types as _t
if not hasattr(_b, "__about__"):
    _b.__about__ = _t.SimpleNamespace(__version__=getattr(_b, "__version__", "4.x"))

s = get_settings()
# 用环境变量拼出 asyncpg 的连接串（注意 asyncpg 用的是 postgresql:// 而非 +asyncpg）
DB_DSN = (
    f"postgresql://{s.db_user}:{s.db_password}"
    f"@{s.db_host}:{s.db_port}"
    f"/{s.db_name}"
)

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
TENANT_ID = "tenant_default"
TEST_PASSWORD = "123456"  # 仅用于本地开发测试


async def seed_users():
    """灌入 4 个测试账号（已存在则跳过）。"""
    conn = await asyncpg.connect(DB_DSN)             # 连接数据库
    print("✅ 数据库连接成功，开始灌入测试账号...")
    try:
        users = [
            {"username": "admin",     "email": "admin@eduagent.local",     "role": "admin"},
            {"username": "teacher01", "email": "teacher01@eduagent.local", "role": "teacher"},
            {"username": "student01", "email": "student01@eduagent.local", "role": "student"},
            {"username": "student02", "email": "student02@eduagent.local", "role": "student"},
        ]
        async with conn.transaction():
            await conn.executemany(
                """
                INSERT INTO users (id, tenant_id, username, email, password_hash, role)
                VALUES ($1, $2, $3, $4, $5, $6)
                ON CONFLICT (tenant_id, email) DO NOTHING
                """,
                [
                    (uuid.uuid4(), TENANT_ID, u["username"], u["email"],
                     pwd_context.hash(TEST_PASSWORD), u["role"])
                    for u in users
                ],
            )
        print(f"✅ 测试账号处理完成（共 {len(users)} 个，已存在则跳过）")
    finally:
        await conn.close()                           # 无论成败都关闭连接


if __name__ == "__main__":
    asyncio.run(seed_users())
    ...

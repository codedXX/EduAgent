"""只启动认证路由，供单独检查 /login 和 /me。完整应用使用 backend.main:app。"""

from fastapi import FastAPI

from backend.api.v1.auth import router


if __name__ == "__main__":
    import uvicorn

    app = FastAPI()
    app.include_router(router)
    uvicorn.run(app, host="127.0.0.1", port=8000)

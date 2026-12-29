# `yield` 与 `async def` 入门

这个目录用三个很小的例子说明：

1. `return` 和 `yield` 的区别；
2. 普通生成器如何被 `for` 消费；
3. `async def` 与 `yield` 组合成异步生成器，并被 `async for` 消费。

## 运行

在项目根目录执行：

```bash
uv run learning/yield_demo/demo_yield.py
uv run learning/yield_demo/demo_async_yield.py
```

## 先记住一句话

- `return`：一次性返回最终结果，函数结束。
- `yield`：先交出一份结果，函数暂停；下次继续迭代时，从暂停的位置接着执行。
- `async def`：函数内部可以使用 `await`，适合等待网络、数据库等异步操作。
- `async def` + `yield`：异步生成器，用 `async for` 一份一份地读取结果。

## 和流式输出的关系

大模型客户端可能已经用 `astream()` 帮我们从模型那里一段一段地拿数据，但 Web 接口还要把这些数据交给前端。常见写法是：

```python
async def event_generator():
    async for chunk in chain.astream(message):
        yield {"event": "message", "data": chunk}
```

这里的 `yield` 不是重新实现模型流式输出，而是把后端收到的每一段数据继续交给 SSE 响应。

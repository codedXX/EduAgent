"""通过 debug_eduagent.py short / long 调试 QA 记忆。只在进程内模拟外部依赖。"""

from unittest.mock import AsyncMock, MagicMock, patch

from langchain_core.messages import AIMessage, HumanMessage

from backend.agents.qa.graph import build_qa_graph
from backend.agents.qa.nodes import save_memory_node
from backend.core import memory
from backend.core.reranker import RankedDocument

SUMMARY = "学员想弄清 Redis 缓存失效条件。"


async def ask(session_id, question, *, seed_rounds=0):
    """模拟普通接口每次重建图，只发送本轮问题。可先向检查点放入几轮模拟历史。"""
    graph = build_qa_graph()
    config = memory.build_config("s1", session_id)
    if seed_rounds:
        history = []
        for i in range(1, seed_rounds + 1):
            history.extend([HumanMessage(content=f"第{i}问"), AIMessage(content=f"第{i}答")])
        await graph.aupdate_state(config, {"messages": history}, as_node="save_memory")

    state = {
        "student_id": "s1", "session_id": session_id, "tenant_id": "lab",
        "messages": [HumanMessage(content=question)], "enable_web_search": False,
    }
    result = await graph.ainvoke(state, config=config)
    print(config["configurable"]["thread_id"], "回复后消息数", len(result["messages"]))
    return result


async def short_memory(qa):
    print("① 相同会话追加消息，切换会话隔离历史")
    first = await ask("A", "课程里的 Redis 是什么？")
    second = await ask("A", "课程里的 Redis 缓存何时失效？")
    other = await ask("B", "课程里的 Redis 缓存何时失效？")
    assert [len(s["messages"]) for s in (first, second, other)] == [2, 4, 2]

    print("② 会话 C 已有 11 轮对话。比较检查点与实际送给模型的消息。")
    result = await ask("C", "课程里的 Redis 第12问", seed_rounds=11)
    prompt = qa.ainvoke.await_args.args[0]
    print("模型输入", len(prompt), "条，含系统消息、20 条历史及当前问题")
    print("历史从", prompt[1].content, "到", prompt[-2].content)
    assert len(result["messages"]) == 24 and len(prompt) == 22
    assert (prompt[1].content, prompt[-2].content) == ("第2问", "第11答")


async def long_memory(qa, summaries):
    print("① 真实图执行第 10 轮。先看生成节点检查时有几条消息，再看合并后。")
    result = await ask("A", "课程里的 Redis 缓存何时失效？", seed_rounds=9)
    print("图中 should_summarize", result["should_summarize"], "模拟摘要表", summaries)

    print("② 教学对照。手动用回复合并后的消息重新判断，再调用保存节点。")
    after_reply = memory.should_trigger_summary(result["messages"])
    print("重新判断", after_reply)
    await save_memory_node({**result, "should_summarize": after_reply})
    print("模拟摘要表", summaries)
    assert summaries.get("student_s1_session_A") == SUMMARY

    print("③ 模拟进程重启。使用空的检查点，保留模拟摘要表。")
    with patch.object(memory, "_memory_savers", {}):
        restored = await ask("A", "课程里的 Redis 过期策略是什么？")
        system = qa.ainvoke.await_args.args[0][0].content
        print("同一会话的系统提示词含摘要", SUMMARY in system)
        assert len(restored["messages"]) == 2 and SUMMARY in system
        other = await ask("B", "课程里的 Redis 过期策略是什么？")
        print("不同会话读到的摘要", other["existing_summary"])
        assert other["existing_summary"] is None


async def run_memory(case):
    # 保留原节点构造的 SQL，只替换执行端。内存字典无法验证真实 PostgreSQL 持久化。
    summaries = {}

    async def execute(statement, params):
        sql = str(statement).strip()
        if sql.startswith("SELECT summary FROM qa_sessions"):
            value = summaries.get(params["tid"])
            row = MagicMock()
            row.fetchone.return_value = (value,) if value else None
            return row
        if sql.startswith("INSERT INTO qa_sessions"):
            summaries[params["thread_id"]] = params["summary"]
            return
        raise AssertionError(sql)

    db = MagicMock()
    db.execute = execute
    qa = AsyncMock()
    qa.ainvoke.side_effect = lambda _: AIMessage(content="模拟课程回答")
    summarizer = AsyncMock()
    summarizer.ainvoke.return_value = AIMessage(content=SUMMARY)
    chunk = RankedDocument("Redis 可设置过期时间。", 0.92, 0, {"source_name": "缓存讲义"})

    with (
        patch.object(memory, "_memory_savers", {}),
        patch("backend.dependencies.AsyncSessionLocal") as session,
        patch("backend.agents.qa.nodes.get_llm", return_value=qa),
        patch("backend.core.llm_factory.get_llm", return_value=summarizer),
        patch("backend.core.reranker.retrieve", return_value=([chunk], chunk.score)),
        patch("backend.mcp.client.call_mcp_tool", return_value=[]),
    ):
        session.return_value.__aenter__.return_value = db
        if case == "short":
            await short_memory(qa)
        elif case == "long":
            await long_memory(qa, summaries)
        else:
            raise ValueError(case)

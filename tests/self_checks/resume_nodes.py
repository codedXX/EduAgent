"""默认只编译简历图。另传 --state 和 --student-id 时调用模型并在测试库验证结果写入。"""

import argparse
import asyncio
import json
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import text


async def check_summary_and_save(path: Path, student_id: UUID):
    from backend.agents.resume.nodes import generate_summary_node, save_results_node
    from backend.dependencies import AsyncSessionLocal

    data = json.loads(path.read_text(encoding="utf-8"))
    review_id = uuid4()
    # 只读取评审字段。保存节点会清理 pdf_local_path，不能把输入文件里的路径传给它。
    state = {key: data[key] for key in ("structured", "weighted_score", "dimension_scores", "issues")}
    state.update(review_id=str(review_id), student_id=str(student_id))
    async with AsyncSessionLocal() as session:
        tenant_id = (await session.execute(
            text("SELECT tenant_id FROM users WHERE id = :student_id"), {"student_id": student_id}
        )).scalar_one()

    state.update(await generate_summary_node(state))
    async with AsyncSessionLocal.begin() as session:
        await session.execute(
            text("""INSERT INTO resume_reviews (id, tenant_id, student_id, pdf_minio_path, status)
                    VALUES (:id, :tenant_id, :student_id, '', 'processing')"""),
            {"id": review_id, "tenant_id": tenant_id, "student_id": student_id},
        )
    try:
        await save_results_node(state)
        async with AsyncSessionLocal() as session:
            row = (await session.execute(
                text("SELECT status, scores, structured_data, issues, summary FROM resume_reviews WHERE id = :id"),
                {"id": review_id},
            )).mappings().one()
        assert row["status"] == "done"
        assert row["scores"]["weighted_score"] == state["weighted_score"]
        assert row["structured_data"] == state["structured"]
        assert row["issues"] == state["issues"]
        assert row["summary"] == state["summary"]
        print("简历审查结果写入与回读一致。")
    finally:
        async with AsyncSessionLocal.begin() as session:
            await session.execute(text("DELETE FROM resume_reviews WHERE id = :id"), {"id": review_id})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, help="可用于模型调用的脱敏简历评审状态 JSON")
    parser.add_argument("--student-id", type=UUID, help="开发数据库已有的学员 UUID")
    args = parser.parse_args()
    if bool(args.state) != bool(args.student_id):
        parser.error("--state 和 --student-id 需一同提供")

    from backend.agents.resume.graph import build_resume_graph

    nodes = set(build_resume_graph().get_graph().nodes) - {"__start__", "__end__"}
    assert nodes == {
        "upload_to_minio", "download_pdf", "extract_text", "extract_structured",
        "run_six_dimensions", "diagnose_issues", "generate_summary", "save_results",
    }
    print("简历图编译成功，已核对 8 个节点。")
    if args.state:
        asyncio.run(check_summary_and_save(args.state, args.student_id))


if __name__ == "__main__":
    main()

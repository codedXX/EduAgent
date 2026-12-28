"""在开发数据库验证成绩发布。运行 python -m tests.self_checks.exam_publish。

读取已有题目，写入一条独立的测试提交及其成绩，结束时清理本次记录。
"""

import asyncio
from uuid import uuid4

from sqlalchemy import text

from backend.agents.exam.nodes import apply_teacher_decision_node, publish_results_node
from backend.dependencies import AsyncSessionLocal


async def check_publish_results():
    async with AsyncSessionLocal.begin() as session:
        question = (await session.execute(text(
            "SELECT id, tenant_id FROM questions WHERE question_type = 'short_answer' LIMIT 1"
        ))).first()
        if question is None:
            raise RuntimeError("开发库中没有简答题。请先导入试卷和题目。")
        submission_id = str(uuid4())
        await session.execute(
            text("""
                INSERT INTO exam_submissions (id, tenant_id, source, status)
                VALUES (:id, :tenant_id, 'word', 'pending_review')
            """),
            {"id": submission_id, "tenant_id": question.tenant_id},
        )

    try:
        question_id = str(question.id)
        state = {
            "submission_id": submission_id,
            "pre_review_summary": {"by_question": [{
                "question_id": question_id,
                "question_type": "short_answer",
                "score": 7,
                "full_score": 10,
                "ai_feedback": "基本正确，表述不完整",
                "student_answer": "递归是函数调用自身的过程",
                "knowledge_tag": "递归算法",
            }]},
            "teacher_decision": {
                "action": "modify",
                "teacher_id": "",
                "modifications": [{
                    "question_id": question_id,
                    "new_score": 8,
                    "comment": "核心概念正确，调高至 8 分",
                }],
            },
            "weak_points": [{"tag": "递归算法"}],
            "weak_points_summary": "建议补充递归练习",
        }
        state.update(await apply_teacher_decision_node(state))
        result = await publish_results_node(state)
        assert result["published"] and result["structured_output"]["final_score"] == 8

        async with AsyncSessionLocal() as session:
            row = (await session.execute(
                text("""
                    SELECT s.status, r.ai_score, r.teacher_score, r.final_score
                    FROM exam_submissions s JOIN exam_reviews r ON r.submission_id = s.id
                    WHERE s.id = :id
                """),
                {"id": submission_id},
            )).one()
            assert tuple(row) == ("published", 7, 8, 8)
    finally:
        # exam_reviews 的 submission_id 外键会级联清理这条提交对应的成绩。
        async with AsyncSessionLocal.begin() as session:
            await session.execute(
                text("DELETE FROM exam_submissions WHERE id = :id"), {"id": submission_id}
            )
    print("成绩发布和数据库回读验证通过，已清理测试提交。")


if __name__ == "__main__":
    asyncio.run(check_publish_results())

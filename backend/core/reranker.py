from dataclasses import dataclass

from backend.core import dashscope
from backend.core.knowledge_base import KnowledgeBaseClient, keyword_vector
from backend.core.logger import get_logger

logger = get_logger(__name__)


@dataclass
class RankedDocument:
    content: str
    score: float
    original_index: int
    metadata: dict


def retrieve(
    query: str,
    tenant_id: str,
    course_id: str | None = None,
    recall_top_k: int = 10,
    rerank_top_k: int = 3,
) -> tuple[list[RankedDocument], float]:
    """百炼查询向量 → Milvus 混合召回 → 百炼精排。"""
    if not query.strip() or recall_top_k <= 0 or rerank_top_k <= 0:
        return [], 0.0

    dense = dashscope.embed([query], "query")[0]
    kb = KnowledgeBaseClient()
    candidates = kb._hybrid_search(
        query_embedding=dense,
        query_sparse=keyword_vector(query),
        top_k=recall_top_k,
        filters=kb._build_filter(tenant_id, course_id),
    )
    if not candidates:
        return [], 0.0

    texts = [doc["content"] for doc in candidates]
    scores = dashscope.rerank(query, texts, rerank_top_k)
    ranked = [
        RankedDocument(texts[i], score, i, candidates[i]["metadata"])
        for i, score in scores
    ]
    confidence = ranked[0].score if ranked else 0.0
    logger.info("reranker.done", candidates=len(texts), confidence=confidence)
    return ranked, confidence

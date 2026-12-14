"""百炼原生 HTTP 接口。聊天中转站不参与向量检索。"""

import math
from typing import Literal

import httpx

from backend.config import get_settings

VECTOR_DIM = 1024
MAX_BATCH_SIZE = 20
_client = httpx.Client(timeout=httpx.Timeout(60, connect=10), trust_env=False)


def _request(path: str, model: str, inputs: dict, parameters: dict) -> dict:
    settings = get_settings()
    key = settings.dashscope_api_key.strip()
    if not key:
        raise ValueError("请在 .env.local 中填写 DASHSCOPE_API_KEY")
    url = settings.dashscope_base_url.rstrip("/") + "/services/" + path
    response = _client.post(
        url,
        headers={"Authorization": f"Bearer {key}"},
        json={"model": model, "input": inputs, "parameters": parameters},
    )
    response.raise_for_status()
    data = response.json()
    if not isinstance(data.get("output"), dict):
        raise ValueError(f"百炼 {model} 返回异常，request_id={data.get('request_id')}")
    return data["output"]


def embed(texts: list[str], text_type: Literal["document", "query"]) -> list[list[float]]:
    """对输入顺序和维度做校验，防止将向量关联到错误的文档。"""
    vectors = []
    model = get_settings().dashscope_embedding_model
    for start in range(0, len(texts), MAX_BATCH_SIZE):
        batch = texts[start:start + MAX_BATCH_SIZE]
        output = _request(
            "embeddings/text-embedding/text-embedding", model,
            {"texts": batch}, {"text_type": text_type, "dimension": VECTOR_DIM},
        )
        rows = output["embeddings"]
        # 百炼原生 HTTP 使用 text_index，部分网关返回 index。
        by_index = {row.get("text_index", row.get("index")): row["embedding"] for row in rows}
        if len(rows) != len(batch) or set(by_index) != set(range(len(batch))):
            raise ValueError(f"百炼 {model} 返回的向量数量或索引异常")
        for i in range(len(batch)):
            vector = by_index[i]
            if len(vector) != VECTOR_DIM or not all(math.isfinite(x) for x in vector):
                raise ValueError(f"百炼 {model} 应返回 {VECTOR_DIM} 维有效向量")
            vectors.append(vector)
    return vectors


def rerank(query: str, documents: list[str], top_k: int) -> list[tuple[int, float]]:
    """返回按相关度降序排列的 (原始文档索引, 分数)。"""
    if not documents or top_k <= 0:
        return []
    model = get_settings().dashscope_rerank_model
    limit = min(top_k, len(documents))
    output = _request(
        "rerank/text-rerank/text-rerank", model,
        {"query": query, "documents": documents}, {"top_n": limit},
    )
    scores = {}
    for row in output["results"]:
        index, score = row["index"], float(row["relevance_score"])
        if not isinstance(index, int) or not 0 <= index < len(documents) or index in scores:
            raise ValueError(f"百炼 {model} 返回的文档索引异常")
        if not 0 <= score <= 1:
            raise ValueError(f"百炼 {model} 返回的相关度分数异常")
        scores[index] = score
    return sorted(scores.items(), key=lambda pair: pair[1], reverse=True)[:limit]

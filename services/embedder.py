"""语义搜索 Embedding 服务：基于 sentence-transformers + BGE-small-zh。"""

import logging

import numpy as np
from sentence_transformers import SentenceTransformer

logger = logging.getLogger(__name__)

MODEL_NAME = "BAAI/bge-small-zh-v1.5"
CHUNK_SIZE = 300
CHUNK_OVERLAP = 50


def chunk_text(text: str, max_chars: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """将长文本按滑窗切分为多个段落。"""
    if len(text) <= max_chars:
        return [text]
    chunks = []
    start = 0
    while start < len(text):
        end = start + max_chars
        chunks.append(text[start:end])
        start += max_chars - overlap
    return chunks


class Embedder:
    def __init__(self):
        logger.info("Loading embedding model: %s ...", MODEL_NAME)
        self.model = SentenceTransformer(MODEL_NAME)
        logger.info("Model loaded.")

    def encode(self, texts: list[str] | str) -> np.ndarray:
        """编码文本为归一化向量。"""
        return self.model.encode(texts, normalize_embeddings=True, convert_to_numpy=True)

    def build_index(self, docs: dict) -> dict:
        """为所有文档预计算 embedding 索引。

        返回: {doc_id: {"chunks": [str], "embeddings": np.ndarray}}
        """
        index = {}
        all_chunks_meta = []  # [(doc_id, chunk_idx, chunk_text), ...]
        all_chunks_text = []

        for doc_id, doc in docs.items():
            chunks = chunk_text(doc["text"])
            # 每个 chunk 前拼接标题，增强语义匹配
            title_prefix = doc["title"] + " "
            for i, chunk in enumerate(chunks):
                all_chunks_meta.append((doc_id, i))
                all_chunks_text.append(title_prefix + chunk)
            index[doc_id] = {"chunks": chunks}

        logger.info("Encoding %d chunks from %d docs ...", len(all_chunks_text), len(docs))
        all_embeddings = self.encode(all_chunks_text)
        logger.info("Encoding done.")

        # 按 doc_id 分组存放 embeddings
        ptr = 0
        for doc_id in docs:
            n = len(index[doc_id]["chunks"])
            index[doc_id]["embeddings"] = all_embeddings[ptr : ptr + n]
            ptr += n

        return index

    def search(
        self, query_vec: np.ndarray, index: dict, docs: dict, top_k: int = 10
    ) -> list[dict]:
        """语义搜索：返回按相似度降序排列的 top_k 结果。

        每个文档的得分为其所有 chunks 与 query 的最大点积（归一化后即余弦相似度）。
        snippet 取得分最高的 chunk 前 100 字。
        """
        scored = []
        for doc_id, entry in index.items():
            sims = entry["embeddings"] @ query_vec  # shape: (n_chunks,)
            best_idx = int(np.argmax(sims))
            score = float(sims[best_idx])
            snippet = entry["chunks"][best_idx][:100]
            scored.append({
                "id": doc_id,
                "title": docs[doc_id]["title"],
                "snippet": snippet,
                "score": round(score, 4),
            })

        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:top_k]

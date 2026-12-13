"""Local TF-IDF and keyword search over the supplied catalog service."""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import Any

from catalog import CatalogService

TOKEN = re.compile(r"[a-z0-9]+")


def tokens(text: str) -> list[str]:
    # Split punctuation so a user can type a SKU with spaces or hyphens.
    return TOKEN.findall(text.casefold())


@dataclass(frozen=True)
class SearchConfig:
    semantic_weight: float = 0.55
    exact_bonus: float = 0.50
    code_exact_bonus: float = 0.50
    overlap_bonus: float = 0.08
    auto_select_threshold: float = 0.68
    auto_select_margin: float = 0.16
    minimum_score: float = 0.08


class HybridSearch:
    def __init__(self, service: CatalogService, config: SearchConfig = SearchConfig()):
        self.service = service
        self.config = config
        self.rows = service.all_products()
        # The short name matters more than a long marketing description.
        documents = [
            tokens(f"{row['name']} {row['name']} {row['category']} {row['description']}")
            for row in self.rows
        ]
        document_frequency = Counter(token for doc in documents for token in set(doc))
        count = len(documents)
        self.idf = {
            token: math.log((count + 1) / (frequency + 1)) + 1
            for token, frequency in document_frequency.items()
        }
        self.vectors = [self._vector(doc) for doc in documents]
        self.norms = [self._norm(vector) for vector in self.vectors]

    def _vector(self, words: list[str]) -> dict[str, float]:
        counts = Counter(words)
        return {word: (1 + math.log(freq)) * self.idf.get(word, 0) for word, freq in counts.items()}

    @staticmethod
    def _norm(vector: dict[str, float]) -> float:
        return math.sqrt(sum(value * value for value in vector.values()))

    def rank(self, query: str) -> list[dict[str, Any]]:
        words = tokens(query)
        if not words:
            return []
        query_vector = self._vector(words)
        query_norm = self._norm(query_vector)
        normalized_query = " ".join(words)
        ranked = []
        for row, vector, norm in zip(self.rows, self.vectors, self.norms):
            semantic = (
                sum(query_vector.get(word, 0) * vector.get(word, 0) for word in query_vector)
                / (query_norm * norm)
                if query_norm and norm else 0.0
            )
            name_words = set(tokens(row["name"]))
            code_words = set(tokens(row["code"]))
            keyword = len(set(words) & (name_words | code_words)) / len(set(words))
            name = " ".join(tokens(row["name"]))
            code = " ".join(tokens(row["code"]))
            if normalized_query in name or normalized_query in code:
                keyword = max(keyword, 0.85)
            exact_code = normalized_query == code
            exact = normalized_query == name or exact_code
            score = (
                self.config.semantic_weight * semantic
                + (1 - self.config.semantic_weight) * keyword
                + (self.config.exact_bonus if exact else 0)
                + (self.config.code_exact_bonus if exact_code else 0)
                + (self.config.overlap_bonus if semantic > 0 and keyword > 0 else 0)
            )
            if score >= self.config.minimum_score:
                ranked.append({
                    "id": row["id"], "code": row["code"], "name": row["name"],
                    "category": row["category"], "score": round(score, 4),
                    "exact": exact,
                })
        ranked.sort(key=lambda item: (-item["score"], item["id"]))
        return ranked

    def decision(self, query: str) -> dict[str, Any]:
        ranked = self.rank(query)
        if not ranked:
            return {
                "status": "no_results",
                "message": "I couldn't find a match. Try a product name, SKU, or a shorter search.",
                "results": [],
            }
        top = ranked[0]
        margin = top["score"] - (ranked[1]["score"] if len(ranked) > 1 else 0)
        exact_count = sum(item["exact"] for item in ranked)
        unique_exact = top["exact"] and exact_count == 1
        if unique_exact or (exact_count < 2 and
            top["score"] >= self.config.auto_select_threshold
            and margin >= self.config.auto_select_margin
        ):
            return {"status": "selected", "product": top, "results": [top]}
        choices = ranked[:5]
        return {
            "status": "needs_clarification",
            "question": "Which of these products did you mean? Please pick an ID.",
            "results": choices,
        }

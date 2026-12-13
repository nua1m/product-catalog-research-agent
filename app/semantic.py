"""Optional OpenRouter embedding lookup for unfamiliar product language."""

from __future__ import annotations

import asyncio
import math
from typing import Any

from openai import AsyncOpenAI


def _unit(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(value * value for value in vector))
    return [value / norm for value in vector] if norm else vector


class OpenRouterSemanticLookup:
    """Embed catalog rows once per process, then embed each fallback query."""

    def __init__(self, api_key: str, model: str = "openai/text-embedding-3-small"):
        self.model = model
        self.client = AsyncOpenAI(api_key=api_key, base_url="https://openrouter.ai/api/v1")
        self._document_vectors: list[list[float]] | None = None
        self._lock = asyncio.Lock()

    async def similarities(self, query: str, rows: list[dict[str, Any]]) -> dict[str, float]:
        if self._document_vectors is None:
            async with self._lock:
                if self._document_vectors is None:
                    documents = [
                        f"{row['name']}. {row['category']}. {row['description'][:500]}"
                        for row in rows
                    ]
                    response = await self.client.embeddings.create(model=self.model, input=documents)
                    vectors = [_unit(item.embedding) for item in sorted(response.data, key=lambda item: item.index)]
                    if len(vectors) != len(rows):
                        raise RuntimeError("Embedding response did not cover the full catalog")
                    self._document_vectors = vectors
        response = await self.client.embeddings.create(model=self.model, input=query)
        query_vector = _unit(response.data[0].embedding)
        return {
            row["id"]: sum(a * b for a, b in zip(vector, query_vector))
            for row, vector in zip(rows, self._document_vectors)
        }

"""Local TF-IDF and keyword search over the supplied catalog service."""

from __future__ import annotations

import asyncio
import logging
import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import Any

from catalog import CatalogService
from .specs import Requirements
from .vocabulary import expand_query, tokens

logger = logging.getLogger(__name__)

# These words express a browsing request rather than a product specification.
BROWSE_WORDS = {
    "all", "any", "are", "available", "browse", "carry", "categories",
    "category", "do", "equipment", "have", "items", "list", "products",
    "sell", "some", "stock", "supplies", "types", "what", "which", "you",
    "and", "can", "could", "would", "your", "i", "we", "us", "see", "range",
    "catalog", "catalogue", "currently", "offer", "department", "kind", "selection",
    "options", "there", "stocked",
}

CATALOG_ID = re.compile(r"(?<![\w-])(?:P-\d+|\d{7})(?![\w-])", re.I)
COMPARISON = re.compile(r"\b(?:compar\w*|vs\.?|versus|differences?|side[ -]by[ -]side)\b", re.I)


def _browse_words(query: str) -> list[str]:
    # Keep shorthand normalization local to browsing; "U" can be part of a SKU.
    query = re.sub(r"\bwhat['’]s\b", "what is", query, flags=re.I)
    return ["you" if word == "u" else word for word in tokens(query)]


def is_catalog_overview(query: str) -> bool:
    words = set(_browse_words(query))
    overview_nouns = {"catalog", "catalogue", "inventory", "categories", "category", "items", "products"}
    if words - BROWSE_WORDS - overview_nouns - {"is"}:
        return False
    return bool(words & overview_nouns or "browse" in words or "list" in words or (
        "what" in words and words & {"have", "sell", "carry", "offer", "available", "stock"}
    ))


def _category_word(word: str) -> str:
    return word[:-1] if word.endswith("s") else word

@dataclass(frozen=True)
class SearchConfig:
    semantic_weight: float = 0.55
    exact_bonus: float = 0.50
    code_exact_bonus: float = 0.50
    overlap_bonus: float = 0.08
    auto_select_threshold: float = 0.68
    auto_select_margin: float = 0.16
    minimum_score: float = 0.08
    result_floor: float = 0.25
    semantic_fallback_trigger: float = 0.55
    semantic_fallback_minimum: float = 0.50


class HybridSearch:
    def __init__(self, service: CatalogService, config: SearchConfig = SearchConfig(), semantic_lookup=None):
        self.service = service
        self.config = config
        self.semantic_lookup = semantic_lookup
        self.rows = service.all_products()
        self.by_id = {row["id"].upper(): row for row in self.rows}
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

    def browse(self, query: str) -> dict[str, Any] | None:
        """List matching categories when the query asks to browse, not identify one item."""
        if is_catalog_overview(query):
            only_in_stock = re.search(r"\bin stock\b", query, re.I)
            counts = Counter(row["category"] for row in self.rows if not only_in_stock or (row["stock"] or 0) > 0)
            return {
                "status": "categories",
                "categories": [{"name": name, "count": counts[name]} for name in sorted(counts)],
                "in_stock_only": bool(only_in_stock),
                "results": [],
            }

        requested = {_category_word(word) for word in _browse_words(query) if word not in BROWSE_WORDS}
        if not requested:
            return None
        categories = sorted({row["category"] for row in self.rows})
        matching = [
            category for category in categories
            if requested <= {_category_word(word) for word in tokens(category)}
        ]
        if not matching:
            return None
        rows = [row for row in self.rows if row["category"] in matching]
        if re.search(r"\bin stock\b", query, re.I):
            rows = [row for row in rows if (row["stock"] or 0) > 0]
        return {
            "status": "category_results",
            "categories": matching,
            "total_count": len(rows),
            "results": [
                {key: row[key] for key in ("id", "code", "name", "category")}
                for row in rows
            ],
        }

    def _vector(self, words: list[str]) -> dict[str, float]:
        counts = Counter(words)
        return {word: (1 + math.log(freq)) * self.idf.get(word, 0) for word, freq in counts.items()}

    @staticmethod
    def _norm(vector: dict[str, float]) -> float:
        return math.sqrt(sum(value * value for value in vector.values()))

    def rank(self, query: str) -> list[dict[str, Any]]:
        original_words = tokens(query)
        if not original_words:
            return []
        words = expand_query(original_words)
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

    def _lookup(self, query):
        ids = list(dict.fromkeys(CATALOG_ID.findall(query.upper())))
        if not ids:
            return self.browse(query)
        if any(key not in self.by_id for key in ids):
            return {"status": "no_results", "message": "A requested catalog ID was not found. Check the ID.", "results": []}
        if len(ids) > 1 and COMPARISON.search(query):
            if len(ids) > 5:
                return {"status": "no_results", "message": "Please compare up to five IDs at a time.", "results": []}
            rows = []
            for key in ids:
                row = self.by_id[key]
                facts = {field: row[field] for field in ("id", "name", "price", "currency", "uom", "stock")}
                facts["description"] = row["description"][:150]
                rows.append(facts)
            return {"status": "comparison", "results": rows}
        rows = [{key: self.by_id[item][key] for key in ("id", "code", "name", "category")} for item in ids[:5]]
        if len(rows) == 1:
            return {"status": "selected", "product": rows[0], "results": rows}
        return {"status": "needs_clarification", "question": "Which catalog ID do you want?", "results": rows}

    def _local_search(self, query, buyer_text):
        inferred = Requirements.parse(query)
        buyer = Requirements.parse(buyer_text)
        limits = buyer.with_context(inferred) if buyer_text else inferred
        lookup = self._lookup(buyer_text) if buyer_text else None
        lookup = lookup or self._lookup(query)
        if lookup is None and limits.groups:
            lookup = self.browse(limits.remaining) or self.browse(inferred.remaining)
        if lookup:
            if lookup["status"] == "category_results" and (limits.groups or limits.materials or limits.excluded):
                choices = [r for r in lookup["results"] if not limits.missing(self.by_id[r["id"]])]
                if not choices:
                    return self._decision_from_ranked([]), [], limits, set()
                lookup.update(results=choices, total_count=len(choices))
            elif lookup["results"] and lookup["status"] in {"selected", "needs_clarification"}:
                matching = [r for r in lookup["results"] if not limits.missing(self.by_id[r["id"]])]
                if not matching:
                    return self._alternative(lookup["results"][0], limits), [], limits, set()
                if len(matching) == 1:
                    lookup = {"status": "selected", "product": matching[0], "results": matching}
                else:
                    lookup["results"] = matching
            return lookup, [], limits, set()

        ranked = self.rank(query)
        identity = set()
        if limits.groups or limits.excluded:
            # Rank product words independently of a numeric budget/rating. A cheap
            # bolt containing "40" is irrelevant to a query for lamps under RM40.
            filler = BROWSE_WORDS | {"i", "is", "it", "one", "fits", "rated", "uses", "use",
                                     "each", "per", "unit", "cost", "price", "id", "or"}
            words = [w for w in tokens(inferred.remaining) if w not in filler and w not in limits.excluded]
            family = self.rank(" ".join(words)) if words else []
            if family and family[0]["score"] >= self.config.result_floor and not (ranked and ranked[0]["exact"]):
                ranked = family
            if ranked:
                identity = set(words) & set(tokens(ranked[0]["name"]))
        return None, ranked, limits, identity

    def _alternative(self, row, limits):
        requirements = limits.missing(self.by_id[row["id"]])
        if any(f"without {word}" in requirements for word in limits.excluded):
            return {"status": "no_results", "results": [],
                    "message": "I couldn't confirm a matching product with the requested material exclusions."}
        missing = ", ".join(requirements)[:120]
        return {"status": "alternative", "results": [row],
                "question": f"I couldn't confirm a match for {missing}. Would you like this alternative instead?"}

    def _choose(self, ranked, limits, identity, *, allow_auto=True):
        result = self._choose_candidates(ranked, limits, identity, allow_auto=allow_auto)
        if (result["status"] in {"selected", "needs_clarification"}
                and {"jacket", "jackets"} & set(tokens(limits.remaining))
                and "vest" not in tokens(limits.remaining)
                and result["results"][0]["name"] == "High Visibility Vest"):
            return {"status": "alternative", "results": result["results"][:1],
                    "question": "Would a High Visibility Vest work as an alternative to a jacket? "
                                "Please choose its ID if you want it."}
        return result

    def _choose_candidates(self, ranked, limits, identity, *, allow_auto=True):
        if not ranked or ranked[0]["score"] < self.config.result_floor or not (limits.groups or limits.materials or limits.excluded):
            return self._decision_from_ranked(ranked, allow_auto=allow_auto)
        relevant = [row for row in ranked if row["score"] >= self.config.result_floor
                    and identity <= set(tokens(row["name"]))]
        if not relevant:
            return self._decision_from_ranked([])
        compatible = [row for row in relevant if not limits.missing(self.by_id[row["id"]])]
        if not compatible:
            return self._alternative(relevant[0], limits)
        return self._decision_from_ranked(compatible, allow_auto=allow_auto)

    def decision(self, query: str) -> dict[str, Any]:
        lookup, ranked, limits, identity = self._local_search(query, "")
        return lookup or self._choose(ranked, limits, identity)

    async def adecision(self, query: str, buyer_text: str = "") -> dict[str, Any]:
        lookup, local, limits, identity = await asyncio.to_thread(self._local_search, query, buyer_text)
        if lookup:
            return lookup
        if not tokens(query):
            return self._decision_from_ranked([])
        if not self.semantic_lookup or (local and local[0]["score"] >= self.config.semantic_fallback_trigger):
            return self._choose(local, limits, identity)
        try:
            similarity = await self.semantic_lookup.similarities(query, self.rows)
        except Exception:
            logger.warning("Semantic lookup unavailable; using local ranking", exc_info=True)
            return self._choose(local, limits, identity)
        if not similarity or max(similarity.values()) < self.config.semantic_fallback_minimum:
            return self._choose(local, limits, identity)
        local_scores = {item["id"]: item["score"] for item in local}
        ranked = []
        for row in self.rows:
            dense = similarity.get(row["id"], 0.0)
            if dense < 0.25 and row["id"] not in local_scores:
                continue
            ranked.append({
                "id": row["id"], "code": row["code"], "name": row["name"],
                "category": row["category"],
                "score": round(dense + 0.10 * local_scores.get(row["id"], 0.0), 4),
                "exact": False,
            })
        ranked.sort(key=lambda item: (-item["score"], item["id"]))
        # A semantic-only rescue is a suggestion, never an automatic choice.
        result = self._choose(ranked, limits, identity, allow_auto=False)
        result["strategy"] = "semantic_fallback"
        if result["status"] == "needs_clarification":
            result["question"] = (
                "I couldn't confirm an exact match. Are any of these close alternatives? "
                "Please pick an ID, or say none."
            )
        return result

    def _decision_from_ranked(self, ranked: list[dict[str, Any]], *, allow_auto: bool = True) -> dict[str, Any]:
        if not ranked or ranked[0]["score"] < self.config.result_floor:
            return {
                "status": "no_results",
                "message": "I couldn't find a match. Try a product name, SKU, or a shorter search.",
                "results": [],
            }
        top = ranked[0]
        margin = top["score"] - (ranked[1]["score"] if len(ranked) > 1 else 0)
        exact_count = sum(item["exact"] for item in ranked)
        unique_exact = top["exact"] and exact_count == 1
        if allow_auto and (unique_exact or (exact_count < 2 and
            top["score"] >= self.config.auto_select_threshold
            and margin >= self.config.auto_select_margin
        )):
            return {"status": "selected", "product": top, "results": [top]}
        choices = [item for item in ranked if item["exact"]][:5] if exact_count > 1 else ranked[:5]
        return {
            "status": "needs_clarification",
            "question": "Which of these products did you mean? Please pick an ID.",
            "results": choices,
        }

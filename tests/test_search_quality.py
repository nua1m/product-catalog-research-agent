"""Behavior checks for useful search results and safe no-match handling."""

from __future__ import annotations

import asyncio
import json
import unittest
from pathlib import Path

from app.search import HybridSearch
from catalog import CatalogService


class FakeSemanticLookup:
    def __init__(self, score: float):
        self.score = score

    async def similarities(self, query, rows):
        return {row["id"]: (self.score if row["id"] == "P-0052" else 0.1) for row in rows}


class SearchQualityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.search = HybridSearch(CatalogService())

    def test_supplied_retrieval_queries(self):
        cases = json.loads(Path("eval/queries.json").read_text(encoding="utf-8"))
        failures = []
        for case in cases:
            ranked = self.search.rank(case["query"])
            actual = ranked[0]["id"] if ranked else None
            if actual != case["expected_id"]:
                failures.append((case["query"], actual))
        self.assertEqual(failures, [])

    def test_practical_queries_and_absent_items(self):
        cases = json.loads(Path("eval/real_world_queries.json").read_text(encoding="utf-8"))
        failures = []
        for case in cases:
            decision = self.search.decision(case["query"])
            actual = decision["results"][0]["id"] if decision["status"] != "no_results" else None
            if actual != case["expected_id"]:
                failures.append((case["query"], actual))
        self.assertEqual(failures, [])

    def test_confidence_behavior(self):
        self.assertEqual(self.search.decision("jacket")["product"]["id"], "P-0052")
        self.assertEqual(self.search.decision("hex bolt")["status"], "needs_clarification")
        self.assertEqual(self.search.decision("pneumatic ratchet")["status"], "no_results")

    def test_embedding_fallback_requires_strong_signal(self):
        async def run():
            weak = HybridSearch(CatalogService(), semantic_lookup=FakeSemanticLookup(0.3))
            strong = HybridSearch(CatalogService(), semantic_lookup=FakeSemanticLookup(0.6))
            self.assertEqual((await weak.adecision("unknown widget"))["status"], "no_results")
            result = await strong.adecision("unknown widget")
            self.assertEqual(result["status"], "needs_clarification")
            self.assertEqual(result["strategy"], "semantic_fallback")
            self.assertEqual(result["results"][0]["id"], "P-0052")

        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()

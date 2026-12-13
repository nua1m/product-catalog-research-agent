"""Behavior checks for useful search results and safe no-match handling."""

from __future__ import annotations

import asyncio
import json
import unittest
from unittest.mock import Mock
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

    def test_jacket_singular_and_plural_use_same_local_match(self):
        async def run():
            service = CatalogService()
            semantic = Mock()
            search = HybridSearch(service, semantic_lookup=semantic)
            for singular, plural in (
                ("jacket", "jackets"),
                ("do u have any jacket?", "do u have any jackets?"),
                ("reflective jacket", "reflective jackets"),
            ):
                with self.subTest(query=plural):
                    self.assertEqual(search.rank(singular), search.rank(plural))
                    expected = search.decision(singular)
                    for query in (singular, plural):
                        result = await search.adecision(query, query)
                        self.assertEqual(result["status"], expected["status"])
                        self.assertIn(result["status"], {"selected", "needs_clarification"})
                        self.assertEqual(result["results"][0]["id"], "P-0052")
            for query in ("waterproof jackets", "leather jackets"):
                self.assertEqual((await search.adecision(query, query))["status"], "alternative")
            semantic.similarities.assert_not_called()

        asyncio.run(run())

    def test_budget_filter_checks_beyond_five_visible_choices(self):
        template = self.search.by_id["P-0017"]
        rows = [dict(template, id=f"T-{i}", price=2 if i < 7 else 1) for i in range(8)]
        service = Mock()
        service.all_products.return_value = rows
        search = HybridSearch(service)
        self.assertNotIn("T-7", [item["id"] for item in search.decision("Cable Gland PG16")["results"]])
        self.assertEqual(search.decision("Cable Gland PG16 below RM1.50")["product"]["id"], "T-7")

    def test_buyer_minimum_survives_exact_model_paraphrase(self):
        result = asyncio.run(self.search.adecision("LED panel 30 watts", "LED panel of at least 30 watts"))
        self.assertEqual(result["product"]["id"], "P-0033")

    def test_buyer_exclusion_survives_positive_model_paraphrase(self):
        result = asyncio.run(self.search.adecision("brass PG16 cable gland", "PG16 cable gland except brass"))
        self.assertEqual(result["product"]["id"], "P-0017")

    def test_pipe_range_requires_one_value_and_the_correct_dimension(self):
        for query in ("PVC pipe between 1 and 2 metres", "PVC pipe between 2 and 4 centimetres long"):
            self.assertEqual(self.search.decision(query)["status"], "alternative")
        result = self.search.decision("PVC pipe 25mm bore and a length between 300 and 310 cm")
        self.assertEqual(result["product"]["id"], "P-0058")

    def test_category_browsing(self):
        for query in ("Do you have electrical items?", "Show me electrical products", "electricals"):
            result = self.search.decision(query)
            self.assertEqual(result["status"], "category_results")
            self.assertEqual(result["categories"], ["Electrical", "Electricals"])
            self.assertEqual(result["total_count"], 9)
            self.assertEqual(len(result["results"]), 9)
            self.assertIn("0090013", {row["id"] for row in result["results"]})
            self.assertLessEqual(len(json.dumps(result, ensure_ascii=False, separators=(",", ":"))), 2000)
        self.assertEqual(self.search.decision("What products do you have?")["status"], "categories")
        self.assertIsNone(self.search.browse("electrical tape"))
        self.assertIsNone(self.search.browse("pneumatic ratchet"))

    def test_inventory_overview_and_specific_requests(self):
        for query in ("what items do u have", "What do you carry?", "What's in your inventory?"):
            with self.subTest(query=query):
                result = self.search.decision(query)
                self.assertEqual(result["status"], "categories")
                self.assertEqual(sum(row["count"] for row in result["categories"]), len(self.search.rows))
        stocked = self.search.decision("What items do u have in stock?")
        self.assertEqual(sum(row["count"] for row in stocked["categories"]),
                         sum((row["stock"] or 0) > 0 for row in self.search.rows))
        self.assertEqual(self.search.decision("what items do u have for plumbing?")["categories"], ["Plumbing"])
        self.assertIsNone(self.search.browse("what items do u have in my shortlist?"))
        self.assertIsNone(self.search.browse("do u have hex bolts?"))

    def test_every_catalog_id_and_unknown_ids(self):
        for row in self.search.rows:
            with self.subTest(product=row["id"]):
                result = self.search.decision(f"Get details for {row['id'].lower()}.")
                self.assertEqual(result["product"]["id"], row["id"])
        for query in ("P-9999", "0099998"):
            self.assertEqual(self.search.decision(query)["status"], "no_results")

    def test_buyer_requirements_survive_model_rewording(self):
        async def run():
            for query, buyer in (
                ("safety boots", "Do you carry safety boots in size 10?"),
                ("high visibility vest", "Find me a leather jacket"),
                ("Cordless Drill 18V", "Is there an 18V cordless drill under RM100?"),
                ("LED Panel Light 18W", "Can I buy a 75-watt LED panel?"),
            ):
                result = await self.search.adecision(query, buyer)
                self.assertEqual(result["status"], "alternative")
                self.assertNotIn("product", result)

        asyncio.run(run())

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

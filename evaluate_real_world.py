"""Check practical catalog queries, including out-of-catalog requests."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from app.search import HybridSearch
from catalog import CatalogService


def check_decision(case, result, rows):
    if result["status"] != case["status"]:
        return False
    ids = [row["id"] for row in result["results"]]
    if case["status"] == "selected":
        return result["product"]["id"] == case["expected_id"] and ids == [case["expected_id"]]
    if result.get("product") is not None:
        return False
    if case["status"] == "comparison":
        return ids == list(case["prices"]) and all(
            row["price"] == case["prices"][row["id"]] for row in result["results"]
        )
    if case["status"] == "alternative":
        allowed = case.get("expected_ids_any") or [case["expected_id"]]
        return bool(ids) and set(ids) <= set(allowed)
    if case["status"] == "category_results":
        expected = [row["id"] for row in rows if row["category"] in case["categories"]]
        return sorted(ids) == sorted(expected) and result["total_count"] == len(expected)
    if case["status"] == "categories":
        return {item["name"] for item in result["categories"]} == {row["category"] for row in rows}
    if case["status"] == "needs_clarification":
        return set(ids) == set(case["expected_choices"])
    return case["status"] == "no_results" and not ids


def main() -> int:
    cases = json.loads(Path("eval/real_world_queries.json").read_text(encoding="utf-8"))
    search = HybridSearch(CatalogService())
    failures = []
    outcomes = Counter()
    wrong_auto_selections = []
    for case in cases:
        decision = search.decision(case["query"])
        outcomes[decision["status"]] += 1
        actual_id = (
            decision["results"][0]["id"]
            if decision["results"] else None
        )
        if actual_id != case["expected_id"]:
            failures.append({
                "query": case["query"], "expected_id": case["expected_id"],
                "actual_id": actual_id, "status": decision["status"],
            })
        if decision["status"] == "selected" and actual_id != case["expected_id"]:
            wrong_auto_selections.append(case["query"])
    retrieval = {
        "correct": len(cases) - len(failures), "total": len(cases),
        "failures": failures, "outcomes": outcomes,
        "wrong_auto_selections": wrong_auto_selections,
    }
    decisions = json.loads(Path("eval/decision_queries.json").read_text(encoding="utf-8"))
    misses = []
    for case in decisions:
        result = search.decision(case["query"])
        if not check_decision(case, result, search.rows):
            misses.append({"case": case, "actual": result})
    print(json.dumps({
        "retrieval": retrieval,
        "decisions": {"correct": len(decisions) - len(misses), "total": len(decisions), "failures": misses},
    }, indent=2))
    return int(bool(misses or failures))


if __name__ == "__main__":
    raise SystemExit(main())

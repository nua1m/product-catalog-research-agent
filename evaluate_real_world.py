"""Check practical catalog queries, including out-of-catalog requests."""

from __future__ import annotations

import json
from pathlib import Path

from app.search import HybridSearch
from catalog import CatalogService


def main() -> None:
    cases = json.loads(Path("eval/real_world_queries.json").read_text(encoding="utf-8"))
    search = HybridSearch(CatalogService())
    failures = []
    outcomes = {"selected": 0, "needs_clarification": 0, "no_results": 0}
    wrong_auto_selections = []
    for case in cases:
        decision = search.decision(case["query"])
        outcomes[decision["status"]] += 1
        actual_id = (
            decision["results"][0]["id"]
            if decision["status"] != "no_results" else None
        )
        if actual_id != case["expected_id"]:
            failures.append({
                "query": case["query"], "expected_id": case["expected_id"],
                "actual_id": actual_id, "status": decision["status"],
            })
        if decision["status"] == "selected" and actual_id != case["expected_id"]:
            wrong_auto_selections.append(case["query"])
    print(json.dumps({
        "correct": len(cases) - len(failures), "total": len(cases),
        "failures": failures, "outcomes": outcomes,
        "wrong_auto_selections": wrong_auto_selections,
    }, indent=2))


if __name__ == "__main__":
    main()

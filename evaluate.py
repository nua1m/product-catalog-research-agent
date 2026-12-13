"""Evaluate top-1 product retrieval before and after one scoring change."""

from __future__ import annotations

import json
from pathlib import Path

from catalog import CatalogService
from app.search import HybridSearch, SearchConfig


def run(code_exact_bonus: float) -> dict:
    cases = json.loads(Path("eval/queries.json").read_text(encoding="utf-8"))
    search = HybridSearch(CatalogService(), SearchConfig(code_exact_bonus=code_exact_bonus))
    failures = []
    for case in cases:
        ranked = search.rank(case["query"])
        actual_id = ranked[0]["id"] if ranked else None
        if actual_id != case["expected_id"]:
            failures.append({
                "query": case["query"],
                "expected_id": case["expected_id"],
                "actual_id": actual_id,
            })
    return {
        "code_exact_bonus": code_exact_bonus,
        "correct": len(cases) - len(failures),
        "total": len(cases),
        "failures": failures,
    }


if __name__ == "__main__":
    print(json.dumps({"before": run(0.0), "after": run(0.50)}, indent=2))

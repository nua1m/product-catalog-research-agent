"""Run labeled buyer conversations against the configured live OpenRouter agent."""

import argparse
import asyncio
import json
from pathlib import Path
import re

from app.agent import build_agent


def currency_errors(answer, amounts):
    errors = []
    if re.search(r"[$]|\bUSD\b", answer, re.I):
        errors.append("catalog price labeled in dollars")
    for amount in amounts:
        if not re.search(r"(?<!\w)" + re.escape(amount) + r"(?!\d|\.\d)", answer):
            errors.append(f"missing catalog amount {amount}")
    return errors


async def evaluate(path):
    scenarios = json.loads(path.read_text(encoding="utf-8"))
    agent = build_agent()
    passed = total = 0
    for index, scenario in enumerate(scenarios):
        config = {"configurable": {"thread_id": f"buyer-{index}"}}
        print(f"\n{scenario['name']}")
        for turn in scenario["turns"]:
            state = await agent.ainvoke({"messages": [("user", turn["ask"])]}, config)
            answer = state["messages"][-1].content
            selected = (state.get("selected_product") or {}).get("id")
            shortlist = {item["id"]: item["quantity"] for item in state.get("shortlist") or []}
            errors = [f"missing answer pattern {pattern!r}" for pattern in turn["answer"]
                      if not re.search(pattern, answer, re.I)]
            errors.extend(currency_errors(answer, turn.get("amounts", [])))
            if "selected" in turn and selected != turn["selected"]:
                errors.append(f"expected selection {turn['selected']}, got {selected}")
            if shortlist != turn["shortlist"]:
                errors.append(f"expected shortlist {turn['shortlist']}, got {shortlist}")
            print(f"Buyer: {turn['ask']}\nAgent: {answer}\nShortlist: {shortlist}", flush=True)
            print("FAIL: " + ", ".join(errors) if errors else "PASS", flush=True)
            total += 1
            passed += int(not errors)
    print(f"\n{passed}/{total} live chat turns passed")
    return int(passed != total)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", nargs="?", type=Path, default=Path("eval/buyer_chats.json"))
    raise SystemExit(asyncio.run(evaluate(parser.parse_args().cases)))

"""Run the catalog agent in a terminal."""

from __future__ import annotations

import asyncio
import sys
import uuid

from app.agent import build_agent


async def main() -> None:
    try:
        agent = build_agent()
    except RuntimeError as exc:
        print(exc)
        sys.exit(1)
    config = {"configurable": {"thread_id": str(uuid.uuid4())}}
    print("Catalog agent ready. Type 'exit' to quit.")
    while True:
        try:
            prompt = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if prompt.lower() in {"exit", "quit"}:
            break
        if not prompt:
            continue
        try:
            result = await agent.ainvoke({"messages": [{"role": "user", "content": prompt}]}, config)
            print("Agent:", result["messages"][-1].content)
        except Exception as exc:
            print(f"Agent request failed: {exc}")


if __name__ == "__main__":
    asyncio.run(main())

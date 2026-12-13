"""Run the catalog agent in a terminal."""

from __future__ import annotations

import asyncio
import sys
import uuid
import argparse
from pathlib import Path

from app.agent import build_agent
from app.sessions import SessionStore, restore_session


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", default="default", help="Name of the local chat to resume.")
    parser.add_argument("--new", action="store_true", help="Start a new named chat.")
    args = parser.parse_args()
    session_name = uuid.uuid4().hex[:10] if args.new else args.session
    try:
        agent = build_agent()
    except RuntimeError as exc:
        print(exc)
        sys.exit(1)
    store = SessionStore(Path(__file__).resolve().parent / ".sessions" / "chats.sqlite3")
    revision, saved = store.load(session_name)
    config = {"configurable": {"thread_id": session_name}}
    await restore_session(agent, config, saved)
    print(f"Session: {session_name}. Completed turns are saved locally.")
    print("Type 'exit' to quit, 'clear shortlist' to empty your list, or 'new chat' to start fresh.")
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
        command = prompt.casefold().strip().rstrip(".!?")
        if command in {"new chat", "clear chat"}:
            session_name = uuid.uuid4().hex[:10]
            config = {"configurable": {"thread_id": session_name}}
            revision = 0
            print(f"Started empty session: {session_name}. Your previous session is still saved.")
            continue
        if command == "clear screen":
            print("\033[2J\033[H", end="")
            continue
        if command == "clear shortlist":
            existing = (await agent.aget_state(config)).values
            if "shortlist" not in existing:
                await agent.aupdate_state(config, {"shortlist": []}, as_node="__start__")
            await agent.aupdate_state(config, {"shortlist": {"replace": True, "items": []},
                                               "selected_product": None}, as_node="__start__")
            revision = store.save(session_name, revision, (await agent.aget_state(config)).values)
            print("Agent: Shortlist cleared.")
            continue
        try:
            result = await agent.ainvoke({"messages": [{"role": "user", "content": prompt}]}, config)
            revision = store.save(session_name, revision, result)
            print("Agent:", result["messages"][-1].content)
        except Exception as exc:
            print(f"Agent request failed: {exc}")
            # Continue from the most recent saved, completed turn.
            agent = build_agent()
            revision, saved = store.load(session_name)
            await restore_session(agent, config, saved)


if __name__ == "__main__":
    asyncio.run(main())

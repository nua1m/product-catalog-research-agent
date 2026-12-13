"""Save completed terminal chat turns in a local SQLite database."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path

from langchain_core.messages import messages_from_dict, messages_to_dict


class SessionStore:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS sessions (name TEXT PRIMARY KEY, revision INTEGER, state TEXT)")

    def load(self, name):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("SELECT revision, state FROM sessions WHERE name=?", (name,)).fetchone()
        if row is None:
            return 0, None
        state = json.loads(row[1])
        state["messages"] = messages_from_dict(state["messages"])
        return row[0], state

    def save(self, name, revision, state):
        payload = {key: state.get(key) for key in
                   ("selected_product", "offered_product_ids", "shortlist")}
        payload["offered_product_ids"] = state.get("offered_product_ids") or []
        payload["shortlist"] = state.get("shortlist") or []
        payload["messages"] = messages_to_dict(state.get("messages", []))
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("SELECT revision FROM sessions WHERE name=?", (name,)).fetchone()
            if (current[0] if current else 0) != revision:
                raise RuntimeError("This session changed in another terminal. Restart to reload it.")
            db.execute("INSERT OR REPLACE INTO sessions VALUES (?, ?, ?)",
                       (name, revision + 1, json.dumps(payload)))
        return revision + 1


async def restore_session(agent, config, saved):
    if saved is not None:
        await agent.aupdate_state(config, {"messages": [], "shortlist": []}, as_node="__start__")
        values = dict(saved)
        values["shortlist"] = {"replace": True, "items": saved.get("shortlist") or []}
        await agent.aupdate_state(config, values, as_node="__start__")

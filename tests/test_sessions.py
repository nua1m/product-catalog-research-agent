"""Restart and command regressions using the actual agent graph."""

import asyncio
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.memory import InMemorySaver

from app.agent import enforce_clarification
from app.search import HybridSearch
from app.sessions import SessionStore, restore_session
from app.state import AgentState
from app.tools import make_tools
from catalog import CatalogService
from test_workflows import ScriptedModel


class SessionTests(unittest.TestCase):
    def test_terminal_clear_command_and_restart(self):
        import chat
        service = CatalogService()

        def graph():
            return create_agent(model=ScriptedModel(), tools=make_tools(service, HybridSearch(service)),
                state_schema=AgentState, middleware=[enforce_clarification], checkpointer=InMemorySaver())

        with tempfile.TemporaryDirectory() as directory:
            store = SessionStore(Path(directory) / "chat.sqlite3")
            with patch.object(chat, "SessionStore", return_value=store), patch.object(chat, "build_agent", side_effect=graph):
                with patch.object(sys, "argv", ["chat.py", "--session", "commands"]), \
                     patch("builtins.input", side_effect=["clear", "clear shortlist", "exit"]):
                    asyncio.run(chat.main())
                _, saved = store.load("commands")
                self.assertEqual(saved["shortlist"], [])
                self.assertIn("clear screen", saved["messages"][-1].content)
                with patch.object(sys, "argv", ["chat.py", "--session", "commands"]), \
                     patch("builtins.input", side_effect=["what items do u have", "exit"]):
                    asyncio.run(chat.main())
                _, saved = store.load("commands")
                self.assertIn("63 catalog items", saved["messages"][-1].content)
    def test_saved_conversation_survives_a_new_process(self):
        async def run():
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "session.sqlite3"
                service = CatalogService()
                agent = create_agent(
                    model=ScriptedModel(responses=[
                        AIMessage(content="", tool_calls=[{"name": "search_products",
                            "args": {"query": "P-0017"}, "id": "search"}]),
                        AIMessage(content="", tool_calls=[{"name": "add_to_shortlist",
                            "args": {"product_id": "P-0017", "quantity": 2}, "id": "add"}]),
                        AIMessage(content="Saved."),
                    ]), tools=make_tools(service, HybridSearch(service)),
                    state_schema=AgentState, checkpointer=InMemorySaver(),
                )
                config = {"configurable": {"thread_id": "buyer"}}
                state = await agent.ainvoke({"messages": [HumanMessage(content="Add two P-0017")]}, config)
                store = SessionStore(path)
                store.save("buyer", 0, state)
                # Read and restore in another Python process, not just another object.
                script = """
import asyncio, sys
from pathlib import Path
from langchain.agents import create_agent
from langgraph.checkpoint.memory import InMemorySaver
from app.sessions import SessionStore, restore_session
from app.state import AgentState
from test_workflows import ScriptedModel
from app.search import HybridSearch
from app.tools import make_tools
from catalog import CatalogService
async def run():
    revision, saved = SessionStore(Path(sys.argv[1])).load('buyer')
    service = CatalogService()
    graph = create_agent(model=ScriptedModel(), tools=make_tools(service, HybridSearch(service)),
                         state_schema=AgentState, checkpointer=InMemorySaver())
    config = {'configurable': {'thread_id': 'buyer'}}
    await restore_session(graph, config, saved)
    state = (await graph.aget_state(config)).values
    assert state['shortlist'][0]['quantity'] == 2
    assert state['offered_product_ids'] == ['P-0017']
    assert any(m.type == 'human' and 'Add two' in m.content for m in state['messages'])
    assert revision == 1
asyncio.run(run())
"""
                result = await asyncio.to_thread(subprocess.run, [sys.executable, "-c",
                    "import sys; sys.path.insert(0, 'tests')\n" + script, str(path)],
                    capture_output=True, text=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stderr)
                with self.assertRaises(RuntimeError):
                    store.save("buyer", 0, state)
        asyncio.run(run())

    def test_bare_clear_changes_no_shortlist_items(self):
        async def run():
            service = CatalogService()
            agent = create_agent(model=ScriptedModel(), tools=make_tools(service, HybridSearch(service)),
                state_schema=AgentState, middleware=[enforce_clarification])
            item = dict(service.get_product("P-0017"), quantity=2)
            state = await agent.ainvoke({"messages": [HumanMessage(content="clear")], "shortlist": [item]})
            self.assertIn("clear screen", state["messages"][-1].content)
            self.assertIn("clear shortlist", state["messages"][-1].content)
            self.assertEqual(state["shortlist"][0]["quantity"], 2)
        asyncio.run(run())

"""Integration checks for state updates and LangChain tool execution."""

from __future__ import annotations

import asyncio
import json
import unittest

from langchain.agents import create_agent
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import Field

from app.agent import SYSTEM_PROMPT, enforce_clarification, time_model_call
from app.search import HybridSearch
from app.state import AgentState, add_shortlist_items
from app.tools import make_tools
from catalog import CatalogService
from evaluate_chats import currency_errors


class ScriptedModel(BaseChatModel):
    responses: list[AIMessage] = Field(default_factory=list)
    calls: int = 0

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        response = self.responses[self.calls]
        self.calls += 1
        return ChatResult(generations=[ChatGeneration(message=response)])


class WorkflowTests(unittest.TestCase):
    def test_remove_shortlist_items_without_research_and_preserve_other_rows(self):
        async def run():
            service = CatalogService()
            tools = make_tools(service, HybridSearch(service))
            self.assertEqual(len(tools), 4)
            items = [dict(service.get_product("P-0017"), quantity=3),
                     dict(service.get_product("P-0032"), quantity=1)]
            calls = [
                ("Remove one gland", {"product_id": "P-0017", "action": "remove", "quantity": 1}, "removed", 2),
                ("Remove 99 glands", {"product_id": "P-0017", "action": "remove", "quantity": 99}, "invalid_quantity", 2),
                ("Remove zero", {"product_id": "P-0017", "action": "remove", "quantity": 0}, "invalid_quantity", 2),
                ("Remove this absent item", {"product_id": "P-9999", "action": "remove"}, "not_in_shortlist", 2),
                ("Remove all glands", {"product_id": "P-0017", "action": "remove"}, "removed", 0),
            ]
            responses = []
            for n, (_, args, _, _) in enumerate(calls):
                responses.extend([AIMessage(content="", tool_calls=[{
                    "name": "add_to_shortlist", "args": args, "id": str(n),
                }]), AIMessage(content="Done.")])
            agent = create_agent(model=ScriptedModel(responses=responses), tools=tools,
                state_schema=AgentState, middleware=[enforce_clarification], checkpointer=InMemorySaver())
            config = {"configurable": {"thread_id": "remove"}}
            for n, (prompt, _, expected, count) in enumerate(calls):
                inputs = {"messages": [HumanMessage(content=prompt)]}
                if n == 0:
                    inputs["shortlist"] = items
                state = await agent.ainvoke(inputs, config)
                tool_result = next(m for m in reversed(state["messages"]) if isinstance(m, ToolMessage))
                self.assertEqual(json.loads(tool_result.content)["status"], expected)
                remaining = {r["id"]: r["quantity"] for r in state["shortlist"]}
                self.assertEqual(remaining.get("P-0017", 0), count)
                self.assertEqual(remaining["P-0032"], 1)
                if expected == "removed":
                    self.assertIn("Removed", state["messages"][-1].content)
            self.assertEqual(items[0]["quantity"], 3)
        asyncio.run(run())

    def test_overview_uses_real_tool_and_displays_every_category(self):
        async def run():
            service = CatalogService()
            agent = create_agent(
                model=ScriptedModel(), tools=make_tools(service, HybridSearch(service)),
                state_schema=AgentState, middleware=[enforce_clarification],
            )
            state = await agent.ainvoke({"messages": [HumanMessage(content="what items do u have")]})
            tools_used = [m for m in state["messages"] if isinstance(m, ToolMessage)]
            self.assertEqual([m.name for m in tools_used], ["search_products"])
            answer = state["messages"][-1].content
            for category in service.list_categories():
                count = sum(row["category"] == category for row in service.all_products())
                self.assertIn(f"- {category}: {count} items", answer)
            self.assertIn("Which category", answer)
            self.assertFalse(state.get("selected_product"))

        asyncio.run(run())

    def test_currency_check_rejects_dollars_even_with_correct_number(self):
        for reply in ("Added two for $2.60.", "RM2.60 ($2.60)", "USD 2.60", "RM2.600"):
            self.assertTrue(currency_errors(reply, ["RM2.60"]), reply)
        self.assertFalse(currency_errors("Added subtotal: RM2.60.", ["RM2.60"]))

    def test_wrong_model_currency_is_replaced_by_catalog_receipt(self):
        async def run():
            service = CatalogService()
            model = ScriptedModel(responses=[
                AIMessage(content="", tool_calls=[{
                    "name": "add_to_shortlist", "args": {"product_id": "P-0017", "quantity": 2}, "id": "add"
                }]),
                AIMessage(content="The total is $2.60."),
            ])
            agent = create_agent(model=model, tools=make_tools(service, HybridSearch(service)),
                                 state_schema=AgentState, middleware=[enforce_clarification])
            state = await agent.ainvoke({"offered_product_ids": ["P-0017"],
                                         "messages": [HumanMessage(content="Add two of those.")]})
            reply = state["messages"][-1].content
            self.assertIn("RM2.60", reply)
            self.assertNotIn("$", reply)
            self.assertEqual(state["shortlist"][0]["quantity"], 2)
        asyncio.run(run())

    def test_tool_rejects_boolean_quantity_before_it_reaches_state(self):
        service = CatalogService()
        add = make_tools(service, HybridSearch(service))[2]
        update = add.invoke({"type": "tool_call", "name": add.name, "id": "bool", "args": {
            "product_id": "P-0017", "quantity": True, "state": {"offered_product_ids": ["P-0017"]},
        }}).update
        self.assertEqual(json.loads(update["messages"][0].content)["status"], "invalid_quantity")
        self.assertNotIn("shortlist", update)

    def test_summary_after_parallel_add_uses_committed_quantities(self):
        async def run():
            service = CatalogService()
            model = ScriptedModel(responses=[
                AIMessage(content="", tool_calls=[
                    {"name": "get_shortlist", "args": {}, "id": "show"},
                    {"name": "add_to_shortlist", "args": {"product_id": "P-0017", "quantity": 2}, "id": "add"},
                ]),
                AIMessage(content="Your shortlist is empty."),
            ])
            agent = create_agent(model=model, tools=make_tools(service, HybridSearch(service)),
                                 state_schema=AgentState, middleware=[enforce_clarification])
            state = await agent.ainvoke({"offered_product_ids": ["P-0017"],
                "messages": [HumanMessage(content="Add two and show the whole shortlist.")]})
            reply = state["messages"][-1].content
            self.assertIn("P-0017: 2", reply)
            self.assertIn("Total: RM2.60.", reply)
            self.assertNotIn("empty", reply)
        asyncio.run(run())

    def test_parallel_searches_and_details_preserve_latest_batch(self):
        async def run():
            service = CatalogService()

            def batch(tool_name, field, ids):
                return AIMessage(content="", tool_calls=[
                    {"name": tool_name, "args": {field: key}, "id": tool_name + key} for key in ids
                ])

            ids = ["P-0032", "P-0033"]
            agent = create_agent(
                model=ScriptedModel(responses=[
                    batch("search_products", "query", ids),
                    batch("get_product_details", "product_id", ids),
                    AIMessage(content="Both products compared."),
                    batch("search_products", "query", ["P-0017"]),
                    AIMessage(content="Found the gland."),
                ]),
                tools=make_tools(service, HybridSearch(service)), state_schema=AgentState,
                checkpointer=InMemorySaver(),
            )
            config = {"configurable": {"thread_id": "parallel-comparison"}}
            state = await agent.ainvoke({"messages": [HumanMessage(content="Compare the two panels.")]}, config)
            results = [json.loads(m.content) for m in state["messages"] if isinstance(m, ToolMessage)]
            self.assertEqual([r["status"] for r in results], ["selected", "selected", "ok", "ok"])
            self.assertEqual(set(state["offered_product_ids"]), set(ids))
            self.assertIsNone(state["selected_product"])
            self.assertFalse(state.get("shortlist"))
            state = await agent.ainvoke({"messages": [HumanMessage(content="Find P-0017")]}, config)
            self.assertEqual(state["offered_product_ids"], ["P-0017"])
            self.assertEqual(state["selected_product"]["id"], "P-0017")

        asyncio.run(run())
    def test_shortlist_reducer(self):
        first = add_shortlist_items(None, [{"id": "P-0001", "quantity": 2}])
        merged = add_shortlist_items(first, [{"id": "P-0001", "quantity": 3}])
        self.assertEqual(merged[0]["quantity"], 5)
        self.assertEqual(first[0]["quantity"], 2)
        reset = add_shortlist_items(merged, {"replace": True, "items": [{"id": "P-0003", "quantity": 1}]})
        self.assertEqual(reset, [{"id": "P-0003", "quantity": 1}])

    def test_async_search_tool_updates_state(self):
        async def run():
            service = CatalogService()
            model = ScriptedModel(responses=[
                AIMessage(content="", tool_calls=[{
                    "name": "search_products", "args": {"query": "hex bolt"}, "id": "search_1"
                }]),
                AIMessage(content="Here are the choices."),
            ])
            agent = create_agent(
                model=model,
                tools=make_tools(service, HybridSearch(service)),
                system_prompt=SYSTEM_PROMPT,
                state_schema=AgentState,
                middleware=[enforce_clarification, time_model_call],
                checkpointer=InMemorySaver(),
            )
            result = await agent.ainvoke(
                {"messages": [HumanMessage(content="Find a hex bolt")]},
                {"configurable": {"thread_id": "integration-search"}},
            )
            self.assertIn("P-0001", result["offered_product_ids"])
            tool_messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
            self.assertEqual(len(tool_messages), 1)
            self.assertEqual(json.loads(tool_messages[0].content)["status"], "needs_clarification")
            self.assertLessEqual(len(tool_messages[0].content), 2000)
            self.assertEqual(
                sum(product_id in result["messages"][-1].content for product_id in result["offered_product_ids"]),
                len(result["offered_product_ids"]),
            )

        asyncio.run(run())

    def test_category_query_lists_all_electrical_items(self):
        async def run():
            service = CatalogService()
            model = ScriptedModel(responses=[AIMessage(content="", tool_calls=[{
                "name": "search_products",
                "args": {"query": "Do you have electrical items?"},
                "id": "category_search",
            }])])
            agent = create_agent(
                model=model,
                tools=make_tools(service, HybridSearch(service)),
                system_prompt=SYSTEM_PROMPT,
                state_schema=AgentState,
                middleware=[enforce_clarification, time_model_call],
                checkpointer=InMemorySaver(),
            )
            result = await agent.ainvoke(
                {"messages": [HumanMessage(content="Do you have electrical items?")]},
                {"configurable": {"thread_id": "category-search"}},
            )
            messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
            self.assertEqual(len(messages), 1)
            payload = json.loads(messages[0].content)
            self.assertEqual(payload["status"], "category_results")
            self.assertEqual(len(result["offered_product_ids"]), 9)
            self.assertTrue(all(row["id"] in result["messages"][-1].content for row in payload["results"]))
            self.assertLessEqual(len(messages[0].content), 2000)

        asyncio.run(run())

    def test_shortlist_across_turns_and_invalid_input(self):
        async def run():
            service = CatalogService()
            calls = [
                ("search_products", {"query": "FST-HB-M12X50"}),
                ("get_product_details", {"product_id": "P-0001"}),
                ("add_to_shortlist", {"product_id": "P-0001", "quantity": 2}),
                ("add_to_shortlist", {"product_id": "P-0001", "quantity": 3}),
                ("add_to_shortlist", {"product_id": "P-0001", "quantity": 0}),
                ("add_to_shortlist", {"product_id": "P-0001", "quantity": 1.5}),
                ("add_to_shortlist", {"product_id": "P-0001", "quantity": "two"}),
                ("add_to_shortlist", {"product_id": "P-9999", "quantity": 1}),
                ("get_product_details", {"product_id": "P-9999"}),
                ("get_shortlist", {}),
            ]
            responses = []
            for index, (name, args) in enumerate(calls):
                responses.extend([
                    AIMessage(content="", tool_calls=[{
                        "name": name, "args": args, "id": f"call_{index}"
                    }]),
                    AIMessage(content="Done."),
                ])
            agent = create_agent(
                model=ScriptedModel(responses=responses),
                tools=make_tools(service, HybridSearch(service)),
                system_prompt=SYSTEM_PROMPT,
                state_schema=AgentState,
                middleware=[enforce_clarification, time_model_call],
                checkpointer=InMemorySaver(),
            )
            config = {"configurable": {"thread_id": "integration-shortlist"}}
            result = None
            for index in range(len(calls)):
                result = await agent.ainvoke(
                    {"messages": [HumanMessage(content=f"Step {index}")]}, config
                )
            self.assertIsNotNone(result)
            self.assertEqual(result["shortlist"][0]["quantity"], 5)
            self.assertEqual(len(result["shortlist"]), 1)
            messages = [json.loads(m.content) for m in result["messages"] if isinstance(m, ToolMessage)]
            self.assertEqual([message["status"] for message in messages[-6:-3]], ["invalid_quantity"] * 3)
            self.assertEqual(messages[-3]["status"], "search_required")
            self.assertEqual(messages[-2]["status"], "not_found")
            self.assertEqual(messages[-1]["items"][0]["quantity"], 5)
            self.assertTrue(all(len(json.dumps(message)) <= 2000 for message in messages))

        asyncio.run(run())

    def test_previously_offered_boots_require_buyer_acceptance(self):
        async def run():
            service = CatalogService()
            calls = [
                ("search_products", {"query": "Safety Boots Size 7"}),
                ("add_to_shortlist", {"product_id": "P-0053", "quantity": 1}),
                ("add_to_shortlist", {"product_id": "P-0053", "quantity": 1}),
            ]
            responses = []
            for index, (name, args) in enumerate(calls):
                responses.extend([
                    AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": str(index)}]),
                    AIMessage(content="Done."),
                ])
            agent = create_agent(
                model=ScriptedModel(responses=responses), tools=make_tools(service, HybridSearch(service)),
                state_schema=AgentState, checkpointer=InMemorySaver(),
            )
            config = {"configurable": {"thread_id": "boot-acceptance"}}
            for prompt, status in [
                ("Find size 7 safety boots", "selected"),
                ("Add those if you have size 11", "requirements_mismatch"),
                ("Size 7 is fine after all, add one pair", "added"),
            ]:
                state = await agent.ainvoke({"messages": [HumanMessage(content=prompt)]}, config)
                message = next(m for m in reversed(state["messages"]) if isinstance(m, ToolMessage))
                self.assertEqual(json.loads(message.content)["status"], status)
                if status == "requirements_mismatch":
                    self.assertFalse(state.get("shortlist"))
                    self.assertIsNone(state["selected_product"])
            self.assertEqual(state["shortlist"][0]["quantity"], 1)

        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()

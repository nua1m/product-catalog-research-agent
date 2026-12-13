"""LangChain agent and OpenRouter model configuration."""

from __future__ import annotations

import logging
import os
import time
import json
from uuid import uuid4

from langchain.agents import create_agent
from langchain.agents.middleware import wrap_model_call
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver
from dotenv import load_dotenv

from catalog import CatalogService

from .search import HybridSearch, is_catalog_overview
from .semantic import OpenRouterSemanticLookup
from .state import AgentState
from .tools import make_tools, shortlist_view

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You help a user find catalog products and build a shortlist.
Use search_products for category availability and product searches before selecting
a product or using a product ID. Keep exact IDs and all requested sizes, units,
materials and price limits in the search query. An alternative requires an explicit
choice from the buyer before getting details or adding it. Never guess
an ID. If search_products returns needs_clarification, copy its question and
every returned choice with its ID; do not omit or reorder choices and do not add
your own follow-up question. After the user picks an ID,
call get_product_details before discussing or adding it. For shortlist requests,
use add_to_shortlist and get_shortlist rather than claiming you changed state.
For removal, call get_shortlist to identify existing items, then call
add_to_shortlist with action="remove". Omit quantity to remove the whole item.
Ask which item when the request is ambiguous. An item already on the shortlist
can be removed without another catalog search. Never treat a removal request
as a request merely to display the list.
If search_products returns category_results, list every returned product with
its ID and name. If it returns categories, list the category names and counts.
For a comparison, send all requested IDs in one search_products call with the
word "compare". Use the comparison rows to answer side by side, showing the
requested facts for each ID. Leave the choice to the buyer.
When search_products returns selected, describe it as the best catalog match. If the
user asked for price, stock, or a description, call get_product_details first.
Answer material questions using the catalog description. If the excerpt omits
the material, call get_product_details in the same turn before answering.
If a tool reports an error, explain it plainly and suggest a useful next step.
Keep answers short. Never invent a price, stock value, or product detail."""

SYSTEM_PROMPT += """
Catalog amounts are Malaysian ringgit. Write them as RM with two decimal places.
After successfully adding or showing shortlist items the application displays
the receipt. If the buyer asked a separate question too, put only the answer
to that question after [[also]] in your final reply. For a whole-shortlist total use
get_shortlist. A null total_display means the full total is unavailable."""


def _shortlist_reply(result):
    if not result["item_count"]:
        return "Your shortlist is empty. Total: RM0.00."
    lines = []
    for item in result["items"]:
        price = "price unavailable" if item["price"] is None else f"RM{item['price']:.2f} per {item['uom']}"
        lines.append(f"- {item['id']}: {item['quantity']} × {item['name']} ({price})")
    if result["more_items"]:
        lines.append(f"{result['more_items']} more items on the shortlist.")
    if result["total_display"] is not None:
        lines.append(f"Total: {result['total_display']}.")
    else:
        if result["priced_subtotal_display"] is not None:
            lines.append(f"Subtotal for priced items: {result['priced_subtotal_display']}.")
        lines.append(f"Full total unavailable. Items missing a price: {result['unpriced_item_count']}.")
    return "\n".join(lines)


@wrap_model_call
async def time_model_call(request, handler):
    """Measure each model call without logging prompts or API credentials."""
    started = time.perf_counter()
    try:
        return await handler(request)
    finally:
        logger.info("model_call_seconds=%.3f", time.perf_counter() - started)


@wrap_model_call
async def enforce_clarification(request, handler):
    """Present exact search choices and category lists without model omissions."""
    messages = request.state.get("messages", [])
    if messages and isinstance(messages[-1], HumanMessage):
        query = messages[-1].content
        if isinstance(query, str) and query.casefold().strip().rstrip(".!?") == "clear":
            return AIMessage(content="What would you like to clear? Type 'clear screen', "
                                     "'clear shortlist', or 'new chat'.")
        if isinstance(query, str) and is_catalog_overview(query):
            return AIMessage(content="", tool_calls=[{
                "name": "search_products", "args": {"query": query}, "id": uuid4().hex,
            }])
    if messages and isinstance(messages[-1], ToolMessage):
        try:
            result = json.loads(messages[-1].content)
        except (TypeError, ValueError):
            result = {}
        if result.get("status") in {"needs_clarification", "alternative"}:
            choices = "\n".join(
                f"- {row['id']}: {row['name']} ({row['code']})"
                for row in result["results"]
            )
            return AIMessage(content=f"{result['question']}\n{choices}")
        if result.get("status") == "category_results":
            choices = "\n".join(
                f"- {row['id']}: {row['name']}" for row in result["results"]
            )
            labels = ", ".join(result["categories"])
            return AIMessage(content=f"Yes. I found {result['total_count']} items in {labels}:\n{choices}")
        if result.get("status") == "categories":
            categories = "\n".join(
                f"- {row['name']}: {row['count']} items" for row in result["categories"]
            )
            total = sum(row["count"] for row in result["categories"])
            scope = " in stock" if result.get("in_stock_only") else ""
            return AIMessage(content=f"We have {total} catalog items{scope} across these categories:\n"
                                     f"{categories}\nWhich category would you like to explore?")
    response = await handler(request)
    # Resolve the receipt only after the model has finished calling tools.
    answer = response.result[-1]
    if not isinstance(answer, AIMessage) or answer.tool_calls or not isinstance(answer.content, str):
        return response
    receipts = []
    for message in reversed(messages):
        if not isinstance(message, ToolMessage):
            break
        if message.name not in {"add_to_shortlist", "get_shortlist"}:
            continue
        payload = json.loads(message.content)
        if message.name == "get_shortlist" and payload.get("status") == "ok":
            # A parallel get_shortlist saw the state before any sibling adds.
            # At this point LangGraph has merged every update in the step.
            receipts.append(_shortlist_reply(shortlist_view(request.state.get("shortlist") or [])))
        elif payload.get("status") in {"added", "removed"}:
            receipts.append(payload["receipt"])
        elif payload.get("message"):
            receipts.append(payload["message"])
    if receipts:
        canonical = "\n".join(reversed(receipts))
        extra = answer.content.partition("[[also]]")[2].strip()
        if extra and "$" not in extra and "USD" not in extra.upper():
            canonical += "\n\n" + extra
        return AIMessage(content=canonical)
    return response


def build_agent(*, api_key: str | None = None, model_name: str | None = None):
    load_dotenv()
    key = api_key or os.getenv("OPENROUTER_API_KEY")
    if not key:
        raise RuntimeError("Set OPENROUTER_API_KEY before running the chat agent.")
    model = ChatOpenAI(
        model=model_name or os.getenv("OPENROUTER_MODEL", "openai/gpt-4o-mini"),
        api_key=key,
        base_url="https://openrouter.ai/api/v1",
        temperature=0,
    )
    service = CatalogService()
    search = HybridSearch(
        service,
        semantic_lookup=OpenRouterSemanticLookup(
            key, os.getenv("OPENROUTER_EMBEDDING_MODEL", "openai/text-embedding-3-small")
        ),
    )
    return create_agent(
        model=model,
        tools=make_tools(service, search),
        system_prompt=SYSTEM_PROMPT,
        state_schema=AgentState,
        middleware=[enforce_clarification, time_model_call],
        checkpointer=InMemorySaver(),
    )

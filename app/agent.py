"""LangChain agent and OpenRouter model configuration."""

from __future__ import annotations

import logging
import os
import time
import json

from langchain.agents import create_agent
from langchain.agents.middleware import wrap_model_call
from langchain_core.messages import AIMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver
from dotenv import load_dotenv

from catalog import CatalogService

from .search import HybridSearch
from .semantic import OpenRouterSemanticLookup
from .state import AgentState
from .tools import make_tools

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
If search_products returns category_results, list every returned product with
its ID and name. If it returns categories, list the category names and counts.
For a comparison, send all requested IDs in one search_products call with the
word "compare". Use the comparison rows to answer side by side, showing the
requested facts for each ID. Leave the choice to the buyer.
When search_products returns selected, describe it as the best catalog match;
different wording (such as jacket versus vest) is normal, not an error. If the
user asked for price, stock, or a description, call get_product_details first.
Answer material questions using the catalog description. If the excerpt omits
the material, call get_product_details in the same turn before answering.
If a tool reports an error, explain it plainly and suggest a useful next step.
Keep answers short. Never invent a price, stock value, or product detail."""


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
            return AIMessage(content=f"The catalog has these categories:\n{categories}")
    return await handler(request)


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

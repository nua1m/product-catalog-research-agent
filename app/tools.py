"""The four tools exposed to the model."""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Annotated, Any, Literal

from langchain_core.messages import HumanMessage, ToolMessage
from langchain_core.tools import InjectedToolCallId, tool
from langgraph.prebuilt import InjectedState
from langgraph.types import Command

from catalog import CatalogService, ProductNotFound

from .search import COMPARISON, HybridSearch
from .specs import missing_requirements

MAX_RESULT_CHARS = 2000


def _buyer_text(state: dict) -> str:
    latest = next((m for m in reversed(state.get("messages", [])) if isinstance(m, HumanMessage)), None)
    return latest.content if latest and isinstance(latest.content, str) else ""


def _json(payload: dict[str, Any]) -> str:
    content = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    if len(content) > MAX_RESULT_CHARS:
        raise ValueError("Tool result exceeded 2,000 characters")
    return content


def _command(tool_call_id: str, payload: dict[str, Any], **updates: Any) -> Command:
    return Command(update={
        **updates,
        "messages": [ToolMessage(content=_json(payload), tool_call_id=tool_call_id)],
    })


def shortlist_view(items):
    total = sum((Decimal(str(item["price"])) * item["quantity"]
                 for item in items if item["price"] is not None), Decimal(0))
    unpriced = sum(1 for item in items if item["price"] is None)
    visible = [
        {key: item[key] for key in ("id", "name", "quantity", "uom", "price")}
        for item in items[:12]
    ]
    payload = {
        "status": "ok", "items": visible, "item_count": len(items),
        "more_items": max(0, len(items) - len(visible)),
        "known_total_myr": float(total), "unpriced_item_count": unpriced,
        "currency": "MYR",
        "total_display": None if unpriced else f"RM{total:.2f}",
        "priced_subtotal_display": f"RM{total:.2f}" if len(items) > unpriced else None,
    }
    # A shortlist can grow past 12 rows. Keep trimming the view until the
    # tool response is within the task's limit; the state remains complete.
    while len(json.dumps(payload, ensure_ascii=False)) > MAX_RESULT_CHARS:
        visible.pop()
        payload["more_items"] += 1
    return payload


def make_tools(service: CatalogService, search: HybridSearch):
    @tool
    async def search_products(
        query: str,
        state: Annotated[dict, InjectedState],
        tool_call_id: Annotated[str, InjectedToolCallId],
    ) -> Command:
        """Search by name, description, or SKU; also list items in a category or list available categories."""
        # Local ranking runs in a worker thread. Weak matches can also await
        # OpenRouter embeddings without blocking the agent event loop.
        result = await search.adecision(query, _buyer_text(state))
        offered = [row["id"] for row in result["results"]]
        selected = result.get("product") if result["status"] == "selected" else None
        if selected:
            result["description_excerpt"] = service.get_product(selected["id"])["description"][:180]
        return _command(
            tool_call_id, result,
            offered_product_ids=offered,
            selected_product=selected,
        )

    @tool
    def get_product_details(
        product_id: str,
        state: Annotated[dict, InjectedState],
        tool_call_id: Annotated[str, InjectedToolCallId],
    ) -> Command:
        """Get price, stock, and a short description for a product returned by search."""
        try:
            row = service.get_product(product_id)
        except ProductNotFound:
            return _command(tool_call_id, {
                "status": "not_found", "message": f"Product {product_id} was not found. Search again."
            })
        if product_id not in state.get("offered_product_ids", []):
            return _command(tool_call_id, {
                "status": "search_required",
                "message": "Search for this product before requesting its details.",
            })
        detail = {key: row[key] for key in ("id", "code", "name", "category", "price", "currency", "uom", "stock")}
        detail["description"] = row["description"][:450]
        request = _buyer_text(state)
        selected = None if COMPARISON.search(request) or missing_requirements(request, row) else detail
        return _command(tool_call_id, {"status": "ok", "product": detail}, selected_product=selected)

    @tool
    def add_to_shortlist(
        product_id: str,
        state: Annotated[dict, InjectedState],
        tool_call_id: Annotated[str, InjectedToolCallId],
        quantity: int | float | str | bool | None = None,
        action: Literal["add", "remove"] = "add",
    ) -> Command:
        """Edit the shortlist. Add requires a positive quantity and a searched ID.
        For removal use action='remove' and an ID from get_shortlist. Omit quantity
        to remove the whole item, or supply a positive quantity to remove that many.
        """
        if isinstance(quantity, str) and quantity.isdecimal():
            quantity = int(quantity)
        elif isinstance(quantity, float) and quantity.is_integer():
            quantity = int(quantity)
        if quantity is not None and (isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0):
            return _command(tool_call_id, {
                "status": "invalid_quantity", "message": "Quantity must be a positive whole number."
            })
        if action == "remove":
            item = next((row for row in state.get("shortlist") or [] if row["id"] == product_id), None)
            if item is None:
                return _command(tool_call_id, {"status": "not_in_shortlist",
                    "message": f"{product_id} is not on your shortlist."})
            if quantity is not None and quantity > item["quantity"]:
                return _command(tool_call_id, {"status": "invalid_quantity",
                    "message": f"Only {item['quantity']} units are on the shortlist. Remove that many or omit quantity to remove the item."})
            count = item["quantity"] if quantity is None else quantity
            return _command(tool_call_id, {
                "status": "removed", "id": product_id, "quantity_removed": count,
                "receipt": f"Removed {count} × {item['name']} ({product_id}) from your shortlist.",
            }, shortlist={"remove": product_id, "quantity": quantity}, selected_product=None)
        if quantity is None:
            return _command(tool_call_id, {
                "status": "invalid_quantity", "message": "Specify a positive whole-number quantity to add."
            })
        if product_id not in state.get("offered_product_ids", []):
            return _command(tool_call_id, {
                "status": "search_required",
                "message": "I can only add a product returned by the latest search. Search first.",
            })
        try:
            row = service.get_product(product_id)
        except ProductNotFound:
            return _command(tool_call_id, {
                "status": "not_found", "message": f"Product {product_id} was not found."
            })
        missing = missing_requirements(_buyer_text(state), row)
        if missing:
            return _command(tool_call_id, {
                "status": "requirements_mismatch",
                "message": "This item cannot be confirmed for " + ", ".join(missing)[:120] + ". Ask the buyer before adding an alternative.",
            }, selected_product=None)
        item = {key: row[key] for key in ("id", "code", "name", "price", "currency", "uom")}
        item["quantity"] = quantity
        receipt = f"Added {quantity} × {row['name']} ({product_id}) to your shortlist."
        amount = None
        if row["price"] is None:
            receipt += " Price unavailable."
        else:
            unit_price = Decimal(str(row["price"]))
            amount = f"RM{unit_price * quantity:.2f}"
            receipt += f" Added subtotal: {amount} at RM{unit_price:.2f} per {row['uom']}."
        return _command(
            tool_call_id,
            {"status": "added", "id": product_id, "quantity_added": quantity,
             "currency": row["currency"], "amount_added": amount, "receipt": receipt},
            shortlist=[item],
        )

    @tool
    def get_shortlist(state: Annotated[dict, InjectedState]) -> dict[str, Any]:
        """Show the current shortlist from agent state with merged quantities and total."""
        return shortlist_view(state.get("shortlist") or [])

    return [search_products, get_product_details, add_to_shortlist, get_shortlist]

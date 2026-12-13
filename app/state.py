"""Agent state and the shortlist's merge rule."""

from __future__ import annotations

from typing import Annotated, Any, Optional, TypedDict

from langgraph.graph.message import add_messages
from langgraph.channels import LastValue


class OfferedInStep(LastValue):
    """Replace the previous search batch with all IDs offered in this step."""

    def update(self, values):
        if not values:
            return False
        ids = list(dict.fromkeys(item for batch in values for item in batch))
        return super().update([ids])


class SelectionInStep(LastValue):
    """Concurrent tools can select a product only when they agree."""

    def update(self, values):
        if not values:
            return False
        ids = {row["id"] if row else None for row in values}
        return super().update([values[-1] if len(ids) == 1 else None])


def add_shortlist_items(
    current: Optional[list[dict[str, Any]]],
    update: Optional[list[dict[str, Any]] | dict[str, Any]],
) -> list[dict[str, Any]]:
    """Append items, sum repeated IDs, or reset with {"replace": true, "items": [...]}.

    The reducer is pure: it does not mutate either input. LangGraph may replay
    updates from a checkpoint, so mutation would make quantities unreliable.
    """
    if update is None:
        return [dict(item) for item in (current or [])]

    if isinstance(update, dict):
        if "remove" in update:
            product_id = update["remove"]
            quantity = update.get("quantity")
            if quantity is not None and (isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0):
                raise ValueError("Removal quantity must be a positive integer")
            remaining = []
            for item in current or []:
                copy = dict(item)
                if copy["id"] == product_id:
                    if quantity is None:
                        continue
                    copy["quantity"] = max(0, copy["quantity"] - quantity)
                if copy["quantity"]:
                    remaining.append(copy)
            return remaining
        if not update.get("replace"):
            raise ValueError("A shortlist object update needs replace=true")
        items = update.get("items", [])
        merged: dict[str, dict[str, Any]] = {}
    else:
        items = update
        merged = {item["id"]: dict(item) for item in (current or [])}

    for item in items:
        product_id = str(item["id"])
        quantity = item["quantity"]
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Shortlist quantity must be a positive integer")
        if product_id in merged:
            merged[product_id]["quantity"] += quantity
        else:
            merged[product_id] = dict(item)
    return list(merged.values())


class AgentState(TypedDict, total=False):
    messages: Annotated[list, add_messages]
    selected_product: Annotated[Optional[dict[str, Any]], SelectionInStep]
    shortlist: Annotated[Optional[list[dict[str, Any]]], add_shortlist_items]
    offered_product_ids: Annotated[list[str], OfferedInStep]

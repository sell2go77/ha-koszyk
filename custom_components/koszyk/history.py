"""Shopping history (read only): the list of finished trips and the details of one of them."""

from __future__ import annotations

from typing import Any

from .core import KoszykError, item_value, receipt_fits
from .models import State
from .names import translations


def _summary(state: State, trip: dict[str, Any]) -> dict[str, Any]:
    """Amounts are computed from the items: the stored `total_estimated` of older trips multiplied grams by the price per piece."""
    receipt = next((r for r in state["receipts"] if r["id"] == trip.get("receipt_id")), None)
    if receipt and not receipt_fits(receipt, trip.get("finished_at")):
        receipt = None  # before 1.5.0 a receipt could be linked to a trip from another day
    values = [v for v in (item_value(line) for line in trip["lines"]) if v is not None]
    total, source = None, None
    if receipt and receipt.get("total"):
        total, source = receipt["total"], "receipt"
    elif values:
        total, source = round(sum(values), 2), "estimate"
    return {
        "id": trip["id"], "finished_at": trip.get("finished_at"),
        "store": trip.get("store") or (receipt or {}).get("store"),
        "count": len(trip["lines"]), "priced": len(values), "total": total, "total_source": source,
    }


def list_trips(state: State) -> list[dict[str, Any]]:
    """Newest first."""
    return [_summary(state, trip) for trip in reversed(state["trips"])]


def get_trip(state: State, trip_id: str) -> dict[str, Any]:
    trip = next((t for t in state["trips"] if t["id"] == trip_id), None)
    if trip is None:
        raise KoszykError("trip_gone")
    lines = [
        {"name": line["name"], "qty": line.get("qty"), "unit": line.get("unit"), "value": item_value(line), "tr": translations(line["name"])}
        for line in trip["lines"]
    ]
    return {**_summary(state, trip), "lines": lines}

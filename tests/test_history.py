"""Shopping history: trip amounts, matching a receipt by date, reading without changing data."""

from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone

import pytest

from koszyk_pure import core, history
from koszyk_pure.categorizer import Categorizer
from koszyk_pure.models import default_state
from koszyk_pure.parser import parse_item
from koszyk_pure.receipts import commit_receipt

NOW = datetime(2027, 1, 2, 18, 0, tzinfo=timezone.utc)


def line(name, qty=None, unit=None, price=None):
    return {"product_id": "p", "name": name, "qty": qty, "unit": unit, "price_unit": price}


def trip(tid, when, lines=(), store=None, receipt_id=None):
    return {"id": tid, "finished_at": when, "store": store, "lines": list(lines), "total_estimated": 9999.0,
            "total_receipt": None, "receipt_id": receipt_id}


def receipt(rid, date, total=50.0, status="confirmed", **kw):
    return {"id": rid, "status": status, "date": date, "store": "Lidl", "total": total, "lines": [], **kw}


@pytest.fixture()
def s():
    return default_state()


@pytest.mark.parametrize("unit,qty,price,expected", [
    ("szt", 2, 3.5, 7.0), (None, None, 3.5, 3.5), ("kg", 0.5, 10, 5.0), ("l", 2, 4, 8.0), ("opak", 2, 19.99, 39.98),
    ("g", 200, 8.49, None), ("dag", 20, 8.49, None), ("ml", 500, 4, None), ("szt", 1, -0.01, None), ("szt", 1, 0, None), ("szt", 1, None, None),
])
def test_item_value(unit, qty, price, expected):
    assert core.item_value(line("x", qty, unit, price)) == expected


def test_grams_do_not_inflate_list_totals_or_saved_trip(s):
    cat = Categorizer(s["categories"])
    for text, price in (("twaróg 200 g", 8.49), ("masło 2 szt", 5)):
        item = core.add_items(s, [parse_item(text)], cat, added_by="K", now=NOW).items[0]
        core.update_item(s, item["id"], {"price_unit": price}, now=NOW)
        core.toggle(s, item["id"], by="K", now=NOW)
    totals = core.totals(s)
    assert (totals["cart_total"], totals["cart_priced"], totals["bought"]) == (10.0, 1, 2)
    assert core.finish_shopping(s, store=None, now=NOW)["total_estimated"] == 10.0


def test_estimate_counts_priced_lines_and_ignores_saved_total(s):
    s["trips"] = [trip("t1", "2026-12-30T11:30:00+01:00", [line("a", 2, "szt", 3), line("b", 200, "g", 8.49), line("c")], "Biedronka")]
    assert history.list_trips(s) == [{
        "id": "t1", "finished_at": "2026-12-30T11:30:00+01:00", "store": "Biedronka", "count": 3, "priced": 1,
        "total": 6.0, "total_source": "estimate"}]


def test_no_prices_and_empty_history(s):
    assert history.list_trips(s) == []
    s["trips"] = [trip("t1", "2026-12-30T11:30:00+01:00", [line("a")])]
    row = history.list_trips(s)[0]
    assert (row["total"], row["total_source"], row["store"]) == (None, None, None)


@pytest.mark.parametrize("date,fits", [
    ("2027-01-02", True), ("2026-12-30", True), ("2027-01-05", True), ("2026-12-29", False), ("2027-01-06", False), ("2026-01-02", False)])
def test_receipt_up_to_three_days_also_across_new_year(s, date, fits):
    s["trips"] = [trip("t1", NOW.isoformat(), [line("a", 1, "szt", 3)], receipt_id="r1")]
    s["receipts"] = [receipt("r1", date)]
    row = history.list_trips(s)[0]
    assert (row["total"], row["total_source"], row["store"]) == ((50.0, "receipt", "Lidl") if fits else (3.0, "estimate", None))


def test_receipt_without_total_missing_or_undated(s):
    s["trips"] = [trip(f"t{i}", NOW.isoformat(), [line("a", 1, "szt", 3)], receipt_id=f"r{i}") for i in range(3)]
    s["receipts"] = [receipt("r0", "2027-01-02", None), receipt("r1", None)]
    rows = {r["id"]: (r["total"], r["store"]) for r in history.list_trips(s)}
    assert rows == {"t0": (3.0, "Lidl"), "t1": (3.0, None), "t2": (3.0, None)}


def test_details_translate_names_and_do_not_change_state(s):
    s["trips"] = [trip("t1", NOW.isoformat(), [line("mleko", 2, "l", 4.50), line("b", 200, "g", 8.49)]), trip("t2", NOW.isoformat())]
    before = copy.deepcopy(s)
    got = history.get_trip(s, "t1")
    assert got["lines"][0] == {"name": "mleko", "qty": 2, "unit": "l", "value": 9.0, "tr": {"en": "milk"}}
    assert got["lines"][1]["value"] is None and got["total"] == 9.0
    assert [t["id"] for t in history.list_trips(s)] == ["t2", "t1"] and s == before
    with pytest.raises(core.KoszykError) as err:
        history.get_trip(s, "nope")
    assert err.value.key == "trip_gone"


@pytest.mark.parametrize("date,linked", [("2027-01-02", True), ("2026-12-30", True), ("2026-12-29", False), ("2026-11-27", False)])
def test_finish_takes_only_recent_receipt(s, date, linked):
    item = core.add_items(s, [parse_item("mleko")], Categorizer(s["categories"]), added_by="K", now=NOW).items[0]
    core.toggle(s, item["id"], by="K", now=NOW)
    s["receipts"] = [receipt("r1", date)]
    done = core.finish_shopping(s, store=None, now=NOW)
    assert (done["receipt_id"], done["total_receipt"]) == (("r1", 50.0) if linked else (None, None))


def test_commit_links_nearest_free_trip(s):
    def at(days, hour=10):
        return (NOW - timedelta(days=days)).replace(hour=hour).isoformat()

    s["trips"] = [trip("far", at(5)), trip("near_old", at(2)), trip("near_new", at(2, 20)), trip("newest", at(0))]
    order = []
    for i in range(4):
        r = receipt(f"r{i}", at(2)[:10], status="review")
        s["receipts"].append(r)
        order.append(commit_receipt(s, r, [], Categorizer(s["categories"]), now=NOW)["trip_id"])
    assert order == ["near_new", "near_old", "newest", "far"]  # 2 and 3 days apart, every trip once
    r = receipt("r9", "2026-11-01", status="review")
    assert commit_receipt(s, r, [], Categorizer(s["categories"]), now=NOW)["trip_id"] is None

"""Tests of list operations: duplicates, finishing shopping, undo, prices, search, import preview."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from koszyk_pure import core
from koszyk_pure.categorizer import Categorizer
from koszyk_pure.models import default_state
from koszyk_pure.parser import parse_item, parse_text

NOW = datetime(2026, 12, 13, 10, 0, tzinfo=timezone.utc)


@pytest.fixture()
def s():
    return default_state()


@pytest.fixture()
def cat(s):
    return Categorizer(s["categories"])


def add(s, cat, text, **kw):
    return core.add_items(s, [parse_item(text)], cat, added_by="K", now=kw.pop("now", NOW), **kw)


def test_duplicate_sums_same_unit_and_reports_exists(s, cat):
    add(s, cat, "mleko x2")
    res = add(s, cat, "Mleko x3")
    assert res.outcomes[0].status == "merged" and s["items"][0]["qty"] == 5
    res = add(s, cat, "mleko 1l")
    assert res.outcomes[0].status == "exists" and len(s["items"]) == 1


def test_in_cart_and_force(s, cat):
    item = add(s, cat, "chleb").items[0]
    core.toggle(s, item["id"], by="K", now=NOW)
    assert add(s, cat, "chleb").outcomes[0].status == "in_cart"
    assert add(s, cat, "chleb", force=True).outcomes[0].status == "added"


def test_finish_shopping_updates_catalog_and_undo_restores(s, cat):
    milk = add(s, cat, "mleko x2").items[0]
    bread = add(s, cat, "chleb").items[0]
    core.update_item(s, milk["id"], {"price_unit": "3,79".replace(",", ".")}, now=NOW)
    core.toggle(s, milk["id"], by="K", now=NOW)
    rec = core.UndoRecorder()
    trip = core.finish_shopping(s, store="Biedronka", now=NOW, rec=rec)
    assert trip["total_estimated"] == 7.58 and trip["store"] == "Biedronka"
    assert [i["id"] for i in s["items"]] == [bread["id"]]
    product = core.get_product(s, milk["product_id"])
    assert product["stats"]["times_bought"] == 1 and product["last_price"] == 3.79
    assert s["stores"] == ["Biedronka"]

    core.apply_undo(s, rec)
    assert {i["id"] for i in s["items"]} == {milk["id"], bread["id"]}
    assert core.get_product(s, milk["product_id"])["stats"]["times_bought"] == 0
    assert s["trips"] == []
    assert s["stores"] == []  # a store added by the undone operation disappears too


def test_bought_toggle_does_not_touch_stats(s, cat):
    item = add(s, cat, "masło").items[0]
    core.toggle(s, item["id"], by="K", now=NOW)
    core.toggle(s, item["id"], by="K", now=NOW)
    assert core.get_product(s, item["product_id"])["stats"]["times_bought"] == 0


def test_avg_interval_and_history_price(s, cat):
    for day in (0, 4, 10):
        when = NOW + timedelta(days=day)
        item = add(s, cat, "jajka", now=when).items[0]
        core.update_item(s, item["id"], {"price_unit": 12.99}, now=when)
        core.toggle(s, item["id"], by=None, now=when)
        core.finish_shopping(s, store=None, now=when)
    product = s["products"][0]
    assert product["stats"]["times_bought"] == 3 and product["stats"]["avg_interval_days"] == 5.0
    new = add(s, cat, "jajka").items[0]
    assert (new["price_unit"], new["price_source"]) == (12.99, "history")


def test_import_batch_undo_removes_all_and_new_products(s, cat):
    res = core.add_items(s, parse_text("mleko, chleb, masło"), cat, added_by=None, now=NOW)
    assert len(s["items"]) == 3 and len(s["products"]) == 3
    core.apply_undo(s, res.rec)
    assert s["items"] == [] and s["products"] == []


def test_delete_and_undo(s, cat):
    item = add(s, cat, "ser").items[0]
    rec = core.UndoRecorder()
    core.delete_item(s, item["id"], rec)
    assert s["items"] == [] and len(s["products"]) == 1  # the product stays in the catalog
    core.apply_undo(s, rec)
    assert s["items"][0]["id"] == item["id"]


def test_rename_typo_becomes_alias(s, cat):
    item = add(s, cat, "mlecko").items[0]  # a typo, similarity 0.91 >= 0.8
    core.update_item(s, item["id"], {"name": "mleko"}, now=NOW)
    product = core.get_product(s, item["product_id"])
    assert product["name"] == "mleko" and "mlecko" in product["aliases"]
    assert len(s["products"]) == 1
    assert core.search_products(s, "mleck")[0]["id"] == product["id"]


def test_rename_to_other_product_relinks(s, cat):
    other = add(s, cat, "kefir").items[0]
    core.delete_item(s, other["id"])
    item = add(s, cat, "masło").items[0]
    core.update_item(s, item["id"], {"name": "kefir"}, now=NOW)
    assert item["product_id"] == other["product_id"]


def test_search_ranking_and_diacritics(s, cat):
    for name, times in (("ser żółty", 5), ("serek wiejski", 9), ("masło", 1)):
        p = add(s, cat, name).items[0]
        core.get_product(s, p["product_id"])["stats"]["times_bought"] = times
    assert [p["name"] for p in core.search_products(s, "zolty")] == ["ser żółty"]
    assert [p["name"] for p in core.search_products(s, "se")] == ["serek wiejski", "ser żółty"]
    assert core.search_products(s, "s") == []


def test_totals(s, cat):
    a = add(s, cat, "mleko x2").items[0]
    add(s, cat, "chleb")
    core.update_item(s, a["id"], {"price_unit": 3.5}, now=NOW)
    core.toggle(s, a["id"], by=None, now=NOW)
    t = core.totals(s)
    assert t == {"todo": 1, "bought": 1, "total": 2, "cart_total": 7.0, "cart_priced": 1, "estimate_total": 7.0, "estimate_priced": 1}


def test_preview_rows_flags_and_merges(s, cat):
    add(s, cat, "mleko")
    rows = core.preview_rows(s, parse_text("mleko\nchleb x2\nchleb x1\nŻywiec"), cat, now=NOW, ai_categories={"zywiec": "alkohol"})
    by = {r["name"]: r for r in rows}
    assert by["mleko"]["on_list"] and not by["mleko"]["include"]
    assert by["chleb"]["qty"] == 3 and by["chleb"]["category_id"] == "pieczywo"
    assert (by["Żywiec"]["category_id"], by["Żywiec"]["category_source"]) == ("alkohol", "ai")


def test_commit_with_user_category_learns(s, cat):
    core.add_items(s, [parse_item("ogórki")], cat, added_by=None, now=NOW, categories=[("konserwy", "user")])
    assert cat.categorize("ogórki", s["products"]).category_id == "konserwy"

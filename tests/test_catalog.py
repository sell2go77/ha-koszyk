"""Editing the product list and a custom name on a receipt."""

from __future__ import annotations

import copy
from datetime import datetime, timezone

import pytest

from koszyk_pure import catalog, core
from koszyk_pure.categorizer import Categorizer
from koszyk_pure.models import clean_settings, default_state
from koszyk_pure.parser import parse_item
from koszyk_pure.receipts import commit_receipt

NOW = datetime(2026, 12, 31, 10, 0, tzinfo=timezone.utc)


@pytest.fixture()
def s():
    return default_state()


@pytest.fixture()
def cat(s):
    return Categorizer(s["categories"])


@pytest.fixture()
def rec():
    return core.UndoRecorder()


def add(s, cat, text):
    return core.add_items(s, [parse_item(text)], cat, added_by="K", now=NOW).items[0]


def test_add_product(s, cat, rec):
    p = catalog.add_product(s, cat, {"name": " mleko  wiejskie ", "price": 4.255, "unit": "l"}, now=NOW, rec=rec)
    assert (p["name"], p["category_id"], p["default_unit"], p["last_price"]) == ("mleko wiejskie", "nabial", "l", 4.25)
    assert p["prices"][0]["source"] == "manual" and s["items"] == []
    core.apply_undo(s, rec)
    assert s["products"] == []


def test_add_with_category_is_locked(s, cat, rec):
    p = catalog.add_product(s, cat, {"name": "mak", "category_id": "pieczenie"}, now=NOW, rec=rec)
    assert p["category_locked"] and p["category_source"] == "user"
    core.recategorize(s, cat)
    assert p["category_id"] == "pieczenie"


def test_update_renames_list_and_keeps_alias(s, cat, rec):
    item = add(s, cat, "maslo ekstra")
    before = copy.deepcopy(s)
    p = catalog.update_product(s, item["product_id"], {"name": "masło", "category_id": "dom", "price": 7.99, "unit": "szt"}, now=NOW, rec=rec)
    assert p["aliases"] == ["maslo ekstra"] and p["name_norm"] == "maslo"
    assert (item["name"], item["category_id"], item["price_unit"], item["price_source"]) == ("masło", "dom", 7.99, "history")
    assert add(s, cat, "maslo ekstra")["id"] == item["id"]  # the old name still finds this product
    core.apply_undo(s, rec)
    assert s["products"] == before["products"] and s["items"] == before["items"]


def test_rename_back_and_case_only(s, cat, rec):
    pid = add(s, cat, "ser")["product_id"]
    catalog.update_product(s, pid, {"name": "ser gouda"}, now=NOW, rec=rec)
    p = catalog.update_product(s, pid, {"name": "ser"}, now=NOW, rec=rec)
    assert p["aliases"] == ["ser gouda"]
    assert catalog.update_product(s, pid, {"name": "Ser"}, now=NOW, rec=rec)["aliases"] == ["ser gouda"]


def test_manual_item_price_survives_catalog_price(s, cat, rec):
    item = add(s, cat, "ser")
    core.update_item(s, item["id"], {"price_unit": 5}, now=NOW)
    p = catalog.update_product(s, item["product_id"], {"price": 9}, now=NOW, rec=rec)
    assert item["price_unit"] == 5 and p["last_price"] == 9
    catalog.update_product(s, item["product_id"], {"price": None}, now=NOW, rec=rec)
    assert p["last_price"] is None and len(p["prices"]) == 1


def test_rejections_change_nothing(s, cat, rec):
    a, b = add(s, cat, "ser"), add(s, cat, "chleb")
    catalog.update_product(s, b["product_id"], {"name": "bułka"}, now=NOW, rec=rec)
    before = copy.deepcopy(s)
    bad = [
        lambda: catalog.add_product(s, cat, {"name": "SER"}, now=NOW, rec=rec),
        lambda: catalog.add_product(s, cat, {"name": "chleb"}, now=NOW, rec=rec),  # alias of another product
        lambda: catalog.add_product(s, cat, {"name": "x", "category_id": "brak"}, now=NOW, rec=rec),
        lambda: catalog.update_product(s, a["product_id"], {"name": "bulka"}, now=NOW, rec=rec),
        lambda: catalog.update_product(s, a["product_id"], {"name": "nowa", "category_id": "brak"}, now=NOW, rec=rec),
        lambda: catalog.update_product(s, a["product_id"], {"name": "  "}, now=NOW, rec=rec),
        lambda: catalog.update_product(s, "p_brak", {"price": 1}, now=NOW, rec=rec),
        lambda: catalog.delete_product(s, a["product_id"], rec),
        lambda: catalog.delete_product(s, "p_brak", rec),
    ]
    for call in bad:
        with pytest.raises(core.KoszykError):
            call()
    assert s == before


def test_delete_and_undo(s, cat, rec):
    item = add(s, cat, "ser")
    core.delete_item(s, item["id"])
    s["products"][0]["stock"] = {"qty": 1, "unit": "szt", "min": 0}
    with pytest.raises(core.KoszykError, match="zapasach"):
        catalog.delete_product(s, item["product_id"], rec)
    del s["products"][0]["stock"]
    catalog.delete_product(s, item["product_id"], rec)
    assert s["products"] == []
    core.apply_undo(s, rec)
    assert s["products"][0]["name"] == "ser"


def _receipt(*names):
    return {"id": "r1", "store": "Lidl", "date": "2026-12-31", "total": None, "status": "review", "lines": [
        {"kind": "product", "raw_name": n, "unit_price": 2.0, "unit": None, "product_id": None} for n in names]}


def test_receipt_typed_name_uses_existing_or_creates_once(s, cat):
    known = add(s, cat, "ser gouda")["product_id"]
    receipt = _receipt("SerGoudaPl", "BulkaKaj", "BulkaKaj2")
    commit_receipt(s, receipt, [
        {"index": 0, "product_id": None, "new_name": "Ser  GOUDA"}, {"index": 1, "new_name": "kajzerka"}, {"index": 2, "new_name": "kajzerka"},
    ], cat, now=NOW)
    assert [p["name"] for p in s["products"]] == ["ser gouda", "kajzerka"]
    assert receipt["lines"][0]["product_id"] == known
    assert s["products"][1]["receipt_aliases"] == ["BulkaKaj", "BulkaKaj2"]


def test_receipt_deleted_product_falls_back_to_name_and_blank_is_skipped(s, cat):
    receipt = _receipt("A", "B")
    commit_receipt(s, receipt, [{"index": 0, "product_id": "p_usuniety", "new_name": "ser"}, {"index": 1, "new_name": "   "}], cat, now=NOW)
    assert [p["name"] for p in s["products"]] == ["ser"] and receipt["lines"][1]["confirmed"] is False


def test_editors_setting_is_sanitized():
    assert clean_settings({"product_editors": ["a", 1, None, "a", "", "x" * 65, "b"]})["product_editors"] == ["a", "b"]
    assert clean_settings({"product_editors": "a"})["product_editors"] == []
    assert len(clean_settings({"product_editors": [str(i) for i in range(99)]})["product_editors"]) == 50


def test_corrected_receipt_name_is_remembered(s, cat):
    from koszyk_pure.receipts import match_lines
    first = _receipt("MLEKOWIEJPIAT2")
    commit_receipt(s, first, [{"index": 0, "new_name": "mlekowiejpiat2"}], cat, now=NOW)
    commit_receipt(s, _receipt("MlekoWiejPiat2"), [{"index": 0, "new_name": "mleko wiejskie"}], cat, now=NOW)
    third = _receipt("MLEKOWIEJPIAT2")
    match_lines(s, third["lines"])
    assert core.get_product(s, third["lines"][0]["product_id"])["name"] == "mleko wiejskie"


# ------------------------------------------------ undo does not overwrite later changes made by others


def _touch(s, cat, name):
    """A regular user adds a product to the list with their own category; returns the undo record."""
    from koszyk_pure.parser import parse_item
    r = core.UndoRecorder()
    core.add_items(s, [parse_item(name)], cat, added_by="L", now=NOW, categories=[("inne", "user")], rec=r)
    r.seal(s)
    return r


def test_undo_keeps_later_product_edit(s, cat, rec):
    p = catalog.add_product(s, cat, {"name": "masło orzechowe", "category_id": "nabial", "price": 5}, now=NOW, rec=rec)
    old = _touch(s, cat, "masło orzechowe")
    assert p["category_id"] == "inne"
    catalog.update_product(s, p["id"], {"name": "krem orzechowy", "price": 9}, now=NOW, rec=core.UndoRecorder())
    core.apply_undo(s, old)
    now = core.get_product(s, p["id"])
    assert (now["name"], now["last_price"], now["category_id"]) == ("krem orzechowy", 9, "nabial")
    assert s["items"] == []


def test_undo_keeps_later_category_with_lock(s, cat, rec):
    p = catalog.add_product(s, cat, {"name": "masło orzechowe"}, now=NOW, rec=rec)
    old = _touch(s, cat, "masło orzechowe")
    catalog.update_product(s, p["id"], {"category_id": "nabial"}, now=NOW, rec=core.UndoRecorder())
    core.apply_undo(s, old)
    now = core.get_product(s, p["id"])
    assert (now["category_id"], now["category_source"], now["category_locked"]) == ("nabial", "user", True)


def test_undo_does_not_recreate_product_deleted_by_someone_else(s, cat, rec):
    p = catalog.add_product(s, cat, {"name": "masło orzechowe"}, now=NOW, rec=rec)
    old = _touch(s, cat, "masło orzechowe")
    s["items"].clear()
    catalog.delete_product(s, p["id"], core.UndoRecorder())
    core.apply_undo(s, old)
    assert core.get_product(s, p["id"]) is None


def test_undo_does_not_delete_product_edited_later(s, cat):
    old = _touch(s, cat, "masło orzechowe")
    pid = s["items"][0]["product_id"]
    catalog.update_product(s, pid, {"price": 9}, now=NOW, rec=core.UndoRecorder())
    core.apply_undo(s, old)
    assert core.get_product(s, pid)["last_price"] == 9


def test_sealed_undo_of_untouched_product_restores_everything(s, cat, rec):
    p = catalog.add_product(s, cat, {"name": "masło orzechowe", "price": 5}, now=NOW, rec=rec)
    before = copy.deepcopy(s["products"])
    for op in (
        lambda r: catalog.update_product(s, p["id"], {"name": "krem", "category_id": "nabial", "unit": "kg", "price": None}, now=NOW, rec=r),
        lambda r: catalog.delete_product(s, p["id"], r),
    ):
        r = core.UndoRecorder()
        op(r)
        r.seal(s)
        core.apply_undo(s, r)
        assert s["products"] == before

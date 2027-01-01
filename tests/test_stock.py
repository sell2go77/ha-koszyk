"""Home stock: minimum, automatic entry on the list, adding finished shopping, undo."""

from __future__ import annotations

import copy
import json
from datetime import datetime, timezone

import pytest

from koszyk_pure import core, stock
from koszyk_pure.categorizer import Categorizer, find_product
from koszyk_pure.const import QTY_MAX
from koszyk_pure.models import default_state, ensure_defaults
from koszyk_pure.parser import parse_item

NOW = datetime(2026, 12, 31, 10, 0, tzinfo=timezone.utc)


class Env:
    def __init__(self):
        self.s = default_state()
        self.cat = Categorizer(self.s["categories"])

    def set(self, name, qty, minimum, unit="szt"):
        self.rec = core.UndoRecorder()
        return stock.set_stock(self.s, self.cat, product_id=None, name=name, qty=qty, unit=unit, minimum=minimum, now=NOW, rec=self.rec)

    def adjust(self, name, delta):
        self.rec = core.UndoRecorder()
        return stock.adjust_stock(self.s, self.cat, product_id=None, name=name, delta=delta, now=NOW, rec=self.rec)

    def add(self, text, **kw):
        return core.add_items(self.s, [parse_item(text)], self.cat, added_by="K", now=NOW, **kw).items[0]

    def buy(self, item_id):
        core.set_status(self.s, item_id, True, by="K", now=NOW)

    def finish(self):
        self.rec = core.UndoRecorder()
        trip = core.finish_shopping(self.s, store=None, now=NOW, rec=self.rec)
        return stock.receive_trip(self.s, trip, self.cat, now=NOW, rec=self.rec)

    def rows(self):
        return [(i["name"], i["qty"], i["unit"], i["status"], i.get("auto_stock", False)) for i in self.s["items"]]


@pytest.fixture()
def e():
    return Env()


def test_below_threshold_adds_difference(e):
    e.set("woda mineralna", 3, 3)
    assert e.rows() == []  # equal to the minimum is not missing yet
    e.adjust("woda mineralna", -2)
    assert e.rows() == [("woda mineralna", 2, "szt", "todo", True)]
    e.adjust("woda mineralna", -1)
    assert e.rows() == [("woda mineralna", 3, "szt", "todo", True)]


def test_auto_row_shrinks_and_disappears(e):
    e.set("cukier", 0, 2)
    e.adjust("cukier", 1)
    assert e.rows() == [("cukier", 1, "szt", "todo", True)]
    e.adjust("cukier", 1)
    assert e.rows() == []


def test_never_below_zero(e):
    assert e.set("ryż", 1, 0)["stock"]["qty"] == 1
    assert e.adjust("ryż", -5)["stock"]["qty"] == 0
    assert e.rows() == []  # minimum 0 = do not add


@pytest.mark.parametrize("unit,qty,minimum,expected", [("kg", 0.3, 0.5, 0.2), ("szt", 0.5, 2, 2), ("opak", 0.2, 1, 1), ("l", 0.1, 0.3, 0.2)])
def test_missing_amount(unit, qty, minimum, expected):
    assert stock.missing({"qty": qty, "min": minimum, "unit": unit}) == expected


def test_manual_row_is_not_touched(e):
    e.add("mąka 5 szt")
    e.set("mąka", 0, 2)
    e.adjust("mąka", 5)
    assert e.rows() == [("mąka", 5, "szt", "todo", False)]


@pytest.mark.parametrize("change", ["edit", "add_again", "add_with_qty"])
def test_user_touch_detaches_auto_row(e, change):
    e.set("mąka", 0, 2)
    item = e.s["items"][0]
    if change == "edit":
        core.update_item(e.s, item["id"], {"note": "tortowa"}, now=NOW)
    else:
        e.add("mąka" if change == "add_again" else "mąka 1 szt")
    e.adjust("mąka", 5)
    assert len(e.s["items"]) == 1 and "auto_stock" not in e.s["items"][0]


def test_in_cart_not_added_twice(e):
    e.set("mąka", 1, 2)
    e.buy(e.s["items"][0]["id"])
    e.adjust("mąka", -1)
    assert e.rows() == [("mąka", 1, "szt", "bought", True)]


def test_deleted_row_returns_after_next_change(e):
    e.set("mąka", 1, 2)
    core.delete_item(e.s, e.s["items"][0]["id"])
    assert e.rows() == []
    e.adjust("mąka", -1)
    assert e.rows() == [("mąka", 2, "szt", "todo", True)]


def test_finish_adds_to_stock_and_undo_restores(e):
    e.set("woda", 1, 3)
    before = copy.deepcopy(e.s)
    e.buy(e.s["items"][0]["id"])
    assert e.finish() == []
    p = find_product(e.s["products"], "woda")
    assert p["stock"]["qty"] == 3 and e.rows() == []
    core.apply_undo(e.s, e.rec)
    assert find_product(e.s["products"], "woda")["stock"] == {"qty": 1, "unit": "szt", "min": 3}
    assert [i["id"] for i in e.s["items"]] == [i["id"] for i in before["items"]]


def test_finish_partial_purchase_adds_rest(e):
    e.set("woda", 0, 6)
    item = e.s["items"][0]
    core.update_item(e.s, item["id"], {"qty": 2}, now=NOW)
    e.buy(item["id"])
    e.finish()
    assert e.rows() == [("woda", 4, "szt", "todo", True)]
    core.apply_undo(e.s, e.rec)
    assert [(i["id"], i["status"]) for i in e.s["items"]] == [(item["id"], "bought")]


@pytest.mark.parametrize("unit,bought,expected", [
    ("szt", "kawa", 1), ("opak", "kawa", 1), ("kg", "kawa 500 g", 0.5), ("kg", "kawa 25 dag", 0.25), ("g", "kawa 1 kg", 1000), ("l", "kawa 500 ml", 0.5),
])
def test_finish_units(e, unit, bought, expected):
    e.set("kawa", 0, 0, unit)
    e.buy(e.add(bought)["id"])
    assert e.finish() == []
    assert find_product(e.s["products"], "kawa")["stock"]["qty"] == expected


@pytest.mark.parametrize("unit,bought", [("szt", "kawa 0,5 kg"), ("kg", "kawa"), ("szt", "kawa 1 opak"), ("l", "kawa 1 kg")])
def test_finish_incompatible_units_flagged(e, unit, bought):
    e.set("kawa", 1, 0, unit)
    e.buy(e.add(bought)["id"])
    assert e.finish() == ["kawa"]
    p = find_product(e.s["products"], "kawa")
    assert p["stock"]["qty"] == 1 and p["stock"]["check"] is True
    e.adjust("kawa", 1)
    assert "check" not in p["stock"]


def test_finish_unsure_stock_does_not_reorder(e):
    e.add("kawa 1 kg")
    e.set("kawa", 0, 2)
    e.buy(e.s["items"][0]["id"])
    assert e.finish() == ["kawa"] and e.rows() == []


def test_finish_ignores_untracked(e):
    e.buy(e.add("chleb")["id"])
    assert e.finish() == [] and "stock" not in e.s["products"][0]


def test_remove_drops_auto_row_and_undo(e):
    p = e.set("mąka", 0, 2)
    rec = core.UndoRecorder()
    stock.remove_stock(e.s, e.cat, product_id=p["id"], name=None, now=NOW, rec=rec)
    assert e.rows() == [] and "stock" not in p and len(e.s["products"]) == 1
    core.apply_undo(e.s, rec)
    assert e.rows() == [("mąka", 2, "szt", "todo", True)] and e.s["products"][0]["stock"]["min"] == 2


def test_errors_leave_state_unchanged(e):
    e.add("chleb")
    before = copy.deepcopy(e.s)
    for call in (lambda: e.adjust("chleb", 1), lambda: e.adjust("nieznane", 1), lambda: e.set("   ", 1, 1)):
        with pytest.raises(core.KoszykError):
            call()
    assert e.s == before


def test_auto_row_keeps_default_unit_and_category(e):
    p = e.set("kawa ziarnista", 5, 1)
    p.update(default_unit="kg", category_id="dom", category_source="user", category_locked=True)
    e.adjust("kawa ziarnista", -5)
    assert e.s["items"][0]["category_id"] == "dom" and p["default_unit"] == "kg" and p["category_source"] == "user"


@pytest.mark.parametrize("bad", [None, [], {"qty": 1}, {"qty": "2", "unit": "szt", "min": 1}, {"qty": -1, "unit": "szt", "min": 1},
                                 {"qty": float("nan"), "unit": "szt", "min": 1}, {"qty": True, "unit": "szt", "min": 1}, {"qty": 1, "unit": "wiadro", "min": 1}])
def test_broken_stock_in_file_is_dropped(e, bad):
    e.add("mąka")
    e.s["products"][0]["stock"] = bad
    ensure_defaults(e.s)
    assert "stock" not in e.s["products"][0]


def test_state_is_json_and_survives_reload(e):
    e.set("kawa", 0.25, 0.5, "kg")
    copy_ = ensure_defaults(json.loads(json.dumps(e.s, allow_nan=False)))
    assert copy_["products"][0]["stock"] == {"qty": 0.25, "unit": "kg", "min": 0.5} and copy_["schema_version"] == 1


# ---------------------------------------------------------------- cases found in the 1.3 code review


def test_set_only_threshold_keeps_level_and_flag(e):
    p = e.set("kawa", 5, 1)
    p["stock"]["check"] = True
    stock.set_stock(e.s, e.cat, product_id=p["id"], name=None, minimum=6, now=NOW, rec=core.UndoRecorder())
    assert p["stock"] == {"qty": 5, "unit": "szt", "min": 6, "check": True}
    stock.set_stock(e.s, e.cat, product_id=p["id"], name=None, qty=5, now=NOW, rec=core.UndoRecorder())
    assert "check" not in p["stock"]


def test_unbuy_after_refill_removes_auto_row(e):
    e.set("mąka", 0, 2)
    iid = e.s["items"][0]["id"]
    e.buy(iid)
    e.adjust("mąka", 5)
    core.set_status(e.s, iid, False, by="K", now=NOW)
    stock.after_unbuy(e.s, iid, e.cat, now=NOW, rec=core.UndoRecorder())
    assert e.rows() == []


def test_undo_finish_keeps_later_stock_change(e):
    e.set("woda", 1, 3)
    e.buy(e.s["items"][0]["id"])
    e.finish()
    finish = e.rec
    e.adjust("woda", -1)  # 3 -> 2, already after shopping
    core.apply_undo(e.s, finish)
    assert find_product(e.s["products"], "woda")["stock"]["qty"] == 0  # 1 from before the shopping minus the later 1


def test_undo_of_add_keeps_stock_change(e):
    e.set("woda", 5, 1)
    added = core.add_items(e.s, [parse_item("woda")], e.cat, added_by="K", now=NOW)
    e.adjust("woda", -2)
    core.apply_undo(e.s, added.rec)
    assert find_product(e.s["products"], "woda")["stock"]["qty"] == 3 and e.rows() == []


@pytest.mark.parametrize("editor,tracked,bought,renamed", [(False, False, 1, False), (True, False, 1, True), (True, True, 1, False), (False, False, 0, True), (False, True, 0, False)])
def test_list_edit_renames_product_only_when_allowed(e, editor, tracked, bought, renamed):
    item = e.add("woda gazowana")
    p = e.s["products"][0]
    p["stats"]["times_bought"] = bought
    if tracked:
        p["stock"] = {"qty": 1, "unit": "szt", "min": 0}
    core.update_item(e.s, item["id"], {"name": "woda niegazowana"}, now=NOW, can_edit_products=editor)
    assert (p["name"] == "woda niegazowana") is renamed and (item["product_id"] == p["id"]) is renamed
    assert item["name"] == "woda niegazowana"


def test_quantities_never_exceed_limit(e):
    """A huge number must not turn into infinity and break saving the file."""
    item = e.add("woda mineralna 2 szt")
    for _ in range(3):
        core.update_item(e.s, item["id"], {"qty": 1e308}, now=NOW)
        e.add("woda mineralna 5 szt")
    assert item["qty"] == QTY_MAX
    e.set("woda mineralna", 10, 0)
    e.buy(item["id"])
    e.finish()
    p = find_product(e.s["products"], "woda mineralna")
    assert p["stock"]["qty"] == QTY_MAX
    core.apply_undo(e.s, e.rec)
    assert find_product(e.s["products"], "woda mineralna")["stock"]["qty"] == 10
    json.dumps(e.s, allow_nan=False)

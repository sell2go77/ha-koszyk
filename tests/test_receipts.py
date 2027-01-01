"""Tests of receipts and AI replies."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from koszyk_pure import core
from koszyk_pure.ai import AiError, parse_json_text, validate_categorize, validate_matches, validate_paste
from koszyk_pure.categorizer import Categorizer
from koszyk_pure.models import default_state
from koszyk_pure.parser import parse_item
from koszyk_pure.receipts import (
    apply_discounts,
    check_total,
    commit_receipt,
    detect_type,
    match_lines,
    normalize_receipt,
    owned_paths,
    scrub,
    similarity,
)

NOW = datetime(2026, 12, 10, 18, 20, tzinfo=timezone.utc)


def test_owned_paths_rejects_traversal_and_foreign_files(tmp_path):
    base = tmp_path / "media" / "koszyk" / "paragony"
    base.mkdir(parents=True)
    good = str(base / "r_20261210_1.jpg")
    escape = str(base / ".." / ".." / ".." / "config.yaml")
    nested = str(base / "sub" / "x.jpg")
    media_id = "media-source://media_source/local/koszyk/paragony/x.jpg"
    owned, rejected = owned_paths(base, [good, escape, nested, media_id])
    assert owned == [(base / "r_20261210_1.jpg").resolve()]
    assert rejected == [escape, nested, media_id]

AI_RECEIPT = {
    "store": "Biedronka",
    "date": "2026-12-10",
    "total": 12.57,
    "lines": [
        {"raw_name": "MLEKO UHT 3,2% 1L LACIATE", "qty": 2, "unit": "szt", "unit_price": 3.79, "line_total": 7.58, "kind": "product"},
        {"raw_name": "RABAT", "qty": None, "unit": None, "unit_price": None, "line_total": -1.00, "kind": "discount"},
        {"raw_name": "CHLEB RAZOWY 500G", "qty": 1, "unit": "szt", "unit_price": 5.49, "line_total": 5.49, "kind": "product"},
        {"raw_name": "KAUCJA BUTELKA", "qty": 1, "unit": "szt", "unit_price": 0.50, "line_total": 0.50, "kind": "deposit"},
    ],
}


@pytest.fixture()
def state():
    s = default_state()
    cat = Categorizer(s["categories"])
    core.add_items(s, [parse_item("mleko 3,2%"), parse_item("chleb")], cat, added_by=None, now=NOW)
    for item in s["items"]:
        core.set_status(s, item["id"], True, by="K", now=NOW)
    return s


def test_discount_lowers_previous_product_and_deposit_separate():
    lines = apply_discounts(normalize_receipt(AI_RECEIPT)["lines"])
    milk, discount, bread, deposit = lines
    assert milk["line_total"] == 6.58 and milk["unit_price"] == 3.29 and milk["discount"] == -1.0
    assert bread["unit_price"] == 5.49
    assert deposit["kind"] == "deposit" and deposit["line_total"] == 0.5
    assert discount["kind"] == "discount"


def test_total_check():
    lines = apply_discounts(normalize_receipt(AI_RECEIPT)["lines"])
    ok = check_total(lines, 12.57)
    assert ok["computed"] == 12.57 and not ok["warning"]
    bad = check_total(lines, 13.00)
    assert bad["warning"] and bad["diff"] == -0.43


def test_match_by_similarity_prefers_bought_then_alias(state):
    receipt = normalize_receipt(AI_RECEIPT)
    receipt["lines"] = apply_discounts(receipt["lines"])
    unresolved = match_lines(state, receipt["lines"])
    milk_pid = next(p["id"] for p in state["products"] if p["name"] == "mleko 3,2%")
    bread_pid = next(p["id"] for p in state["products"] if p["name"] == "chleb")
    assert receipt["lines"][0]["product_id"] == milk_pid
    assert receipt["lines"][2]["product_id"] == bread_pid
    assert unresolved == []
    # after learning the alias the match is exact
    receipt["id"] = "r_20261210_1"
    commit_receipt(state, receipt, [], Categorizer(state["categories"]), now=NOW)
    again = normalize_receipt(AI_RECEIPT)
    match_lines(state, again["lines"])
    assert again["lines"][0]["match_confidence"] == 1.0


def _catalog(*names):
    """State with products in the catalog (items to buy, nothing in "Bought")."""
    s = default_state()
    core.add_items(s, [parse_item(n) for n in names], Categorizer(s["categories"]), added_by=None, now=NOW)
    return s


def _match_one(s, raw):
    lines = normalize_receipt({"lines": [{"raw_name": raw, "line_total": 1.0, "kind": "product"}]})["lines"]
    unresolved = match_lines(s, lines)
    product = next((p for p in s["products"] if p["id"] == lines[0].get("product_id")), None)
    return (product["name"] if product else None), unresolved


CATALOG = ("mleko", "mleko wiejskie piątnica", "prażynki", "boczek", "woda", "masło", "masło orzechowe", "banan")


@pytest.mark.parametrize("raw, expected", [
    ("mlekowiejpiat2", "mleko wiejskie piątnica"),  # the most detailed product in the catalog
    ("prazynkimix110-120g", "prażynki"),
    ("prażynkimix", "prażynki"),
    ("boczsłupMori", "boczek"),
    ("wodaCisof Per", "woda"),
    ("masłoextra200g", "masło"),  # not "masło orzechowe": the word "orzech" is missing
])
def test_glued_receipt_abbreviations_match_catalog(raw, expected):
    name, unresolved = _match_one(_catalog(*CATALOG), raw)
    assert name == expected and unresolved == []


def test_glued_abbreviation_falls_back_to_generic_product():
    name, unresolved = _match_one(_catalog("mleko", "mleko owsiane", "chleb"), "mlekowiejpiat2")
    assert name == "mleko" and unresolved == []


def test_glued_abbreviation_needs_more_than_three_letters():
    name, unresolved = _match_one(_catalog("masło", "banan"), "maskaplus")
    assert name is None and unresolved == [0]


def test_unknown_line_is_unresolved(state):
    lines = normalize_receipt({"lines": [{"raw_name": "KREM DO STOP XYZ", "line_total": 9.99, "kind": "product"}]})["lines"]
    assert match_lines(state, lines) == [0]


def test_similarity_examples():
    assert similarity("MLEKO UHT 3,2% 1L LACIATE", "mleko 3,2%") >= 0.75
    assert similarity("PAPIER TOAL. VELVET", "pomidory") < 0.75


def test_commit_sets_prices_history_and_overrides_manual(state):
    milk = next(i for i in state["items"] if i["name"] == "mleko 3,2%")
    core.update_item(state, milk["id"], {"price_unit": 4.0}, now=NOW)
    trip = core.finish_shopping(state, store="Biedronka", now=NOW)
    assert trip is not None
    product = next(p for p in state["products"] if p["name"] == "mleko 3,2%")
    assert product["prices"][-1]["source"] == "manual"

    receipt = normalize_receipt(AI_RECEIPT)
    receipt["lines"] = apply_discounts(receipt["lines"])
    receipt.update(id="r_20261210_1", status="review", file=None)
    state["receipts"].append(receipt)
    match_lines(state, receipt["lines"])
    res = commit_receipt(state, receipt, [], Categorizer(state["categories"]), now=NOW)
    assert res["trip_id"] == trip["id"] and trip["total_receipt"] == 12.57
    assert [p["source"] for p in product["prices"]] == ["receipt"]  # the manual price from this trip is replaced
    assert product["last_price"] == 3.29
    assert "MLEKO UHT 3,2% 1L LACIATE" in product["receipt_aliases"]
    assert receipt["status"] == "confirmed"


def test_commit_before_finish_prices_bought_items(state):
    receipt = normalize_receipt(AI_RECEIPT)
    receipt["lines"] = apply_discounts(receipt["lines"])
    receipt.update(id="r_1", status="review", file=None)
    state["receipts"].append(receipt)
    match_lines(state, receipt["lines"])
    commit_receipt(state, receipt, [{"index": 2, "skip": True}], Categorizer(state["categories"]), now=NOW)
    milk = next(i for i in state["items"] if i["name"] == "mleko 3,2%")
    bread = next(i for i in state["items"] if i["name"] == "chleb")
    assert (milk["price_unit"], milk["price_source"]) == (3.29, "receipt")
    assert bread["price_source"] is None
    trip = core.finish_shopping(state, store=None, now=NOW)
    assert trip["receipt_id"] == "r_1" and trip["total_receipt"] == 12.57  # remembered until "Finish shopping"


def test_scrub_card_numbers_and_nip():
    assert scrub("Karta: 4111 1111 1111 1111") == "Karta:"
    assert scrub("VISA ****1234 zapłacono") == "VISA zapłacono"
    assert scrub("NIP: 123-456-78-90 Biedronka") == "Biedronka"
    assert scrub("Karta Moja Biedronka 9876543210123") == "Karta Moja Biedronka"
    assert scrub("MLEKO 3,2% 1L") == "MLEKO 3,2% 1L"


def test_normalize_receipt_scrubs_and_validates():
    data = normalize_receipt({
        "store": "Lidl NIP 1234567890",
        "date": "10.12.2026",
        "total": "12,30",
        "lines": [{"raw_name": "SER 1234567890123", "unit_price": "3,50", "qty": 2, "kind": "weird"}, "x"],
    })
    assert data["store"] == "Lidl" and data["date"] is None and data["total"] == 12.3
    line = data["lines"][0]
    assert (line["raw_name"], line["kind"], line["line_total"]) == ("SER", "product", 7.0)
    with pytest.raises(ValueError):
        normalize_receipt({"no": "lines"})


def test_detect_type_magic_bytes():
    assert detect_type(b"\xff\xd8\xff\xe0rest") == ("jpg", "image/jpeg")
    assert detect_type(b"%PDF-1.7") == ("pdf", "application/pdf")
    assert detect_type(b"RIFF\x00\x00\x00\x00WEBPVP8") == ("webp", "image/webp")
    assert detect_type(b"<script>alert(1)</script>") is None


# ------------------------------------------------------------------ AI (fake replies)

VALID = {"nabial", "napoje", "inne"}


def test_parse_json_with_fence_and_noise():
    assert parse_json_text('```json\n{"items": []}\n```') == {"items": []}
    assert parse_json_text('Oto wynik: {"results": []} dzięki') == {"results": []}
    with pytest.raises(AiError):
        parse_json_text("to nie jest json")
    with pytest.raises(AiError):
        parse_json_text(None)


def test_validate_paste_contract():
    items = validate_paste({"items": [
        {"name": "Mleko", "qty": "2", "unit": None, "category_id": "nabial", "source_text": "2 mleka"},
        {"name": "Żywiec", "category_id": "alkohol_nieistniejacy"},
        {"name": "", "category_id": "nabial"},
        "śmieć",
    ]}, VALID)
    assert items[0] == {"name": "Mleko", "qty": 2, "unit": "szt", "note": None, "category_id": "nabial", "source_text": "2 mleka"}
    assert items[1]["category_id"] == "inne" and len(items) == 2
    with pytest.raises(AiError):
        validate_paste({"wrong": []}, VALID)


def test_validate_categorize_and_matches():
    assert validate_categorize({"results": [{"name": "woda", "category_id": "napoje"}, {"name": "x", "category_id": "?"}]}, VALID) == {"woda": "napoje", "x": "inne"}
    got = validate_matches({"matches": [{"raw_name": "MLK", "product_id": "p_1", "confidence": 1.7}, {"raw_name": "Q", "product_id": "p_zly"}]}, {"p_1"})
    assert got == {"MLK": ("p_1", 1.0), "Q": (None, 0.0)}


def test_ai_categories_applied_to_pending_items():
    s = default_state()
    cat = Categorizer(s["categories"])
    res = core.add_items(s, [parse_item("Żywiec")], cat, added_by=None, now=NOW, ai_enabled=True)
    assert res.ai_pending_ids
    changed = core.apply_ai_categories(s, {"żywiec": "alkohol"})
    item = s["items"][0]
    assert changed == [item["id"]] and (item["category_id"], item["category_source"], item["ai_pending"]) == ("alkohol", "ai", False)
    assert s["products"][0]["category_source"] == "ai"

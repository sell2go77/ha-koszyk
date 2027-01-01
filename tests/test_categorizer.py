"""Categorisation tests."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from koszyk_pure import core
from koszyk_pure.categories_default import DEFAULT_KEYWORDS
from koszyk_pure.categorizer import Categorizer
from koszyk_pure.models import default_state
from koszyk_pure.parser import parse_item

NOW = datetime(2026, 12, 13, 10, 0, tzinfo=timezone.utc)

CASES = [
    ("mleko", "nabial"),
    ("MLEKO", "nabial"),
    ("zolty ser", "nabial"),
    ("mleko kokosowe", "konserwy"),
    ("mleko modyfikowane", "dziecko"),
    ("serwetki", "papier"),
    ("sernik", "pieczywo"),
    ("papryka", "warzywa_owoce"),
    ("papryka wędzona", "przyprawy"),
    ("pomidory", "warzywa_owoce"),
    ("pomidory w puszce", "konserwy"),
    ("truskawki", "warzywa_owoce"),
    ("mrożone truskawki", "mrozonki"),
    ("paluszki", "slodycze"),
    ("paluszki rybne", "mrozonki"),
    ("płatki owsiane", "sniadaniowe"),
    ("płatki kosmetyczne", "higiena"),
    ("kapsułki do prania", "chemia"),
    ("kapsułki do kawy", "kawa_herbata"),
    ("sól", "przyprawy"),
    ("sól do zmywarki", "chemia"),
    ("chusteczki", "papier"),
    ("chusteczki nawilżane", "higiena"),
    ("filtry do kawy", "papier"),
    ("masło", "nabial"),
    ("masło orzechowe", "sniadaniowe"),
    ("płyn do płukania ust", "higiena"),
    ("płyn do płukania", "chemia"),
    ("tuńczyk", "konserwy"),
    ("Domestos", "chemia"),
    # more cases guarding against dictionary conflicts
    ("makaron pszenny", "suche"),
    ("mąka", "pieczenie"),
    ("pieprz mielony", "przyprawy"),
    ("mielone", "mieso_wedliny"),
    ("wódka", "alkohol"),
    ("winogrona", "warzywa_owoce"),
    ("ciasteczka", "slodycze"),
    ("kaszanka", "mieso_wedliny"),
    ("cukierki", "slodycze"),
    ("filet z dorsza", "ryby"),
]


@pytest.fixture()
def categorizer():
    return Categorizer(default_state()["categories"])


@pytest.mark.parametrize(("name", "expected"), CASES)
def test_keyword_cases(categorizer, name, expected):
    assert categorizer.categorize_or_default(name, []).category_id == expected


def test_parser_plus_category(categorizer):
    parsed = parse_item("woda 1,5l x6")
    assert parsed is not None
    assert categorizer.categorize_or_default(parsed.name, []).category_id == "napoje"


def test_brand_without_ai_goes_to_other(categorizer):
    result = categorizer.categorize_or_default("Żywiec", [])
    assert (result.category_id, result.source) == ("inne", "default")
    assert categorizer.categorize("Żywiec", []) is None  # undecided -> candidate for AI


def test_dictionary_size():
    total = sum(len(v.get("base", [])) + len(v.get("modifier", [])) for v in DEFAULT_KEYWORDS.values())
    assert total >= 400


def test_user_choice_wins_and_is_learned():
    state = default_state()
    cat = Categorizer(state["categories"])
    res = core.add_items(state, [parse_item("serwetki")], cat, added_by="K", now=NOW)
    item_id = res.items[0]["id"]
    core.update_item(state, item_id, {"category_id": "dom"}, now=NOW)
    product = state["products"][0]
    assert (product["category_id"], product["category_source"], product["category_locked"]) == ("dom", "user", True)
    # next time it is added: the catalog wins over the dictionary
    assert cat.categorize("serwetki", state["products"]).category_id == "dom"


def test_recategorize_never_touches_user():
    state = default_state()
    cat = Categorizer(state["categories"])
    core.add_items(state, [parse_item("serwetki"), parse_item("mleko")], cat, added_by=None, now=NOW)
    serwetki = next(i for i in state["items"] if i["name"] == "serwetki")
    core.update_item(state, serwetki["id"], {"category_id": "dom"}, now=NOW)
    mleko = next(i for i in state["items"] if i["name"] == "mleko")
    mleko["category_id"], mleko["category_source"] = "inne", "keywords"
    changed = core.recategorize(state, cat, include_ai=True)
    assert serwetki["category_id"] == "dom"
    assert mleko["category_id"] == "nabial"
    assert changed >= 1


def test_user_keywords(categorizer):
    state = default_state()
    for c in state["categories"]:
        if c["id"] == "alkohol":
            c["keywords_user"] = ["żywiec"]
    assert Categorizer(state["categories"]).categorize_or_default("Żywiec", []).category_id == "alkohol"


def test_hidden_category_not_used():
    state = default_state()
    for c in state["categories"]:
        if c["id"] == "chemia":
            c["hidden"] = True
    assert Categorizer(state["categories"]).categorize_or_default("Domestos", []).category_id == "inne"

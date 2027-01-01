"""English version: name dictionary, categories, parser, messages. The Polish results must stay the same."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import re
import sys
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from conftest import PKG_DIR
from koszyk_pure import ai, catalog, core, messages, names, stock
from koszyk_pure.categories_default import DEFAULT_CATEGORIES, category_translations
from koszyk_pure.categorizer import Categorizer, find_product
from koszyk_pure.keywords_en import CATEGORY_NAMES_EN, KEYWORDS_EN
from koszyk_pure.models import default_state
from koszyk_pure.normalize import norm_name
from koszyk_pure.parser import parse_item, parse_text

NOW = datetime(2026, 12, 31, 10, 0, tzinfo=timezone.utc)
ROWS = [[[n.strip() for n in side.split(",")] for side in line.split("=")]
        for line in names._TEXT.splitlines() if line and not line.startswith("#")]


@pytest.fixture()
def s():
    return default_state()


@pytest.fixture()
def cat(s):
    return Categorizer(s["categories"])


def add(s, cat, text, **kw):
    return core.add_items(s, parse_text(text), cat, added_by="K", now=NOW, **kw)


# ------------------------------------------------ dictionary


@pytest.mark.parametrize("side", [0, 1])
def test_dictionary_has_no_duplicates(side):
    keys = [norm_name(n) for row in ROWS for n in row[side]]
    assert all(keys) and sorted(k for k in set(keys) if keys.count(k) > 1) == []


def test_dictionary_round_trip():
    for pl, en in ROWS:
        assert names.translations(pl[0]) == {"en": en[0]}, pl
        back = names.translations(en[0])
        assert back == {"pl": pl[0]} or norm_name(en[0]) in {norm_name(r[0][0]) for r in ROWS}, en


def test_unknown_names_stay_and_suffix_and_case_are_kept():
    for name in ("Tyskie", "Cillit Bang", "kabangryztarczy90g", "Śmietana jajka bułki", "p", ""):
        assert names.translations(name) == {}
    assert names.translations("śmietana 18%") == {"en": "sour cream 18%"}
    assert names.translations("Mleko 3,2%") == {"en": "Milk 3,2%"}


def test_category_names():
    assert set(CATEGORY_NAMES_EN) == {c[1] for c in DEFAULT_CATEGORIES} == set(KEYWORDS_EN)
    s = default_state()
    assert category_translations(s["categories"][0]) == {"en": "Fruit & vegetables"}
    assert category_translations({**s["categories"][0], "name": "Ryneczek"}) == {}
    assert category_translations({"id": "c_1", "name": "Nabiał i jaja", "builtin": False}) == {}


# ------------------------------------------------ one product, two names


def test_english_name_uses_existing_product_and_keeps_its_name(s, cat):
    add(s, cat, "mleko 2 szt")
    result = add(s, cat, "2 pcs Milk")
    assert [o.status for o in result.outcomes] == ["merged"]
    assert [(i["name"], i["qty"], i["unit"]) for i in s["items"]] == [("mleko", 4, "szt")] and len(s["products"]) == 1
    s["items"].clear()
    add(s, cat, "milk")
    assert [i["name"] for i in s["items"]] == ["mleko"]
    assert core.find_todo(s, "milk") == core.find_todo(s, "MLEKO") == s["items"][0]["id"]


def test_polish_name_uses_existing_english_product(s, cat):
    add(s, cat, "yogurt")
    assert [i["name"] for i in s["items"]] == ["yogurt"]
    assert add(s, cat, "jogurt").outcomes[0].status == "exists" and len(s["products"]) == 1


def test_exact_name_wins_over_translation(s, cat):
    add(s, cat, "jaja, jajka")
    assert len(s["products"]) == 2  # Polish synonyms are still separate products
    add(s, cat, "chips")
    assert find_product(s["products"], "chips")["name"] == "chips"


def test_catalog_and_stock_know_translations(s, cat):
    rec = core.UndoRecorder()
    catalog.add_product(s, cat, {"name": "mleko"}, now=NOW, rec=rec)
    with pytest.raises(core.KoszykError) as err:
        catalog.add_product(s, cat, {"name": "milk"}, now=NOW, rec=rec)
    assert err.value.key == "product_exists" and err.value.text("en") == "This product already exists: mleko"
    stock.set_stock(s, cat, product_id=None, name="milk", qty=0, unit="szt", minimum=2, now=NOW, rec=rec)
    assert len(s["products"]) == 1 and [(i["name"], i["qty"]) for i in s["items"]] == [("mleko", 2)]
    assert [p["name"] for p in core.search_products(s, "mil")] == ["mleko"]


# ------------------------------------------------ categories


@pytest.mark.parametrize(("name", "expected"), [
    ("milk", "nabial"), ("whole milk", "nabial"), ("bread", "pieczywo"), ("pork", "mieso_wedliny"), ("pork chops", "mieso_wedliny"),
    ("chicken wings", "mieso_wedliny"), ("socks", "dom"), ("serviettes", "papier"), ("balsamic vinegar", "przyprawy"),
    ("window cleaner", "chemia"), ("apple pie", "pieczywo"), ("apples", "warzywa_owoce"), ("apple juice", "napoje"),
    ("black pepper", "przyprawy"), ("red peppers", "warzywa_owoce"), ("peanut butter", "sniadaniowe"), ("ice cream", "mrozonki"),
    ("frozen strawberries", "mrozonki"), ("canned tomatoes", "konserwy"), ("tinned tomatoes", "konserwy"), ("rice cakes", "slodycze"),
    ("cat food", "zwierzeta"), ("toilet paper", "papier"), ("dish soap", "chemia"), ("hand soap", "higiena"), ("diapers", "dziecko"),
    ("ibuprofen", "apteka"), ("batteries", "dom"), ("ground coffee", "kawa_herbata"), ("red wine", "alkohol"), ("salmon fillet", "ryby"),
    ("pumpkin seeds", "slodycze"), ("coffee filters", "papier"), ("milk chocolate", "slodycze"), ("orange juice", "napoje"),
    ("salad", "garmazerka"), ("sweet potatoes", "warzywa_owoce"), ("washing powder", "chemia"), ("baking powder", "pieczenie"),
    ("kabanos sausages", "mieso_wedliny"), ("hot dog buns", "pieczywo"), ("raspberry jam", "sniadaniowe"), ("grape juice", "napoje"),
    ("tomato soup", "garmazerka"), ("frozen pizza", "mrozonki"), ("strawberry yogurt", "nabial"), ("garlic sauce", "przyprawy"),
])
def test_english_categories(cat, name, expected):
    assert cat.categorize_or_default(name, []).category_id == expected


def test_every_english_dictionary_name_has_a_category(cat):
    assert [n for _, en in ROWS for n in en if cat.keyword_only(n) is None] == ["mint"]  # like "mięta": a herb, chewing gum or tea


def test_english_words_do_not_change_polish_categories(cat, monkeypatch):
    monkeypatch.setattr("koszyk_pure.categorizer.KEYWORDS_EN", {})
    polish_only = Categorizer(default_state()["categories"])
    for pl, _ in ROWS:
        for name in pl:
            a, b = cat.keyword_only(name), polish_only.keyword_only(name)
            assert (a and a.category_id) == (b and b.category_id), name


@pytest.mark.parametrize(("name", "expected"), [
    ("chipsy cheese", "slodycze"), ("wódka Stock", "alkohol"), ("pasta jajeczna", "nabial"),
    ("sok orange", "napoje"), ("lody cookies", "mrozonki"), ("szampon apple", "higiena"),
    ("pasta do butów", None), ("soda kaustyczna", None), ("old spice", None), ("guma mint", None),
])
def test_polish_name_with_english_word_uses_polish_keywords(cat, monkeypatch, name, expected):
    got = cat.keyword_only(name)
    assert (got and got.category_id) == expected
    monkeypatch.setattr("koszyk_pure.categorizer.KEYWORDS_EN", {})
    old = Categorizer(default_state()["categories"]).keyword_only(name)
    assert (old and old.category_id) == expected


@pytest.mark.parametrize(("name", "expected"), [("pasta", "suche"), ("soda", "napoje"), ("stock", "przyprawy"), ("fresh pasta", "suche")])
def test_ambiguous_english_words_still_have_a_category(cat, name, expected):
    assert cat.keyword_only(name).category_id == expected


# ------------------------------------------------ parser


@pytest.mark.parametrize(("text", "expected"), [
    ("2 pcs milk", ("milk", 2, "szt")), ("milk 2 pcs.", ("milk", 2, "szt")), ("3 packs of rice", ("rice", 3, "opak")),
    ("1 packet crisps", ("crisps", 1, "opak")), ("2 litres milk", ("milk", 2, "l")), ("1.5 liters of water", ("water", 1.5, "l")),
    ("500 grams flour", ("flour", 500, "g")), ("2 kilos of potatoes", ("potatoes", 2, "kg")), ("half a kilo of ham", ("ham", 0.5, "kg")),
    ("two bananas", ("bananas", 2, "szt")), ("please buy eggs", ("eggs", None, None)), ("don't forget butter", ("butter", None, None)),
    ("and some cheese, please", ("cheese", None, None)), ("packing tape", ("packing tape", None, None)),
    ("piece of cake", ("piece of cake", None, None)), ("ten ser", ("ten ser", None, None)), ("sandwiches", ("sandwiches", None, None)),
])
def test_english_parser(text, expected):
    item = parse_item(text.split(",")[0])
    assert (item.name, item.qty, item.unit) == expected


# ------------------------------------------------ messages and AI


def test_every_message_is_bilingual_and_known_to_the_card():
    card = (PKG_DIR / "frontend" / "koszyk-card.js").read_text(encoding="utf-8")
    code = "".join(p.read_text(encoding="utf-8") for p in PKG_DIR.glob("*.py"))
    for key, (pl, en) in messages.MESSAGES.items():
        assert pl != en and set(re.findall(r"{\w+}", pl)) == set(re.findall(r"{\w+}", en))
        assert not re.search("[ąćęłńóśźż]", en, re.I)
        assert code.count(f'"{key}"') >= 2, f"unused {key}"
        if not key.startswith("corrupt") and key not in ("not_on_list", "panel_title"):  # the card does not receive these
            assert len(re.findall(rf"\b{key}:", card)) == 2, f"the card does not know {key}"
    for key in re.findall(r'KoszykError\("(\w+)"', code):
        assert key in messages.MESSAGES


@pytest.mark.parametrize(("code", "lang"), [("pl", "pl"), ("pl-PL", "pl"), ("en", "en"), ("en-GB", "en"), ("de", "en"), (None, "en")])
def test_language_choice(code, lang):
    assert messages.language(code) == lang


def test_ai_instructions_by_language(s):
    pl, en = ai.paste_instructions("K", "T"), ai.paste_instructions("K", "T", "en")
    assert pl.startswith("Jesteś") and en.startswith("You are") and '"category_id": "nabial"' in en
    for text in (en, ai.categorize_instructions("K", ["milk"], "en"), ai.receipt_instructions("en"), ai.match_instructions(["X"], [("p", "milk")], "en")):
        assert not re.search("[ąćęłńóśźż]", text, re.I)
        json.loads(re.search(r"^{.*}$", text, re.M).group(0))
    assert "nabial — Dairy & eggs" in ai.categories_block(s["categories"], {}, "en")
    assert "nabial — Nabiał i jaja" in ai.categories_block(s["categories"], {})


def test_translation_files_match():
    en, pl = (json.loads((PKG_DIR / p).read_text(encoding="utf-8")) for p in ("translations/en.json", "translations/pl.json"))

    def paths(node, prefix=""):
        return {prefix} if not isinstance(node, dict) else {p for k, v in node.items() for p in paths(v, f"{prefix}/{k}")}
    assert paths(en) == paths(pl)
    assert not re.search("[ąćęłńóśźż]", json.dumps(en, ensure_ascii=False), re.I)


def test_card_string_tables_have_the_same_keys():
    card = (PKG_DIR / "frontend" / "koszyk-card.js").read_text(encoding="utf-8")
    blocks = [re.search(rf"^const STRINGS_{lang} = {{\n(.*?)^}};", card, re.S | re.M).group(1) for lang in ("PL", "EN")]
    pl, en = ([re.match(r" +\w+:", line).group(0) for line in b.splitlines() if re.match(r" +\w+:", line)] for b in blocks)
    assert pl == en and len(pl) > 150
    assert not re.search("[ąćęłńóśźż]", re.sub(r"/\*.*?\*/", "", blocks[1]), re.I)


# ------------------------------------------------ the todo entity with Home Assistant in English


@pytest.fixture()
def todo(monkeypatch):
    for name in ("homeassistant", "homeassistant.components", "homeassistant.components.todo", "homeassistant.config_entries",
                 "homeassistant.core", "homeassistant.helpers", "homeassistant.helpers.entity_platform", "koszyk_pure.coordinator"):
        monkeypatch.setitem(sys.modules, name, MagicMock())
    fake = sys.modules["homeassistant.components.todo"]
    fake.TodoListEntity, fake.TodoItem = type("TodoListEntity", (), {"_context": None}), SimpleNamespace
    fake.TodoItemStatus = SimpleNamespace(COMPLETED="completed", NEEDS_ACTION="needs_action")
    spec = importlib.util.spec_from_file_location("koszyk_pure.todo", PKG_DIR / "todo.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(("lang", "text", "summary"), [
    ("en", "mleko 2 szt", "mleko (2 pcs)"), ("en", "ryż 1,5 opak", "ryż (1.5 pack)"), ("pl", "ryż 1,5 opak", "ryż (1,5 opak)"), ("en", "masło", "masło"),
])
def test_todo_ticking_an_item_changes_nothing_else(todo, s, cat, lang, text, summary):
    add(s, cat, text)
    coordinator = SimpleNamespace(state=s, lang=lang, async_update=AsyncMock(), async_set_bought=AsyncMock())
    entity = todo.KoszykTodoList(coordinator, SimpleNamespace(entry_id="e"))
    shown = entity._attr_todo_items[0]
    assert shown.summary == summary
    shown.status = "completed"
    asyncio.run(entity.async_update_todo_item(shown))
    coordinator.async_update.assert_not_awaited()
    coordinator.async_set_bought.assert_awaited_once()


def _todo_entity(todo, s, lang):
    coordinator = SimpleNamespace(state=s, lang=lang, async_update=AsyncMock(), async_set_bought=AsyncMock(),
                                  _async_add_parsed=AsyncMock(return_value={"outcomes": []}))
    return todo.KoszykTodoList(coordinator, SimpleNamespace(entry_id="e")), coordinator


@pytest.mark.parametrize(("lang", "start", "edited", "expected"), [
    ("pl", "mleko 2 szt", "mleko (3 szt)", ("mleko", 3, "szt")),
    ("pl", "ryż 2 opak", "ryż (1,5 kg)", ("ryż", 1.5, "kg")),
    ("pl", "mleko 2 szt", "mleko owsiane (2 szt)", ("mleko owsiane", 2, "szt")),
    ("pl", "mleko 2 szt", "mleko (4)", ("mleko", 4, "szt")),
    ("pl", "mleko 2 szt", "mleko", ("mleko", None, None)),
    ("pl", "mleko 2 szt", "mleko 5 szt", ("mleko", 5, "szt")),
    ("en", "mleko 2 szt", "mleko (3 pcs)", ("mleko", 3, "szt")),
    ("en", "ryż 2 opak", "ryż (1.5 pack)", ("ryż", 1.5, "opak")),
])
def test_todo_edited_quantity_is_kept(todo, s, cat, lang, start, edited, expected):
    add(s, cat, start)
    entity, coordinator = _todo_entity(todo, s, lang)
    shown = entity._attr_todo_items[0]
    shown.summary = edited
    asyncio.run(entity.async_update_todo_item(shown))
    changes = coordinator.async_update.await_args.args[1]
    assert (changes["name"], changes["qty"], changes["unit"]) == expected and "note" not in changes


def test_todo_quantity_edit_keeps_number_in_the_name(todo, s, cat):
    add(s, cat, "cola 2 szt")
    s["items"][0]["name"] = "cola 1,5 l"
    entity, coordinator = _todo_entity(todo, s, "pl")
    shown = entity._attr_todo_items[0]
    assert shown.summary == "cola 1,5 l (2 szt)"
    shown.summary = "cola 1,5 l (3 szt)"
    asyncio.run(entity.async_update_todo_item(shown))
    assert coordinator.async_update.await_args.args[1] == {"name": "cola 1,5 l", "qty": 3, "unit": "szt"}


@pytest.mark.parametrize(("text", "expected"), [
    ("mleko (3 szt)", ("mleko", 3, "szt", None)), ("mleko (bez laktozy)", ("mleko", None, None, "bez laktozy")),
    ("mleko (3,2%)", ("mleko", None, None, "3,2%")), ("mleko 2 szt", ("mleko", 2, "szt", None)),
])
def test_todo_added_item_reads_brackets(todo, s, text, expected):
    entity, coordinator = _todo_entity(todo, s, "pl")
    asyncio.run(entity.async_create_todo_item(SimpleNamespace(summary=text, description=None, status=None)))
    parsed = coordinator._async_add_parsed.await_args.args[0][0]
    assert (parsed.name, parsed.qty, parsed.unit, parsed.note) == expected

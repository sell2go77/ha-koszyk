"""Parser tests."""

from __future__ import annotations

import pytest

from koszyk_pure.parser import has_separators, parse_item, parse_text

CASES = [
    ("mleko", "mleko", None, None, None),
    ("2 mleko", "mleko", 2, "szt", None),
    ("mleko x2", "mleko", 2, "szt", None),
    ("2x mleko", "mleko", 2, "szt", None),
    ("mleko ×2", "mleko", 2, "szt", None),
    ("mleko 2l", "mleko", 2, "l", None),
    ("mleko 3,2%", "mleko 3,2%", None, None, None),
    ("mleko 3,2% x2", "mleko 3,2%", 2, "szt", None),
    ("woda 1,5l x6", "woda 1,5l", 6, "szt", None),
    ("1,5 kg ziemniaków", "ziemniaków", 1.5, "kg", None),
    ("ser 200g", "ser", 200, "g", None),
    ("szynka 30 dkg", "szynka", 30, "dag", None),
    ("jajka 10 szt.", "jajka", 10, "szt", None),
    ("chleb (razowy, krojony)", "chleb", None, None, "razowy, krojony"),
    ("- [ ] masło", "masło", None, None, None),
    ("3. 🍞 bułki x6", "bułki", 6, "szt", None),
    ("kup proszę mleko", "mleko", None, None, None),
    ("pół kg mąki", "mąki", 0.5, "kg", None),
    ("2 op. makaronu penne", "makaronu penne", 2, "opak", None),
]


@pytest.mark.parametrize(("text", "name", "qty", "unit", "note"), CASES)
def test_parse_item(text, name, qty, unit, note):
    item = parse_item(text)
    assert item is not None
    assert (item.name, item.qty, item.unit, item.note) == (name, qty, unit, note)


def test_multiline_message():
    text = (
        "Kup proszę:\n"
        "mleko, 2 chleby, jajka 10szt\n"
        "- papier toaletowy\n"
        "- pomidory w puszce x2\n"
        "masło (82%)\n"
        "1,5 kg ziemniaków\n"
        "dzięki!\n"
    )
    got = [(i.name, i.qty, i.unit, i.note) for i in parse_text(text)]
    assert got == [
        ("mleko", None, None, None),
        ("chleby", 2, "szt", None),
        ("jajka", 10, "szt", None),
        ("papier toaletowy", None, None, None),
        ("pomidory w puszce", 2, "szt", None),
        ("masło", None, None, "82%"),
        ("ziemniaków", 1.5, "kg", None),
    ]


def test_skip_fillers_and_empty():
    assert parse_item("dzięki!") is None
    assert parse_item("  ") is None
    assert parse_text("Na obiad:\n\n") == []


def test_text_after_colon_is_processed():
    assert [i.name for i in parse_text("Na obiad: schab, ziemniaki")] == ["schab", "ziemniaki"]


def test_long_line_flagged_for_review():
    line = "kup mleko chleb masło jajka ser pomidory ogórki cebulę czosnek i jeszcze coś"
    items = parse_text(line)
    assert len(items) == 1 and items[0].needs_review


def test_case_preserved_and_percent_kept():
    item = parse_item("Mleko Łaciate 3,2%")
    assert item is not None and item.name == "Mleko Łaciate 3,2%"


def test_separators_detection():
    assert has_separators("mleko, chleb")
    assert has_separators("mleko; chleb")
    assert not has_separators("1,5 kg ziemniaków")
    assert not has_separators("mleko")

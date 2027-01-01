"""Shopping list text parser: item -> name, quantity, unit, note."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .const import NAME_MAX_LEN, NOTE_MAX_LEN
from .normalize import fold

LONG_LINE_CHARS = 60


@dataclass
class ParsedItem:
    """Result of parsing one item."""

    name: str
    qty: float | int | None = None
    unit: str | None = None
    note: str | None = None
    needs_review: bool = False
    unit_implicit: bool = False  # unit "szt" added by default (a bare number / multiplier)
    source_text: str = ""


# Bullets, numbering and checkboxes at the beginning of an item
_LEADING_RE = re.compile(
    r"^\s*(?:[-*•–—·+]+|\d{1,3}[.)](?=\s)|\[\s?[xX✓✔]?\s?\]|[☐☑✅✔✓])\s*"
)
_EMOJI_RE = re.compile(
    "[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U00002B00-\U00002BFF"
    "\U00002300-\U000023FF\U0000FE0F\U0000200D\U000020E3]"
)
# Filler phrases (on folded text, without diacritics)
_FILLER_START_RE = re.compile(
    r"^(?:kup prosze|kupisz|kup|wez|i jeszcze|jeszcze|nie zapomnij o|nie zapomnij|plus|pls|prosze"
    r"|please|buy|don'?t forget|we need|and|also|some)"
    r"(?=[\s,:!.]|$)[\s,:!.]*"
)
_FILLER_END_RE = re.compile(r"(?:^|[\s,])(?:pls|dzieki|dziekuje|please|thanks|thank you)$")
_NOTE_RE = re.compile(r"\(([^()]*)\)")
_MULT_RE = re.compile(r"(?:(?<=\s)|^)(?:[x×]\s?(\d+)|(\d+)\s?[x×])(?=\s|$)")
_NUM = r"(\d+(?:[.,]\d+)?)"
_UNIT = (
    r"(sztuk[a-z]*|szt\.?|kilogram[a-z]*|kilo|kg|gram[a-z]*|gr|g|dag|dkg|deko|"
    r"litr[a-z]*|ml|l|opak[a-z]*\.?|op\.?|paczk[a-z]*|"
    r"pcs\.?|pc|pieces?|kilos|grams|lit(?:er|re)s?|packs?|packets?|packages?|pkg)"
)
_QTY_START_RE = re.compile(rf"^{_NUM}\s*{_UNIT}(?=\s|$)")
_QTY_END_RE = re.compile(rf"(?:^|\s){_NUM}\s*{_UNIT}$")
_BARE_START_RE = re.compile(rf"^{_NUM}\s+(?=\S)")
_WORD_NUM_RE = re.compile(r"^(pol|jeden|jedna|jedno|dwa|dwie|trzy|cztery|piec|half an?|half|one|two|three|four|five|six)\s+")
_OF_RE = re.compile(r"^of\s+(?=\S)")  # "2 packs of rice"
_WORD_NUMS = {"pol": 0.5, "jeden": 1, "jedna": 1, "jedno": 1, "dwa": 2, "dwie": 2, "trzy": 3, "cztery": 4, "piec": 5,
              "half a": 0.5, "half an": 0.5, "half": 0.5, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
_TRIM_CHARS = " \t,;:-–—"


def _unit_from_alias(alias: str) -> str:
    a = alias.rstrip(".")
    if a.startswith(("szt", "sztuk", "pc", "piece")):
        return "szt"
    if a in ("kg", "kilo", "kilos") or a.startswith("kilogram"):
        return "kg"
    if a in ("g", "gr") or a.startswith("gram"):
        return "g"
    if a in ("dag", "dkg", "deko"):
        return "dag"
    if a == "ml":
        return "ml"
    if a == "l" or a.startswith(("litr", "liter")):
        return "l"
    return "opak"  # op, opak*, paczk*, pack*, pkg


def _to_number(raw: str) -> float | int:
    value = float(raw.replace(",", "."))
    return int(value) if value.is_integer() else value


def _cut(text: str, start: int, end: int) -> str:
    return (text[:start] + " " + text[end:]).strip()


def _strip_leading(text: str) -> str:
    while True:
        new = _LEADING_RE.sub("", text, count=1)
        if new == text:
            return text
        text = new


def _strip_fillers(text: str) -> str:
    changed = True
    while changed and text:
        changed = False
        m = _FILLER_START_RE.match(fold(text))
        if m and m.end() > 0:
            text, changed = text[m.end():].strip(), True
        while text and text[-1] in "!.":
            text, changed = text[:-1].rstrip(), True
        m = _FILLER_END_RE.search(fold(text))
        if m:
            text, changed = text[: m.start()].rstrip(_TRIM_CHARS), True
    return text


def parse_item(text: str) -> ParsedItem | None:
    """Parses one item. Returns None when nothing is left after cleaning."""
    source = text.strip()
    s = _EMOJI_RE.sub(" ", source)
    s = _strip_leading(" ".join(s.split()))
    s = _strip_fillers(s)

    note = None
    notes = [n.strip() for n in _NOTE_RE.findall(s) if n.strip()]
    if notes:
        note = ", ".join(notes)
        s = " ".join(_NOTE_RE.sub(" ", s).split())
        s = _strip_fillers(s)

    qty: float | int | None = None
    unit: str | None = None
    unit_implicit = False

    m = _MULT_RE.search(fold(s))
    if m:
        qty = int(m.group(1) or m.group(2))
        unit, unit_implicit = "szt", True
        s = _cut(s, m.start(), m.end())
    else:
        wm = _WORD_NUM_RE.match(fold(s))
        if wm:
            s = f"{_WORD_NUMS[wm.group(1)]} " + s[wm.end():]
        folded = fold(s)
        m = _QTY_START_RE.match(folded) or _QTY_END_RE.search(folded)
        if m:
            qty, unit = _to_number(m.group(1)), _unit_from_alias(m.group(2))
            s = _cut(s, m.start(), m.end())
            if of := _OF_RE.match(fold(s)):
                s = s[of.end():]
        else:
            m = _BARE_START_RE.match(folded)
            if m:
                qty, unit, unit_implicit = _to_number(m.group(1)), "szt", True
                s = s[m.end():]

    name = " ".join(s.split()).strip(_TRIM_CHARS)
    if not name:
        return None
    return ParsedItem(
        name=name[:NAME_MAX_LEN],
        qty=qty,
        unit=unit,
        note=note[:NOTE_MAX_LEN] if note else None,
        unit_implicit=unit_implicit,
        source_text=source,
    )


def _split_line(line: str) -> list[str]:
    """Splits a line at commas and semicolons (not in brackets, not between digits)."""
    parts: list[str] = []
    depth = 0
    buf = []
    for i, ch in enumerate(line):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        if ch in ",;" and depth == 0:
            between_digits = (
                ch == "," and 0 < i < len(line) - 1 and line[i - 1].isdigit() and line[i + 1].isdigit()
            )
            if not between_digits:
                parts.append("".join(buf))
                buf = []
                continue
        buf.append(ch)
    parts.append("".join(buf))
    return [p for p in (x.strip() for x in parts) if p]


def parse_text(text: str) -> list[ParsedItem]:
    """Parses multi-line text (a pasted list) into items."""
    items: list[ParsedItem] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if ":" in line:
            head, _, tail = line.rpartition(":")
            if not tail.strip():
                continue  # a header such as "Kup proszę:"
            if not (head[-1:].isdigit() and tail[:1].isdigit()):  # not a time such as "12:30"
                line = tail.strip()
        pieces = _split_line(line)
        for piece in pieces:
            parsed = parse_item(piece)
            if parsed is None:
                continue
            if len(pieces) == 1 and len(piece) > LONG_LINE_CHARS:
                parsed.needs_review = True
            items.append(parsed)
    return items


def has_separators(text: str) -> bool:
    """Does the quick add text contain several items."""
    return any(len(_split_line(line)) > 1 for line in text.splitlines()) or "\n" in text.strip()

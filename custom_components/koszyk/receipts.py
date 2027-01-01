"""Receipts: AI reply validation, discounts and deposits, total check, matching, confirmation.

Pure functions (without Home Assistant). The upload and AI calls are in the integration layer.
"""

from __future__ import annotations

import difflib
import math
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from .categorizer import Categorizer, find_product
from .const import (
    NAME_MAX_LEN,
    RECEIPT_MATCH_THRESHOLD,
    RECEIPT_TOTAL_TOLERANCE,
    STATUS_BOUGHT,
    STORE_MAX_LEN,
)
from .core import _add_price, _create_product, get_product, receipt_distance, receipt_fits
from .models import State
from .normalize import fold, norm_name, tokens

LINE_KINDS = ("product", "discount", "deposit", "other")
RECEIPT_ALIASES_MAX = 20

# ------------------------------------------------------------------ file type


def detect_type(head: bytes) -> tuple[str, str] | None:
    """MIME from magic bytes -> (extension, mime). None = type not allowed."""
    if head.startswith(b"\xff\xd8\xff"):
        return "jpg", "image/jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png", "image/png"
    if head.startswith(b"%PDF-"):
        return "pdf", "application/pdf"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp", "image/webp"
    if head[4:8] == b"ftyp" and head[8:12] in (b"heic", b"heix", b"mif1", b"msf1", b"heif"):
        return "heic", "image/heic"
    return None


# ------------------------------------------------------------------ privacy

_NIP_RE = re.compile(r"\bNIP\b[\s:.\-]*[A-Z]{0,2}[\d\s\-]{8,}", re.IGNORECASE)
_MASKED_CARD_RE = re.compile(r"[*xX•]{4,}[\s\-]?\d{2,4}")
_DIGIT_RUN_RE = re.compile(r"(?:\d[\s\-]?){8,}\d")  # payment/loyalty cards, till numbers, tax ids (NIP)


def scrub(text: str | None) -> str | None:
    """Removes tax ids (NIP), card numbers (also masked) and long digit strings."""
    if text is None:
        return None
    out = _NIP_RE.sub(" ", str(text))
    out = _MASKED_CARD_RE.sub(" ", out)
    out = _DIGIT_RUN_RE.sub(" ", out)
    return " ".join(out.split())


# ------------------------------------------------------------------ AI reply validation


def to_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        if not isinstance(value, (int, float)):
            value = str(value).replace(" ", "").replace(",", ".").replace("zł", "").replace("PLN", "")
        number = float(value)
    except (ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def normalize_receipt(data: Any) -> dict[str, Any]:
    """Validates and cleans up the receipt reading. ValueError when the structure is unusable."""
    if not isinstance(data, dict) or not isinstance(data.get("lines"), list):
        raise ValueError("No 'lines' list in the AI reply")
    date = data.get("date")
    if not (isinstance(date, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", date)):
        date = None
    store = scrub(data.get("store")) if isinstance(data.get("store"), str) else None
    lines = []
    for raw in data["lines"]:
        if not isinstance(raw, dict):
            continue
        name = scrub(raw.get("raw_name")) if isinstance(raw.get("raw_name"), str) else ""
        kind = raw.get("kind") if raw.get("kind") in LINE_KINDS else "product"
        line_total = to_float(raw.get("line_total"))
        if not name and line_total is None:
            continue
        qty = to_float(raw.get("qty"))
        unit = raw.get("unit") if raw.get("unit") in ("szt", "kg") else None
        unit_price = to_float(raw.get("unit_price"))
        if kind == "product" and line_total is None and unit_price is not None:
            line_total = round(unit_price * (qty or 1), 2)
        if kind == "product" and unit_price is None and line_total is not None:
            unit_price = round(line_total / qty, 2) if qty else line_total
        if kind == "discount" and line_total is not None:
            line_total = -abs(line_total)
        lines.append({
            "raw_name": (name or "?")[:NAME_MAX_LEN], "qty": qty, "unit": unit, "unit_price": unit_price,
            "line_total": line_total, "discount": 0.0, "kind": kind,
            "product_id": None, "match_confidence": 0.0, "confirmed": False,
        })
    return {
        "store": store[:STORE_MAX_LEN] if store else None,
        "date": date,
        "total": to_float(data.get("total")),
        "lines": lines,
    }


# ------------------------------------------------------------------ discounts, deposits, total


def apply_discounts(lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A discount lowers the previous product line (its unit price). Deposits do not affect prices."""
    out = [dict(line) for line in lines]
    last_product: int | None = None
    for idx, line in enumerate(out):
        if line["kind"] == "product":
            last_product = idx
        elif line["kind"] == "discount" and last_product is not None and line.get("line_total"):
            prod = out[last_product]
            amount = float(line["line_total"])
            prod["discount"] = round(float(prod.get("discount") or 0) + amount, 2)
            prod["line_total"] = round(float(prod.get("line_total") or 0) + amount, 2)
            qty = prod.get("qty") or 1
            prod["unit_price"] = round(prod["line_total"] / qty, 2)
    return out


def owned_paths(base_dir: Path, files: list[str]) -> tuple[list[Path], list[str]]:
    """Splits paths into (files directly in the receipts directory, rejected).

    Paths are resolved (".." and links), so an entry in koszyk.json cannot point to a file outside the directory.
    """
    base = base_dir.resolve()
    owned: list[Path] = []
    rejected: list[str] = []
    for raw in files:
        path = Path(raw).resolve()
        if path.parent == base:
            owned.append(path)
        else:
            rejected.append(raw)
    return owned, rejected


def check_total(lines: list[dict[str, Any]], total: float | None) -> dict[str, Any]:
    """Sum of lines after `apply_discounts` (discounts already in the items, deposits added) vs the receipt total."""
    computed = 0.0
    seen_product = False
    for line in lines:
        if line["kind"] == "product":
            seen_product = True
        if line["kind"] == "discount" and seen_product:
            continue  # discount already subtracted from the previous product line
        computed += float(line.get("line_total") or 0)
    computed = round(computed, 2)
    diff = None if total is None else round(computed - float(total), 2)
    return {"computed": computed, "diff": diff, "warning": diff is not None and abs(diff) > RECEIPT_TOTAL_TOLERANCE}


# ------------------------------------------------------------------ matching


def similarity(raw_name: str, product_name: str) -> float:
    """Token similarity of a receipt line to a product name (0..1)."""
    a = [t for t in tokens(raw_name) if len(t) >= 2]
    b = [t for t in tokens(product_name) if len(t) >= 2]
    if not a or not b:
        return 0.0
    hits = 0
    for t in b:
        if any(u.startswith(t) or (len(u) >= 3 and t.startswith(u)) for u in a):
            hits += 1
    containment = hits / len(b)
    seq = difflib.SequenceMatcher(None, " ".join(a), " ".join(b)).ratio()
    return round(max(seq, containment * 0.95), 3)


_NOT_LETTERS_RE = re.compile(r"[^a-z]+")
_SIZE_RE = re.compile(r"\d[\d.,\-x]*\s*(?:kg|dag|ml|g|l|szt|%)?")
ABBREV_MIN_LETTERS = 4


def abbrev_score(raw_name: str, product_name: str) -> tuple[float, int]:
    """Glued abbreviations from Polish receipts ("mlekowiejpiat2", "boczsłupMori").

    Every word of the product (≥3 letters) must, in order, start in the glued receipt text with an abbreviation
    of at least 4 letters (or the whole word when shorter). Returns (confidence 0..0.95, number of matched letters);
    the second value settles ties in favour of the more detailed product.
    """
    glued = _NOT_LETTERS_RE.sub("", _SIZE_RE.sub(" ", fold(raw_name)))
    words = [w for w in tokens(product_name) if len(w) >= 3 and w.isalpha()]
    if len(glued) < ABBREV_MIN_LETTERS or not words:
        return 0.0, 0
    pos = covered = 0
    for word in words:
        k = 0
        while k < len(word) and pos + k < len(glued) and glued[pos + k] == word[k]:
            k += 1
        if k < min(len(word), ABBREV_MIN_LETTERS):
            return 0.0, 0
        pos += k
        covered += k
    return round(min(0.95, 0.8 + 0.15 * covered / len(glued)), 3), covered


def match_lines(state: State, lines: list[dict[str, Any]]) -> list[int]:
    """Fills in product_id/match_confidence. Returns the indexes of undecided lines (for AI)."""
    alias_index: dict[str, str] = {}
    for product in state["products"]:
        for alias in product.get("receipt_aliases") or []:
            alias_index.setdefault(norm_name(alias), product["id"])
    bought_ids = {i.get("product_id") for i in state["items"] if i["status"] == STATUS_BOUGHT}
    bought = [p for p in state["products"] if p["id"] in bought_ids]
    unresolved = []
    for idx, line in enumerate(lines):
        if line["kind"] != "product":
            continue
        hit = alias_index.get(norm_name(line["raw_name"]))
        if hit:
            line.update(product_id=hit, match_confidence=1.0)
            continue
        best_id, best_score, best_key = None, 0.0, (0.0, 0)
        for group in (bought, state["products"]):
            for product in group:
                abbrev, covered = abbrev_score(line["raw_name"], product["name"])
                score = max(similarity(line["raw_name"], product["name"]), abbrev)
                key = (score, covered)  # on a tie the longer abbreviation match wins (more detailed product)
                if key > best_key:
                    best_id, best_score, best_key = product["id"], score, key
            if best_score >= RECEIPT_MATCH_THRESHOLD:
                break  # items from the current shopping have priority
        if best_score >= RECEIPT_MATCH_THRESHOLD:
            line.update(product_id=best_id, match_confidence=best_score)
        else:
            line["match_confidence"] = best_score
            unresolved.append(idx)
    return unresolved


# ------------------------------------------------------------------ confirmation


def commit_receipt(
    state: State,
    receipt: dict[str, Any],
    decisions: list[dict[str, Any]],
    categorizer: Categorizer,
    *,
    now: datetime,
) -> dict[str, Any]:
    """Confirms a receipt: prices for "Bought" items and history, learning aliases, link to the trip.

    decisions: [{"index": n, "product_id": "p_..."|None, "new_name": str|None, "skip": bool, "unit_price": float|None}]
    """
    date = receipt.get("date") or now.date().isoformat()
    by_index = {d["index"]: d for d in decisions if isinstance(d.get("index"), int)}
    applied = 0
    for idx, line in enumerate(receipt["lines"]):
        if line["kind"] != "product":
            continue
        decision = by_index.get(idx, {"product_id": line.get("product_id")})
        if decision.get("skip"):
            line["confirmed"] = False
            continue
        product = get_product(state, decision.get("product_id"))
        if product is None and decision.get("new_name"):
            name = " ".join(str(decision["new_name"]).split())[:NAME_MAX_LEN]
            product = find_product(state["products"], name)  # the typed name may already be in the product list
            if product is None and name:
                res = categorizer.categorize_or_default(name, state["products"])
                product = _create_product(state, name, res.category_id, res.source, None)
        if product is None:
            line["confirmed"] = False
            continue
        price = to_float(decision.get("unit_price"))
        if price is None:
            price = line.get("unit_price")
        key = norm_name(line["raw_name"])
        for other in state["products"]:  # a correction by the user links the receipt text to the chosen product
            if other is not product and any(norm_name(a) == key for a in other.get("receipt_aliases") or []):
                other["receipt_aliases"] = [a for a in other["receipt_aliases"] if norm_name(a) != key]
        aliases = product.setdefault("receipt_aliases", [])
        if line["raw_name"] not in aliases:
            aliases.append(line["raw_name"])
            del aliases[:-RECEIPT_ALIASES_MAX]
        if price is not None:
            product["prices"] = [
                p for p in product.get("prices", []) if not (p.get("date") == date and p.get("source") == "manual")
            ]  # the receipt replaces the manual price of the same trip
            _add_price(product, {
                "date": date, "price_unit": round(float(price), 2), "unit": line.get("unit"),
                "store": receipt.get("store"), "source": "receipt", "receipt_id": receipt["id"],
            })
            for item in state["items"]:
                if item["status"] == STATUS_BOUGHT and item.get("product_id") == product["id"]:
                    item.update(price_unit=round(float(price), 2), price_source="receipt")
        line.update(product_id=product["id"], confirmed=True)
        applied += 1
    receipt["status"] = "confirmed"
    free = [t for t in reversed(state["trips"]) if t.get("receipt_id") is None and receipt_fits(receipt, t.get("finished_at"))]
    if not free:
        return {"applied": applied, "trip_id": None}
    trip = min(free, key=lambda t: receipt_distance(receipt, t["finished_at"]))  # the nearest one, on a tie the newest
    trip.update(receipt_id=receipt["id"], total_receipt=receipt.get("total"))
    return {"applied": applied, "trip_id": trip["id"]}

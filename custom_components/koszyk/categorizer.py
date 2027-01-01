"""Product categorisation: catalog -> keyword dictionary -> (AI in the layer above) -> "inne".

Rules: score = weight x 100 + number of matched characters; the highest score wins,
a tie is settled by the lower category `order`.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from .categories_default import DEFAULT_KEYWORDS
from .const import CATEGORY_FALLBACK
from .keywords_en import KEYWORDS_EN
from .names import counterparts
from .normalize import fold, norm_name, tokens

WEIGHT_BASE = 1
WEIGHT_MODIFIER = 3
MIN_PREFIX_LEN = 3
# English words from the dictionary. A stem found only in them ("por" in "pork") does not prove that the name is Polish.
_ENGLISH_WORDS = {
    word for spec in KEYWORDS_EN.values() for phrases in spec.values() for phrase in phrases for word in tokens(phrase.replace("=", ""))
}
_POLISH_WORDS = {"bez", "dla", "do", "na", "od", "w", "z", "ze"}


@dataclass(frozen=True)
class Keyword:
    """Keyword or phrase after normalisation."""

    category_id: str
    parts: tuple[str, ...]
    exact: tuple[bool, ...]
    weight: int

    @property
    def length(self) -> int:
        return sum(len(p) for p in self.parts)


@dataclass(frozen=True)
class CategoryResult:
    """Categorisation result."""

    category_id: str
    source: str  # catalog | keywords
    score: int = 0


def parse_keyword(category_id: str, raw: str, weight: int) -> Keyword | None:
    """Turns dictionary notation ("rdzen", "fraza dwoch", "=token") into a Keyword."""
    parts: list[str] = []
    exact: list[bool] = []
    for word in fold(raw).split():
        is_exact = word.startswith("=")
        word = "".join(ch for ch in word.lstrip("=") if ch.isalpha())
        if not word:
            continue
        parts.append(word)
        exact.append(is_exact or len(word) < MIN_PREFIX_LEN)
    if not parts:
        return None
    if len(parts) == 1 and len(parts[0]) < MIN_PREFIX_LEN and not raw.strip().startswith("="):
        return None  # a single stem shorter than 3 characters would be too general
    return Keyword(category_id, tuple(parts), tuple(exact), weight)


def build_keywords(categories: Iterable[dict[str, Any]], defaults: dict[str, Any] = DEFAULT_KEYWORDS) -> list[Keyword]:
    """Built-in `defaults` dictionary (for built-in categories) + the user's words; skips hidden categories."""
    result: list[Keyword] = []
    for cat in categories:
        if cat.get("hidden"):
            continue
        cid = cat["id"]
        if cat.get("builtin"):
            spec = defaults.get(cid, {})
            for raw in spec.get("base", []):
                if kw := parse_keyword(cid, raw, WEIGHT_BASE):
                    result.append(kw)
            for raw in spec.get("modifier", []):
                if kw := parse_keyword(cid, raw, WEIGHT_MODIFIER):
                    result.append(kw)
        for raw in cat.get("keywords_user") or []:
            if kw := parse_keyword(cid, raw, WEIGHT_BASE):
                result.append(kw)
    return result


def _matches(name_tokens: list[str], kw: Keyword) -> bool:
    n = len(kw.parts)
    for i in range(len(name_tokens) - n + 1):
        if all(
            (name_tokens[i + j] == part) if is_exact else name_tokens[i + j].startswith(part)
            for j, (part, is_exact) in enumerate(zip(kw.parts, kw.exact))
        ):
            return True
    return False


def match_keywords(
    name: str, keywords: Iterable[Keyword], order: dict[str, int]
) -> tuple[str, int] | None:
    """Best dictionary match: (category_id, score) or None."""
    name_tokens = tokens(name)
    if not name_tokens:
        return None
    best: tuple[int, int, str] | None = None  # (score, -order, category_id)
    for kw in keywords:
        if not _matches(name_tokens, kw):
            continue
        cand = (kw.weight * 100 + kw.length, -order.get(kw.category_id, 9999), kw.category_id)
        if best is None or cand[:2] > best[:2]:
            best = cand
    return (best[2], best[0]) if best else None


def find_product(products: Iterable[dict[str, Any]], name: str) -> dict[str, Any] | None:
    """Product from the catalog by `name_norm`, alias and finally by translation ("milk" -> "mleko")."""
    products = list(products)
    if found := _find_exact(products, name):
        return found
    for source in ("en", "pl"):
        for other in counterparts(name, source):
            if found := _find_exact(products, other):
                return found
    return None


def _find_exact(products: list[dict[str, Any]], name: str) -> dict[str, Any] | None:
    key = norm_name(name)
    if not key:
        return None
    alias_hit = None
    for product in products:
        if product.get("name_norm") == key:
            return product
        if alias_hit is None and any(norm_name(a) == key for a in product.get("aliases") or []):
            alias_hit = product
    return alias_hit


class Categorizer:
    """Local categorisation pipeline (without AI)."""

    def __init__(self, categories: list[dict[str, Any]]) -> None:
        self.valid = {c["id"] for c in categories}
        self.order = {c["id"]: int(c.get("order", 9999)) for c in categories}
        self.keywords = build_keywords(categories)
        self.keywords_en = build_keywords(categories, KEYWORDS_EN)

    def categorize(self, name: str, products: Iterable[dict[str, Any]]) -> CategoryResult | None:
        """Returns the category from the catalog or dictionary; None = undecided (candidate for AI)."""
        product = find_product(products, name)
        if (
            product
            and product.get("category_id") in self.valid
            and (product.get("category_locked") or product.get("category_source") != "default")
        ):
            return CategoryResult(product["category_id"], "catalog")
        return self.keyword_only(name)

    def keyword_only(self, name: str) -> CategoryResult | None:
        """Dictionary only, without the catalog (for recalculating categories)."""
        hit = match_keywords(name, self.keywords, self.order)
        if not self._is_polish(name):
            hits = [hit, match_keywords(name, self.keywords_en, self.order)]
            hits += [match_keywords(n, self.keywords, self.order) for n in counterparts(name, "en")[:1]]  # "milk" like "mleko"
            hit = max(filter(None, hits), key=lambda h: h[1], default=None)
        return CategoryResult(hit[0], "keywords", hit[1]) if hit else None

    def _is_polish(self, name: str) -> bool:
        """A Polish name uses only Polish words: "guma mint" is chewing gum, and "pasta do butów" (shoe polish) is not pasta."""
        words = tokens(name)
        rest = " ".join(w for w in words if w not in _ENGLISH_WORDS)
        return any(ch in "ąćęłńóśźż" for ch in name.lower()) or not _POLISH_WORDS.isdisjoint(words) or match_keywords(rest, self.keywords, self.order) is not None

    def categorize_or_default(self, name: str, products: Iterable[dict[str, Any]]) -> CategoryResult:
        """Like `categorize`, but undecided names go to "inne" (source `default`)."""
        return self.categorize(name, products) or CategoryResult(CATEGORY_FALLBACK, "default")

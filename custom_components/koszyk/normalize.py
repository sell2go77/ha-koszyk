"""Normalisation of Polish text: lower case, no diacritics, tokens."""

from __future__ import annotations

import re
import unicodedata

_PL_MAP = str.maketrans("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ", "acelnoszzacelnoszz")
_TOKEN_RE = re.compile(r"[a-z]+")
# Units split from numbers ("1,5l" -> "l") carry no meaning for categories
_UNIT_TOKENS = frozenset({"l", "ml", "g", "gr", "kg", "dag", "dkg", "szt", "sztuk", "op", "opak", "x", "pcs", "pc"})


def fold(text: str) -> str:
    """Lower case and no diacritics, keeping the text length 1:1.

    Keeping the length makes it possible to match regular expressions on the folded
    text and cut fragments from the original text at the same indexes.
    """
    out = []
    for ch in text.lower().translate(_PL_MAP):
        if ch.isascii():
            out.append(ch)
            continue
        base = unicodedata.normalize("NFKD", ch)[0]
        out.append(base if len(base) == 1 and base.isascii() else ch)
    return "".join(out)


def norm_name(text: str) -> str:
    """Product identity key: folded text with collapsed spaces."""
    return " ".join(fold(text).split())


def tokens(text: str) -> list[str]:
    """Word tokens for categorisation: without numbers, punctuation and units."""
    return [t for t in _TOKEN_RE.findall(fold(text)) if t not in _UNIT_TOKENS]

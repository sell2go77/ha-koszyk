"""AI calls through `ai_task.generate_data` and validation of the replies.

Instructions, JSON parsing and validation are pure functions (testable without Home Assistant).
The service is called without `structure` and asked for JSON in the reply text. This works with every
provider, also those that do not support nested structures.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from collections import deque
from collections.abc import Iterable
from typing import TYPE_CHECKING, Any

from .categories_default import category_translations
from .const import AI_MAX_CALLS_PER_MIN, NAME_MAX_LEN, NOTE_MAX_LEN, UNITS
from .receipts import normalize_receipt, to_float

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger("custom_components.koszyk")

FEATURE_GENERATE_DATA = 1
FEATURE_SUPPORT_ATTACHMENTS = 2

CATEGORY_EXAMPLES_MAX = 5


class AiError(Exception):
    """AI call or reply error (always handled with a fallback)."""


# ------------------------------------------------------------------ instructions


def categories_block(categories: Iterable[dict[str, Any]], examples: dict[str, list[str]], lang: str = "pl") -> str:
    """List of categories (id — name (examples)), including the user's own categories."""
    lines = []
    for cat in categories:
        if cat.get("hidden"):
            continue
        ex = [e for e in examples.get(cat["id"], []) if " " not in e][:CATEGORY_EXAMPLES_MAX]
        ex += list(cat.get("keywords_user") or [])[: max(0, CATEGORY_EXAMPLES_MAX - len(ex))]
        suffix = f" ({', '.join(ex)})" if ex else ""
        name = category_translations(cat).get(lang, cat["name"])
        lines.append(f"{cat['id']} — {name}{suffix}")
    return "\n".join(lines)


PASTE_INSTRUCTIONS = """Jesteś asystentem listy zakupów w polskim gospodarstwie domowym.
Otrzymasz tekst z listą zakupów (może zawierać literówki, zdrobnienia, ilości, zbędne słowa).
Zadanie:
1. Wyodrębnij osobne produkty. Pomiń zwroty grzecznościowe i komentarze.
2. Dla każdego podaj nazwę w formie podstawowej (mianownik), małymi literami,
   zachowując istotne cechy (marka, wariant, procent tłuszczu, rozmiar opakowania).
3. Ilość i jednostkę podaj tylko, jeśli wynikają z tekstu. Jednostki: szt, kg, g, dag, l, ml, opak.
4. Dodatkowe uwagi (np. „bez laktozy”, „tylko z Biedronki”) wpisz w note.
5. Przypisz category_id WYŁĄCZNIE z listy poniżej. Gdy nie pasuje nic — "inne".
Odpowiedz WYŁĄCZNIE obiektem JSON w formacie:
{{"items": [{{"name": "mleko", "qty": 2, "unit": "szt", "note": null, "category_id": "nabial", "source_text": "2 mleka"}}]}}
Kategorie:
{categories}
Tekst:
{text}"""

CATEGORIZE_INSTRUCTIONS = """Jesteś asystentem listy zakupów w polskim gospodarstwie domowym.
Przypisz kategorię każdej nazwie produktu z listy. category_id wybierz WYŁĄCZNIE z listy kategorii.
Gdy nie pasuje nic — "inne".
Odpowiedz WYŁĄCZNIE obiektem JSON w formacie:
{{"results": [{{"name": "...", "category_id": "..."}}]}}
Kategorie:
{categories}
Produkty:
{names}"""

RECEIPT_INSTRUCTIONS = """Odczytaj polski paragon fiskalny z załącznika.
Zwróć wyłącznie pozycje sprzedaży. Ignoruj: PTU/VAT, „SPRZEDAŻ OPODATKOWANA”, sumy częściowe,
dane płatności, numery kart (płatniczych i lojalnościowych), NIP, numery kas i transakcji.
Dla każdej linii: raw_name dokładnie jak na paragonie; qty (dla towarów ważonych waga w kg);
unit ("szt" lub "kg"); unit_price; line_total.
Rabaty/upusty/obniżki zwróć jako osobne linie kind="discount" z ujemnym line_total.
Kaucję za opakowania zwróć jako kind="deposit".
Podaj store (nazwa sieci), date (YYYY-MM-DD) i total (SUMA PLN).
Jeśli wartość jest nieczytelna — null, nie zgaduj.
Odpowiedz WYŁĄCZNIE obiektem JSON w formacie:
{"store": "Biedronka", "date": "2026-12-10", "total": 89.12, "lines": [{"raw_name": "MLEKO UHT 3,2% 1L", "qty": 2, "unit": "szt", "unit_price": 3.79, "line_total": 7.58, "kind": "product"}]}"""

MATCH_INSTRUCTIONS = """Dopasuj każdą linię z polskiego paragonu do produktu z listy kandydatów albo zwróć null.
Nazwy na paragonach (zwłaszcza Biedronka) to sklejone skróty: rodzaj produktu + skrót odmiany/marki + gramatura,
np. "mlekowiejpiat2" = mleko wiejskie Piątnica, "boczsłupMori" = boczek (Morliny), "wodaCisof Per" = woda
(Cisowianka), "prazynkimix110-120g" = prażynki, "masłoextra200g" = masło, "MLEKO UHT 3,2% 1L" = mleko 3,2%.
Zasady:
1. Najpierw szukaj kandydata, który opisuje ten sam produkt szczegółowo (rodzaj + odmiana/marka).
2. Gdy go nie ma, wybierz kandydata ogólnego tego samego rodzaju (np. "mleko", "boczek", "woda").
3. Nie łącz różnych rodzajów (masło ≠ masło orzechowe, chyba że paragon to wskazuje). Gdy nic nie pasuje — null.
confidence: 0.9+ gdy pasuje szczegółowo, 0.7–0.9 dla produktu ogólnego, poniżej 0.5 gdy zgadujesz.
Odpowiedz WYŁĄCZNIE obiektem JSON w formacie:
{{"matches": [{{"raw_name": "...", "product_id": "p_... albo null", "confidence": 0.0}}]}}
Linie z paragonu:
{lines}
Kandydaci (product_id — nazwa):
{candidates}"""


# English versions. Unit codes and "inne" stay the same because they are stored in the data.
PASTE_INSTRUCTIONS_EN = """You are a household shopping list assistant.
You will get the text of a shopping list (it may contain typos, quantities and unnecessary words).
Task:
1. Extract the separate products. Skip greetings and comments.
2. For each product give its name in lower case, in the language used in the text (do not translate),
   keeping the important features (brand, variant, fat percentage, package size).
3. Give quantity and unit only if they follow from the text. Allowed unit codes:
   szt (pieces), kg, g, dag (10 g), l, ml, opak (packs).
4. Put additional remarks (e.g. "lactose free", "only from Lidl") in note.
5. Choose category_id ONLY from the list below. If nothing fits, use "inne".
Reply ONLY with a JSON object in this format:
{{"items": [{{"name": "milk", "qty": 2, "unit": "szt", "note": null, "category_id": "nabial", "source_text": "2 milks"}}]}}
Categories:
{categories}
Text:
{text}"""

CATEGORIZE_INSTRUCTIONS_EN = """You are a household shopping list assistant.
Assign a category to every product name on the list. Choose category_id ONLY from the list of categories.
If nothing fits, use "inne". Return every name exactly as given.
Reply ONLY with a JSON object in this format:
{{"results": [{{"name": "...", "category_id": "..."}}]}}
Categories:
{categories}
Products:
{names}"""

RECEIPT_INSTRUCTIONS_EN = """Read the shop receipt in the attachment. It can be in any language.
Return only the sold items. Ignore: tax lines, subtotals, payment details, card numbers (payment and loyalty),
tax identification numbers, till and transaction numbers.
For every line: raw_name exactly as printed; qty (for weighed goods the weight in kg);
unit ("szt" for pieces or "kg"); unit_price; line_total.
Return discounts as separate lines with kind="discount" and a negative line_total.
Return bottle and packaging deposits with kind="deposit".
Give store (chain name), date (YYYY-MM-DD) and total (amount to pay).
If a value is unreadable use null, do not guess.
Reply ONLY with a JSON object in this format:
{"store": "Lidl", "date": "2026-12-10", "total": 89.12, "lines": [{"raw_name": "SEMI SKIMMED MILK 1L", "qty": 2, "unit": "szt", "unit_price": 1.45, "line_total": 2.90, "kind": "product"}]}"""

MATCH_INSTRUCTIONS_EN = """Match every line of a shop receipt to a product from the list of candidates, or return null.
Names on receipts are often abbreviations: product type + variant or brand + weight,
e.g. "SEMI SKMD MLK 2L" = semi skimmed milk, "CHKN BRST 500G" = chicken breast. Candidates can be in another language.
Rules:
1. First look for a candidate that describes the same product in detail (type + variant or brand).
2. If there is none, choose a general candidate of the same type (e.g. "milk", "bacon", "water").
3. Do not join different types (butter is not peanut butter, unless the receipt says so). If nothing fits, use null.
confidence: 0.9+ for a detailed match, 0.7-0.9 for a general product, below 0.5 when guessing.
Reply ONLY with a JSON object in this format:
{{"matches": [{{"raw_name": "...", "product_id": "p_... or null", "confidence": 0.0}}]}}
Receipt lines:
{lines}
Candidates (product_id — name):
{candidates}"""


def paste_instructions(categories_text: str, text: str, lang: str = "pl") -> str:
    return (PASTE_INSTRUCTIONS if lang == "pl" else PASTE_INSTRUCTIONS_EN).format(categories=categories_text, text=text)


def categorize_instructions(categories_text: str, names: list[str], lang: str = "pl") -> str:
    return (CATEGORIZE_INSTRUCTIONS if lang == "pl" else CATEGORIZE_INSTRUCTIONS_EN).format(categories=categories_text, names="\n".join(f"- {n}" for n in names))


def receipt_instructions(lang: str = "pl") -> str:
    return RECEIPT_INSTRUCTIONS if lang == "pl" else RECEIPT_INSTRUCTIONS_EN


def match_instructions(raw_names: list[str], candidates: list[tuple[str, str]], lang: str = "pl") -> str:
    return (MATCH_INSTRUCTIONS if lang == "pl" else MATCH_INSTRUCTIONS_EN).format(
        lines="\n".join(f"- {n}" for n in raw_names),
        candidates="\n".join(f"{pid} — {name}" for pid, name in candidates),
    )


# ------------------------------------------------------------------ parsing and validation

_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.IGNORECASE)


def parse_json_text(data: Any) -> Any:
    """AI reply -> JSON object (removes ```json blocks, tolerates text around the object)."""
    if isinstance(data, (dict, list)):
        return data
    if not isinstance(data, str):
        raise AiError("The AI reply is empty or not text")
    text = _FENCE_RE.sub("", data.strip())
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError as err:
                raise AiError(f"Invalid JSON from AI: {err}") from err
        raise AiError("The AI reply contains no JSON") from None


def _clean_str(value: Any, max_len: int) -> str | None:
    if not isinstance(value, str):
        return None
    value = " ".join(value.split())[:max_len]
    return value or None


def validate_paste(data: Any, valid_categories: set[str]) -> list[dict[str, Any]]:
    """List parsing reply. Unknown category -> "inne"."""
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        raise AiError("No 'items' list in the AI reply")
    items = []
    for raw in data["items"]:
        if not isinstance(raw, dict):
            continue
        name = _clean_str(raw.get("name"), NAME_MAX_LEN)
        if not name:
            continue
        qty = to_float(raw.get("qty"))
        if qty is not None and qty <= 0:
            qty = None
        unit = raw.get("unit") if raw.get("unit") in UNITS else None
        if qty is not None and unit is None:
            unit = "szt"
        cid = raw.get("category_id")
        items.append({
            "name": name,
            "qty": (int(qty) if qty is not None and float(qty).is_integer() else qty),
            "unit": unit if qty is not None else None,
            "note": _clean_str(raw.get("note"), NOTE_MAX_LEN),
            "category_id": cid if cid in valid_categories else "inne",
            "source_text": _clean_str(raw.get("source_text"), 200) or name,
        })
    return items


def validate_categorize(data: Any, valid_categories: set[str]) -> dict[str, str]:
    """Categorisation reply: name -> category_id."""
    if not isinstance(data, dict) or not isinstance(data.get("results"), list):
        raise AiError("No 'results' list in the AI reply")
    out = {}
    for raw in data["results"]:
        if isinstance(raw, dict) and isinstance(raw.get("name"), str):
            cid = raw.get("category_id")
            out[raw["name"]] = cid if cid in valid_categories else "inne"
    return out


def validate_receipt(data: Any) -> dict[str, Any]:
    """Receipt reading reply."""
    try:
        return normalize_receipt(data)
    except ValueError as err:
        raise AiError(str(err)) from err


def validate_matches(data: Any, valid_products: set[str]) -> dict[str, tuple[str | None, float]]:
    """Receipt matching reply: raw_name -> (product_id|None, confidence)."""
    if not isinstance(data, dict) or not isinstance(data.get("matches"), list):
        raise AiError("No 'matches' list in the AI reply")
    out = {}
    for raw in data["matches"]:
        if not isinstance(raw, dict) or not isinstance(raw.get("raw_name"), str):
            continue
        pid = raw.get("product_id")
        conf = to_float(raw.get("confidence")) or 0.0
        out[raw["raw_name"]] = (pid if pid in valid_products else None, max(0.0, min(1.0, conf)))
    return out


# ------------------------------------------------------------------ calls (need hass)


def ai_entities(hass: HomeAssistant) -> list[tuple[str, int]]:
    """ai_task entities that can generate data: (entity_id, supported_features)."""
    result = []
    for state in hass.states.async_all("ai_task"):
        features = int(state.attributes.get("supported_features") or 0)
        if features & FEATURE_GENERATE_DATA:
            result.append((state.entity_id, features))
    return result


def ai_available(hass: HomeAssistant) -> bool:
    """The ai_task.generate_data service and at least one ai_task entity."""
    return hass.services.has_service("ai_task", "generate_data") and bool(ai_entities(hass))


def pick_entity(hass: HomeAssistant, preferred: str | None, *, attachments: bool) -> str | None:
    """Entity for a task. Without a preference: for attachments the first one that supports them,
    for text the first available one."""
    entities = dict(ai_entities(hass))
    if preferred and preferred in entities:
        if not attachments or entities[preferred] & FEATURE_SUPPORT_ATTACHMENTS:
            return preferred
    if attachments:
        return next((eid for eid, f in entities.items() if f & FEATURE_SUPPORT_ATTACHMENTS), None)
    return next(iter(entities), None)


class AiGate:
    """At most 1 parallel call per task type and at most N calls per minute."""

    def __init__(self, max_per_min: int = AI_MAX_CALLS_PER_MIN) -> None:
        self._max = max_per_min
        self._calls: deque[float] = deque()
        self._locks: dict[str, asyncio.Lock] = {}

    def lock(self, kind: str) -> asyncio.Lock:
        return self._locks.setdefault(kind, asyncio.Lock())

    def take(self) -> bool:
        now = time.monotonic()
        while self._calls and now - self._calls[0] > 60:
            self._calls.popleft()
        if len(self._calls) >= self._max:
            return False
        self._calls.append(now)
        return True


async def async_generate(
    hass: HomeAssistant,
    gate: AiGate,
    *,
    kind: str,
    instructions: str,
    entity_id: str | None,
    timeout_s: int,
    attachments: list[dict[str, str]] | None = None,
) -> Any:
    """Calls ai_task.generate_data and returns the parsed JSON. Every error -> AiError."""
    async with gate.lock(kind):
        if not gate.take():
            raise AiError("The limit of AI calls per minute was exceeded")
        data: dict[str, Any] = {"task_name": f"koszyk_{kind}", "instructions": instructions}
        if entity_id:
            data["entity_id"] = entity_id
        if attachments:
            data["attachments"] = attachments
        started = time.monotonic()
        try:
            async with asyncio.timeout(timeout_s):
                response = await hass.services.async_call(
                    "ai_task", "generate_data", data, blocking=True, return_response=True
                )
        except TimeoutError as err:
            _LOGGER.debug("AI %s: timeout after %ss", kind, timeout_s)
            raise AiError("The AI reply timed out") from err
        except Exception as err:  # noqa: BLE001 - a provider error must never block the UI
            _LOGGER.debug("AI %s: error %s", kind, type(err).__name__)
            raise AiError(f"AI error: {err}") from err
        _LOGGER.debug("AI %s: reply in %.1fs", kind, time.monotonic() - started)
        return parse_json_text((response or {}).get("data"))

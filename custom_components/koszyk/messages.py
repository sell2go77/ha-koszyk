"""Messages for the user in Polish and English.

The card gets a key and parameters and translates them itself (language is a device setting). The text from here is visible
in Home Assistant services, notifications and in an older card cached on a phone.
"""

from __future__ import annotations

from typing import Any, Final

MESSAGES: Final[dict[str, tuple[str, str]]] = {
    "name_required": ("Wpisz nazwę produktu", "Enter a product name"),
    "product_exists": ("Taki produkt już istnieje: {name}", "This product already exists: {name}"),
    "no_category": ("Nie ma takiej kategorii", "There is no such category"),
    "product_gone": ("Tego produktu już nie ma", "This product no longer exists"),
    "product_on_list": (
        "Produkt jest na liście zakupów. Najpierw usuń go z listy",
        "The product is on the shopping list. Remove it from the list first",
    ),
    "product_in_stock": (
        "Produkt jest w zapasach. Najpierw usuń go z zapasów",
        "The product is in the pantry. Remove it from the pantry first",
    ),
    "stock_gone": ("Tego produktu nie ma już w zapasach", "This product is no longer in the pantry"),
    "undo_expired": ("Nie można już cofnąć tej operacji", "This change can no longer be undone"),
    "item_gone": ("Ta pozycja już nie istnieje", "This item no longer exists"),
    "nothing_bought": ("Nic jeszcze nie kupiono", "Nothing has been bought yet"),
    "trip_gone": ("Tych zakupów nie ma już w historii", "This shopping trip is no longer in the history"),
    "receipt_not_waiting": ("Ten paragon nie czeka na zatwierdzenie", "This receipt is not waiting for confirmation"),
    "too_many_items": ("Za dużo pozycji naraz ({count}). Limit to {limit}", "Too many items at once ({count}). The limit is {limit}"),
    "not_configured": ("Integracja Koszyk nie jest skonfigurowana", "The Koszyk integration is not configured"),
    "admin_settings": ("Tylko administrator może zmieniać ustawienia", "Only an administrator can change the settings"),
    "admin_permissions": ("Tylko administrator może nadawać uprawnienia", "Only an administrator can grant permissions"),
    "no_product_permission": ("Nie masz uprawnień do zmiany bazy produktów", "You are not allowed to change the product list"),
    "not_on_list": ("Nie znaleziono produktu na liście „Do kupienia”", "The product was not found on the “To buy” list"),
    "no_ai_entity": ("Brak encji AI Task z obsługą załączników", "There is no AI Task entity that supports attachments"),
    "file_too_big": ("Plik jest większy niż 10 MB", "The file is larger than 10 MB"),
    "no_file": ("Brak pliku", "No file was sent"),
    "bad_file_type": (
        "Dozwolone są tylko zdjęcia (JPG, PNG, WEBP, HEIC) i PDF",
        "Only photos (JPG, PNG, WEBP, HEIC) and PDF files are allowed",
    ),
    "corrupt_title": ("Koszyk: uszkodzony plik danych", "Koszyk: damaged data file"),
    "corrupt_body": (
        "Plik `{path}` był uszkodzony. Zachowano go jako `{copy}`, a listę wczytano z: {source}.",
        "The file `{path}` was damaged. It was kept as `{copy}` and the list was loaded from: {source}.",
    ),
    "panel_title": ("Zakupy", "Shopping"),
    "corrupt_empty": ("pusty stan", "an empty list"),
}


def language(code: str | None) -> str:
    """Home Assistant language -> Koszyk language: Polish for Polish, English for every other."""
    return "pl" if str(code or "").lower().split("-")[0] == "pl" else "en"


def text(key: str, lang: str, **params: Any) -> str:
    return MESSAGES[key][0 if lang == "pl" else 1].format(**params)

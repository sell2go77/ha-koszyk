"""Constants of the Koszyk integration (no Home Assistant dependencies)."""

from __future__ import annotations

from typing import Any, Final

DOMAIN: Final = "koszyk"
VERSION: Final = "1.6.0"
SCHEMA_VERSION: Final = 1

# Files
STORAGE_SUBDIR: Final = "koszyk"
STATE_FILENAME: Final = "koszyk.json"
BACKUP_SUBDIR: Final = "backup"
RECEIPTS_SUBPATH: Final = "koszyk/paragony"  # relative to the "local" media directory (/media)

# Frontend
STATIC_URL: Final = "/koszyk_files"
CARD_FILENAME: Final = "koszyk-card.js"
PANEL_URL: Final = "koszyk"  # the page in the Home Assistant sidebar

# Events
EVENT_CHANGED: Final = "koszyk_changed"

# Times and limits
SAVE_DELAY_S: Final = 2.0
AI_BATCH_DELAY_S: Final = 2.0
AI_BATCH_MAX: Final = 30
AI_MAX_CALLS_PER_MIN: Final = 20
UNDO_TTL_S: Final = 600
UNDO_MAX: Final = 30
CLIENT_OP_CACHE: Final = 500
NAME_MAX_LEN: Final = 100
QTY_MAX: Final = 100000
PRODUCT_EDITORS_MAX: Final = 50
NOTE_MAX_LEN: Final = 200
STORE_MAX_LEN: Final = 60
IMPORT_TEXT_MAX_LEN: Final = 20000
IMPORT_MAX_ROWS: Final = 500
RECEIPT_MAX_BYTES: Final = 10 * 1024 * 1024
PRICE_HISTORY_MAX: Final = 20
RECEIPT_TRIP_MAX_DAYS: Final = 3  # the longest allowed gap between a receipt and a shopping trip
TRIPS_RETENTION_DAYS: Final = 365
RECEIPTS_META_RETENTION_DAYS: Final = 365
RECEIPT_MATCH_THRESHOLD: Final = 0.75
RENAME_ALIAS_SIMILARITY: Final = 0.8
RECEIPT_TOTAL_TOLERANCE: Final = 0.05

UNITS: Final = ("szt", "kg", "g", "dag", "l", "ml", "opak")
CATEGORY_FALLBACK: Final = "inne"

STATUS_TODO: Final = "todo"
STATUS_BOUGHT: Final = "bought"

CATEGORY_SOURCES: Final = ("user", "catalog", "keywords", "ai", "default")
PRICE_SOURCES: Final = ("manual", "history", "receipt")

# Category look in the card: classic = no colours, tinted = A, cards = B, accent = C
CATEGORY_STYLES: Final = ("classic", "tinted", "cards", "accent")

DEFAULT_SETTINGS: Final[dict[str, Any]] = {
    "sidebar_panel": True,
    "ai_enabled": True,
    "ai_task_entity": None,
    "ai_receipt_entity": None,
    "ai_timeout_s": 20,
    "ai_paste_mode": True,
    "recent_badge_days": 3,
    "sort_within_category": "alpha",
    "category_style": "tinted",
    "show_prices": True,
    "ask_price_on_buy": False,
    "auto_finish_hours": 0,
    "currency": "PLN",
    "receipt_retention_days": 30,
    "backup_keep": 14,
    "settings_admin_only": True,
    "product_editors": [],  # Home Assistant account ids; an administrator can always edit
}

# Setting types for validation (without voluptuous, so that the pure modules can be tested without Home Assistant)
SETTINGS_TYPES: Final[dict[str, tuple[type, ...]]] = {
    "sidebar_panel": (bool,),
    "ai_enabled": (bool,),
    "ai_task_entity": (str, type(None)),
    "ai_receipt_entity": (str, type(None)),
    "ai_timeout_s": (int,),
    "ai_paste_mode": (bool,),
    "recent_badge_days": (int,),
    "sort_within_category": (str,),
    "category_style": (str,),
    "show_prices": (bool,),
    "ask_price_on_buy": (bool,),
    "auto_finish_hours": (int,),
    "currency": (str,),
    "receipt_retention_days": (int,),
    "backup_keep": (int,),
    "settings_admin_only": (bool,),
    "product_editors": (list,),
}

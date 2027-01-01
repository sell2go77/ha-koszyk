"""Loads the pure modules of the integration as the `koszyk_pure` package without running __init__.py.

The business logic (parser, categorizer, storage, receipts, core, ai) does not depend on Home Assistant,
so these tests need only the standard library and pytest.
"""

from __future__ import annotations

import sys
import types
from pathlib import Path

PKG_DIR = Path(__file__).resolve().parents[1] / "custom_components" / "koszyk"

if "koszyk_pure" not in sys.modules:
    pkg = types.ModuleType("koszyk_pure")
    pkg.__path__ = [str(PKG_DIR)]  # type: ignore[attr-defined]
    sys.modules["koszyk_pure"] = pkg

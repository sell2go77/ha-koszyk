"""Persistent koszyk.json: atomic writes, backups, migrations, detection of external changes.

The class is synchronous and does not depend on Home Assistant; call it in the executor
(`hass.async_add_executor_job`). Debouncing is done in the layer above (coordinator).
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from .const import SCHEMA_VERSION
from .models import State, default_state, ensure_defaults

_LOGGER = logging.getLogger("custom_components.koszyk")

BACKUP_PREFIX = "koszyk-"


class StorageError(Exception):
    """File with an unsupported (newer) schema version."""


def migrate_v0_to_v1(data: dict[str, Any]) -> dict[str, Any]:
    """v0 (draft format without `schema_version`): items with `done`/`category` -> v1."""
    items = []
    for raw in data.get("items", []):
        item = {k: v for k, v in raw.items() if k not in ("done", "category")}
        item["status"] = "bought" if raw.get("done") else raw.get("status", "todo")
        if "category" in raw and "category_id" not in raw:
            item["category_id"] = raw["category"]
        items.append(item)
    data["items"] = items
    data["schema_version"] = 1
    return data


MIGRATIONS: dict[int, Callable[[dict[str, Any]], dict[str, Any]]] = {0: migrate_v0_to_v1}


@dataclass
class LoadResult:
    state: State
    recovered_from: Path | None = None  # backup used instead of the damaged file
    corrupt_file: Path | None = None  # kept copy of the damaged file
    migrated_from: int | None = None
    created: bool = False


class JsonStore:
    """State file + backup directory."""

    def __init__(self, path: Path, backup_dir: Path, backup_keep: int = 14) -> None:
        self.path = Path(path)
        self.backup_dir = Path(backup_dir)
        self.backup_keep = backup_keep
        self._mtime_ns: int | None = None

    # ------------------------------------------------------------ reading

    def _read(self, path: Path) -> dict[str, Any]:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict):
            raise ValueError("The top-level JSON element must be an object")
        return data

    def _current_mtime(self) -> int | None:
        try:
            return self.path.stat().st_mtime_ns
        except FileNotFoundError:
            return None

    def backups(self) -> list[Path]:
        """Backups, newest first."""
        if not self.backup_dir.is_dir():
            return []
        return sorted(self.backup_dir.glob(f"{BACKUP_PREFIX}*.json"), reverse=True)

    def load(self, now: datetime) -> LoadResult:
        """Loads the state. Damaged JSON: does not overwrite it (.corrupt copy), takes the newest valid backup."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self._mtime_ns = None
            return LoadResult(state=default_state(), created=True)

        result = LoadResult(state={})
        try:
            data = self._read(self.path)
        except (ValueError, UnicodeDecodeError) as err:
            corrupt = self.path.with_name(f"{self.path.name}.corrupt-{now:%Y%m%d-%H%M%S}")
            shutil.copy2(self.path, corrupt)
            result.corrupt_file = corrupt
            _LOGGER.error("Damaged file %s (%s); copy: %s", self.path, err, corrupt)
            data = None
            for backup in self.backups():
                try:
                    data = self._read(backup)
                except (ValueError, UnicodeDecodeError):
                    continue
                result.recovered_from = backup
                break
            if data is None:
                data = default_state()

        version = int(data.get("schema_version", 0) or 0)
        if version > SCHEMA_VERSION:
            raise StorageError(
                f"The file {self.path} has schema_version={version}, but the integration supports {SCHEMA_VERSION}"
            )
        if version < SCHEMA_VERSION:
            if result.recovered_from is None and result.corrupt_file is None:
                self._backup_copy(now, suffix="-pre-migration")
            result.migrated_from = version
            while version < SCHEMA_VERSION:
                data = MIGRATIONS[version](data)
                version = int(data["schema_version"])
        result.state = ensure_defaults(data)
        self._mtime_ns = self._current_mtime()
        return result

    def external_change(self) -> bool:
        """Was the file changed outside the integration since the last read/write."""
        current = self._current_mtime()
        return current is not None and current != self._mtime_ns

    # ------------------------------------------------------------ writing

    def _backup_copy(self, now: datetime, suffix: str = "") -> Path | None:
        if not self.path.exists():
            return None
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        target = self.backup_dir / f"{BACKUP_PREFIX}{now:%Y%m%d-%H%M%S}{suffix}.json"
        shutil.copy2(self.path, target)
        return target

    def _daily_backup(self, now: datetime) -> None:
        """At most one backup a day (at the first save of the day) + rotation."""
        today = f"{BACKUP_PREFIX}{now:%Y%m%d}"
        if any(b.name.startswith(today) for b in self.backups()):
            return
        self._backup_copy(now)
        for old in self.backups()[self.backup_keep:]:
            try:
                old.unlink()
            except OSError as err:
                _LOGGER.warning("Could not remove the old backup %s: %s", old, err)

    def save(self, state: State, now: datetime) -> None:
        """Write to a temporary file -> fsync -> os.replace."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._daily_backup(now)
        state["updated_at"] = now.isoformat(timespec="seconds")
        payload = json.dumps(state, ensure_ascii=False, indent=2)
        fd, tmp_name = tempfile.mkstemp(prefix=".koszyk-", suffix=".tmp", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_name, self.path)
        except BaseException:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
        self._mtime_ns = self._current_mtime()

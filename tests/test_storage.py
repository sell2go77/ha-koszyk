"""Storage tests."""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone

import pytest

from koszyk_pure import storage
from koszyk_pure.models import default_state
from koszyk_pure.storage import JsonStore, StorageError

NOW = datetime(2026, 12, 13, 10, 0, tzinfo=timezone.utc)


@pytest.fixture()
def store(tmp_path):
    return JsonStore(tmp_path / "koszyk.json", tmp_path / "backup", backup_keep=3)


def test_fresh_load_and_save_roundtrip(store):
    res = store.load(NOW)
    assert res.created
    res.state["stores"].append("Biedronka")
    store.save(res.state, NOW)
    text = store.path.read_text(encoding="utf-8")
    assert "Mięso i wędliny" in text  # ensure_ascii=False
    assert '\n  "schema_version": 1' in text  # 2-space indent
    assert store.load(NOW).state["stores"] == ["Biedronka"]


def test_interrupted_write_keeps_original(store, monkeypatch):
    state = default_state()
    state["stores"] = ["A"]
    store.save(state, NOW)
    original = store.path.read_text(encoding="utf-8")

    def boom(*_args, **_kwargs):
        raise OSError("dysk pełny")

    monkeypatch.setattr(storage.os, "replace", boom)
    state["stores"] = ["B"]
    with pytest.raises(OSError):
        store.save(state, NOW)
    assert store.path.read_text(encoding="utf-8") == original
    assert not list(store.path.parent.glob(".koszyk-*.tmp"))  # no leftover temporary file


def test_corrupt_file_uses_latest_backup(store):
    state = default_state()
    state["stores"] = ["z backupu"]
    store.save(state, NOW)
    store._backup_copy(NOW + timedelta(seconds=1))  # backup with correct content
    store.path.write_text("{ uszkodzony", encoding="utf-8")
    res = store.load(NOW + timedelta(minutes=1))
    assert res.recovered_from is not None
    assert res.state["stores"] == ["z backupu"]
    assert res.corrupt_file is not None and res.corrupt_file.read_text(encoding="utf-8") == "{ uszkodzony"
    assert store.path.read_text(encoding="utf-8") == "{ uszkodzony"  # not overwritten on reading


def test_corrupt_without_backup_starts_empty(store):
    store.path.parent.mkdir(parents=True, exist_ok=True)
    store.path.write_text("[]", encoding="utf-8")
    res = store.load(NOW)
    assert res.corrupt_file is not None and res.state["items"] == []


def test_external_change_detected(store):
    store.save(default_state(), NOW)
    assert not store.external_change()
    data = json.loads(store.path.read_text(encoding="utf-8"))
    data["stores"] = ["ręcznie"]
    store.path.write_text(json.dumps(data), encoding="utf-8")
    st = store.path.stat()
    os.utime(store.path, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000))
    assert store.external_change()
    assert store.load(NOW).state["stores"] == ["ręcznie"]
    assert not store.external_change()


def test_migration_v0_to_v1(store):
    store.path.parent.mkdir(parents=True, exist_ok=True)
    v0 = {"items": [{"id": "i_1", "name": "mleko", "done": True, "category": "nabial"}]}
    store.path.write_text(json.dumps(v0), encoding="utf-8")
    res = store.load(NOW)
    assert res.migrated_from == 0
    item = res.state["items"][0]
    assert (item["status"], item["category_id"], res.state["schema_version"]) == ("bought", "nabial", 1)
    assert any("pre-migration" in b.name for b in store.backups())


def test_newer_schema_refused(store):
    store.path.parent.mkdir(parents=True, exist_ok=True)
    store.path.write_text(json.dumps({"schema_version": 99}), encoding="utf-8")
    with pytest.raises(StorageError):
        store.load(NOW)


def test_backup_once_per_day_and_rotation(store):
    state = default_state()
    store.save(state, NOW)  # first save: no file -> no backup
    store.save(state, NOW + timedelta(hours=1))  # first save of an existing file that day -> backup
    store.save(state, NOW + timedelta(hours=2))  # same day -> no backup
    assert len(store.backups()) == 1
    for day in range(1, 6):
        store.save(state, NOW + timedelta(days=day))
    assert len(store.backups()) == 3  # backup_keep
    assert store.backups()[0].name.startswith("koszyk-20261218")


def test_ensure_defaults_repairs_manual_edit(store):
    store.path.parent.mkdir(parents=True, exist_ok=True)
    store.path.write_text(json.dumps({
        "schema_version": 1,
        "items": [{"id": "i_x", "name": "coś", "category_id": "nie_ma"}],
        "settings": {"backup_keep": "dużo", "show_prices": False},
    }), encoding="utf-8")
    state = store.load(NOW).state
    assert state["items"][0]["category_id"] == "inne"
    assert state["settings"]["backup_keep"] == 14 and state["settings"]["show_prices"] is False
    assert any(c["id"] == "inne" for c in state["categories"])


@pytest.mark.parametrize(("raw", "expected"), [
    ({}, "tinted"),  # an old file without the key gets the default variant
    ({"category_style": "accent"}, "accent"),
    ({"category_style": "cards"}, "cards"),
    ({"category_style": "classic"}, "classic"),
    ({"category_style": "tecza"}, "tinted"),
    ({"category_style": 3}, "tinted"),
])
def test_category_style_setting(raw, expected):
    from koszyk_pure.models import clean_settings
    assert clean_settings(raw)["category_style"] == expected

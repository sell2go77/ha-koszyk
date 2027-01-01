"""Home Assistant layer over the pure logic: state in memory, debounced saving, change push, AI, receipts."""

from __future__ import annotations

import asyncio
import copy
import logging
import secrets
from collections import OrderedDict
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.event import async_call_later, async_track_time_interval
from homeassistant.util import dt as dt_util

from . import ai as ai_mod
from . import catalog, core, messages, stock
from .categories_default import DEFAULT_KEYWORDS, category_translations
from .categorizer import Categorizer
from .const import (
    AI_BATCH_DELAY_S,
    AI_BATCH_MAX,
    BACKUP_SUBDIR,
    CLIENT_OP_CACHE,
    DOMAIN,
    EVENT_CHANGED,
    IMPORT_MAX_ROWS,
    RECEIPTS_SUBPATH,
    SAVE_DELAY_S,
    STATE_FILENAME,
    STATUS_BOUGHT,
    STATUS_TODO,
    STORAGE_SUBDIR,
    UNDO_MAX,
    UNDO_TTL_S,
    VERSION,
)
from .core import KoszykError
from .keywords_en import KEYWORDS_EN
from .models import State, clean_settings, new_id
from .names import translations
from .normalize import norm_name
from .parser import ParsedItem, has_separators, parse_item, parse_text
from .receipts import apply_discounts, check_total, commit_receipt, match_lines, owned_paths
from .storage import JsonStore

_LOGGER = logging.getLogger("custom_components.koszyk")

Mutation = Callable[[State, core.UndoRecorder], Any]


class KoszykCoordinator:
    """One instance = one list."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        base = Path(hass.config.path(STORAGE_SUBDIR))
        self.store = JsonStore(base / STATE_FILENAME, base / BACKUP_SUBDIR)
        self.state: State = {}
        self.categorizer: Categorizer = Categorizer([])
        self.gate = ai_mod.AiGate()
        self._lock = asyncio.Lock()
        self._listeners: list[Callable[[], None]] = []
        self._pending_ops: list[Mutation] = []
        self._save_unsub: CALLBACK_TYPE | None = None
        self._undo: OrderedDict[str, tuple[float, core.UndoRecorder]] = OrderedDict()
        self._client_ops: OrderedDict[str, Any] = OrderedDict()
        self._ai_queue: dict[str, None] = {}
        self._ai_unsub: CALLBACK_TYPE | None = None
        self._unsubs: list[CALLBACK_TYPE] = []
        self._tasks: set[asyncio.Task] = set()

    # ------------------------------------------------------------ life cycle

    @property
    def receipts_dir(self) -> Path:
        media = self.hass.config.media_dirs.get("local") or self.hass.config.path("media")
        return Path(media) / RECEIPTS_SUBPATH

    async def async_load(self) -> None:
        res = await self.hass.async_add_executor_job(self.store.load, dt_util.now())
        self.state = res.state
        if res.created and self.hass.config.currency:
            self.state["settings"]["currency"] = self.hass.config.currency
        self._apply_settings()
        if res.corrupt_file is not None:
            source = res.recovered_from.name if res.recovered_from else messages.text("corrupt_empty", self.lang)
            persistent_notification.async_create(
                self.hass,
                messages.text("corrupt_body", self.lang, path=self.store.path, copy=res.corrupt_file.name, source=source),
                title=messages.text("corrupt_title", self.lang),
                notification_id=f"{DOMAIN}_corrupt",
            )
        if res.created or res.migrated_from is not None or res.corrupt_file is not None:
            await self._async_save_now()
        self._unsubs.append(async_track_time_interval(self.hass, self._async_periodic, timedelta(minutes=10)))

    async def async_unload(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        if self._ai_unsub:
            self._ai_unsub()
        for task in list(self._tasks):
            task.cancel()
        await self.async_flush()

    async def async_flush(self) -> None:
        """Immediate save (Home Assistant stop, unload)."""
        if self._save_unsub:
            self._save_unsub()
            self._save_unsub = None
        if self._pending_ops:
            await self._async_save_now()

    def _apply_settings(self) -> None:
        self.store.backup_keep = int(self.state["settings"]["backup_keep"])
        self.categorizer = Categorizer(self.state["categories"])

    # ------------------------------------------------------------ listeners

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> CALLBACK_TYPE:
        self._listeners.append(listener)

        @callback
        def remove() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return remove

    @callback
    def _notify(self, action: str | None = None, item_ids: list[str] | None = None) -> None:
        for listener in list(self._listeners):
            listener()
        if action:
            self.hass.bus.async_fire(EVENT_CHANGED, {"action": action, "item_ids": item_ids or []})

    # ------------------------------------------------------------ changes and saving

    async def _async_reload_if_external(self) -> None:
        """File changed from outside -> reload it and replay the unsaved operations."""
        if not await self.hass.async_add_executor_job(self.store.external_change):
            return
        _LOGGER.warning("The file %s was changed outside the integration, reloading", self.store.path)
        res = await self.hass.async_add_executor_job(self.store.load, dt_util.now())
        self.state = res.state
        for op in self._pending_ops:
            try:
                op(self.state, core.UndoRecorder())
            except Exception:  # noqa: BLE001 - an operation may not fit the new state
                _LOGGER.warning("Could not replay an operation after reloading the file", exc_info=True)
        self._apply_settings()

    async def async_mutate(
        self, op: Mutation, *, action: str | None = None, undoable: bool = False
    ) -> tuple[Any, str | None]:
        """Runs an operation on the state. Returns (result, undo token)."""
        async with self._lock:
            await self._async_reload_if_external()
            rec = core.UndoRecorder()
            result = op(self.state, rec)
            self._pending_ops.append(op)
            rec.seal(self.state)
            token = self._remember_undo(rec) if undoable and not rec.empty else None
            self._schedule_save()
        ids = list(rec.items) if action else None
        self._notify(action, ids)
        return result, token

    def _schedule_save(self) -> None:
        if self._save_unsub:
            self._save_unsub()
        self._save_unsub = async_call_later(self.hass, SAVE_DELAY_S, self._async_save_cb)

    async def _async_save_cb(self, _now: Any) -> None:
        self._save_unsub = None
        await self._async_save_now()

    async def _async_save_now(self) -> None:
        async with self._lock:
            await self._async_reload_if_external()
            snapshot = copy.deepcopy(self.state)
            await self.hass.async_add_executor_job(self.store.save, snapshot, dt_util.now())
            self.state["updated_at"] = snapshot["updated_at"]
            self._pending_ops.clear()

    async def async_reload(self) -> None:
        """The koszyk.reload service: forced reload of the file."""
        await self.async_flush()
        async with self._lock:
            res = await self.hass.async_add_executor_job(self.store.load, dt_util.now())
            self.state = res.state
            self._apply_settings()
        self._notify("reloaded")

    # ------------------------------------------------------------ undo and idempotency

    def _remember_undo(self, rec: core.UndoRecorder) -> str:
        now = dt_util.utcnow().timestamp()
        for key in [k for k, (ts, _) in self._undo.items() if now - ts > UNDO_TTL_S]:
            del self._undo[key]
        token = secrets.token_hex(6)
        self._undo[token] = (now, rec)
        while len(self._undo) > UNDO_MAX:
            self._undo.popitem(last=False)
        return token

    async def async_undo(self, token: str) -> list[str]:
        entry = self._undo.pop(token, None)
        if entry is None:
            raise KoszykError("undo_expired")
        rec = entry[1]
        result, _ = await self.async_mutate(lambda s, _r: core.apply_undo(s, rec), action="undone")
        return result

    async def async_once(self, client_op_id: str | None, factory: Callable[[], Any]) -> Any:
        """A repeated `client_op_id` returns the previous result without running again."""
        if not client_op_id:
            return await factory()
        if client_op_id in self._client_ops:
            return await asyncio.shield(self._client_ops[client_op_id])
        # Stored before running: two cards sending the same queue at once also get one result.
        future = asyncio.get_running_loop().create_future()
        self._client_ops[client_op_id] = future
        try:
            result = await factory()
        except BaseException as err:
            self._client_ops.pop(client_op_id, None)
            if isinstance(err, Exception):
                future.set_exception(err)
                future.exception()  # retrieved: no warning when nobody was waiting
            else:
                future.cancel()
            raise
        future.set_result(result)
        while len(self._client_ops) > CLIENT_OP_CACHE:
            self._client_ops.popitem(last=False)
        return result

    # ------------------------------------------------------------ AI: availability

    @property
    def settings(self) -> dict[str, Any]:
        return self.state["settings"]

    @property
    def lang(self) -> str:
        """Home Assistant language: for services, notifications and background AI. The card language is chosen on the device."""
        return messages.language(self.hass.config.language)

    def ai_status(self) -> dict[str, bool]:
        enabled = bool(self.settings["ai_enabled"]) and ai_mod.ai_available(self.hass)
        receipt = enabled and ai_mod.pick_entity(
            self.hass, self.settings.get("ai_receipt_entity") or self.settings.get("ai_task_entity"), attachments=True
        ) is not None
        return {"available": enabled, "paste": enabled and bool(self.settings["ai_paste_mode"]), "receipt": receipt}

    def _categories_text(self, lang: str) -> str:
        if lang == "pl":
            examples = {cid: spec["base"] for cid, spec in DEFAULT_KEYWORDS.items()}
        else:
            examples = {cid: [w.removeprefix("=") for w in spec["base"]] for cid, spec in KEYWORDS_EN.items()}
        return ai_mod.categories_block(self.state["categories"], examples, lang)

    def _valid_categories(self) -> set[str]:
        return core.category_ids(self.state)

    # ------------------------------------------------------------ adding

    async def async_add_text(
        self, text: str, *, added_by: str | None, force: bool = False, from_catalog: bool = False
    ) -> dict[str, Any]:
        """Text from the quick add field (commas/semicolons = several items)."""
        # A chosen product is taken as a whole: "woda 1,5 l" is a name, not 1.5 l of "woda".
        known = core.find_product(self.state["products"], text) if from_catalog else None
        if known:
            parsed = [ParsedItem(name=known["name"])]
        else:
            parsed = parse_text(text) if has_separators(text) else [p for p in [parse_item(text)] if p]
        if not parsed:
            raise KoszykError("name_required")
        return await self._async_add_parsed(parsed, added_by=added_by, force=force, from_catalog=from_catalog)

    async def _async_add_parsed(
        self,
        parsed: list[Any],
        *,
        added_by: str | None,
        force: bool = False,
        from_catalog: bool = False,
        categories: list[tuple[str, str] | None] | None = None,
    ) -> dict[str, Any]:
        _check_row_limit(parsed)
        ai_on = self.ai_status()["available"]
        now = dt_util.now()

        def op(state: State, rec: core.UndoRecorder) -> core.AddResult:
            return core.add_items(
                state, parsed, self.categorizer, added_by=added_by, now=now, force=force,
                categories=categories, from_catalog=from_catalog, ai_enabled=ai_on, rec=rec,
            )

        result, token = await self.async_mutate(op, action="added", undoable=True)
        for item_id in result.ai_pending_ids:
            item = core.get_item(self.state, item_id)
            if item:
                self._queue_ai(item["name"])
        return {
            "outcomes": [{"status": o.status, "item_id": o.item["id"], "name": o.item["name"]} for o in result.outcomes],
            "undo": token,
        }

    # ------------------------------------------------------------ AI: categorisation in batches

    def _queue_ai(self, name: str) -> None:
        self._ai_queue[name] = None
        if self._ai_unsub is None:
            self._ai_unsub = async_call_later(self.hass, AI_BATCH_DELAY_S, self._async_ai_batch_cb)

    async def _async_ai_batch_cb(self, _now: Any) -> None:
        self._ai_unsub = None
        names = list(self._ai_queue)[:AI_BATCH_MAX]
        for name in names:
            self._ai_queue.pop(name, None)
        if not names:
            return
        try:
            data = await ai_mod.async_generate(
                self.hass, self.gate, kind="categorize",
                instructions=ai_mod.categorize_instructions(self._categories_text(self.lang), names, self.lang),
                entity_id=self.settings.get("ai_task_entity"), timeout_s=int(self.settings["ai_timeout_s"]),
            )
            results = ai_mod.validate_categorize(data, self._valid_categories())
            await self.async_mutate(lambda s, _r: core.apply_ai_categories(s, results), action="categorized")
            missing = [n for n in names if norm_name(n) not in {norm_name(k) for k in results}]
        except ai_mod.AiError as err:
            _LOGGER.debug("AI categorisation failed: %s", err)
            missing = names
        if missing:
            await self.async_mutate(lambda s, _r: core.clear_ai_pending(s, missing), action="categorized")
        if self._ai_queue and self._ai_unsub is None:
            self._ai_unsub = async_call_later(self.hass, AI_BATCH_DELAY_S, self._async_ai_batch_cb)

    # ------------------------------------------------------------ text import

    async def async_preview(
        self, text: str, use_ai: bool | None, product_ids: list[str] | None = None, lang: str | None = None
    ) -> dict[str, Any]:
        """Preview: AI (when enabled) with a fallback to the local parser."""
        ai = self.ai_status()
        lang = lang or self.lang
        want_ai = ai["paste"] if use_ai is None else (use_ai and ai["available"])
        mode, error = "local", None
        parsed: list[Any] = []
        ai_categories: dict[str, str] = {}
        if want_ai and text.strip():
            try:
                data = await ai_mod.async_generate(
                    self.hass, self.gate, kind="paste",
                    instructions=ai_mod.paste_instructions(self._categories_text(lang), text, lang),
                    entity_id=self.settings.get("ai_task_entity"), timeout_s=int(self.settings["ai_timeout_s"]),
                )
                for row in ai_mod.validate_paste(data, self._valid_categories()):
                    parsed.append(ParsedItem(
                        name=row["name"], qty=row["qty"], unit=row["unit"], note=row["note"], source_text=row["source_text"]
                    ))
                    ai_categories[norm_name(row["name"])] = row["category_id"]
                mode = "ai"
            except ai_mod.AiError as err:
                _LOGGER.debug("AI import failed: %s", err)
                error = "ai_unavailable"
                parsed = []
        if mode == "local":
            parsed = parse_text(text)
        for product_id in product_ids or []:  # chosen from the list: the name is not split into parts
            if product := core.get_product(self.state, product_id):
                parsed.append(ParsedItem(name=product["name"]))
        _check_row_limit(parsed)
        rows = core.preview_rows(self.state, parsed, self.categorizer, now=dt_util.now(), ai_categories=ai_categories)
        return {"mode": mode, "error": error, "rows": rows}

    async def async_import_commit(self, rows: list[dict[str, Any]], *, added_by: str | None) -> dict[str, Any]:
        """Adds the confirmed items as one batch (one "Undo")."""
        parsed: list[Any] = []
        categories: list[tuple[str, str] | None] = []
        for row in rows:
            parsed.append(ParsedItem(name=row["name"], qty=row.get("qty"), unit=row.get("unit"), note=row.get("note")))
            source = "user" if row.get("category_changed") else (row.get("category_source") or "keywords")
            categories.append((row["category_id"], source) if row.get("category_id") else None)
        return await self._async_add_parsed(parsed, added_by=added_by, force=True, categories=categories)

    async def async_import_text_service(self, text: str, *, use_ai: bool | None, added_by: str | None) -> dict[str, Any]:
        """Import without a preview (automations)."""
        preview = await self.async_preview(text, use_ai)
        rows = [r for r in preview["rows"] if r["include"]]
        if not rows:
            return {"outcomes": [], "undo": None, "mode": preview["mode"]}
        result = await self.async_import_commit(rows, added_by=added_by)
        result["mode"] = preview["mode"]
        return result

    # ------------------------------------------------------------ other operations

    def _set_status(
        self, state: State, rec: core.UndoRecorder, item_id: str, bought: bool, by: str | None, now: datetime
    ) -> dict[str, Any] | None:
        item = core.set_status(state, item_id, bought, by=by, now=now, rec=rec)
        if not bought:
            stock.after_unbuy(state, item_id, self.categorizer, now=now, rec=rec)
        return item

    async def async_toggle(self, item_id: str, *, by: str | None) -> dict[str, Any]:
        item = core.get_item(self.state, item_id)
        if item is None:
            raise KoszykError("item_gone")
        action = "unbought" if item["status"] == STATUS_BOUGHT else "bought"
        now = dt_util.now()
        result, token = await self.async_mutate(
            lambda s, r: self._set_status(s, r, item_id, action == "bought", by, now), action=action, undoable=True
        )
        return {"status": result["status"] if result else None, "undo": token}

    async def async_set_status(self, item_id: str, bought: bool, *, by: str | None) -> dict[str, Any]:
        """Explicit state (not a toggle): a repeat from the offline queue does not revert another person's change."""
        item = core.get_item(self.state, item_id)
        if item is None:
            raise KoszykError("item_gone")
        target = STATUS_BOUGHT if bought else STATUS_TODO
        if item["status"] == target:
            return {"status": target, "undo": None}
        now = dt_util.now()
        _, token = await self.async_mutate(
            lambda s, r: self._set_status(s, r, item_id, bought, by, now),
            action="bought" if bought else "unbought", undoable=True,
        )
        return {"status": target, "undo": token}

    async def async_set_bought(self, item_id: str, bought: bool, *, by: str | None) -> None:
        now = dt_util.now()
        await self.async_mutate(
            lambda s, r: self._set_status(s, r, item_id, bought, by, now),
            action="bought" if bought else "unbought",
        )

    async def async_update(
        self, item_id: str, changes: dict[str, Any], *, can_edit_products: bool = False
    ) -> dict[str, Any]:
        if core.get_item(self.state, item_id) is None:
            raise KoszykError("item_gone")
        now = dt_util.now()
        category_changed = "category_id" in changes
        _, token = await self.async_mutate(
            lambda s, r: core.update_item(s, item_id, changes, now=now, rec=r, can_edit_products=can_edit_products),
            action="updated", undoable=True,
        )
        if category_changed:
            self.categorizer = Categorizer(self.state["categories"])
        return {"undo": token}

    async def async_delete(self, item_id: str) -> dict[str, Any]:
        _, token = await self.async_mutate(lambda s, r: core.delete_item(s, item_id, r), action="removed", undoable=True)
        return {"undo": token}

    async def async_finish(self, store: str | None) -> dict[str, Any]:
        now = dt_util.now()

        def op(state: State, rec: core.UndoRecorder) -> tuple[dict[str, Any] | None, list[str]]:
            trip = core.finish_shopping(state, store=store, now=now, rec=rec)
            return trip, stock.receive_trip(state, trip, self.categorizer, now=now, rec=rec) if trip else []

        (trip, skipped), token = await self.async_mutate(op, action="finished", undoable=True)
        if trip is None:
            raise KoszykError("nothing_bought")
        return {"trip_id": trip["id"], "undo": token, "stock_skipped": skipped}

    # ------------------------------------------------------------ home stock and product list

    async def _async_product_op(self, op: Mutation, action: str) -> dict[str, Any]:
        product, token = await self.async_mutate(op, action=action, undoable=True)
        return {"product_id": product["id"], "undo": token}

    async def async_stock_set(
        self, *, product_id: str | None, name: str | None,
        qty: float | None = None, unit: str | None = None, minimum: float | None = None
    ) -> dict[str, Any]:
        now = dt_util.now()
        return await self._async_product_op(lambda s, r: stock.set_stock(
            s, self.categorizer, product_id=product_id, name=name, qty=qty, unit=unit, minimum=minimum, now=now, rec=r
        ), "stock")

    async def async_stock_adjust(self, *, product_id: str | None, name: str | None, delta: float) -> dict[str, Any]:
        now = dt_util.now()
        return await self._async_product_op(lambda s, r: stock.adjust_stock(
            s, self.categorizer, product_id=product_id, name=name, delta=delta, now=now, rec=r
        ), "stock")

    async def async_stock_remove(self, *, product_id: str | None, name: str | None) -> dict[str, Any]:
        now = dt_util.now()
        return await self._async_product_op(lambda s, r: stock.remove_stock(
            s, self.categorizer, product_id=product_id, name=name, now=now, rec=r
        ), "stock")

    async def async_product_add(self, fields: dict[str, Any]) -> dict[str, Any]:
        now = dt_util.now()
        return await self._async_product_op(
            lambda s, r: catalog.add_product(s, self.categorizer, fields, now=now, rec=r), "product")

    async def async_product_update(self, product_id: str, changes: dict[str, Any]) -> dict[str, Any]:
        now = dt_util.now()
        return await self._async_product_op(
            lambda s, r: catalog.update_product(s, product_id, changes, now=now, rec=r), "product")

    async def async_product_delete(self, product_id: str) -> dict[str, Any]:
        return await self._async_product_op(lambda s, r: catalog.delete_product(s, product_id, r), "product")

    async def async_recategorize(self, include_ai: bool = True) -> int:
        changed, _ = await self.async_mutate(
            lambda s, _r: core.recategorize(s, self.categorizer, include_ai=include_ai), action="recategorized"
        )
        return int(changed)

    async def async_update_categories(self, categories: list[dict[str, Any]]) -> None:
        """Name, icon, order, hiding, custom categories, keywords_user."""
        current = {c["id"]: c for c in self.state["categories"]}
        new_list = []
        for raw in categories:
            cid = raw.get("id") or new_id("c")
            base = dict(current.get(cid, {"id": cid, "builtin": False}))
            base["name"] = " ".join(str(raw.get("name") or base.get("name") or cid).split())[:40]
            base["icon"] = str(raw.get("icon") or base.get("icon") or "mdi:tag-outline")[:60]
            base["order"] = int(raw.get("order", base.get("order", 500)))
            base["hidden"] = bool(raw.get("hidden", False)) and cid != "inne"
            base["keywords_user"] = [
                " ".join(k.split())[:40] for k in (raw.get("keywords_user") or []) if isinstance(k, str) and k.strip()
            ][:100]
            new_list.append(base)
        kept = {c["id"] for c in new_list}
        for cid, cat in current.items():  # built-in categories and "inne" cannot be removed, only hidden
            if cid not in kept and (cat.get("builtin") or cid == "inne"):
                new_list.append(cat)
        removed = set(current) - {c["id"] for c in new_list}

        def op(state: State, _rec: core.UndoRecorder) -> None:
            state["categories"] = sorted(new_list, key=lambda c: c["order"])
            for obj in state["items"] + state["products"]:
                if obj.get("category_id") in removed:
                    obj["category_id"], obj["category_source"] = "inne", "default"

        await self.async_mutate(op, action="categories")
        self.categorizer = Categorizer(self.state["categories"])

    async def async_update_settings(self, changes: dict[str, Any]) -> dict[str, Any]:
        merged = {**self.settings, **changes}

        def op(state: State, _rec: core.UndoRecorder) -> None:
            state["settings"] = clean_settings(merged)

        await self.async_mutate(op, action="settings")
        self._apply_settings()
        return self.settings

    # ------------------------------------------------------------ automatic tasks (finishing shopping, receipt retention)

    async def _async_periodic(self, _now: Any) -> None:
        hours = int(self.settings.get("auto_finish_hours") or 0)
        if hours > 0:
            bought = [i for i in self.state["items"] if i["status"] == STATUS_BOUGHT]
            stamps = [core.parse_dt(i.get("bought_at") or i.get("added_at")) for i in self.state["items"]]
            last = max((s for s in stamps if s), default=None)
            if bought and last and dt_util.now() - last >= timedelta(hours=hours):
                _LOGGER.info("Shopping finished automatically after %s h without activity", hours)
                await self.async_finish(None)
        await self._async_cleanup_receipt_files()

    async def _async_cleanup_receipt_files(self) -> None:
        days = int(self.settings.get("receipt_retention_days") or 0)
        limit = (dt_util.now() - timedelta(days=days)).date().isoformat()
        to_delete = [
            r for r in self.state["receipts"]
            if r.get("file")
            and r.get("status") in ("confirmed", "failed")
            and (days == 0 or (r.get("date") or "9999") < limit)
        ]
        if not to_delete:
            return
        # Remove only files that are directly in the receipts directory (after resolving ".." and links);
        # the "file" field could have been changed by hand in koszyk.json.
        await self.hass.async_add_executor_job(_unlink_owned, self.receipts_dir, [str(r["file"]) for r in to_delete])
        ids = {r["id"] for r in to_delete}

        def op(state: State, _rec: core.UndoRecorder) -> None:
            for r in state["receipts"]:
                if r["id"] in ids:
                    r["file"] = None

        await self.async_mutate(op)

    # ------------------------------------------------------------ receipts

    async def async_receipt_uploaded(self, content: bytes, ext: str, mime: str) -> str:
        """Saves the file under a name given by the server and starts processing."""
        now = dt_util.now()
        receipt_id = _new_receipt_id(now)
        path = self.receipts_dir / f"{receipt_id}.{ext}"
        await self.hass.async_add_executor_job(_write_file, path, content)
        media_id = f"media-source://media_source/local/{RECEIPTS_SUBPATH}/{path.name}"
        await self._async_start_receipt(receipt_id, str(path), media_id, mime, now.date().isoformat())
        return receipt_id

    async def async_receipt_from_media(self, media_content_id: str) -> str:
        """The koszyk.import_receipt service: a file already available in Home Assistant media."""
        now = dt_util.now()
        receipt_id = _new_receipt_id(now)
        mime = "application/pdf" if media_content_id.lower().endswith(".pdf") else "image/jpeg"
        # file=None: the file does not belong to the integration, so the cleanup never removes it
        await self._async_start_receipt(receipt_id, None, media_content_id, mime, now.date().isoformat())
        return receipt_id

    async def _async_start_receipt(self, receipt_id: str, file: str | None, media_id: str, mime: str, date: str) -> None:
        record = {"id": receipt_id, "file": file, "status": "processing", "store": None, "date": date, "total": None, "lines": []}
        await self.async_mutate(lambda s, _r: s["receipts"].append(record), action="receipt_processing")
        task = self.hass.async_create_background_task(
            self._async_process_receipt(receipt_id, media_id, mime), f"{DOMAIN}_receipt_{receipt_id}"
        )
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _async_process_receipt(self, receipt_id: str, media_id: str, mime: str) -> None:
        entity = ai_mod.pick_entity(
            self.hass, self.settings.get("ai_receipt_entity") or self.settings.get("ai_task_entity"), attachments=True
        )
        try:
            if entity is None:
                raise ai_mod.AiError("Brak encji AI Task z obsługą załączników")
            data = await ai_mod.async_generate(
                self.hass, self.gate, kind="receipt", instructions=ai_mod.receipt_instructions(self.lang), entity_id=entity,
                timeout_s=max(60, int(self.settings["ai_timeout_s"]) * 3),
                attachments=[{"media_content_id": media_id, "media_content_type": mime}],
            )
            parsed = ai_mod.validate_receipt(data)
            parsed["lines"] = apply_discounts(parsed["lines"])
            unresolved = match_lines(self.state, parsed["lines"])
            if unresolved:
                await self._async_ai_match(parsed["lines"], unresolved)
            status = "review"
        except ai_mod.AiError as err:
            _LOGGER.debug("Receipt %s: %s", receipt_id, err)
            parsed, status = None, "failed"

        def op(state: State, _rec: core.UndoRecorder) -> None:
            for r in state["receipts"]:
                if r["id"] == receipt_id:
                    if parsed:
                        r.update(store=parsed["store"], total=parsed["total"], lines=parsed["lines"])
                        r["date"] = parsed["date"] or r["date"]
                    r["status"] = status

        await self.async_mutate(op, action="receipt_" + status)

    async def _async_ai_match(self, lines: list[dict[str, Any]], unresolved: list[int]) -> None:
        bought_ids = {i.get("product_id") for i in self.state["items"] if i["status"] == STATUS_BOUGHT}
        ranked = sorted(
            self.state["products"],
            key=lambda p: (p["id"] not in bought_ids, -(p.get("stats", {}).get("times_bought") or 0)),
        )[:80]
        raw_names = [lines[i]["raw_name"] for i in unresolved]
        try:
            data = await ai_mod.async_generate(
                self.hass, self.gate, kind="receipt_match",
                instructions=ai_mod.match_instructions(raw_names, [(p["id"], p["name"]) for p in ranked], self.lang),
                entity_id=self.settings.get("ai_task_entity"), timeout_s=int(self.settings["ai_timeout_s"]),
            )
            matches = ai_mod.validate_matches(data, {p["id"] for p in self.state["products"]})
        except ai_mod.AiError as err:
            _LOGGER.debug("AI receipt matching failed: %s", err)
            return
        for idx in unresolved:
            pid, conf = matches.get(lines[idx]["raw_name"], (None, 0.0))
            if pid:
                lines[idx].update(product_id=pid, match_confidence=round(conf, 3))

    async def async_receipt_commit(self, receipt_id: str, decisions: list[dict[str, Any]]) -> dict[str, Any]:
        receipt = next((r for r in self.state["receipts"] if r["id"] == receipt_id), None)
        if receipt is None or receipt.get("status") != "review":
            raise KoszykError("receipt_not_waiting")
        now = dt_util.now()

        def op(state: State, _rec: core.UndoRecorder) -> dict[str, Any]:
            target = next(r for r in state["receipts"] if r["id"] == receipt_id)
            return commit_receipt(state, target, decisions, self.categorizer, now=now)

        result, _ = await self.async_mutate(op, action="receipt_confirmed")
        if int(self.settings.get("receipt_retention_days") or 0) == 0:
            await self._async_cleanup_receipt_files()
        return result

    async def async_receipt_discard(self, receipt_id: str) -> None:
        def op(state: State, _rec: core.UndoRecorder) -> None:
            for r in state["receipts"]:
                if r["id"] == receipt_id and r.get("status") in ("review", "failed", "processing"):
                    r["status"] = "failed"

        await self.async_mutate(op, action="receipt_failed")
        await self._async_cleanup_receipt_files()

    # ------------------------------------------------------------ migration from another list

    async def async_import_from_todo(self, entity_id: str) -> int:
        """One-time, read-only import of open items from another todo entity."""
        response = await self.hass.services.async_call(
            "todo", "get_items", {"entity_id": entity_id, "status": ["needs_action"]}, blocking=True, return_response=True
        )
        raw_items = ((response or {}).get(entity_id) or {}).get("items") or []
        parsed = []
        for raw in raw_items:
            summary = str(raw.get("summary") or "")
            if "──" in summary or "—–" in summary:
                continue  # category separators from the previous list
            item = parse_item(summary)
            if item:
                if raw.get("description") and not item.note:
                    item.note = str(raw["description"])
                parsed.append(item)
        if not parsed:
            return 0
        result = await self._async_add_parsed(parsed, added_by=None)
        return sum(1 for o in result["outcomes"] if o["status"] == "added")

    # ------------------------------------------------------------ snapshot for the card (koszyk/subscribe)

    def snapshot(self) -> dict[str, Any]:
        state = self.state
        products = [
            {
                "id": p["id"], "name": p["name"], "aliases": p.get("aliases") or [], "category_id": p["category_id"],
                "last_price": p.get("last_price"), "default_unit": p.get("default_unit"),
                "times_bought": (p.get("stats") or {}).get("times_bought") or 0,
                "last_bought_at": (p.get("stats") or {}).get("last_bought_at"),
                "stock": p.get("stock"), "tr": translations(p["name"]),
            }
            for p in state["products"]
        ]
        receipts = []
        for r in state["receipts"]:
            if r.get("status") in ("processing", "review", "failed"):
                view = {k: r.get(k) for k in ("id", "status", "store", "date", "total", "lines")}
                view["check"] = check_total(r.get("lines") or [], r.get("total")) if r.get("status") == "review" else None
                receipts.append(view)
        return {
            "version": VERSION,
            "settings": state["settings"],
            "categories": [{**c, "tr": category_translations(c)} for c in state["categories"]],
            "items": [{**i, "tr": translations(i["name"])} for i in state["items"] if i["status"] in (STATUS_TODO, STATUS_BOUGHT)],
            "products": products,
            "stores": state["stores"],
            "totals": core.totals(state),
            "ai": self.ai_status(),
            "receipts": receipts[-5:],
            "now": dt_util.now().isoformat(timespec="seconds"),
        }


def _new_receipt_id(now: datetime) -> str:
    """Random, because a sequence number repeated when two uploads came at once and the second file replaced the first."""
    return f"r_{now:%Y%m%d}_{secrets.token_hex(8)}"


def _check_row_limit(parsed: list[Any]) -> None:
    if len(parsed) > IMPORT_MAX_ROWS:
        raise KoszykError("too_many_items", count=len(parsed), limit=IMPORT_MAX_ROWS)


def _write_file(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_bytes(content)
    tmp.replace(path)


def _unlink_owned(base_dir: Path, files: list[str]) -> None:
    owned, rejected = owned_paths(base_dir, files)
    for raw in rejected:
        _LOGGER.warning("Skipping a file outside the receipts directory: %s", raw)
    for path in owned:
        try:
            path.unlink(missing_ok=True)
        except OSError as err:
            _LOGGER.warning("Could not remove the receipt file %s: %s", path, err)

"""Screen test without Home Assistant: the real "Koszyk offline" app + the real server code on sample data.

It does not connect to Home Assistant or touch a real list. Needs playwright (Edge) and voluptuous.
  python tests/ui_local.py phone360|phone412|desktop|roles|english|history [screenshot directory]
"""

from __future__ import annotations

import asyncio
import functools
import http.server
import importlib.util
import json
import sys
import tempfile
import threading
import time
import types
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import voluptuous as vol
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1] / "custom_components" / "koszyk"
VIEWS = {"phone360": (360, 740, "dark"), "phone412": (412, 915, "light"), "desktop": (1280, 800, "dark"), "roles": (412, 915, "dark"), "english": (360, 740, "light"), "history": (360, 740, "dark")}
VIEW = sys.argv[1]
SHOTS = Path(sys.argv[2]) if len(sys.argv) > 2 else None

# ------------------------------------------------------------------ fake Home Assistant around the real integration code


class HomeAssistantError(Exception):
    pass


def load_server():
    for name in ("homeassistant", "homeassistant.components", "homeassistant.config_entries", "homeassistant.core",
                 "homeassistant.exceptions", "homeassistant.helpers", "homeassistant.helpers.event", "homeassistant.util"):
        sys.modules[name] = MagicMock()
    sys.modules["homeassistant.core"].callback = lambda f: f
    sys.modules["homeassistant.exceptions"].HomeAssistantError = HomeAssistantError
    sys.modules["homeassistant.util"].dt.now = lambda: datetime.now().astimezone()
    sys.modules["homeassistant.util"].dt.utcnow = lambda: datetime.now().astimezone()
    api = sys.modules["homeassistant.components"].websocket_api

    def command(schema):
        def wrap(func):
            func.schema = vol.Schema({**schema, vol.Required("id"): int})
            func.command = next(str(v) for k, v in schema.items() if str(k) == "type")
            return func
        return wrap

    api.websocket_command = command
    api.async_response = lambda f: f
    api.event_message = lambda i, event: {"id": i, "type": "event", "event": event}
    pkg = types.ModuleType("kz")
    pkg.__path__ = [str(ROOT)]
    sys.modules["kz"] = pkg
    for name in ("coordinator", "websocket_api"):
        spec = importlib.util.spec_from_file_location(f"kz.{name}", ROOT / f"{name}.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
    return sys.modules["kz.coordinator"], sys.modules["kz.websocket_api"]


class Server:
    """One coordinator, many connections; `ready=False` imitates Home Assistant while it is starting."""

    def __init__(self):
        self.mod, self.ws = load_server()
        from kz import core, models, parser
        self.core, self.parser = core, parser
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self.loop.run_forever, daemon=True).start()
        self.c = self.run(self._make(models))
        self.handlers = {f.command: f for f in vars(self.ws).values() if hasattr(f, "command")}
        self.ready, self.online, self.log, self.conn, self.stale = True, True, [], None, []
        self.users = [SimpleNamespace(id="u1", name="Anna", is_admin=True, is_active=True, system_generated=False),
                      SimpleNamespace(id="u2", name="Piotr", is_admin=False, is_active=True, system_generated=False)]

    def run(self, coro):
        return asyncio.run_coroutine_threadsafe(coro, self.loop).result(20)

    async def _make(self, models):
        async def executor(func, *args):
            return func(*args)

        hass = MagicMock()
        hass.config.language = "pl"
        hass.async_add_executor_job = executor

        async def users():
            return self.users
        hass.auth.async_get_users = users
        self.tmp = tempfile.mkdtemp(prefix="koszyk-ui-")
        hass.config.path = lambda *p: str(Path(self.tmp, *p))
        c = self.mod.KoszykCoordinator.__new__(self.mod.KoszykCoordinator)
        from collections import OrderedDict

        from kz.categorizer import Categorizer
        c.hass, c.state, c._lock = hass, models.default_state(), asyncio.Lock()
        c._listeners, c._pending_ops, c._undo, c._client_ops = [], [], OrderedDict(), OrderedDict()
        c._save_unsub, c.categorizer = None, Categorizer(c.state["categories"])
        c.store = SimpleNamespace(external_change=lambda: False, path="-", backup_keep=1)
        c._schedule_save = lambda: None
        c._apply_settings = lambda: None
        c.ai_status = lambda: {"available": False, "paste": False, "receipt": True}
        c._notify = lambda *a, **k: [f() for f in list(c._listeners)]

        def listen(f):
            c._listeners.append(f)
            return lambda: c._listeners.remove(f)
        c.async_add_listener = listen
        return c

    def seed(self):
        s, now = self.c.state, datetime.now().astimezone()
        for i, (name, price) in enumerate([("mleko", 4.25), ("chleb razowy", 6.49), ("masło", 7.99), ("ser gouda", 9.99), ("woda mineralna", 2.19), ("cukier", 3.5), ("mak", 5.2)]):
            self.core.add_items(s, [self.parser.parse_item(name)], self.c.categorizer, added_by="K", now=now)
            s["products"][-1]["stats"]["times_bought"] = 9 - i
            s["products"][-1].update(last_price=price, prices=[{"date": "2026-12-20", "price_unit": price, "unit": "szt", "store": "Lidl", "source": "receipt", "receipt_id": None}])
        extra = self.core._create_product(s, "cola 1,5 l", "napoje", "user", None)
        extra["stats"]["times_bought"] = 1
        s["items"].clear()

    def product(self, name):
        return next((p for p in self.c.state["products"] if p["name"] == name), None)

    def items(self):
        return [(i["name"], i["qty"], i["status"]) for i in self.c.state["items"]]

    def connect(self, route, user):
        """The needed part of the Home Assistant WebSocket protocol."""
        if self.conn:  # previous connection of the same page
            for unsub in self.conn.subscriptions.values():
                unsub()
            self.conn = None
        if not self.online:
            self.stale.append(route)  # dead connection: no reply, closed when the network returns
            return
        conn = SimpleNamespace(user=user, subscriptions={}, send_message=lambda m: route.send(json.dumps(m)))
        conn.send_result = lambda i, r=None: conn.send_message({"id": i, "type": "result", "success": True, "result": r})
        conn.send_error = lambda i, code, msg, **tr: conn.send_message({"id": i, "type": "result", "success": False, "error": {"code": code, "message": msg, **tr}})
        self.conn = conn
        hass = self.c.hass
        hass.data = {"koszyk": {"coordinator": self.c}}
        out: list = []

        def on_message(raw):
            msg = json.loads(raw)
            if msg["type"] == "auth":
                route.send(json.dumps({"type": "auth_ok"}))
                return
            if msg["type"] == "ping":
                conn.send_message({"id": msg["id"], "type": "pong"})
                return
            if msg["type"] == "auth/current_user":
                conn.send_result(msg["id"], {"id": user.id, "name": user.name, "is_admin": user.is_admin})
                return
            if msg["type"] == "unsubscribe_events":
                conn.subscriptions.pop(msg["subscription"], lambda: None)()
                conn.send_result(msg["id"])
                return
            if not self.ready:
                conn.send_error(msg["id"], "unknown_command", "Unknown command.")
                return
            self.log.append(msg)
            handler = self.handlers[msg["type"]]
            try:
                msg = handler.schema(msg)
            except vol.Invalid as err:
                conn.send_error(msg["id"], "invalid_format", str(err))
                return

            async def go():  # send only after returning to the Playwright thread, in the same order as Home Assistant
                real, conn.send_message = conn.send_message, out.append
                try:
                    res = handler(hass, conn, msg)
                    if asyncio.iscoroutine(res):
                        await res
                finally:
                    conn.send_message = real
            self.run(go())
            while out:
                conn.send_message(out.pop(0))

        route.on_message(on_message)
        route.send(json.dumps({"type": "auth_required"}))


# ------------------------------------------------------------------ page

class Static(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path):
        path = path.split("?")[0]
        return str(ROOT / "frontend" / path.removeprefix("/koszyk_files/"))

    def log_message(self, *a):
        pass


problems: list[str] = []


def check(cond, text):
    print(("OK   " if cond else "FAIL ") + text)
    if not cond:
        problems.append(text)


def until(fn, text, timeout=6.0):
    """Waits for a condition (processing page events) and records the result."""
    end = time.time() + timeout
    while time.time() < end:
        try:
            if fn():
                check(True, text)
                return
        except Exception:  # noqa: BLE001 - the element has not appeared yet
            pass
        pg.wait_for_timeout(50)
    check(False, text)


def open_app(browser, server, user):
    w, h, scheme = VIEWS[VIEW]
    ctx = browser.new_context(viewport={"width": w, "height": h}, color_scheme=scheme, has_touch=w < 800, is_mobile=w < 800, locale="en-US" if VIEW == "english" else "pl-PL")
    page = ctx.new_page()
    page.route_web_socket("**/api/websocket", lambda route: server.connect(route, user))
    page.on("pageerror", lambda e: check(False, f"JS error: {e}"))
    page.on("console", lambda m: m.type == "error" and "ERR_INTERNET_DISCONNECTED" not in m.text and "Failed to load" not in m.text and check(False, f"console: {m.text}"))
    page.add_init_script("""if (!localStorage.getItem('koszyk-app-auth-v1')) localStorage.setItem('%s', JSON.stringify({access_token:'t',refresh_token:'r',expires:Date.now()+9e9}))""" % LS_AUTH)
    page.goto(f"http://localhost:{PORT}/koszyk_files/app/index.html")
    page.wait_for_selector("koszyk-card .tab")
    return ctx, page


def q(sel, **kw):
    return pg.locator("koszyk-card").locator(sel, **kw)


def shot(name):
    if SHOTS:
        SHOTS.mkdir(parents=True, exist_ok=True)
        pg.screenshot(path=str(SHOTS / f"{VIEW}-{name}.png"))


def tab(name):
    q(".tab", has_text=name).click()


def sheet_btn(name):
    q(".sheet-f .btn", has_text=name).click()


def close():
    q('.sheet-h button[aria-label="Zamknij"]').click()


def menu(name):
    q(".tab.more").click()
    q(".menu-item", has_text=name).click()


def st(name):
    return q(".st", has_text=name)


def network(on):
    server.online = on  # the fake WebSocket ignores the browser network setting
    ctx.set_offline(not on)
    while on and server.stale:
        server.stale.pop().close(code=1001, reason="offline")


def offline(on):
    network(not on)
    until(lambda: (q(".offline").is_visible()) is on, f"offline bar: {'visible' if on else 'hidden'}")


def fits():
    """Nothing sticks out of the screen horizontally."""
    bad = pg.evaluate("""() => { const r = document.querySelector('koszyk-card').shadowRoot; const w = innerWidth;
        return [...r.querySelectorAll('.tab,.btn,.st,.pr,.rc-line,.sheet,.rec,.chip')].filter(e => { const b = e.getBoundingClientRect();
        return b.width && (b.right > w + 1 || b.left < -1 || (e.matches('.tab,.btn') && e.scrollWidth > e.clientWidth + 1)); }).map(e => e.className + ':' + e.textContent.slice(0, 40)); }""")
    check(not bad, f"layout fits the screen {bad or ''}")


# ------------------------------------------------------------------ scenarios

def scenario_main(srv):
    P = srv.product
    # empty list and "Create my shopping list"
    until(lambda: q(".empty .btn").count() == 2, "empty list has two buttons")
    fits(); shot("01-start")
    q(".empty .btn", has_text="Utwórz").click()
    check("Win+H" in q(".tip").inner_text() or "mikrofonu" in q(".tip").inner_text(), "dictation hint")
    sheet_btn("Dalej")
    check("co najmniej jeden" in q(".inline-err").inner_text(), "empty form is not accepted")
    q("textarea").fill("serek wiejski 2 szt")
    q(".chip", has_text="masło").click(); q(".chip", has_text="mleko").click(); q(".chip", has_text="mleko").click()
    fits(); shot("02-utworz")
    sheet_btn("Dalej")
    until(lambda: q(".pv-row").count() == 2, "preview: text + chosen product")
    q('.sheet-h button[aria-label="Wstecz"]').click()
    check(q("textarea").input_value() == "serek wiejski 2 szt" and q('.chip[aria-pressed="true"]').count() == 1, "Back keeps the text and selection")
    sheet_btn("Dalej"); q(".pv-row").first.wait_for(); sheet_btn("Dodaj 2")
    until(lambda: sorted(srv.items()) == [("masło", None, "todo"), ("serek wiejski", 2, "todo")], "list created")

    q(".add").fill("cola"); q(".ac-item", has_text="cola 1,5 l").click()
    until(lambda: ("cola 1,5 l", None, "todo") in srv.items(), "chosen product with a number in its name added as a whole")
    srv.c.state["items"].pop(); srv_push(srv)

    # recent lists
    for n in range(1, 5):
        q(".dock .btn", has_text="Wklej").click()
        q("textarea").fill(f"testowa{n} rzecz\nchleb razowy")
        sheet_btn("Rozdziel")
        q(".pv-row").first.wait_for(); close()
    q(".dock .btn", has_text="Wklej").click()
    texts = q(".rec .txt > span:first-child").all_inner_texts()
    check(texts == [f"testowa{n} rzecz, chleb razowy" for n in (4, 3, 2)], f"3 recent lists, newest first {texts}")
    fits(); shot("03-wklej")
    q(".rec", has_text="testowa2").locator("button").click()
    check(q("textarea").input_value() == "testowa2 rzecz\nchleb razowy", "Insert restores the full text")
    sheet_btn("Rozdziel"); q(".pv-row").first.wait_for(); close()
    q(".dock .btn", has_text="Wklej").click()
    check(q(".rec").count() == 3 and "testowa2" in q(".rec").first.inner_text(), "repeated list moves to the top without a duplicate")
    q(".link", has_text="Wyczyść").click()
    check(q(".rec").count() == 0 and pg.evaluate("localStorage.getItem('koszyk-recent-v1')") is None, "Clear removes the lists from the device")
    check(not any("testowa" in json.dumps(m, ensure_ascii=False) and m["type"] != "koszyk/import/preview" for m in srv.log), "recent lists are not sent to the server")
    close()

    # home stock
    tab("Zapasy")
    until(lambda: "Nie pilnujesz" in q(".empty").inner_text(), "empty stock with an explanation")
    check(q(".empty").evaluate("e => e.getClientRects().length === 1 && e.offsetWidth > e.parentElement.offsetWidth * 0.8"), "empty stock explanation in one column")
    check(not q(".dock .btn", has_text="Wklej").is_visible(), "Paste hidden on Stock")
    q(".add").fill("wod"); q(".ac-item", has_text="woda mineralna").click()
    inputs = q(".sheet input")
    inputs.nth(0).fill("abc"); sheet_btn("Zapisz")
    check("Wpisz liczbę" in q(".inline-err").inner_text(), "invalid level rejected")
    inputs.nth(0).fill("4"); inputs.nth(1).fill("3"); sheet_btn("Zapisz")
    until(lambda: "4 szt" in st("woda").inner_text() and q(".sheet").count() == 0, "stock added from a suggestion")
    q(".add").fill("sól morska"); q(".add").press("Enter")
    q(".sheet input").nth(0).fill("1,5"); q(".sheet select").select_option("kg"); q(".sheet input").nth(1).fill("0,5"); sheet_btn("Zapisz")
    until(lambda: P("sól morska")["stock"] == {"qty": 1.5, "unit": "kg", "min": 0.5}, "new product in stock, decimal comma")
    y = st("woda").bounding_box()["y"]
    less = st("woda").locator(".step").first
    less.click(); less.click(); less.click()
    until(lambda: P("woda mineralna")["stock"]["qty"] == 1, "three quick taps on − = 3 fewer")
    check(abs(st("woda").bounding_box()["y"] - y) < 2, "row does not move away from the finger")
    check("1 szt" in st("woda").inner_text(), "level on the screen")
    until(lambda: ("woda mineralna", 2, "todo") in srv.items() and "na liście: 2 szt" in st("woda").inner_text(), "missing 2 pcs added to the list")
    check(q(".tab", has_text="Zapasy").inner_text() == "Zapasy · 1", "number of missing products on the tab")
    until(lambda: "Poniżej progu" in q(".cat").first.inner_text() and "woda" in q(".cat").first.inner_text(), "after a moment the missing product moves to the top")
    fits(); shot("04-zapasy")
    st("sól").locator(".step").last.click()
    until(lambda: P("sól morska")["stock"]["qty"] == 2, "step 0.5 for kg")
    st("woda").locator(".step").last.click(); st("woda").locator(".step").last.click()
    until(lambda: not any(i[0] == "woda mineralna" for i in srv.items()), "level back at the minimum: entry removed")
    for _ in range(2): st("woda").locator(".step").first.click()
    until(lambda: ("woda mineralna", 2, "todo") in srv.items(), "entry back on the list")
    # minimum only: a level changed by someone else in the meantime stays
    st("sól").locator(".txt").click(); q(".sheet input").nth(1).fill("0,2")
    P("sól morska")["stock"]["qty"] = 9; sheet_btn("Zapisz")
    until(lambda: P("sól morska")["stock"] == {"qty": 9, "unit": "kg", "min": 0.2}, "changing the minimum does not overwrite the level")
    # buying and "Finish shopping"
    tab("Do kupienia")
    q(".row", has_text="woda mineralna").click(); q(".row", has_text="masło").click()
    tab("Kupione"); q(".foot .btn").click(); sheet_btn("Zapisz")
    until(lambda: P("woda mineralna")["stock"]["qty"] == 3, "shopping added to the stock")
    q(".toast button", has_text="Cofnij").click()
    until(lambda: P("woda mineralna")["stock"]["qty"] == 1 and ("woda mineralna", 2, "bought") in srv.items(), "Undo restores the stock and basket")
    tab("Zapasy"); check("w koszyku" in st("woda").inner_text(), "description: in basket")
    st("sól").locator(".txt").click(); shot("05-zapas-szczegoly"); sheet_btn("Usuń z zapasów")
    until(lambda: "stock" not in P("sól morska") and st("sól").count() == 0, "removed from stock, product stays")

    # product list
    menu("Produkty")
    check("Produkty · 10" in q(".sheet-h").inner_text(), f"product counter ")
    fits(); shot("06-produkty")
    q('.srow input').fill("MASL"); check(q(".pr").count() == 1 and "7,99" in q(".pr").inner_text(), "search without Polish letters")
    q(".pr").click()
    until(lambda: "20.12.2026 · Lidl" in q(".sheet-b").inner_text(), "price history")
    shot("07-produkt")
    f = q(".sheet .field input")
    f.nth(0).fill("ser gouda"); sheet_btn("Zapisz")
    until(lambda: "już istnieje" in q(".inline-err").inner_text(), "name in use rejected, form stays open")
    f.nth(0).fill("masło ekstra"); f.nth(1).fill("8,49"); q(".sheet .field select").first.select_option("dom"); sheet_btn("Zapisz")
    until(lambda: P("masło ekstra") and P("masło ekstra")["last_price"] == 8.49 and P("masło ekstra")["category_id"] == "dom", "edited name, price and category")
    until(lambda: "masło ekstra" in q(".pr").inner_text(), "back to the list with the search kept")
    check(("masło ekstra", None, "bought") in srv.items(), "new name also on the list")
    sheet_btn("Dodaj"); f = q(".sheet .field input")
    check(f.nth(0).input_value() == "MASL", "searched text as the name of a new product")
    f.nth(0).fill("<img src=x onerror=alert(1)>"); f.nth(1).fill("1"); sheet_btn("Zapisz")
    until(lambda: q(".pr", has_text="<img").count() == 1 and q(".pr img").count() == 0, "HTML in a name is plain text")
    q(".pr", has_text="<img").click(); sheet_btn("Usuń")
    until(lambda: P("<img src=x onerror=alert(1)>") is None, "product removed")
    q(".toast button", has_text="Cofnij").click()
    until(lambda: P("<img src=x onerror=alert(1)>") is not None, "Undo restores the product")
    menu("Produkty"); q(".srow input").fill("masło"); q(".pr").click(); sheet_btn("Usuń")
    until(lambda: "na liście" in q(".inline-err").inner_text(), "product on the list cannot be removed")
    close()

    # receipt
    s = srv.c.state
    lines = [{"kind": "product", "raw_name": n, "unit_price": p, "unit": None, "product_id": i, "match_confidence": 1, "line_total": p, "discount": None}
             for n, p, i in [("MlekoWiej", 4.5, P("mleko")["id"]), ("SerGoudaPl", 11.0, None), ("BulkaKajz", 0.45, None), ("Reklamowka", 0.5, None)]]
    s["receipts"].append({"id": "r_t", "status": "review", "store": "Biedronka", "date": "2026-12-31", "total": 16.45, "lines": lines})
    srv_push(srv)
    tab("Do kupienia")
    q('.dock .btn[aria-label="Paragon"]').click()
    names = q(".rc-line .n")
    until(lambda: names.count() == 4 and names.nth(0).input_value() == "mleko" and names.nth(1).input_value() == "sergoudapl", "receipt: name fields")
    names.nth(1).fill("ser g")
    until(lambda: q(".sug.open button").all_inner_texts() == ["ser gouda", "➕ nowy produkt „ser g”"], "suggestions next to the name")
    fits(); shot("08-paragon")
    q(".sug.open button").first.click()
    check(names.nth(1).input_value() == "ser gouda" and "znany" in q(".rc-line").nth(1).inner_text(), "choice from suggestions")
    names.nth(2).fill(""); sheet_btn("Zatwierdź")
    check("Wpisz nazwę" in q(".inline-err").last.inner_text() and s["receipts"][0]["status"] == "review", "empty name blocks confirmation")
    names.nth(2).fill("Kajzerka"); q(".rc-line").nth(3).locator(".link").click(); sheet_btn("Zatwierdź")
    until(lambda: s["receipts"][0]["status"] == "confirmed", "receipt confirmed")
    check(P("Kajzerka")["last_price"] == 0.45 and P("ser gouda")["last_price"] == 11 and P("ser gouda")["receipt_aliases"] == ["SerGoudaPl"]
          and P("reklamowka") is None, "custom name, existing product and skipped line saved")

    # recalculating categories on the Categories screen
    q(".tab.more").click(); check(q(".menu-item", has_text="Przelicz").count() == 0, "Recalculate is gone from the menu")
    q(".menu-item", has_text="Kategorie").click()
    q('.cat-edit input[placeholder^="Słowa"]').nth(1).fill("kajzerka"); shot("09-kategorie")
    q(".btn", has_text="Zapisz i przelicz").click()
    until(lambda: q(".toast").inner_text().startswith("Przeliczono"), "recalculation done")
    order = sorted(s["categories"], key=lambda c: c["order"])
    check(P("Kajzerka")["category_id"] == order[1]["id"] and P("masło ekstra")["category_id"] == "dom", "new keyword used at once, manual category kept")

    # permissions
    menu("Ustawienia")
    until(lambda: q(".chkline", has_text="Piotr").count() == 1, "list of people in settings")
    check(q(".chkline", has_text="Anna").locator("input").is_disabled() and q(".chkline", has_text="Anna").locator("input").is_checked(), "administrator always selected")
    fits(); shot("10-ustawienia")
    q(".chkline", has_text="Piotr").click(); sheet_btn("Zapisz")
    until(lambda: s["settings"]["product_editors"] == ["u2"], "permission saved")
    menu("Ustawienia"); until(lambda: q(".chkline", has_text="Piotr").locator("input").is_checked(), "permission loaded"); close()

    scenario_offline(srv)


def srv_push(srv):
    srv.c._notify()
    pg.wait_for_timeout(100)


def scenario_offline(srv):
    P, s = srv.product, srv.c.state
    tab("Zapasy")
    before, n_log = P("woda mineralna")["stock"]["qty"], len(srv.log)
    offline(True)
    st("woda").locator(".step").last.click(); st("woda").locator(".step").last.click(); st("woda").locator(".step").first.click()
    until(lambda: f"{before + 1} szt" in st("woda").inner_text(), "offline: level changes at once")
    q(".add").fill("mąka"); q(".add").press("Enter"); q(".sheet input").nth(0).fill("0"); q(".sheet input").nth(1).fill("2"); sheet_btn("Zapisz")
    until(lambda: "dopisze po połączeniu" in st("mąka").inner_text(), "offline: new stock with a description")
    st("mąka").locator(".step").last.click()
    until(lambda: "1 szt" in st("mąka").inner_text(), "offline: change of new stock")
    shot("11-offline-zapasy")
    menu("Produkty"); q(".srow input").fill("cukier"); q(".pr").click()
    until(lambda: "wymaga połączenia" in q(".sheet-b").inner_text(), "offline: price history with an explanation")
    q(".sheet .field input").nth(1).fill("4,10"); sheet_btn("Zapisz")
    until(lambda: "4,10" in q(".pr").inner_text(), "offline: changed price visible")
    q(".srow input").fill(""); sheet_btn("Dodaj"); q(".sheet .field input").nth(0).fill("mak"); sheet_btn("Zapisz"); close()
    q(".tab", has_text="Do kupienia").click()
    q(".dock .btn", has_text="Wklej").click(); check("bez podglądu" in q(".sheet-f").inner_text(), "offline: button without preview")
    q("textarea").fill("ziemniaki 2 kg\nkoperek, cebula, woda mineralna"); sheet_btn("Dodaj bez")
    until(lambda: q(".row.queued").count() == 4, "offline: pasted list shown as waiting")
    check(len(srv.log) == n_log, "offline: nothing reached the server")
    # closing and reopening without a network (service worker + device storage)
    pg.reload(); q(".tab").first.wait_for()
    until(lambda: q(".row.queued").count() == 4, "after reopening offline: the list is there")
    tab("Zapasy")
    until(lambda: f"{before + 1} szt" in st("woda").inner_text() and "1 szt" in st("mąka").inner_text(), "after reopening offline: the stock is there")
    # the network returns while Home Assistant is still starting
    srv.ready = False
    network(True)
    pg.wait_for_timeout(1500)
    check(len(json.loads(pg.evaluate("localStorage.getItem('koszyk-queue-v1')"))) == 8, "HA is starting: queue kept")
    check(f"{before + 1} szt" in st("woda").inner_text(), "HA is starting: screen without an error")
    st("woda").locator(".step").last.click()  # a new change while older ones are still waiting
    srv.ready = True
    until(lambda: P("mąka") and P("mąka")["stock"]["qty"] == 1 and P("woda mineralna")["stock"]["qty"] == before + 2, "after connecting: stock sent once and in order", 12)
    adj = [m["delta"] for m in srv.log[n_log:] if m["type"] == "koszyk/stock/adjust" and m.get("product_id") == P("woda mineralna")["id"]]
    check(adj == [1, 1, -1, 1], f"order of changes kept {adj}")
    check(("woda mineralna", None, "todo") in srv.items() and ("woda mineralna", 2, "bought") in srv.items(), "pasted offline although it is in the basket")
    until(lambda: "już istnieje: mak" in q(".toast").inner_text(), "rejected change shown with the reason")
    check(P("cukier")["last_price"] == 4.1 and ("mąka", 1, "todo") in srv.items(), "price and missing flour saved")
    check({"ziemniaki", "koperek", "cebula"} <= {i[0] for i in srv.items()}, "pasted list split into items")
    until(lambda: not q(".offline").is_visible() and "na liście: 1 szt" in st("mąka").inner_text(), "screen matches the server")
    # Home Assistant restart with the card open: the subscription is lost and must come back
    srv.ready = False
    network(False); pg.wait_for_timeout(300); network(True); pg.wait_for_timeout(1500)
    srv.ready = True
    until(lambda: len(srv.c._listeners) == 1, "after HA restart: the card listens again", 12)
    P("cukier")["stock"] = {"qty": 7, "unit": "szt", "min": 1}
    srv_push(srv)
    until(lambda: "7 szt" in st("cukier").inner_text(), "after HA restart: changes made by others visible")


def scenario_roles(srv):
    s = srv.c.state
    menu("Produkty")
    check("Tylko podgląd" in q(".sheet-f").inner_text() and q(".sheet-f .btn").count() == 0, "no permission: view only")
    q(".pr").first.click()
    check(q(".sheet .field input:enabled, .sheet .field select:enabled").count() == 0 and q(".sheet-f").count() == 0, "no permission: fields locked")
    until(lambda: "Lidl" in q(".sheet-b").inner_text(), "no permission: price history visible"); shot("podglad"); close()
    q(".tab.more").click(); check(q(".menu-item").all_inner_texts() == ["Produkty", "Historia zakupów"] or q(".menu-item").count() == 2, "no permission: no settings or categories"); close()
    menu("Historia"); until(lambda: "Nie ma jeszcze" in q(".sheet-b").inner_text(), "no permission: history available (empty)"); close()
    res = pg.evaluate("""async (id) => { const c = document.querySelector('koszyk-card').hass.connection; const out = [];
      for (const m of [{type:'koszyk/product/delete',product_id:id},{type:'koszyk/product/add',name:'x'},{type:'koszyk/users/list'},{type:'koszyk/settings/update',settings:{product_editors:['u2']}}])
        out.push(await c.sendMessagePromise(m).then(() => 'ok', (e) => e.code)); return out; }""", s["products"][0]["id"])
    check(res == ["unauthorized"] * 4, f"server rejects bypassing the screen {res}")
    check("product_editors" not in pg.evaluate("document.querySelector('koszyk-card')._data.settings"), "list of permitted people hidden")
    tab("Zapasy"); q(".add").fill("cukier"); q(".add").press("Enter"); sheet_btn("Zapisz")
    until(lambda: srv.product("cukier").get("stock"), "no permission: stock can be changed")
    s["settings"]["product_editors"] = ["u2"]
    srv_push(srv)
    menu("Produkty"); check(q(".sheet-f .btn", has_text="Dodaj").count() == 1, "after granting: can edit")
    q(".pr", has_text="mak").click(); q(".sheet .field input").nth(1).fill("6"); sheet_btn("Zapisz")
    until(lambda: srv.product("mak")["last_price"] == 6, "after granting: change saved")
    close(); s["settings"]["product_editors"] = []; srv_push(srv)
    language("en"); q(".tab.more").click(); check("Only an administrator" in q(".sheet").inner_text(), "no permission: language can be switched")
    err = pg.evaluate("""async () => { const c = document.querySelector('koszyk-card'); return c._call('koszyk/product/add', {name: 'x'}).catch((e) => [e.message, c._err(e)]); }""")
    check(err == ["Nie masz uprawnień do zmiany bazy produktów", "You are not allowed to change the product base"] or not any(ch in err[1] for ch in "ąęłóśżźćń"), f"refusal in English {err}")


def language(code):
    q(".tab.more").click(); q(f'[data-lang="{code}"]').click()
    check(q(f'[data-lang="{code}"]').get_attribute("aria-pressed") == "true", f"menu after switching to {code}")
    close_any()


def close_any():
    q(".sheet-h button").last.click()


def english_only(where):
    """There is no Polish app text and no Polish letters on the screen."""
    bad = pg.evaluate("""() => { const r = document.querySelector('koszyk-card').shadowRoot; const seen = [];
      for (const e of r.querySelectorAll('*:not(style)')) { for (const n of e.childNodes) if (n.nodeType === 3) seen.push(n.textContent);
        for (const a of ['aria-label', 'title']) if (e.getAttribute(a)) seen.push(e.getAttribute(a)); if (e.placeholder) seen.push(e.placeholder);
        if (e.tagName === 'INPUT' && e.type !== 'checkbox') seen.push(e.value); }
      const flat = (o) => Object.values(o).flatMap((v) => typeof v === 'string' ? [v] : typeof v === 'object' ? flat(v) : []);
      const en = new Set(flat(STRINGS_EN)); const pl = new Set(flat(STRINGS_PL).filter((t) => !en.has(t)));
      return seen.map((t) => t.replaceAll('zł', '').trim()).filter((t) => pl.has(t) || /[ąćęłńóśźż]/i.test(t) || /\\b(szt|opak|kupione|razem|próg)\\b/i.test(t)); }""")
    check(not bad, f"{where}: everything in English {bad or ''}")


def changes(srv, start):
    quiet = ("koszyk/subscribe", "koszyk/settings/get", "koszyk/import/preview", "koszyk/product/prices", "koszyk/users/list", "koszyk/trips", "koszyk/trip")
    return [m["type"] for m in srv.log[start:] if m["type"] not in quiet]


def scenario_english(srv):
    P, s = srv.product, srv.c.state
    now = datetime.now().astimezone()
    for name in ("jaja", "jajka", "yogurt"):
        srv.core.add_items(s, [srv.parser.parse_item(name)], srv.c.categorizer, added_by="K", now=now)
    s["items"].clear(); srv_push(srv)
    check(pg.evaluate("document.documentElement.lang") == "en", "English phone: the app starts in English")
    until(lambda: q(".empty .btn").count() == 2, "empty list")
    english_only("start"); fits(); shot("01-start")
    q(".empty .btn", has_text="Create").click(); english_only("Create"); fits(); shot("02-create")
    sheet_btn("Next"); check("at least one" in q(".inline-err").inner_text(), "empty form: description in English")
    q("textarea").fill("2 pcs milk, half a kilo of ham, 3 packs of rice"); q(".chip", has_text="butter").click(); sheet_btn("Next")
    until(lambda: q(".pv-row").count() == 4, "list preview"); english_only("preview"); fits(); shot("03-preview")
    sheet_btn("Add 4")
    until(lambda: sorted(srv.items()) == [("ham", 0.5, "todo"), ("masło", None, "todo"), ("mleko", 2, "todo"), ("rice", 3, "todo")], f"'milk' goes to 'mleko', new names in English {srv.items()}")
    until(lambda: q(".row", has_text="milk").count() == 1 and "2 pcs" in q(".row", has_text="milk").inner_text() and "3 pack" in q(".row", has_text="rice").inner_text(), "list shows translations and units")
    check(not any(p["name"] in ("milk", "butter") for p in s["products"]), "no duplicated products")
    english_only("list"); fits(); shot("04-list")
    q(".add").fill("mil"); until(lambda: q(".ac-item").all_inner_texts()[0].strip().find("milk") >= 0, "suggestions in English")
    q(".ac-item").first.click(); until(lambda: "Already on the list: milk" in q(".toast").inner_text(), "message with a translated name")

    # opening and saving without changes sends and renames nothing
    n = len(srv.log)
    q(".row", has_text="milk").click(button="right"); check(q(".sheet input").first.input_value() == "milk", "edit form shows the translation")
    english_only("edit"); fits(); sheet_btn("Save")
    menu("Products"); english_only("products"); fits(); shot("05-products")
    q(".srow input").fill("butter"); check(q(".pr").count() == 1, "search in English"); q(".pr").click()
    until(lambda: "Dec 20, 2026 · Lidl" in q(".sheet-b").inner_text(), "price history with an English date"); english_only("product"); fits(); shot("06-product")
    sheet_btn("Save"); close_any(); pg.wait_for_timeout(200)
    check(changes(srv, n) == [], f"saving without changes sends nothing {changes(srv, n)}")
    names = [c["name"] for c in s["categories"]]
    menu("Categories"); english_only("categories"); fits(); shot("07-categories")
    q('.cat-edit button[aria-label="Down"]').first.click(); sheet_btn("Save")
    until(lambda: "Saved" in q(".toast").inner_text(), "categories saved")
    check(sorted(c["name"] for c in s["categories"]) == sorted(names), "category names in the data unchanged")
    menu("Settings"); until(lambda: q(".chkline", has_text="Piotr").count() == 1, "settings"); english_only("settings"); fits(); shot("08-settings"); close_any()

    # server errors in English although Home Assistant is in Polish
    menu("Products"); sheet_btn("Add"); q(".sheet .field input").first.fill("butter"); sheet_btn("Save")
    until(lambda: "This product already exists: butter" in q(".inline-err").inner_text(), "server error in English"); close_any()

    # home stock
    tab("Stock"); until(lambda: q(".empty").count() == 1, "stock empty"); english_only("empty stock")
    q(".add").fill("sugar"); q(".add").press("Enter"); check(q(".sheet-h").inner_text().strip().startswith("sugar"), "stock: title in English")
    q(".sheet input").nth(0).fill("1.5"); q(".sheet input").nth(1).fill("2"); english_only("stock form"); fits(); sheet_btn("Save")
    until(lambda: P("cukier").get("stock") == {"qty": 1.5, "unit": "szt", "min": 2} and P("sugar") is None, f"stock saved with 'cukier' {P('cukier').get('stock')}")
    until(lambda: "minimum 2 · on the list" in st("sugar").inner_text() and "1.5 pcs" in st("sugar").inner_text(), "stock description"); english_only("stock"); fits(); shot("09-stock")
    n = len(srv.log); st("sugar").locator(".txt").click(); sheet_btn("Save"); pg.wait_for_timeout(200); check(changes(srv, n) == [], "stock without changes sends nothing")

    # receipt: two products with the same translation are not mixed up
    lines = [{"kind": "product", "raw_name": r, "unit_price": 5.0, "unit": None, "product_id": i, "match_confidence": 1, "line_total": 5.0, "discount": None}
             for r, i in (("JAJKA L", P("jajka")["id"]), ("CHLEB", None))]
    s["receipts"].append({"id": "r_e", "status": "review", "store": "Tesco", "date": "2026-12-31", "total": 10, "lines": lines}); srv_push(srv)
    tab("To buy"); q('.dock .btn[aria-label="Receipt"]').click()
    until(lambda: q(".rc-line .n").first.input_value() == "eggs", "receipt: translation in the name field")
    q(".rc-line .n").nth(1).fill("mil"); q(".sug.open button", has_text="milk").first.click(); english_only("receipt"); fits(); shot("10-receipt")
    sheet_btn("Confirm"); until(lambda: s["receipts"][0]["status"] == "confirmed", "receipt confirmed")
    check(P("jajka")["last_price"] == 5 and P("jaja")["last_price"] is None and P("mleko")["last_price"] == 5, "prices at the right products")

    # shopping
    q(".row", has_text="milk").click(); tab("Bought"); english_only("bought"); fits(); shot("11-bought")
    q(".foot .btn").click(); english_only("finish"); sheet_btn("Save"); until(lambda: "Shopping saved" in q(".toast").inner_text(), "shopping saved")

    # switching: text in the field, remembering, columns
    tab("To buy"); q(".add").fill("abc"); language("pl")
    check(q(".add").input_value() == "abc" and q(".tab").first.inner_text().startswith("Do kupienia") and q(".row", has_text="masło").count() == 1, "in Polish, typed text kept")
    pg.reload(); until(lambda: q(".tab").first.inner_text().startswith("Do kupienia"), "choice remembered"); q(".row").first.wait_for()
    pg.set_viewport_size({"width": 1280, "height": 800}); until(lambda: q(".list.cols").count() == 1, "wide screen: columns")
    language("en"); until(lambda: q(".list.cols").count() == 1, "columns kept after changing the language"); pg.set_viewport_size({"width": 360, "height": 740})
    pg.evaluate("() => { const c = document.querySelector('koszyk-card'); c.hass = {...c.hass, language: 'pl'}; }")
    check(q(".tab").first.inner_text().startswith("To buy"), "own choice wins over the profile language")
    for code, first in (("de", "To buy"), ("pl", "Do kupienia"), ("en", "To buy")):
        pg.evaluate("(l) => { localStorage.removeItem('koszyk-lang-v1'); const c = document.querySelector('koszyk-card'); c.hass = {...c.hass, language: l}; }", code)
        check(q(".tab").first.inner_text().startswith(first), f"no choice: profile {code} gives '{first}'")

    # offline
    offline(True); english_only("offline"); check("Offline" in q(".offline").inner_text(), "offline bar in English")
    q(".add").fill("2 pcs milk"); q(".add").press("Enter"); until(lambda: q(".row.queued").count() == 1, "offline: waiting to be sent")
    check(q(".cat", has_text="2 pcs milk").locator(".cat-h").inner_text().find("Dairy") >= 0, "offline: category from the English name")
    menu("Products"); sheet_btn("Add"); q(".sheet .field input").first.fill("butter"); sheet_btn("Save"); english_only("offline products"); close_any(); shot("12-offline")
    offline(False); until(lambda: "The change was not saved: This product already exists: butter" in q(".toast").inner_text(), "rejected change described in English", 12)
    until(lambda: ("mleko", 2, "todo") in srv.items(), "after connecting: 'milk' is 'mleko'")

    # another currency
    s["settings"]["currency"] = "EUR"; srv_push(srv)
    until(lambda: "€" in q(".hdr-sum").inner_text() and "€7.99" in q(".row", has_text="butter").inner_text(), "euro in the header and row"); fits(); shot("13-eur")

    # login screen
    pg.evaluate("localStorage.setItem('koszyk-app-auth-v1', 'null')"); pg.reload(); pg.wait_for_selector(".screen button")
    check(pg.locator(".screen button").inner_text() == "Log in" and "Home Assistant account" in pg.locator(".screen").inner_text(), "login in English")


def scenario_history(srv):
    s = srv.c.state

    def ln(name, qty=None, unit=None, price=None):
        return {"product_id": None, "name": name, "qty": qty, "unit": unit, "price_unit": price}

    def trip(tid, when, store, lines, rid=None):
        return {"id": tid, "finished_at": when, "store": store, "lines": lines, "total_estimated": 2500.00, "total_receipt": None, "receipt_id": rid}

    tab("Kupione"); until(lambda: q(".empty .btn").count() == 1, "empty Bought tab has a history button"); fits(); shot("01-kupione")
    q(".empty .btn").click(); until(lambda: "Nie ma jeszcze" in q(".sheet-b").inner_text(), "empty history described")
    check(q('.sheet-h button[aria-label="Wstecz"]').count() == 0, "from the tab: no back arrow"); close()

    long_name = "bardzo długa nazwa produktu z promocji dwa w cenie jednego"
    s["receipts"] += [{"id": "r1", "status": "confirmed", "date": "2026-12-29", "store": "Lidl", "total": 120.50, "lines": []},
                      {"id": "r2", "status": "confirmed", "date": "2026-11-02", "store": "Biedronka", "total": 88.20, "lines": []}]
    s["trips"] += [trip(f"o{i}", f"2026-10-{i + 1:02}T12:00:00+02:00", "Aldi", [ln("mak", 1, "szt", 1)]) for i in range(20)]
    s["trips"] += [trip("t1", "2026-11-18T17:20:00+01:00", None, [ln("mak")]),
                   trip("t2", "2026-12-12T09:40:00+01:00", "<b>Sklep</b>", [ln("masło", 2, "szt", 5), ln("ser", 1, "szt", -0.01)], "r2"),
                   trip("t3", "2026-12-28T11:30:00+01:00", None, [ln("masło", 4, "szt", 3.25), ln("twaróg", 200, "g", 8.49), ln("mleko", 2, "l", 4.50), ln(long_name)], "r1")]
    start, before = len(srv.log), json.dumps(s, sort_keys=True)
    menu("Historia"); until(lambda: q(".pr").count() == 23, "all trips")
    rows = q(".pr").all_inner_texts()
    check("Lidl" in rows[0] and "28.12, 11:30 · 4 produkty" in rows[0] and "120,50 zł" in rows[0] and "≈" not in rows[0], f"trip with a receipt {rows[0]!r}")
    check("<b>Sklep</b>" in rows[1] and "≈ 10,00 zł" in rows[1], f"unrelated receipt and negative price skipped, HTML is text {rows[1]!r}")
    check("Bez nazwy sklepu" in rows[2] and "—" in rows[2], "trip without prices and store")
    heads = q(".sheet .sect").all_inner_texts()
    check([h.split("\n")[0] for h in heads] == ["Grudzień 2026", "Listopad 2026", "Październik 2026"], f"months {heads}")
    check("2 wizyty · ≈ 130,50 zł" in heads[0].replace("\xa0", " ") and "1 wizyta" in heads[1] and "zł" not in heads[1], "monthly totals")
    check("2500" not in q(".sheet-b").inner_text(), "old wrong estimate not visible")
    fits(); shot("02-lista")
    q(".pr").first.click(); until(lambda: "Z paragonu" in q(".sheet-b").inner_text(), "details with a receipt")
    text = q(".sheet-b").inner_text().replace("\xa0", " ")
    check("13,00 zł" in text and "200 g" in text and "1698" not in text and long_name in text and "28.12.2026" in q(".sheet-h").inner_text(), "trip items")
    fits(); shot("03-paragon")
    q('.sheet-h button[aria-label="Wstecz"]').click(); check(q(".pr").count() == 23, "back: list without waiting")
    q(".pr").nth(1).click(); until(lambda: "1 z 2 produktów z ceną" in q(".sheet-b").inner_text(), "details with an estimate"); fits(); shot("04-szacunek")
    q('.sheet-h button[aria-label="Wstecz"]').click()
    q(".pr").last.scroll_into_view_if_needed(); top = q(".sheet-b").evaluate("e => e.scrollTop")
    q(".pr").last.click(); q('.sheet-h button[aria-label="Wstecz"]').click()
    back = q(".sheet-b").evaluate("e => e.scrollTop"); check(top > 0 and abs(back - top) < 3, f"back: same place {top} {back}")
    q('.sheet-h button[aria-label="Wstecz"]').click(); check(q(".menu-item").count() == 4, "back from the list: menu"); close()

    # trip removed while it is being viewed
    menu("Historia"); until(lambda: q(".pr").count() == 23, "list"); gone = s["trips"].pop()
    q(".pr").first.click(); until(lambda: "nie ma już w historii" in q(".sheet-b").inner_text(), "removed trip: message"); close(); s["trips"].append(gone)

    # without prices
    s["settings"]["show_prices"] = False; srv_push(srv)
    menu("Historia"); until(lambda: q(".pr").count() == 23, "list without prices"); check("zł" not in q(".sheet-b").inner_text() and "≈" not in q(".sheet-b").inner_text(), "prices off: list without amounts")
    q(".pr").first.click(); until(lambda: "4 produkty · 11:30" in q(".sheet-b").inner_text(), "prices off: details"); check("zł" not in q(".sheet-b").inner_text(), "prices off: no amounts"); close()
    s["settings"]["show_prices"] = True; srv_push(srv)

    # English
    language("en"); menu("Shopping history"); until(lambda: q(".pr").count() == 23, "list in English")
    check("December 2026" in q(".sheet .sect").first.inner_text() and "2 trips" in q(".sheet .sect").first.inner_text(), "English headings")
    s["trips"][-1]["lines"].pop()  # custom name without a translation
    fits(); shot("05-en"); q(".pr").first.click(); until(lambda: "From receipt" in q(".sheet-b").inner_text() and "butter" in q(".sheet-b").inner_text() and "4 pcs" in q(".sheet-b").inner_text(), "details in English")
    english_only("details"); fits(); shot("06-en"); close_any(); language("pl")
    s["trips"][-1]["lines"].append(ln(long_name))
    check(changes(srv, start) == [] and json.dumps(s, sort_keys=True) == before, "viewing changes nothing")

    # wide screen and no network
    pg.set_viewport_size({"width": 1280, "height": 800}); menu("Historia"); until(lambda: q(".pr").count() == 23, "computer: list"); fits(); shot("07-komputer"); close()
    pg.set_viewport_size({"width": 412, "height": 915}); menu("Historia"); until(lambda: q(".pr").count() == 23, "412 px: list"); fits(); close()
    offline(True); menu("Historia"); until(lambda: "wymaga połączenia" in q(".sheet-b").inner_text(), "offline: message"); shot("08-offline"); close(); offline(False)

    # g in the header and in "Bought"
    now = datetime.now().astimezone()
    for text, price in (("twaróg 200 g", 8.49), ("masło 2 szt", 5.0)):
        srv.core.add_items(s, [srv.parser.parse_item(text)], srv.c.categorizer, added_by="K", now=now); s["items"][-1].update(status="bought", bought_at=now.isoformat(), price_unit=price)
    srv_push(srv); until(lambda: "10,00" in q(".foot .sum").inner_text() and "(1/2" in q(".foot .sum").inner_text(), "Bought: grams not in the total")
    check("10,00" in q(".hdr-sum").inner_text(), "header: grams not in the total"); shot("09-gramy")
    q(".foot .btn").click(); sheet_btn("Zapisz"); until(lambda: s["trips"][-1]["id"].startswith("t_"), "shopping finished")
    tab("Kupione"); q(".empty .btn").click(); until(lambda: "≈ 10,00" in q(".pr").first.inner_text().replace("\xa0", " "), "new trip in the history at once")


LS_AUTH = "koszyk-app-auth-v1"
if __name__ == "__main__":
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Static)
    PORT = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    server = Server()
    server.seed()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        ctx, pg = open_app(browser, server, server.users[1 if VIEW == "roles" else 0])
        pg.set_default_timeout(5000)
        try:
            {"roles": scenario_roles, "english": scenario_english, "history": scenario_history}.get(VIEW, scenario_main)(server)
        except Exception as err:  # noqa: BLE001 - record where it stopped
            shot("blad")
            check(False, f"stopped: {str(err)[:600]}")
            import traceback
            print([f"{f.lineno}: {f.line}" for f in traceback.extract_tb(err.__traceback__) if f.filename == __file__])
        browser.close()
    print(f"--- {VIEW}: {'ALL OK' if not problems else f'{len(problems)} problems'}")
    sys.exit(bool(problems))

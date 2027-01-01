"""Checks a fresh installation in an empty Home Assistant: setup, entities, the sidebar page and the card.

  python tests/install_check.py http://127.0.0.1:8123

Use it only with a new, throwaway Home Assistant: it creates the first user and a dashboard.
"""

from __future__ import annotations

import asyncio
import json
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import websockets
from playwright.sync_api import sync_playwright

URL = sys.argv[1].rstrip("/")
CLIENT = URL + "/"


def call(path, body=None, token=None, form=False):
    data = None if body is None else urllib.parse.urlencode(body).encode() if form else json.dumps(body).encode()
    headers = {} if form or body is None else {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(URL + path, data, headers), timeout=30) as res:
        raw = res.read()
    return json.loads(raw) if raw[:1] in (b"{", b"[") else raw


def wait_for(path, seconds, token=None, ready=lambda r: True):
    end = time.time() + seconds
    while True:
        try:
            if ready(call(path, token=token)):
                return
        except (OSError, urllib.error.URLError):
            pass
        if time.time() > end:
            raise SystemExit(f"timeout: {path}")
        time.sleep(2)


async def commands(token, *messages):
    async with websockets.connect(URL.replace("http", "ws", 1) + "/api/websocket", max_size=None) as ws:
        await ws.recv()
        await ws.send(json.dumps({"type": "auth", "access_token": token}))
        assert json.loads(await ws.recv())["type"] == "auth_ok"
        out = []
        for number, message in enumerate(messages, 1):
            await ws.send(json.dumps({"id": number, **message}))
            while (reply := json.loads(await ws.recv())).get("id") != number or reply["type"] != "result":
                pass
            assert reply["success"], (message["type"], reply)
            out.append(reply["result"])
        return out


def send(coroutine):
    """In a separate thread, because Playwright already runs an event loop in this one."""
    with ThreadPoolExecutor(1) as pool:
        return pool.submit(asyncio.run, coroutine).result()


def add_integration(token):
    """Adds Koszyk like a user would and checks the services and entities; returns the entry id."""
    flow = call("/api/config/config_entries/flow", {"handler": "koszyk"}, token)
    assert flow["type"] == "form", flow
    done = call(f"/api/config/config_entries/flow/{flow['flow_id']}", {}, token)
    assert done["type"] == "create_entry", done
    call("/api/services/koszyk/add_item?return_response", {"name": "milk", "qty": 2, "unit": "l"}, token)
    call("/api/services/todo/add_item", {"entity_id": "todo.koszyk", "item": "bread"}, token)
    states = {s["entity_id"]: s["state"] for s in call("/api/states", token=token) if "koszyk" in s["entity_id"]}
    print("entities", states)
    assert states == {"todo.koszyk": "2", "sensor.koszyk_to_buy": "2"}

    entries, trips, repairs = send(commands(
        token, {"type": "config_entries/get", "domain": "koszyk"}, {"type": "koszyk/trips"}, {"type": "repairs/list_issues"}))
    assert [e["state"] for e in entries] == ["loaded"] and trips == {"trips": []}
    print("repairs", [(i["domain"], i["issue_id"]) for i in repairs["issues"]])
    assert not [i for i in repairs["issues"] if "koszyk" in (i["domain"], i.get("issue_domain"))]
    return entries[0]["entry_id"]


def main():
    wait_for("/api/onboarding", 300)
    user = {"client_id": CLIENT, "name": "Test", "username": "test", "password": secrets.token_urlsafe(16), "language": "en"}
    code = call("/api/onboarding/users", user)["auth_code"]
    tokens = call("/auth/token", {"grant_type": "authorization_code", "code": code, "client_id": CLIENT}, form=True)
    token = tokens["access_token"]
    for step, body in (("core_config", {}), ("analytics", {}), ("integration", {"client_id": CLIENT, "redirect_uri": CLIENT})):
        call(f"/api/onboarding/{step}", body, token)
    wait_for("/api/config", 300, token, lambda r: r["state"] == "RUNNING")
    print("Home Assistant", call("/api/config", token=token)["version"])

    errors = []
    stored = {**tokens, "hassUrl": URL, "clientId": CLIENT, "expires": int(time.time() * 1000) + 1500000}
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")

        def open_page(width, height, path):
            page = browser.new_page(viewport={"width": width, "height": height}, locale="en-US")
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.add_init_script(f"localStorage.setItem('hassTokens', {json.dumps(json.dumps(stored))})")
            page.goto(URL + path)
            return page

        # the browser is already open when the integration is added: no reload and no dashboard needed
        page = open_page(1280, 800, "/profile")
        page.locator("#sidebar-panel-profile, ha-sidebar").first.wait_for(timeout=60000)
        page.wait_for_timeout(3000)
        assert page.locator("#sidebar-panel-koszyk").count() == 0
        entry = add_integration(token)
        page.locator("#sidebar-panel-koszyk").click(timeout=20000)
        page.locator("koszyk-panel koszyk-card .row", has_text="milk").wait_for(timeout=20000)
        assert page.locator("koszyk-panel button[aria-label='Open the sidebar']").is_hidden()
        page.screenshot(path="install-desktop.png")
        page.close()

        phone = open_page(412, 915, "/koszyk")
        try:
            card = phone.locator("koszyk-panel koszyk-card")
            card.locator(".row", has_text="milk").wait_for(timeout=60000)
            box = card.bounding_box()
            assert round(box["y"] + box["height"]) == 915, box
            assert phone.evaluate("document.scrollingElement.scrollHeight") <= 915
        finally:
            phone.screenshot(path="install-phone.png")
        phone.locator("koszyk-panel button[aria-label='Open the sidebar']").click()
        phone.locator("#sidebar-panel-koszyk").wait_for(timeout=10000)
        phone.wait_for_timeout(600)
        phone.mouse.click(400, 500)  # beside the menu: closes it
        phone.wait_for_timeout(600)
        card.locator(".row", has_text="milk").click()
        card.locator(".tab", has_text="Bought · 1").click()
        card.locator(".foot .btn", has_text="Finish shopping").click()
        card.locator(".sheet-f .btn", has_text="Save").click()
        card.locator(".tab", has_text="Bought · 0").click()
        card.locator(".empty .btn", has_text="Shopping history").click()
        card.locator(".sheet .pr", has_text="1 product").wait_for(timeout=10000)
        phone.screenshot(path="install-history.png")

        # the card on an ordinary dashboard still works
        view = {"title": "Shopping", "path": "koszyk", "type": "panel", "cards": [{"type": "custom:koszyk-card"}]}
        send(commands(
            token, {"type": "lovelace/dashboards/create", "url_path": "test-shopping", "title": "Shopping", "mode": "storage"},
            {"type": "lovelace/config/save", "url_path": "test-shopping", "config": {"views": [view]}}))
        board = open_page(412, 915, "/test-shopping/koszyk")
        board.locator("koszyk-card .row", has_text="bread").wait_for(timeout=60000)
        browser.close()

    def panels():
        return send(commands(token, {"type": "get_panels"}))[0]

    for show in (False, True):
        send(commands(token, {"type": "koszyk/settings/update", "settings": {"sidebar_panel": show}}))
        time.sleep(1)
        assert ("koszyk" in panels()) is show, show
    call(f"/api/config/config_entries/entry/{entry}/reload", {}, token)
    assert panels()["koszyk"]["title"] == "Shopping"
    remove = urllib.request.Request(f"{URL}/api/config/config_entries/entry/{entry}", method="DELETE", headers={"Authorization": f"Bearer {token}"})
    urllib.request.urlopen(remove, timeout=30).read()
    assert "koszyk" not in panels()
    assert not errors, errors
    print("OK")


if __name__ == "__main__":
    main()

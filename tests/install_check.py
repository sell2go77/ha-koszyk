"""Checks a fresh installation in an empty Home Assistant: setup, entities, commands and the card on a dashboard.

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

    flow = call("/api/config/config_entries/flow", {"handler": "koszyk"}, token)
    assert flow["type"] == "form", flow
    done = call(f"/api/config/config_entries/flow/{flow['flow_id']}", {}, token)
    assert done["type"] == "create_entry", done
    call("/api/services/koszyk/add_item?return_response", {"name": "milk", "qty": 2, "unit": "l"}, token)
    call("/api/services/todo/add_item", {"entity_id": "todo.koszyk", "item": "bread"}, token)
    states = {s["entity_id"]: s["state"] for s in call("/api/states", token=token) if "koszyk" in s["entity_id"]}
    print("entities", states)
    assert states == {"todo.koszyk": "2", "sensor.koszyk_to_buy": "2"}

    view = {"title": "Shopping", "path": "koszyk", "type": "panel", "cards": [{"type": "custom:koszyk-card"}]}
    entries, trips, repairs, *_ = asyncio.run(commands(
        token, {"type": "config_entries/get", "domain": "koszyk"}, {"type": "koszyk/trips"}, {"type": "repairs/list_issues"},
        {"type": "lovelace/dashboards/create", "url_path": "test-shopping", "title": "Shopping", "mode": "storage"},
        {"type": "lovelace/config/save", "url_path": "test-shopping", "config": {"views": [view]}}))
    assert [e["state"] for e in entries] == ["loaded"] and trips == {"trips": []}
    print("repairs", [(i["domain"], i["issue_id"]) for i in repairs["issues"]])
    assert not [i for i in repairs["issues"] if "koszyk" in (i["domain"], i.get("issue_domain"))]

    errors = []
    stored = {**tokens, "hassUrl": URL, "clientId": CLIENT, "expires": int(time.time() * 1000) + 1500000}
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")
        page = browser.new_page(viewport={"width": 412, "height": 915}, locale="en-US")
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.add_init_script(f"localStorage.setItem('hassTokens', {json.dumps(json.dumps(stored))})")
        page.goto(f"{URL}/test-shopping/koszyk")
        card = page.locator("koszyk-card")
        try:
            card.locator(".row", has_text="milk").wait_for(timeout=60000)
        finally:
            print("page", page.url, "cards", card.count(), "errors", errors)
            page.screenshot(path="install-list.png")
        card.locator(".row", has_text="milk").click()
        card.locator(".tab", has_text="Bought · 1").click()
        card.locator(".foot .btn", has_text="Finish shopping").click()
        card.locator(".sheet-f .btn", has_text="Save").click()
        card.locator(".tab", has_text="Bought · 0").click()
        card.locator(".empty .btn", has_text="Shopping history").click()
        card.locator(".sheet .pr", has_text="1 product").wait_for(timeout=10000)
        page.screenshot(path="install-history.png")
        browser.close()
    assert not errors, errors
    print("OK")


if __name__ == "__main__":
    main()

/*
 * "Koszyk offline": a standalone app (PWA) with the same <koszyk-card>, working outside Home Assistant.
 *
 *  - Login: the Home Assistant OAuth flow (/auth/authorize → /auth/token), own tokens in localStorage.
 *    Tokens are removed only when the server rejects them, never because there is no network.
 *  - Connection: a minimal Home Assistant WebSocket client (what the card uses: subscribeMessage, sendMessagePromise,
 *    ready/disconnected events, connected). Automatic reconnecting and a ping that detects a dead connection.
 *  - Offline: the card shows the last snapshot from localStorage and queues changes; the service worker (sw.js) serves
 *    the app files without a network.
 *  - User data only through textContent (no innerHTML).
 */
(() => {
  "use strict";

  const ORIGIN = location.origin;
  const APP_DIR = "/koszyk_files/app/";
  const APP_URL = ORIGIN + APP_DIR + "index.html";
  const CLIENT_ID = ORIGIN + APP_DIR;
  const LS_AUTH = "koszyk-app-auth-v1";
  const LS_STATE = "koszyk-app-oauth-state";
  const PING_EVERY_MS = 20000;
  const PING_TIMEOUT_MS = 8000;
  const CONNECTION_LOST = { code: 3, message: "Connection lost" };

  const STRINGS_PL = {
    title: "Koszyk",
    loginLead: "Zaloguj się kontem Home Assistanta. Lista zostanie zapamiętana w telefonie i będzie dostępna także bez internetu.",
    loginButton: "Zaloguj się",
    loginOffline: "Brak połączenia z Home Assistantem. Zaloguj się, gdy telefon będzie online (np. w domu lub przez Tailscale).",
    loginFailed: "Logowanie nie powiodło się",
    insecure: "Tryb offline wymaga adresu HTTPS (np. https://…ts.net). Ten adres działa tylko z połączeniem.",
    error: "Błąd",
  };
  const STRINGS_EN = {
    title: "Koszyk",
    loginLead: "Log in with your Home Assistant account. The list is saved on this device and stays available without internet.",
    loginButton: "Log in",
    loginOffline: "No connection to Home Assistant. Log in when this device is online (e.g. at home or through a VPN).",
    loginFailed: "Login failed",
    insecure: "Offline mode needs an HTTPS address. This address works only with a connection.",
    error: "Error",
  };

  /* The card chooses the language (the switch in its menu or the phone language). */
  let STRINGS;
  function syncLanguage() {
    const lang = customElements.get("koszyk-card").language === "pl" ? "pl" : "en";
    STRINGS = lang === "pl" ? STRINGS_PL : STRINGS_EN;
    document.documentElement.lang = lang;
  }
  window.addEventListener("koszyk-language", syncLanguage);
  syncLanguage();

  /* ------------------------------------------------------------ replacement icons (there is no <ha-icon> outside Home Assistant) */

  const GLYPHS = {
    "mdi:arrow-left": "←", "mdi:camera-outline": "📷", "mdi:cart-check": "✓", "mdi:check-circle": "✔",
    "mdi:chevron-down": "▾", "mdi:clipboard-text-outline": "📋", "mdi:close": "✕", "mdi:cog-outline": "⚙",
    "mdi:creation": "✨", "mdi:dots-horizontal": "⋯", "mdi:file-image-outline": "🖼", "mdi:pencil-outline": "✎",
    "mdi:receipt-text-outline": "🧾", "mdi:refresh": "↻", "mdi:shape-outline": "◆", "mdi:tag-outline": "🏷",
    "mdi:food-apple": "🍎", "mdi:baguette": "🥖", "mdi:cheese": "🧀", "mdi:food-drumstick": "🍗", "mdi:fish": "🐟",
    "mdi:food-takeout-box": "🥡", "mdi:snowflake": "❄", "mdi:pasta": "🍝", "mdi:bowl-mix": "🥣", "mdi:jar": "🫙",
    "mdi:shaker-outline": "🧂", "mdi:bread-slice": "🍞", "mdi:candy": "🍬", "mdi:coffee": "☕", "mdi:bottle-soda": "🥤",
    "mdi:glass-wine": "🍷", "mdi:spray-bottle": "🧴", "mdi:paper-roll": "🧻", "mdi:lotion-outline": "🧼",
    "mdi:baby-bottle-outline": "🍼", "mdi:paw": "🐾", "mdi:pill": "💊", "mdi:home-outline": "🏠",
    "mdi:help-circle-outline": "❔", "mdi:cart-plus": "🛒", "mdi:microphone": "🎤", "mdi:format-list-bulleted": "☰",
    "mdi:plus": "+", "mdi:chevron-right": "›", "mdi:alert-outline": "⚠", "mdi:check": "✓", "mdi:translate": "🌐", "mdi:history": "🕘",
  };

  if (!customElements.get("ha-icon")) {
    customElements.define("ha-icon", class extends HTMLElement {
      static get observedAttributes() { return ["icon"]; }
      connectedCallback() { this._paint(); }
      attributeChangedCallback() { this._paint(); }
      _paint() {
        this.style.cssText = "display:inline-flex;align-items:center;justify-content:center;line-height:1;"
          + "font-size:calc(var(--mdc-icon-size, 20px) * .9);min-width:1em;font-style:normal";
        this.textContent = GLYPHS[this.getAttribute("icon")] || "";
      }
    });
  }

  /* ------------------------------------------------------------ authentication */

  class AuthRejected extends Error {}

  function loadAuth() {
    try { return JSON.parse(localStorage.getItem(LS_AUTH)); } catch (e) { return null; }
  }

  function saveAuth(auth) {
    localStorage.setItem(LS_AUTH, JSON.stringify(auth));
  }

  async function tokenRequest(params) {
    const body = new URLSearchParams({ client_id: CLIENT_ID, ...params });
    const resp = await fetch(ORIGIN + "/auth/token", { method: "POST", body, credentials: "same-origin" });
    if (resp.status === 400 || resp.status === 401 || resp.status === 403) throw new AuthRejected(`HTTP ${resp.status}`);
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    return resp.json();
  }

  let auth = loadAuth();

  async function accessToken() {
    if (!auth) throw new AuthRejected("no auth");
    if (!auth.expires || Date.now() < auth.expires - 60000) return auth.access_token;
    if (!auth.refresh_token) throw new AuthRejected("expired");
    const data = await tokenRequest({ grant_type: "refresh_token", refresh_token: auth.refresh_token });
    auth = { ...auth, access_token: data.access_token, expires: Date.now() + data.expires_in * 1000 };
    saveAuth(auth);
    return auth.access_token;
  }

  function startLogin() {
    const state = Array.from(crypto.getRandomValues(new Uint8Array(12)), (b) => b.toString(16).padStart(2, "0")).join("");
    localStorage.setItem(LS_STATE, state);
    const params = new URLSearchParams({ response_type: "code", client_id: CLIENT_ID, redirect_uri: APP_URL, state });
    location.href = ORIGIN + "/auth/authorize?" + params;
  }

  async function finishLogin(query) {
    const expected = localStorage.getItem(LS_STATE);
    localStorage.removeItem(LS_STATE);
    history.replaceState(null, "", APP_URL);
    if (!expected || query.get("state") !== expected) throw new Error("state");
    const data = await tokenRequest({ grant_type: "authorization_code", code: query.get("code") });
    auth = {
      access_token: data.access_token, refresh_token: data.refresh_token,
      expires: Date.now() + data.expires_in * 1000,
    };
    saveAuth(auth);
  }

  /* ------------------------------------------------------------ WebSocket connection (a subset of the Home Assistant API) */

  class Connection extends EventTarget {
    constructor(onRejected) {
      super();
      this.connected = false;
      this._onRejected = onRejected;
      this._socket = null;
      this._nextId = 1;
      this._pending = new Map(); // id -> {resolve, reject}
      this._subs = new Set(); // {msg, callback, id, ready, resolve, reject}
      this._attempt = 0;
      this._timer = null;
      this._pingTimer = null;
    }

    start() {
      window.addEventListener("online", () => this._kick());
      window.addEventListener("offline", () => this._drop());
      document.addEventListener("visibilitychange", () => { if (!document.hidden) this._kick(); });
      this._open();
    }

    _kick() {
      if (this.connected || this._socket || this._opening) return;
      clearTimeout(this._timer);
      this._open();
    }

    _schedule() {
      clearTimeout(this._timer);
      const delay = Math.min(30000, 1000 * 2 ** Math.min(this._attempt++, 5));
      this._timer = setTimeout(() => this._open(), delay);
    }

    async _open() {
      if (this._socket || this._opening) return; // "online" and returning to the screen can come at the same time
      this._opening = true;
      let token;
      try {
        token = await accessToken();
      } catch (err) {
        this._opening = false;
        if (err instanceof AuthRejected) { this._onRejected(); return; }
        this._schedule(); // no network: try later
        return;
      }
      let socket;
      try {
        socket = new WebSocket(ORIGIN.replace(/^http/, "ws") + "/api/websocket");
      } catch (err) {
        this._opening = false;
        this._schedule();
        return;
      }
      this._socket = socket;
      this._opening = false;
      socket.onmessage = (ev) => {
        let msg;
        try { msg = JSON.parse(ev.data); } catch (e) { return; }
        this._onMessage(socket, msg, token);
      };
      socket.onclose = () => { if (this._socket === socket) this._closed(); };
      socket.onerror = () => {};
    }

    _onMessage(socket, msg, token) {
      if (msg.type === "auth_required") {
        socket.send(JSON.stringify({ type: "auth", access_token: token }));
      } else if (msg.type === "auth_invalid") {
        if (auth && auth.refresh_token) {
          auth = { ...auth, expires: 1 }; // force a token refresh on the next attempt
          saveAuth(auth);
          this._drop();
        } else {
          this._drop(false);
          this._onRejected();
        }
      } else if (msg.type === "auth_ok") {
        this.connected = true;
        this._attempt = 0;
        for (const sub of this._subs) this._sendSubscribe(sub);
        this._startPing();
        this.dispatchEvent(new Event("ready"));
      } else if (msg.type === "result") {
        const waiter = this._pending.get(msg.id);
        if (waiter) {
          this._pending.delete(msg.id);
          if (msg.success) waiter.resolve(msg.result);
          else waiter.reject(msg.error || { code: "unknown_error", message: STRINGS.error });
        }
      } else if (msg.type === "event") {
        for (const sub of this._subs) if (sub.id === msg.id) sub.callback(msg.event);
      } else if (msg.type === "pong") {
        const waiter = this._pending.get(msg.id);
        if (waiter) { this._pending.delete(msg.id); waiter.resolve(); }
      }
    }

    _send(msg) {
      if (!this.connected || !this._socket) return Promise.reject(CONNECTION_LOST);
      const id = this._nextId++;
      return new Promise((resolve, reject) => {
        this._pending.set(id, { resolve, reject });
        try {
          this._socket.send(JSON.stringify({ ...msg, id }));
        } catch (err) {
          this._pending.delete(id);
          reject(CONNECTION_LOST);
        }
      });
    }

    sendMessagePromise(msg) {
      return this._send(msg);
    }

    _sendSubscribe(sub) {
      const id = this._nextId++;
      sub.id = id;
      this._pending.set(id, {
        resolve: () => { if (!sub.ready) { sub.ready = true; sub.resolve(sub.unsubscribe); } },
        reject: (err) => { this._subs.delete(sub); if (!sub.ready) sub.reject(err); },
      });
      try { this._socket.send(JSON.stringify({ ...sub.msg, id })); } catch (e) { /* repeated after connecting */ }
    }

    subscribeMessage(callback, msg) {
      // The promise resolves only after subscribing; without a network it stays pending (the card shows the saved copy).
      return new Promise((resolve, reject) => {
        const sub = { msg, callback, id: null, ready: false, resolve, reject };
        sub.unsubscribe = async () => {
          this._subs.delete(sub);
          if (this.connected && sub.id) {
            try { await this._send({ type: "unsubscribe_events", subscription: sub.id }); } catch (e) { /* does not matter */ }
          }
        };
        this._subs.add(sub);
        if (this.connected) this._sendSubscribe(sub);
      });
    }

    _startPing() {
      clearInterval(this._pingTimer);
      this._pingTimer = setInterval(() => {
        if (!this.connected) return;
        const timeout = setTimeout(() => this._drop(), PING_TIMEOUT_MS);
        this._send({ type: "ping" }).then(() => clearTimeout(timeout), () => clearTimeout(timeout));
      }, PING_EVERY_MS);
    }

    /** Closes the socket without waiting for TCP (a dead mobile connection can hang for minutes). */
    _drop(reconnect = true) {
      const socket = this._socket;
      if (!socket) return;
      socket.onclose = null;
      socket.onmessage = null;
      try { socket.close(); } catch (e) { /* already closed */ }
      this._closed(reconnect);
    }

    _closed(reconnect = true) {
      const wasConnected = this.connected;
      this.connected = false;
      this._socket = null;
      clearInterval(this._pingTimer);
      for (const waiter of this._pending.values()) waiter.reject(CONNECTION_LOST);
      this._pending.clear();
      for (const sub of this._subs) sub.id = null;
      if (wasConnected) this.dispatchEvent(new Event("disconnected"));
      if (reconnect) this._schedule();
    }
  }

  /* ------------------------------------------------------------ screens */

  function el(tag, props, ...children) {
    const node = document.createElement(tag);
    Object.assign(node, props || {});
    node.append(...children);
    return node;
  }

  function showLogin(message) {
    document.querySelectorAll("koszyk-card, .screen").forEach((n) => n.remove());
    const online = navigator.onLine !== false;
    const button = el("button", { type: "button", textContent: STRINGS.loginButton, disabled: !online });
    button.addEventListener("click", startLogin);
    window.addEventListener("online", () => { button.disabled = false; }, { once: true });
    document.body.append(el("div", { className: "screen" },
      el("img", { src: "icon-192.png", alt: "" }),
      el("h1", { textContent: STRINGS.title }),
      el("p", { textContent: message || (online ? STRINGS.loginLead : STRINGS.loginOffline) }),
      button,
      window.isSecureContext ? "" : el("p", { textContent: STRINGS.insecure }),
    ));
  }

  function showCard() {
    const conn = new Connection(() => {
      auth = null;
      localStorage.removeItem(LS_AUTH);
      showLogin();
    });
    const hass = {
      connection: conn,
      states: {},
      user: null,
      fetchWithAuth: async (path, init = {}) => {
        const headers = new Headers(init.headers || {});
        headers.set("Authorization", "Bearer " + await accessToken());
        return fetch(ORIGIN + path, { ...init, headers });
      },
    };
    conn.addEventListener("ready", () => {
      conn.sendMessagePromise({ type: "auth/current_user" }).then((user) => { hass.user = user; }, () => {});
    });
    const card = document.createElement("koszyk-card");
    card.setConfig({});
    card.isPanel = true;
    card.hass = hass;
    card.toggleAttribute("offline", true); // until the first connection
    document.body.append(card);
    conn.start();
  }

  /* ------------------------------------------------------------ start */

  async function main() {
    if ("serviceWorker" in navigator && window.isSecureContext) {
      navigator.serviceWorker.register("sw.js").catch((err) => console.warn("Koszyk: service worker", err));
    }
    const query = new URLSearchParams(location.search);
    if (query.has("code")) {
      try {
        await finishLogin(query);
      } catch (err) {
        showLogin(STRINGS.loginFailed);
        return;
      }
    }
    if (!auth) {
      showLogin();
      return;
    }
    showCard();
  }

  main();
})();

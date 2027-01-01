/*
 * "Koszyk offline" service worker. Scope: /koszyk_files/app/ (does not collide with the Home Assistant worker).
 * Caches only the app files (no data). Strategy: network first (up to 3 s), then the cached copy.
 * /api and /auth requests never go to the cache.
 */
const CACHE = "koszyk-app-v7";
const SHELL = [
  "index.html", "app.js", "manifest.json", "icon-180.png", "icon-192.png", "icon-512.png",
  "/koszyk_files/koszyk-card.js",
];
const NETWORK_TIMEOUT_MS = 3000;

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k.startsWith("koszyk-app-") && k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin || !url.pathname.startsWith("/koszyk_files/")) return;
  event.respondWith(networkFirst(event, url));
});

async function networkFirst(event, url) {
  const cache = await caches.open(CACHE);
  const key = new Request(url.origin + url.pathname); // without ?code=…, ?v=…
  const network = fetch(event.request).then((resp) => {
    if (resp.ok) return cache.put(key, resp.clone()).then(() => resp);
    return resp;
  });
  event.waitUntil(network.catch(() => {}));
  try {
    return await Promise.race([
      network,
      new Promise((_, reject) => setTimeout(() => reject(new Error("timeout")), NETWORK_TIMEOUT_MS)),
    ]);
  } catch (err) {
    const hit = await cache.match(key);
    if (hit) return hit;
    if (event.request.mode === "navigate") {
      const shell = await cache.match(new Request(url.origin + "/koszyk_files/app/index.html"));
      if (shell) return shell;
    }
    return Response.error();
  }
}

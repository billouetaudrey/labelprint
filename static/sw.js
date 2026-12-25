const CACHE_NAME = "labelprint-v1.8.1";
const SHELL_ASSETS = [
  "/static/css/style.css",
  "/static/js/app.js",
  "/manifest.json",
  "/static/icons/icon-192.png",
  "/static/icons/icon-512.png"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(SHELL_ASSETS)).catch(() => {})
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  // Never intercept POST/PUT/DELETE (e.g. /share-target, /login, /api/*)
  if (req.method !== "GET") {
    return;
  }

  const url = new URL(req.url);
  if (
    url.pathname.startsWith("/api/") ||
    url.pathname === "/share-target" ||
    url.pathname === "/login" ||
    url.pathname === "/logout"
  ) {
    return;
  }

  event.respondWith(
    fetch(req)
      .then((res) => {
        if (
          res &&
          res.status === 200 &&
          url.origin === self.location.origin &&
          url.pathname.startsWith("/static/")
        ) {
          const clone = res.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(req, clone));
        }
        return res;
      })
      .catch(() => caches.match(req))
  );
});

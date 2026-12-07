// Nova Sl: uygulama kabuğunu önbelleğe alır; API istekleri her zaman bilgisayara gider.
const KABUK = "novasl-kabuk-v2";
self.addEventListener("install", e => { e.waitUntil(caches.open(KABUK).then(c => c.addAll(["/m/", "/manifest.webmanifest", "/ikon-192.png"]))); self.skipWaiting(); });
self.addEventListener("activate", e => { e.waitUntil(caches.keys().then(k => Promise.all(k.filter(x => x !== KABUK).map(x => caches.delete(x))))); self.clients.claim(); });
self.addEventListener("fetch", e => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.pathname.startsWith("/api/")) return;
  e.respondWith(fetch(e.request).then(r => { const k = r.clone(); caches.open(KABUK).then(c => c.put(e.request, k)); return r; })
                                .catch(() => caches.match(e.request)));
});

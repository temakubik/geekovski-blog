/* GEEKOVSKI · service worker
   Задача — не «офлайн-сайт целиком», а установка приложения и быстрый повторный
   запуск: HTML отдаём из сети (чтобы читатель всегда видел свежую версию),
   статику (шрифты, картинки, CSS) кэшируем надолго. */

// v4: статику кэшируем «сначала кэш», поэтому заменённая фотография под тем же
// именем оставалась у читателя прежней (кот в очках вместо кота на полке).
// Номер версии — единственный способ выкинуть старые файлы у тех, кто уже
// установил приложение; при замене любой картинки или шрифта поднимать.
const VERSION = "geekovski-v16";
const STATIC_CACHE = `${VERSION}-static`;
const PAGE_CACHE = `${VERSION}-pages`;

const OFFLINE_URL = "/offline.html";

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(STATIC_CACHE).then((cache) =>
      cache.addAll([
        OFFLINE_URL,
        "/assets/theme.css?v=c5b4551286d1",
        "/assets/img/app-icon-512.png",
        "/assets/img/favicon.svg",
      ]).catch(() => undefined)
    ).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    Promise.all([
      caches.keys().then((keys) =>
        Promise.all(keys.filter((k) => !k.startsWith(VERSION)).map((k) => caches.delete(k)))
      ),
      self.registration.navigationPreload
        ? self.registration.navigationPreload.enable().catch(() => undefined)
        : Promise.resolve(),
    ]).then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  // статика: stale-while-revalidate — отдаём мгновенно из кэша и тихо обновляем в фоне
  if (/\.(css|js|woff2?|ttf|png|jpe?g|webp|svg|ico)$/i.test(url.pathname)) {
    event.respondWith(
      caches.open(STATIC_CACHE).then((cache) =>
        cache.match(request).then((hit) => {
          const network = fetch(request)
            .then((res) => {
              if (res.ok) cache.put(request, res.clone());
              return res;
            })
            .catch(() => hit || Response.error());
          return hit && hit.ok ? hit : network;
        })
      )
    );
    return;
  }

  // страницы: navigationPreload ускоряет сетевой ответ, при обрыве — последняя копия
  if (request.mode === "navigate") {
    event.respondWith(
      Promise.resolve(event.preloadResponse)
        .then((preloaded) => preloaded || fetch(request))
        .then((res) => {
          if (res && res.ok) {
            const copy = res.clone();
            caches.open(PAGE_CACHE).then((c) => c.put(request, copy));
          }
          return res;
        })
        .catch(() =>
          caches.match(request).then((hit) => hit || caches.match(OFFLINE_URL))
        )
    );
  }
});

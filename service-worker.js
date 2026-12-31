.
// FARMER TO MARKET PLATFORM
// Service Worker for Offline Support

const CACHE_NAME = "farmer-market-v1";

const FILES_TO_CACHE = [
    "./",
    "./index.html",
    "./manifest.json",
    "./css/style.css",
    "./js/script.js",
    "./js/language.js",
    "./images/farm.jpg",
    "./images/farm2.jpg"
];

// Install Service Worker
self.addEventListener("install", event => {

    event.waitUntil(
        caches.open(CACHE_NAME)
        .then(cache => {
            return cache.addAll(FILES_TO_CACHE);
        })
    );

    self.skipWaiting();
});

// Activate Service Worker
self.addEventListener("activate", event => {

    event.waitUntil(
        caches.keys().then(keys => {
            return Promise.all(
                keys.map(key => {
                    if (key !== CACHE_NAME) {
                        return caches.delete(key);
                    }
                })
            );
        })
    );

    self.clients.claim();
});

// Fetch files from cache when offline
self.addEventListener("fetch", event => {

    event.respondWith(
        caches.match(event.request)
        .then(response => {

            if (response) {
                return response;
            }

            return fetch(event.request);

        })
        .catch(() => {
            return caches.match("./index.html");
        })
    );

});
```
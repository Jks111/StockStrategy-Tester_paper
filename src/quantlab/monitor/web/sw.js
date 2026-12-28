// Cache only the public interface. Never intercept or store snapshot responses.
const version = 'quantlab-shell-v2';
const shell = ['/', '/style.css', '/app.js', '/manifest.webmanifest', '/icon.png'];
self.addEventListener('install', e => e.waitUntil(
  caches.open(version).then(cache => cache.addAll(shell))
));
self.addEventListener('activate', e => e.waitUntil(
  caches.keys().then(keys => Promise.all(keys
    .filter(key => key.startsWith('quantlab-shell-') && key !== version)
    .map(key => caches.delete(key))))
));
self.addEventListener('fetch', e => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.origin !== self.location.origin ||
      url.search || !shell.includes(url.pathname)) return;
  e.respondWith(fetch(e.request).catch(async () => (await caches.open(version)).match(url.pathname)));
});

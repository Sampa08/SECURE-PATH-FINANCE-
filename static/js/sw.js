/*
 * Service Worker — Secure Path Finance
 *
 * SECURITY POLICY:
 *   - Only UI shell assets are cached (CSS, JS, fonts, icons).
 *   - Loan data, user data, media files, and API responses are NEVER cached.
 *   - Any request to /accounts/, /loans/, /media/, /dashboard/, /repayments/,
 *     /collateral/ bypasses the cache entirely.
 */

'use strict';

const CACHE_NAME = 'spf-shell-v2';

// Assets safe to cache (UI shell only)
const SHELL_ASSETS = [
  'https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css',
  'https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js',
  'https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.3/font/bootstrap-icons.min.css',
];

// URL prefixes that must NEVER be served from cache
const PRIVATE_PREFIXES = [
  '/accounts/',
  '/loans/',
  '/repayments/',
  '/collateral/',
  '/dashboard/',
  '/media/',
  '/admin/',
];

// ---- Install: pre-cache external shell assets ----
self.addEventListener('install', event => {
  event.waitUntil(
    caches.open(CACHE_NAME).then(cache => cache.addAll(SHELL_ASSETS))
  );
  self.skipWaiting();
});

// ---- Activate: remove old caches immediately ----
self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys().then(keys =>
      Promise.all(keys.filter(k => k !== CACHE_NAME).map(k => caches.delete(k)))
    )
  );
  self.clients.claim();
});

// ---- Fetch: network-only for private, network-first for local static, cache-first for CDN ----
self.addEventListener('fetch', event => {
  const url = new URL(event.request.url);

  // Always bypass cache for private/sensitive routes
  const isPrivate = PRIVATE_PREFIXES.some(p => url.pathname.startsWith(p));
  if (isPrivate || event.request.method !== 'GET') {
    event.respondWith(fetch(event.request));
    return;
  }

  // Network-first for same-origin static assets so UI updates always appear immediately
  if (url.origin === self.location.origin) {
    event.respondWith(
      fetch(event.request)
        .then(response => {
          if (response.ok && url.pathname.startsWith('/static/')) {
            const copy = response.clone();
            caches.open(CACHE_NAME).then(cache => cache.put(event.request, copy));
          }
          return response;
        })
        .catch(() => caches.match(event.request))
    );
    return;
  }

  // Cache-first for CDN shell assets
  event.respondWith(
    caches.match(event.request).then(cached => {
      if (cached) return cached;
      return fetch(event.request).then(response => {
        if (response.ok && url.hostname.includes('jsdelivr.net')) {
          caches.open(CACHE_NAME).then(cache => cache.put(event.request, response.clone()));
        }
        return response;
      });
    })
  );
});

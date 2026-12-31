/**
 * Service Worker — HSb SOC Operations Center PWA
 *
 * Enables:
 *  1. Push notifications (incident alerts on mobile)
 *  2. Offline app shell caching (dashboard works without network)
 *  3. Background sync (queue API calls when offline, replay when online)
 */

const CACHE_NAME = "soc-center-v1";
const APP_SHELL = [
  "/",
  "/manifest.json",
  "/logo.svg",
];

// ─── Install: cache the app shell ──────────────────────────────────────────
self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(APP_SHELL))
  );
  self.skipWaiting();
});

// ─── Activate: clean old caches ─────────────────────────────────────────────
self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key))
      )
    )
  );
  self.clients.claim();
});

// ─── Fetch: network-first for API calls, cache-first for static assets ─────
self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);

  // API calls: always try network first (don't cache API responses)
  if (url.pathname.startsWith("/v1/")) {
    event.respondWith(fetch(event.request));
    return;
  }

  // Static assets: cache-first
  event.respondWith(
    caches.match(event.request).then((cached) => {
      return cached || fetch(event.request).then((response) => {
        // Cache successful responses
        if (response.ok && response.type === "basic") {
          const clone = response.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(event.request, clone));
        }
        return response;
      }).catch(() => {
        // Offline: return cached app shell for navigation requests
        if (event.request.mode === "navigate") {
          return caches.match("/");
        }
      });
    })
  );
});

// ─── Push: display push notifications ─────────────────────────────────────
self.addEventListener("push", (event) => {
  let payload = { notification: { title: "SOC Alert", body: "New alert" } };
  try {
    payload = JSON.parse(event.data.text());
  } catch {
    // Use default payload
  }

  const { title, body, icon, badge, tag, data, actions } = payload.notification || payload;

  event.waitUntil(
    self.registration.showNotification(title || "SOC Alert", {
      body: body || "",
      icon: icon || "/logo.svg",
      badge: badge || "/logo.svg",
      tag: tag || "soc-notification",
      data: data || {},
      actions: actions || [
        { action: "acknowledge", title: "Acknowledge" },
        { action: "view", title: "View" },
      ],
      requireInteraction: true,  // don't auto-dismiss Critical alerts
      vibrate: [200, 100, 200],  // mobile vibration pattern
    })
  );
});

// ─── Notification click: deep link to the incident ─────────────────────────
self.addEventListener("notificationclick", (event) => {
  event.notification.close();

  const url = event.notification.data?.url || "/";
  const action = event.action;

  if (action === "acknowledge") {
    // Acknowledge the incident via API
    const incidentId = event.notification.data?.incident_id;
    if (incidentId) {
      fetch(`/v1/incidents/${incidentId}/acknowledge`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ acknowledged_by: "mobile-pwa" }),
      }).catch(() => {});
    }
    event.waitUntil(clients.openWindow(url));
  } else {
    // Default: open the URL
    event.waitUntil(
      clients.matchAll({ type: "window" }).then((clientList) => {
        // Focus existing window if open
        for (const client of clientList) {
          if (client.url.includes(url) && "focus" in client) {
            return client.focus();
          }
        }
        // Open new window
        if (clients.openWindow) {
          return clients.openWindow(url);
        }
      })
    );
  }
});

// ─── Background sync: replay queued API calls ─────────────────────────────
self.addEventListener("sync", (event) => {
  if (event.tag === "soc-api-queue") {
    event.waitUntil(replayQueuedRequests());
  }
});

async function replayQueuedRequests() {
  const cache = await caches.open("soc-api-queue");
  const requests = await cache.keys();
  for (const request of requests) {
    try {
      const response = await fetch(request);
      if (response.ok) {
        await cache.delete(request);
      }
    } catch {
      // Will retry on next sync
    }
  }
}

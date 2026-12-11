/* Cecil service worker: push notifications + opening the right screen.
   No offline caching on purpose: the app always loads the latest build. */

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));

self.addEventListener("push", (event) => {
  let data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch {
    data = { title: "Cecil", body: event.data ? event.data.text() : "" };
  }
  const title = data.title || "Cecil";
  event.waitUntil(
    self.registration.showNotification(title, {
      body: data.body || "",
      icon: "/brand/icon-192.png",
      badge: "/brand/icon-192.png",
      data: { url: data.url || "/inbox/" },
      tag: data.url || undefined,
      renotify: true,
    }),
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const target = new URL((event.notification.data && event.notification.data.url) || "/inbox/", self.location.origin);
  const url = target.href;
  // News alerts point at the article itself: open it on its own, never navigate Cecil away.
  if (target.origin !== self.location.origin) {
    if (target.protocol === "https:" || target.protocol === "http:") event.waitUntil(self.clients.openWindow(url));
    return;
  }
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((wins) => {
      for (const w of wins) {
        if (w.url.startsWith(self.location.origin) && "focus" in w) {
          w.navigate(url);
          return w.focus();
        }
      }
      return self.clients.openWindow(url);
    }),
  );
});

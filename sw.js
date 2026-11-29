// Overline web: this worker shows notifications, including the ones the alerts server pushes while the
// app is closed. It doesn't cache anything, so a new version of the page is picked up on the next load.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));

self.addEventListener("push", e => {
  let m = {};
  try { m = e.data ? e.data.json() : {}; } catch (x) { m = {title: "Overline", body: e.data ? e.data.text() : ""}; }
  const title = m.title || "Overline";
  e.waitUntil(self.registration.showNotification(title, {
    body: m.body || "",
    tag: m.tag || undefined,
    renotify: !!m.tag,
    icon: "icon-192.png",
    badge: "badge-96.png",
    data: {game: m.game || null}
  }));
});

self.addEventListener("notificationclick", e => {
  e.notification.close();
  const game = e.notification.data && e.notification.data.game;
  e.waitUntil(self.clients.matchAll({type: "window", includeUncontrolled: true}).then(list => {
    for (const c of list) {
      if ("focus" in c) {
        if (game) c.postMessage({open_game: game});
        return c.focus();
      }
    }
    return self.clients.openWindow(game ? "./#game=" + encodeURIComponent(game) : "./");
  }));
});

/* PulseGrid push service worker.
 *
 * Displays a notification for each push message (JSON payload shaped
 * { title, body, url } by the worker) and opens the payload URL when
 * clicked. No credentials, no network calls beyond opening the URL.
 */
self.addEventListener("push", (event) => {
  let data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch (error) {
    data = { body: event.data ? event.data.text() : "" };
  }
  const title = typeof data.title === "string" && data.title ? data.title : "PulseGrid";
  const options = {
    body: typeof data.body === "string" ? data.body : "A new alert was triggered.",
    data: {
      url: typeof data.url === "string" && data.url ? data.url : "/dashboard",
    },
  };
  event.waitUntil(self.registration.showNotification(title, options));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const target = (event.notification.data && event.notification.data.url) || "/dashboard";
  const url = new URL(target, self.registration.scope).href;
  event.waitUntil(
    self.clients
      .matchAll({ type: "window", includeUncontrolled: true })
      .then((clients) => {
        for (const client of clients) {
          if ("focus" in client) {
            client.navigate(url);
            return client.focus();
          }
        }
        return self.clients.openWindow(url);
      }),
  );
});

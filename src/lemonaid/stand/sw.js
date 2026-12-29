// The grove's service worker: it shows the server's push notifications, and a tap opens the lemon's
// page in the app, in its open window if it has one. It also keeps the phone's pages, icons and the
// libraries a lemon's page renders with, so the app opens with no network. The server's answers
// (api/) pass by it: a page keeps its own last good answer (talks.js) and draws that.
// Cache names belong to the whole origin, so each grove's are its own by scope, and a new version
// removes only that grove's older caches.
const OURS = `lemonaid-pages ${self.registration.scope} `, PAGES = `${OURS}2`;
const OWN = ["groups", "lemon", "vaults", "settings", "manifest.webmanifest", "icon.svg", "icon-192.png", "apple-touch-icon.png"];
// Each with the hash lemon.html's tag gives it, so a copy the CDN changed is refused, here as there.
const LIBRARIES = {
  "https://cdnjs.cloudflare.com/ajax/libs/marked/12.0.2/marked.min.js": "sha512-xeUh+KxNyTufZOje++oQHstlMQ8/rpyzPuM+gjMFYK3z5ILJGE7l2NvYL+XfliKURMpBIKKp1XoPN/qswlSMFA==",
  "https://cdnjs.cloudflare.com/ajax/libs/dompurify/3.1.6/purify.min.js": "sha512-jB0TkTBeQC9ZSkBqDhdmfTv1qdfbWpGE72yJ/01Srq6hEzZIz2xkz1e57p9ai7IeHMwEG7HpzG6NdptChif5Pg==",
  "https://cdnjs.cloudflare.com/ajax/libs/highlight.js/11.11.1/highlight.min.js": "sha512-EBLzUL8XLl+va/zAsmXwS7Z2B1F9HUHkZwyS/VKwh3S7T/U0nF4BaU29EP/ZSf6zgiIxYAnKLu6bJ8dqpmX5uw==",
};
const NAVIGATION_SECONDS = 8;  // long for a slow phone, short enough that the kept page shows before the person gives up
const own = url => new URL(url, self.registration.scope);
const keep = async (key, request) => {
  const r = await fetch(request);
  if (r.ok) await (await caches.open(PAGES)).put(key, r.clone());
  return r;
};
self.addEventListener("install", e => e.waitUntil((async () => {
  // One missing piece shouldn't stop the worker that shows notifications from installing.
  await Promise.allSettled([
    ...OWN.map(path => keep(own(path).href, own(path).href)),
    ...Object.entries(LIBRARIES).map(([url, integrity]) => keep(url, new Request(url, {mode: "cors", integrity}))),
  ]);
  await self.skipWaiting();
})()));
self.addEventListener("activate", e => e.waitUntil((async () => {
  for (const name of await caches.keys()) if (name.startsWith(OURS) && name !== PAGES) await caches.delete(name);
  await self.clients.claim();
})()));

// A navigation is asked for again by address, so the request is the worker's own and carries the
// device cookie. Passed on as the browser made it, Firefox leaves a `SameSite=Strict` cookie off a
// switch from another grove, and a paired browser is asked to pair. A navigation can't be answered
// with a followed redirect, so the browser is sent on to it instead.
const visit = async url => {
  const r = await fetch(url);
  return r.redirected ? Response.redirect(r.url) : r;
};

// A page from the server while it answers, so it's never behind, and the one kept when it doesn't.
// A lemon's page is one page whatever lemon it's for, and the app's start (the scope) is the groups.
self.addEventListener("fetch", e => {
  if (e.request.method !== "GET") return;

  const url = new URL(e.request.url);
  if (url.href in LIBRARIES) {  // versioned, so a kept copy is current
    const asked = new Request(url.href, {mode: "cors", integrity: LIBRARIES[url.href]});
    e.respondWith(caches.open(PAGES).then(c => c.match(url.href, {ignoreVary: true})).then(kept => kept || keep(url.href, asked)));
    return;
  }
  if (url.origin !== location.origin || !url.href.startsWith(self.registration.scope)) return;

  const path = url.pathname.slice(own(".").pathname.length);
  const key = path === "" ? "groups" : path;
  if (!OWN.includes(key)) return;

  e.respondWith((async () => {
    let pages = null, kept = null;
    try {
      pages = await caches.open(PAGES);
      kept = await pages.match(own(key).href, {ignoreVary: true});
    } catch (error) { console.warn("lemonaid: cache unavailable", error); }  // a cache miss, not a failed page
    const asked = e.request.mode === "navigate" ? visit(e.request.url) : fetch(e.request);
    const late = () => new Promise((_, refuse) => setTimeout(() => refuse(new Error("timed out")), NAVIGATION_SECONDS * 1000));
    let r;
    try {
      r = await (kept && e.request.mode === "navigate" ? Promise.race([asked, late()]) : asked);
    } catch (error) {
      if (kept) return kept;

      throw error;
    }
    // The pairing gate's hop is no page to keep: offline, it would only ask for itself again.
    if (pages && r.ok && r.type === "basic" && !r.redirected && !r.headers.get("Lemonaid-Hop") && path === key) {
      try { await pages.put(own(key).href, r.clone()); } catch (error) { console.warn("lemonaid: cache write failed", error); }
    }
    return r;
  })());
});

// Every push must show a notification, or the browser may show its own or drop the subscription.
// One for a lemon whose page is open and in view comes silently, and that page closes it once it
// has drawn the news (lemon.html).
const showing = async url => {
  const open = await self.clients.matchAll({type: "window"});
  return open.some(c => c.visibilityState === "visible" && c.url === new URL(url, self.registration.scope).href);
};

// A lemon read elsewhere, such as in the desktop inbox, closes its notification and shows nothing.
// Chrome and Firefox allow that now and then, past which Chrome shows its own notice; the server
// sends a clear only after that lemon's news, and never to Safari, which revokes (push/pusher.py).
const clear = async tag => {
  for (const n of await self.registration.getNotifications({tag})) n.close();
};

self.addEventListener("push", e => {
  let m = {};
  try { m = e.data ? e.data.json() : {}; } catch { m = {title: "lemonaid", body: e.data ? e.data.text() : ""}; }
  if (m.clear) return e.waitUntil(clear(m.clear));
  e.waitUntil(showing(m.url || "groups").then(shown => self.registration.showNotification(m.title || "lemonaid", {
    body: m.body || "",
    tag: m.tag || "",
    renotify: Boolean(m.tag) && !shown,  // a lemon's new notification replaces its last and still buzzes
    silent: shown,
    icon: "icon-192.png",
    badge: "badge.png",  // the icon's rind and segments, cut out of white
    data: {url: m.url || "groups"},
  })));
});

self.addEventListener("notificationclick", e => {
  e.notification.close();
  const url = new URL(e.notification.data && e.notification.data.url || "groups", self.registration.scope).href;
  e.waitUntil((async () => {
    const open = await self.clients.matchAll({type: "window", includeUncontrolled: true});
    const mine = open.find(c => c.url.startsWith(self.registration.scope));
    if (mine) {
      await mine.focus();
      try { await mine.navigate(url); return; } catch {}
    }
    await self.clients.openWindow(url);
  })());
});

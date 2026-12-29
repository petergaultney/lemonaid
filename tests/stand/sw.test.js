// The grove's service worker (src/lemonaid/stand/sw.js), run by `node --test`.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const script = fs.readFileSync(path.join(__dirname, "../../src/lemonaid/stand/sw.js"), "utf8");
const SCOPE = "https://grove.example/";

const worker = open => {
  const handlers = {}, shown = [], closed = [];
  const self = {
    addEventListener: (name, handler) => { handlers[name] = handler; },
    registration: {scope: SCOPE, showNotification: async (title, options) => { shown.push({title, ...options}); },
      getNotifications: async ({tag}) => [{close: () => closed.push(tag)}]},
    clients: {matchAll: async () => open},
  };
  vm.runInNewContext(script, {self, URL});
  const push = async message => {
    let done;
    handlers.push({data: {json: () => message, text: () => ""}, waitUntil: p => { done = p; }});
    await done;
  };
  return {push, shown, closed};
};

const news = {title: "Ada", body: "done", tag: "claude:ada", url: "lemon?channel=claude%3Aada"};

test("a push with the app closed shows a notification that buzzes", async () => {
  const {push, shown} = worker([]);
  await push(news);
  assert.equal(shown.length, 1);
  assert.equal(shown[0].title, "Ada");
  assert.equal(shown[0].silent, false);
  assert.equal(shown[0].renotify, true);
});

test("a push for the lemon whose page is in view still shows one, silently", async () => {
  const {push, shown} = worker([{visibilityState: "visible", url: `${SCOPE}lemon?channel=claude%3Aada`}]);
  await push(news);
  assert.equal(shown.length, 1);
  assert.equal(shown[0].silent, true);
  assert.equal(shown[0].renotify, false);
});

test("a clear for a lemon read elsewhere closes its notification and shows none", async () => {
  const {push, shown, closed} = worker([]);
  await push({clear: "claude:ada"});
  assert.equal(shown.length, 0);
  assert.deepEqual(closed, ["claude:ada"]);
});

test("the worker keeps each library the lemon page loads under the hash the page checks", () => {
  const page = fs.readFileSync(path.join(__dirname, "../../src/lemonaid/stand/lemon.html"), "utf8");
  const tags = [...page.matchAll(/<script src="(https:[^"]+)" integrity="([^"]+)" crossorigin="anonymous">/g)];
  assert.equal(tags.length, 3);
  for (const [, src, integrity] of tags) assert.ok(script.includes(`"${src}": "${integrity}"`), src);
});

const navigation = (kept, fetching, broken = {}) => {
  const handlers = {}, store = new Map(kept ? [[`${SCOPE}groups`, "kept page"]] : []);
  let puts = 0;
  const caches = {
    keys: async () => [],
    open: async () => {
      if (broken.open) throw new Error("no cache");
      return {match: async url => store.get(url), put: async (url, r) => { puts += 1; if (broken.put) throw new Error("full"); store.set(url, r); }};
    },
  };
  const self = {addEventListener: (name, handler) => { handlers[name] = handler; }, registration: {scope: SCOPE}, clients: {}};
  const quick = run => setImmediate(run);  // every deadline, passed at once
  vm.runInNewContext(script, {self, URL, caches, console, Response: {redirect: to => `to ${to}`}, setTimeout: quick, fetch: fetching, location: {origin: new URL(SCOPE).origin}});
  const get = async () => {
    let answered;
    handlers.fetch({request: {method: "GET", url: `${SCOPE}groups`, mode: "navigate"}, respondWith: p => { answered = p; }});
    return answered;
  };
  return Object.assign(get, {puts: () => puts});
};
const silent = () => new Promise(() => {});

test("a page the server doesn't answer for is shown from what was kept, after a wait", async () => {
  const get = navigation(true, silent);
  assert.equal(await get(), "kept page");
});

test("a navigation is asked for by its address, so the worker's request carries the cookie", async () => {
  for (const kept of [true, false]) {
    let given;
    const get = navigation(kept, async (...args) => { given = args; return fresh; });
    await get();
    assert.deepEqual(given, [`${SCOPE}groups`]);
  }
});

test("a navigation the server redirects sends the browser on", async () => {
  const redirected = {redirected: true, url: `${SCOPE}pair`};
  const get = navigation(false, async () => redirected);
  assert.equal(await get(), `to ${SCOPE}pair`);
});

const answer = headers => ({ok: true, type: "basic", redirected: false, headers: new Map(headers), clone() { return this; }});
const fresh = answer([]);

test("the pairing gate's hop isn't kept in place of the page", async () => {
  const get = navigation(true, async () => answer([["Lemonaid-Hop", "1"]]), {put: true});
  await get();  // `put` throws, and the worker logs what it can't write
  assert.equal(get.puts(), 0);
});

test("a cache that can't be opened is a miss, and the network's page is still shown", async () => {
  const get = navigation(false, async () => fresh, {open: true});
  assert.equal(await get(), fresh);
});

test("a page the network answered is shown even when the cache can't take it", async () => {
  const get = navigation(true, async () => fresh, {put: true});
  assert.equal(await get(), fresh);
});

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
  assert.equal(tags.length, 2);
  for (const [, src, integrity] of tags) assert.ok(script.includes(`"${src}": "${integrity}"`), src);
});

const navigation = (kept, fetching, broken = {}) => {
  const handlers = {}, store = new Map(kept ? [[`${SCOPE}groups`, "kept page"]] : []);
  const caches = {
    keys: async () => [],
    open: async () => {
      if (broken.open) throw new Error("no cache");
      return {match: async url => store.get(url), put: async (url, r) => { if (broken.put) throw new Error("full"); store.set(url, r); }};
    },
  };
  const self = {addEventListener: (name, handler) => { handlers[name] = handler; }, registration: {scope: SCOPE}, clients: {}};
  const quick = {timeout: () => AbortSignal.abort(new Error("timed out"))};  // the deadline, already passed
  vm.runInNewContext(script, {self, URL, caches, console, AbortSignal: quick, fetch: fetching, location: {origin: new URL(SCOPE).origin}});
  return async () => {
    let answered;
    handlers.fetch({request: {method: "GET", url: `${SCOPE}groups`, mode: "navigate"}, respondWith: p => { answered = p; }});
    return answered;
  };
};
const silent = async (_url, {signal}) => { signal.throwIfAborted(); await new Promise(() => {}); };

test("a page the server doesn't answer for is shown from what was kept, after a wait", async () => {
  const get = navigation(true, silent);
  assert.equal(await get(), "kept page");
});

test("a page with nothing kept has no deadline on its fetch", async () => {
  let given;
  const get = navigation(false, async (_url, options) => { given = options.signal; return {ok: false}; });
  await get();
  assert.equal(given, undefined);
});

const fresh = {ok: true, type: "basic", redirected: false, clone() { return this; }};

test("a cache that can't be opened is a miss, and the network's page is still shown", async () => {
  const get = navigation(false, async () => fresh, {open: true});
  assert.equal(await get(), fresh);
});

test("a page the network answered is shown even when the cache can't take it", async () => {
  const get = navigation(true, async () => fresh, {put: true});
  assert.equal(await get(), fresh);
});

// The prefix key's grove switch (src/lemonaid/stand/prefix.js), run by `node --test` with stand-ins
// for the browser.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const prefix = fs.readFileSync(path.join(__dirname, "../../src/lemonaid/stand/prefix.js"), "utf8");

// The page at *pathname*, with *extra* globals; returns what pressing the prefix and then `g` did.
async function pressG(pathname, extra) {
  const calls = [];
  let keydown = null;
  const store = {getItem: () => null, setItem: () => {}};
  const context = {
    location: {pathname, search: ""}, localStorage: store, sessionStorage: store,
    document: {addEventListener: (kind, handler) => { if (kind === "keydown") keydown = handler; }, referrer: ""},
    Event: class {}, CustomEvent: class {},
    groveKeys: {prefix: "`", home: "prefix", literal: "h", brief: "b"},
    grovePick: () => calls.push("picker"),
    ...extra(calls),
  };
  context.window = context;
  vm.createContext(context);
  vm.runInContext(prefix, context);
  const press = key => keydown({key, ctrlKey: false, isComposing: false, preventDefault() {}, stopImmediatePropagation() {}});
  press("`");
  press("g");
  await new Promise(resolve => setTimeout(resolve, 0));
  return calls;
}

const native = calls => ({next_grove: async () => { calls.push("native"); return true; }});

test("a lemon's page in a desktop window shows the next grove's window", async () => {
  assert.deepEqual(await pressG("/lemon", calls => ({pywebview: {api: native(calls)}})), ["native"]);
});

test("the canvas uses the window's own calls that its shim kept", async () => {
  const calls = await pressG("/grove", calls => ({groveNative: native(calls), pywebview: {api: {next_grove: () => calls.push("server")}}}));
  assert.deepEqual(calls, ["native"]);
});

test("in a browser, the canvas opens the picker rather than calling the server", async () => {
  const calls = await pressG("/grove", calls => ({groveNative: null, pywebview: {api: {next_grove: () => calls.push("server")}}}));
  assert.deepEqual(calls, ["picker"]);
});

test("a browser's phone page opens the picker", async () => {
  assert.deepEqual(await pressG("/groups", () => ({})), ["picker"]);
});

// Presses the lemonaid button on a lemon opened from the grove; *leave* runs after history.back() and may fire pagehide.
function pressHome(leave) {
  const calls = [], timers = [], heard = {};
  const store = {getItem: () => null, setItem: () => {}};
  const context = {
    location: {pathname: "/lemon", search: "", href: "http://h/lemon", origin: "http://h"}, localStorage: store, sessionStorage: store,
    document: {referrer: "http://h/grove", addEventListener() {}},
    history: {length: 3, back: () => calls.push("back")},
    addEventListener: (kind, run) => { heard[kind] = run; },
    setTimeout: run => timers.push(run) && timers.length - 1, clearTimeout: id => { timers[id] = null; },
    URL, Event: class {}, CustomEvent: class {},
  };
  context.window = context;
  vm.createContext(context);
  vm.runInContext(prefix, context);
  context.groveHome();
  leave(heard);
  timers.forEach(run => run && run());
  return {calls, href: context.location.href};
}

test("the home button goes to the grove itself when history back leaves the lemon standing", () => {
  const {calls, href} = pressHome(() => {});
  assert.deepEqual(calls, ["back"]);
  assert.equal(href, "http://h/");
});

test("the home button's fallback does not fire after the page has been left", () => {
  const {href} = pressHome(heard => heard.pagehide());
  assert.equal(href, "http://h/lemon");
});

test("the grove goes back to the brief tab a lemon was last showing", () => {
  const kept = {};
  const context = {
    location: {pathname: "/lemon", search: "?channel=claude:abc", href: "http://h/lemon?channel=claude:abc", origin: "http://h"},
    localStorage: {getItem: k => kept[k] ?? null, setItem: (k, v) => { kept[k] = v; }}, sessionStorage: {getItem: () => null, setItem() {}},
    document: {referrer: "", addEventListener() {}}, URLSearchParams, URL, Event: class {}, CustomEvent: class {},
  };
  context.window = context;
  vm.createContext(context);
  vm.runInContext(prefix, context);
  context.groveLastTab("brief");
  context.groveBack();

  assert.equal(context.location.href, "http://h/lemon?channel=claude%3Aabc&tab=brief");
});

test("a lemon page's keys act as the stand's own", async () => {
  const calls = [];
  let keydown = null;
  const context = {
    location: {pathname: "/lemon", search: ""}, localStorage: {getItem: () => null, setItem: () => {}},
    document: {addEventListener: (kind, run) => { if (kind === "keydown") keydown = run; }, referrer: ""},
    groveKeys: {prefix: "`", home: "prefix", literal: "h", brief: "b"},
    grovePick: () => calls.push("picker"),
  };
  context.window = context;
  vm.runInNewContext(prefix, context);
  context.grovePassedKeys.take({key: "g", ctrlKey: false});  // not armed
  context.grovePassedKeys.take({key: "`", ctrlKey: false});
  context.grovePassedKeys.take({key: "g", ctrlKey: false});
  context.grovePassedKeys.take({key: "`", ctrlKey: false});
  context.grovePassedKeys.drop();
  context.grovePassedKeys.take({key: "g", ctrlKey: false});

  // The stand's own prefix is not a page's to drop.
  const press = key => keydown({key, ctrlKey: false, preventDefault() {}, stopImmediatePropagation() {}});
  press("`");
  context.grovePassedKeys.drop();
  press("g");
  await new Promise(resolve => setTimeout(resolve, 0));
  assert.deepEqual(calls, ["picker", "picker"]);
});

test("a lemon's page gets the other keys after the prefix, but from its frame only ?", () => {
  const got = [];
  let keydown = null;
  const context = {
    location: {pathname: "/lemon", search: ""}, localStorage: {getItem: () => null, setItem: () => {}},
    document: {
      addEventListener: (kind, run) => { if (kind === "keydown") keydown = run; }, referrer: "",
      dispatchEvent: event => got.push(event.detail.key),
    },
    CustomEvent: class { constructor(kind, {detail} = {}) { this.detail = detail; } },
    groveKeys: {prefix: "`", home: "prefix", literal: "h", brief: "b"},
  };
  context.window = context;
  vm.runInNewContext(prefix, context);
  const press = key => keydown({key, ctrlKey: false, preventDefault() {}, stopImmediatePropagation() {}});
  const framed = key => context.grovePassedKeys.take({key, ctrlKey: false});
  press("`");
  press("t");
  for (const first of [press, framed]) {
    first("`");
    framed("X");
  }
  framed("`");
  framed("?");
  assert.deepEqual(got, ["t", "?"]);
});

// Back from a lemon's page on a phone (src/lemonaid/stand/up.js), run by `node --test`
// with stand-ins for the browser's history and storage.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const script = fs.readFileSync(path.join(__dirname, "../../src/lemonaid/stand/up.js"), "utf8");

const BLOCKS = {data: {blocks: [
  {group: "a", trees: [{lemons: [{channel: "x"}]}]},
  {group: "b", trees: [{lemons: [{channel: "y"}]}]},
]}};

function open({phone = true, via = false, state = null, referrer = "", visited = false, open: openGroup = null, kept = BLOCKS} = {}) {
  const calls = [];
  const listeners = [];
  const session = new Map(via ? [["lemonaid-via-groups", "1"]] : []);
  if (openGroup) session.set("lemonaid-group", openGroup);
  const store = (map) => ({getItem: k => map.has(k) ? map.get(k) : null, setItem: (k, v) => map.set(k, v), removeItem: k => map.delete(k)});
  const context = {
    matchMedia: () => ({matches: phone}),
    document: {referrer},
    location: {origin: "http://h", href: "http://h/lemon?channel=x", search: "?channel=x", pathname: "/lemon", reload: () => calls.push(["reload"])},
    history: {state, replaceState: (...a) => calls.push(["replace", ...a]), pushState: (...a) => calls.push(["push", ...a])},
    sessionStorage: store(session),
    localStorage: store(new Map(kept ? [["lemonaid-groups", JSON.stringify(kept)]] : [])),
    addEventListener: (name, fn) => listeners.push(fn),
    URL, URLSearchParams, encodeURIComponent, groveVisited: visited,
  };
  context.window = context;
  vm.runInNewContext(script, context);
  calls.back = () => { context.location.pathname = "/groups"; listeners.forEach(fn => fn()); };  // Back onto the group's entry
  return calls;
}

test("a lemon opened from the groups is left alone but marked", () => {
  assert.equal(JSON.stringify(open({via: true}).map(c => [c[0], c[1]])), '[["replace",{"lemonGroup":"on"}]]');
});

test("a lemon opened another way gets its group beneath it", () => {
  const calls = open();
  assert.equal(calls[0][3].href, "http://h/groups#group=a");
  assert.equal(calls[1][0], "push");
});

test("with no group known, the list of groups goes beneath", () => {
  assert.equal(open({kept: null})[0][3].href, "http://h/groups");
});

test("a page already marked, a desktop window and the grove's jump are left alone", () => {
  assert.equal(open({state: {lemonGroup: "on"}}).length, 0);
  assert.equal(open({phone: false}).length, 0);
  assert.equal(open({visited: true}).length, 0, "the page it was visited from is beneath it");
  assert.equal(open({referrer: "http://h/grove"}).length, 0);
});

test("back onto the group's entry loads its page, also after a reload kept the state", () => {
  for (const calls of [open(), open({state: {lemonGroup: "on"}})]) {
    calls.back();
    assert.equal(calls.at(-1)[0], "reload");
  }
});

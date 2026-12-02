// The groves a browser switches between (src/lemonaid/stand/groves.js), run by `node --test` with
// stand-ins for the browser.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const groves = fs.readFileSync(path.join(__dirname, "../../src/lemonaid/stand/groves.js"), "utf8");

const storage = (kept = {}) => ({
  kept,
  getItem: k => (k in kept ? kept[k] : null),
  setItem: (k, v) => { kept[k] = String(v); },
  removeItem: k => { delete kept[k]; },
});

// A page at *href* in a browser whose storage for that address holds *local*; *hopped* is what a
// pairing gate's hop kept.
function page(href, {local = {}, hopped = "", document = {readyState: "loading", addEventListener: () => {}}, window = {}} = {}) {
  const url = new URL(href);
  const replaced = [];
  const context = {
    URL, JSON, Set, Number, String, Array, encodeURIComponent, decodeURIComponent,
    location: {href, host: url.host, hostname: url.hostname, pathname: url.pathname, search: url.search, hash: url.hash},
    localStorage: storage(local),
    sessionStorage: storage(hopped ? {"lemonaid-hop-hash": hopped} : {}),
    history: {state: null, replaceState: (_, __, to) => replaced.push(to)},
    document,
    addEventListener: () => {},
    window: {groveName: "work", ...window},
  };
  vm.createContext(context);
  vm.runInContext(groves, context);
  return {api: context.window.groveGroves, context, replaced};
}

const listed = api => Array.from(api.list(), g => `${g.name} ${g.url}`);

test("a grove is added by name and address, and removed", () => {
  const {api} = page("http://work.local:8770/groups");

  assert.equal(api.add("home", "home-server:8770"), "");
  assert.equal(api.add("again", "http://work.local:8770/grove"), "That's this grove; edit it above");
  assert.deepEqual(listed(api), ["home http://home-server:8770/"]);
  api.remove("http://home-server:8770/");
  assert.deepEqual(listed(api), []);
});

test("a switch carries the list and the grove it came from in the fragment", () => {
  const {api, context} = page("http://work.local:8770/groups");
  api.add("home", "http://home-server:8770/");
  api.add("third", "http://third:8770/");

  api.open(api.list()[0]);

  const to = new URL(context.location.href);
  assert.equal(to.origin + to.pathname, "http://home-server:8770/groups");
  const carried = JSON.parse(decodeURIComponent(to.hash.slice("#groves=".length)));
  assert.deepEqual(carried.map(g => g.name), ["home", "third", "work"]);
  assert.ok(carried.every(g => g.color === ""));
});

test("the grove opened learns the others, keeps its own, and clears the fragment", () => {
  const carried = [{name: "home", url: "http://home-server:8770/"}, {name: "work", url: "http://work.local:8770/"}, {bad: 1}];
  const local = {"lemonaid-groves": JSON.stringify([{name: "work (old name)", url: "http://work.local:8770/", mine: true}])};
  const href = `http://home-server:8770/groups#groves=${encodeURIComponent(JSON.stringify(carried))}`;

  const {api, replaced} = page(href, {local});

  assert.deepEqual(listed(api), ["work (old name) http://work.local:8770/"]);
  assert.deepEqual(replaced, ["/groups"]);
});

test("a fragment kept through the pairing gate's hop is read too", () => {
  const carried = [{name: "work", url: "http://work.local:8770/"}];
  const {api, context} = page("http://home-server:8770/groups", {hopped: `#groves=${encodeURIComponent(JSON.stringify(carried))}`});

  assert.deepEqual(listed(api), ["work http://work.local:8770/"]);
  assert.equal(context.sessionStorage.getItem("lemonaid-hop-hash"), null);
});

test("the canvas switches to the other grove's canvas", () => {
  const {api, context} = page("http://work.local:8770/grove");
  api.add("home", "http://home-server:8770/");

  api.open(api.list()[0]);

  assert.ok(context.location.href.startsWith("http://home-server:8770/grove#groves="));
});

test("a later switch updates what an earlier one taught, but never what was added or edited here", () => {
  const carried = [{name: "home", url: "http://home-server:8770/", color: "#3a7bd5"}, {name: "work", url: "http://work.local:8770/"}];
  const href = `http://home-server:8770/groups#groves=${encodeURIComponent(JSON.stringify(carried))}`;

  const {api} = page(href);

  assert.equal(api.here().name, "home");
  assert.equal(api.here().color, "#3a7bd5");
  api.merge([{name: "personal", url: "http://home-server:8770/", color: "#aabbcc"}, {name: "office", url: "http://work.local:8770/"}]);
  assert.deepEqual([api.here().name, api.here().color], ["personal", "#aabbcc"]);
  assert.deepEqual(listed(api), ["office http://work.local:8770/"]);
  assert.equal(api.edit("http://home-server:8770/", "the server", "#00ff00"), "");
  api.merge([{name: "home again", url: "http://home-server:8770/"}]);
  assert.equal(api.here().name, "the server");
  api.add("third", "http://third:8770/");
  api.merge([{name: "renamed elsewhere", url: "http://third:8770/"}]);
  assert.ok(listed(api).includes("third http://third:8770/"));
});

test("a grove's name and color can be edited, and an unnamed grove goes by its host", () => {
  const {api, context} = page("http://work.local:8770/settings");
  context.window.groveName = "";
  api.add("home", "http://home-server:8770/");

  assert.equal(api.here().name, "work.local");
  assert.equal(api.edit("http://home-server:8770/", "server", "#112233"), "");
  assert.deepEqual(listed(api), ["server http://home-server:8770/"]);
  assert.equal(api.list()[0].color, "#112233");
  assert.notEqual(api.here().color, api.list()[0].color);
});

test("a grove's chosen color takes the title bar, with ink that reads on it", () => {
  const set = {};
  const local = {"lemonaid-groves": JSON.stringify([{name: "home", url: "http://home-server:8770/", color: "#112233", mine: true}])};
  const {context} = page("http://home-server:8770/settings", {local, document: {
    readyState: "complete", addEventListener: () => {}, querySelector: () => null,
    documentElement: {style: {setProperty: (k, v) => { set[k] = v; }}},
  }});

  assert.deepEqual(set, {"--grove-accent": "#112233", "--grove-ink": "#f4f6fa"});
  assert.equal(context.document.title, undefined);
});

function painted(href, local) {
  const set = {};
  page(href, {local, document: {
    readyState: "complete", addEventListener: () => {}, querySelector: () => null,
    documentElement: {style: {setProperty: (k, v) => { set[k] = v; }}},
  }});
  return set;
}

test("a grove nobody colored has its title bar in the color settings shows", () => {
  const set = painted("https://work.local:8770/groups", {});

  assert.match(set["--grove-accent"], /^#[0-9a-f]{6}$/);
  assert.equal(set["--grove-accent"], page("https://work.local:8770/groups").api.here().color);
});

test("an entry made under http colors the same grove served over https", () => {
  const local = {"lemonaid-groves": JSON.stringify([{name: "work", url: "http://work.local:8770/", color: "#3a7bd5", mine: true}])};
  const set = painted("https://work.local:8770/groups", local);
  const {api} = page("https://work.local:8770/groups", {local});

  assert.equal(set["--grove-accent"], "#3a7bd5");
  assert.deepEqual(listed(api), []);
  assert.equal(api.add("again", "http://work.local:8770/"), "That's this grove; edit it above");
});

test("an exact-address entry, then one made here, outranks an older learned alias", () => {
  const entries = (...e) => ({"lemonaid-groves": JSON.stringify(e)});
  const learned = {name: "learned", url: "http://work.local:8770/", color: "#112233", mine: false};
  const exact = {name: "chosen here", url: "https://work.local:8770/", color: "#aabbcc", mine: true};
  const alias = {name: "edited alias", url: "http://work.local:8770/", color: "#445566", mine: true};

  assert.deepEqual(painted("https://work.local:8770/groups", entries(learned, exact))["--grove-accent"], "#aabbcc");
  assert.equal(painted("https://work.local:8770/groups", entries(alias, {...exact, mine: false}))["--grove-accent"], "#aabbcc");
  assert.equal(painted("https://work.local:8770/groups", entries(learned, alias))["--grove-accent"], "#445566");
});

test("a desktop window's own groves join the list, and choosing one shows it rather than navigating", async () => {
  const shownHere = [];
  const groveNative = {
    groves: async () => [{name: "home-server:8770", url: "http://home-server:8770/"}, {name: "work.local:8770", url: "http://work.local:8770/"}, {name: "laptop", url: ""}],
    show_grove: async url => shownHere.push(url),
  };
  const {api, context} = page("http://work.local:8770/grove", {window: {groveNative}});
  api.add("home", "http://home-server:8770/");
  api.add("third", "http://third:8770/");

  const every = await api.every();

  assert.deepEqual(Array.from(every, g => [g.name, g.url, g.windowed]), [
    ["home", "http://home-server:8770/", true],
    ["third", "http://third:8770/", false],
    ["laptop", "", true],
  ]);
  await api.go(every[0]);
  await api.go(every[2]);
  assert.deepEqual(shownHere, ["http://home-server:8770/", ""]);
  assert.equal(context.location.href, "http://work.local:8770/grove");
  api.go(every[1]);
  assert.ok(context.location.href.startsWith("http://third:8770/grove#groves="));
});

test("the local window's page keeps its list where it is told, and hands on no address of its own", () => {
  let kept = null;
  const groveStore = {get: () => kept, set: text => { kept = text; }};
  const {api, context} = page("file:///Applications/lemonaid/", {window: {groveStore, groveSelf: "", groveName: "laptop"}});

  assert.equal(api.add("home", "http://home-server:8770/"), "");
  assert.deepEqual(Array.from(JSON.parse(kept), g => g.url), ["http://home-server:8770/"]);
  assert.equal(api.here().name, "laptop");
  api.open(api.list()[0]);
  const carried = JSON.parse(decodeURIComponent(new URL(context.location.href).hash.slice("#groves=".length)));
  assert.deepEqual(carried.map(g => g.url), ["http://home-server:8770/", ""]);
});

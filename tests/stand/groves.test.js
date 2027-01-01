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
function page(href, {local = {}, hopped = "", session = {}, fetch = undefined, document = {readyState: "loading", addEventListener: () => {}, querySelector: () => null, documentElement: {style: {setProperty: () => {}}}}, window = {}, states = []} = {}) {
  const url = new URL(href);
  const replaced = [], intervals = [], shows = [];
  const context = {
    URL, JSON, Set, Number, String, Array, encodeURIComponent, decodeURIComponent, URLSearchParams, fetch, AbortSignal,
    setInterval: run => intervals.push(run),
    location: {href, protocol: url.protocol, host: url.host, hostname: url.hostname, pathname: url.pathname, search: url.search, hash: url.hash},
    localStorage: storage(local),
    sessionStorage: storage(hopped ? {...session, "lemonaid-hop-hash": hopped} : {...session}),
    history: {state: null, replaceState: (to, _, at) => { states.push(to); replaced.push(at); }},
    document,
    addEventListener: (kind, run) => { if (kind === "pageshow") shows.push(run); },
    window: {groveName: "", ...window},
  };
  vm.createContext(context);
  vm.runInContext(groves, context);
  return {api: context.window.groveGroves, context, replaced, intervals, show: () => shows.forEach(run => run())};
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

test("a grove stored twice, under either scheme, is listed once and removed whole", () => {
  const local = {"lemonaid-groves": JSON.stringify([
    {name: "home", url: "http://home-server:8770/", mine: true},
    {name: "home again", url: "https://home-server:8770/"},
    {name: "home dup", url: "http://home-server:8770/"},
  ])};
  const {api} = page("http://work.local:8770/groups", {local});

  assert.equal(api.list().length, 1);
  assert.equal(api.add("x", "https://home-server:8770/"), "That grove is listed already; edit it above");
  api.remove(api.list()[0].url);
  assert.deepEqual(listed(api), []);
});

test("an alias saved here wins over one another grove taught, in either order", () => {
  for (const stored of [
    [{name: "taught", url: "http://home-server:8770/"}, {name: "mine", url: "https://home-server:8770/", mine: true}],
    [{name: "mine", url: "https://home-server:8770/", mine: true}, {name: "taught", url: "http://home-server:8770/"}],
  ]) {
    const {api} = page("http://work.local:8770/groups", {local: {"lemonaid-groves": JSON.stringify(stored)}});

    assert.deepEqual(listed(api), ["mine https://home-server:8770/"]);
  }
});

test("a switch carries the list and the grove it came from in the fragment", () => {
  const {api, context} = page("http://work.local:8770/groups", {window: {groveName: "work"}});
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

test("a switch leaves the grove whole on both sides, whatever block either was zoomed in", () => {
  const zoomed = {"lemonaid-grove-zoomed": "3", "lemonaid-group": "docs"};
  const {api, context} = page("http://maple.local:8770/grove", {});
  Object.assign(context.sessionStorage.kept, zoomed);
  api.add("cedar", "http://cedar.local:8770/");

  api.open(api.list()[0]);

  assert.deepEqual(context.sessionStorage.kept, {});

  const arrived = page("http://cedar.local:8770/grove#groves=%5B%5D", {session: {...zoomed}});
  assert.deepEqual(arrived.context.sessionStorage.kept, {});
});

test("a visit to a lemon's page keeps the zoom its grove had", () => {
  const zoomed = {"lemonaid-grove-zoomed": "3", "lemonaid-group": "docs"};
  const from = page("http://maple.local:8770/grove");
  from.api.add("cedar", "http://cedar.local:8770/");
  const visit = from.api.visiting("http://cedar.local:8770/lemon?channel=x");
  assert.ok(visit.includes("&groves=") || visit.includes("groves="));  // it carries the list, as a switch does
  const {context} = page(visit, {session: {...zoomed}});
  assert.deepEqual(context.sessionStorage.kept, zoomed);
});

test("the canvas switches to the other grove's canvas", () => {
  const {api, context} = page("http://work.local:8770/grove");
  api.add("home", "http://home-server:8770/");

  api.open(api.list()[0]);

  assert.ok(context.location.href.startsWith("http://home-server:8770/grove#groves="));
});

test("a later switch updates what an earlier one taught, but never what was added here", () => {
  const carried = [{name: "home", url: "http://home-server:8770/", color: "#3a7bd5"}, {name: "work", url: "http://work.local:8770/"}];
  const href = `http://home-server:8770/groups#groves=${encodeURIComponent(JSON.stringify(carried))}`;

  const {api} = page(href);

  assert.equal(api.here().name, "home");
  assert.equal(api.here().color, "#3a7bd5");
  api.merge([{name: "personal", url: "http://home-server:8770/", color: "#aabbcc"}, {name: "office", url: "http://work.local:8770/"}]);
  assert.deepEqual([api.here().name, api.here().color], ["personal", "#aabbcc"]);
  assert.deepEqual(listed(api), ["office http://work.local:8770/"]);
  api.add("third", "http://third:8770/");
  api.merge([{name: "renamed elsewhere", url: "http://third:8770/"}]);
  assert.ok(listed(api).includes("third http://third:8770/"));
});

test("a grove's name and color can be edited, and an unnamed grove goes by its host", async () => {
  const {api, context} = page("http://work.local:8770/settings");
  context.window.groveName = "";
  api.add("home", "http://home-server:8770/");

  assert.equal(api.here().name, "work.local");
  assert.equal(await api.edit("http://home-server:8770/", "server", "#112233"), "");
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

// A server that answers `name_grove` with *said*, recording each call.
function server(said = "") {
  const calls = [];
  const fetch = async (url, {body}) => { calls.push([url, JSON.parse(body)]); return {ok: true, json: async () => said}; };
  return {calls, fetch};
}

// A page whose title bar (`body > header`) and canvas chip record what groves.js puts in them.
function titled(href, {local = {}, window = {}, fetch = undefined} = {}) {
  const chip = {textContent: "LEMON GROVE", style: {}};
  const bar = {
    spans: [],
    querySelector(selector) { return selector === ".grove-name" ? this.spans[0] || null : null; },
    insertBefore(span) { span.remove = () => { this.spans = []; }; this.spans.push(span); },
  };
  const document = {
    readyState: "complete", addEventListener: () => {},
    querySelector: selector => (selector === "body > header" ? bar : null),
    getElementById: id => (id === "groves-chip" ? chip : null),
    createElement: () => ({}),
    documentElement: {style: {setProperty: () => {}}},
  };
  const {api, intervals} = page(href, {local, document, fetch, window: {groveName: "", ...window}});
  return {api, chip, intervals, name: () => bar.spans[0]?.textContent ?? null};
}

test("a grove named by its server shows its name and color though the browser knows no other", () => {
  const {chip, name} = titled("http://work.local:8770/groups", {window: {groveName: "work", groveColor: "#2e7d5b"}});

  assert.equal(name(), "work");
  assert.deepEqual([chip.textContent, chip.style.background, chip.style.color], ["work", "#2e7d5b", "#f4f6fa"]);
});

test("a grove nobody named, alone in the browser, keeps the plain title", () => {
  const {chip, name} = titled("http://work.local:8770/groups");

  assert.equal(name(), null);
  assert.deepEqual([chip.textContent, chip.style.background], ["LEMON GROVE", ""]);
});

test("an edit on the grove's own machine is saved on its server, replacing what the browser kept, and shows at once", async () => {
  const {calls, fetch} = server();
  const native = [];
  const groveNative = {name_grove: async (...args) => { native.push(args); return ""; }};
  const local = {"lemonaid-groves": JSON.stringify([{name: "old", url: "http://127.0.0.1:8771/", color: "#112233", mine: true}])};
  const {api, chip, name} = titled("http://127.0.0.1:8771/settings", {local, fetch, window: {groveNative}});

  assert.equal(await api.edit("http://127.0.0.1:8771/", " desk ", "#f2f2f2"), "");
  assert.deepEqual(calls, [["api/name_grove", ["desk", "#f2f2f2"]]]);
  assert.deepEqual(native, []);  // a desktop window showing a served page saves on that server
  api.merge([{name: "learned elsewhere", url: "http://127.0.0.1:8771/"}]);
  assert.equal(api.here().name, "desk");
  assert.equal(name(), "desk");
  assert.deepEqual([chip.textContent, chip.style.color], ["desk", "#0b0e13"]);
});

test("an edit from another machine names the grove for that browser only, over its server's name", async () => {
  const {calls, fetch} = server();
  const {api, chip} = titled("http://work.local:8770/settings", {fetch, window: {groveName: "work", groveColor: "#2e7d5b"}});

  assert.equal(await api.edit("http://work.local:8770/", "my work", "#112233"), "");
  assert.deepEqual(calls, []);
  assert.deepEqual([api.here().name, chip.textContent, chip.style.background], ["my work", "my work", "#112233"]);
});

test("a name given from another view repaints the page with the grove's data", () => {
  const {api, chip} = titled("http://work.local:8770/grove");

  api.heard({name: "home-server", color: "#2e7d5b"});
  assert.deepEqual([chip.textContent, chip.style.background], ["home-server", "#2e7d5b"]);
  api.heard({name: "", color: ""});
  assert.equal(chip.textContent, "LEMON GROVE");
});

test("an open lemon page asks for the grove's name and repaints, under a browser's own name for it", async () => {
  const {calls, fetch} = server({name: "home-server", color: "#2e7d5b"});
  const {chip, intervals, name} = titled("http://work.local:8770/lemon", {fetch});

  await intervals[0]();
  assert.deepEqual(calls, [["api/named", []]]);
  assert.deepEqual([name(), chip.textContent, chip.style.background], ["home-server", "home-server", "#2e7d5b"]);

  const local = {"lemonaid-groves": JSON.stringify([{name: "mine", url: "http://work.local:8770/", color: "#112233", mine: true}])};
  const overridden = titled("http://work.local:8770/lemon", {local, fetch});
  await overridden.intervals[0]();
  assert.equal(overridden.name(), "mine");
});

test("the local window's page goes by its host until the grove is named", () => {
  const local = {groveSelf: "", groveHost: "laptop", groveStore: {get: () => null, set: () => {}}};
  assert.equal(titled("file:///Applications/lemonaid/", {window: local}).chip.textContent, "LEMON GROVE");
  const {api, chip} = titled("file:///Applications/lemonaid/", {window: {...local, groveColor: "#2e7d5b"}});
  assert.equal(api.here().name, "laptop");
  assert.equal(chip.textContent, "laptop");
});

test("a lemon visited from another grove is shown in that one, with its own grove's name next, before its group and name", async () => {
  const visit = (as, {local = {}, state = null} = {}) => {
    const root = {}, sheets = [], home = {nextSibling: "group"}, title = {}, found = {}, order = ["group", title];
    const bar = {
      querySelector: selector => ({h1: title, "a.home": home}[selector] || found[selector] || null),
      insertBefore: (span, before) => {
        Object.defineProperty(span, "nextSibling", {get: () => order[order.indexOf(span) + 1]});
        order.splice(order.indexOf(before), 0, found[`.${span.className}`] = span);
      },
    };
    const document = {
      readyState: "loading", addEventListener() {}, getElementById: () => null, querySelectorAll: () => [home],
      querySelector: selector => (selector === "body > header" ? bar : null), body: {appendChild: sheet => sheets.push(sheet)},
      createElement: () => ({style: {}, addEventListener() {}, querySelectorAll: () => []}),
      documentElement: {style: {setProperty: (name, value) => { root[name] = value; }}},
    };
    const from = encodeURIComponent("https://maple.local:8770/grove?home=1");
    const mark = state ? "" : `#visit&from=${from}${as ? `&as=${encodeURIComponent(JSON.stringify(as))}` : ""}`;
    const {api, context} = page(`https://orchard:8770/lemon?channel=c${mark}`, {local, document, window: {groveName: "orchard", groveColor: "#c9543f"}});
    if (state) context.history.state = state;
    context.history.replaceState = () => {};
    context.matchMedia = () => ({matches: true});
    return {api, context, root, home, sheets, order: () => order.map(span => span.className || span.textContent || (span === title ? "name" : span)), span: name => found[name]};
  };
  const maple = {name: "maple <b>", color: "#3a7bd5", there: "#47ebba"}, from = "https://maple.local:8770/grove?home=1";
  const paint = shown => { shown.api.heard({name: "orchard", color: "#c9543e"}); return shown; };

  const {root, home, span, order, context, sheets} = paint(visit(null, {state: {visited: from, visitedAs: maple}}));
  assert.deepEqual([span(".grove-name").textContent, root["--grove-accent"], root["--home-ring"], home.title], ["maple <b>", "#3a7bd5", "#3a7bd5", "back to maple <b>"]);
  assert.deepEqual([span(".of").textContent, span(".of").style.background, order()], ["orchard", "#47ebba", ["grove-name", "into", "of", "group", "name"]]);
  await context.window.grovePick();
  assert.match(sheets[0].innerHTML, /In <b>maple &lt;b&gt;<\/b>.*data-at="0"[^>]*#47ebba[^]*<b>orchard<\/b>/);

  const bad = paint(visit(null, {state: {visited: from, visitedAs: {name: "maple", color: "red;", there: "url(x)"}}}));
  assert.match(bad.root["--grove-accent"], /^#[0-9a-f]{6}$/);
  assert.equal(bad.span(".of").style.background, "#c9543e");
  const listed = paint(visit(null, {state: {visited: from}, local: {"lemonaid-groves": JSON.stringify([{name: "birch", url: "https://maple.local:8770/", color: "#112233"}])}}));
  assert.deepEqual([listed.span(".grove-name").textContent, listed.root["--grove-accent"]], ["birch", "#112233"], "one an older version sent from is known by this browser's list");
  const plain = paint(visit(null, {state: {visited: true}}));
  assert.deepEqual([plain.span(".grove-name").textContent, plain.span(".of")], ["orchard", undefined]);
});

test("what a visit says of its grove goes from the address into the page's history, and the list with it", () => {
  const as = {name: "maple", color: "#3a7bd5"}, states = [];
  const mark = `#visit&from=${encodeURIComponent("https://maple.local:8770/grove?home=1")}&as=${encodeURIComponent(JSON.stringify(as))}`;
  const list = encodeURIComponent(JSON.stringify([{name: "maple", url: "https://maple.local:8770/"}]));
  const document = {readyState: "loading", addEventListener() {}, querySelector: () => null, documentElement: {style: {setProperty() {}}}};
  for (const arrival of [{hash: `${mark}&groves=${list}`}, {hopped: `${mark}&groves=${list}`}]) {
    const {api, replaced} = page(`https://orchard:8770/lemon?channel=c${arrival.hash || ""}`, {hopped: arrival.hopped, document, states});
    assert.deepEqual([listed(api), replaced], [["maple https://maple.local:8770/"], ["/lemon?channel=c"]]);
  }
  assert.deepEqual(JSON.parse(JSON.stringify(states.map(state => state.visitedAs))), [as, as]);
});

test("a refused save says why and keeps the title", async () => {
  const {api, chip} = titled("http://127.0.0.1:8771/settings", {fetch: server("'blue' is not a color").fetch});

  assert.equal(await api.edit("http://127.0.0.1:8771/", "desk", "#f2f2f2"), "'blue' is not a color");
  assert.equal(chip.textContent, "LEMON GROVE");
});

test("the window's own page saves through the window's Python", async () => {
  const saved = [];
  const groveNative = {name_grove: async (...args) => { saved.push(args); return ""; }};
  const groveStore = {get: () => null, set: () => {}};
  const {api, chip} = titled("file:///Applications/lemonaid/", {window: {groveSelf: "", groveNative, groveStore}});

  assert.equal(await api.edit("", "laptop", "#2e7d5b"), "");
  assert.deepEqual(saved, [["laptop", "#2e7d5b"]]);
  assert.equal(chip.textContent, "laptop");
});

// The picker's markup for a browser at *href* that lists *stored*.
async function picked(href, stored) {
  return (await picker(href, {"lemonaid-groves": JSON.stringify(stored)})).sheet.innerHTML;
}

// An open picker, with a way to press keys in it and see which row is highlighted.
async function picker(href, local, window = {}) {
  let rows = [], keys;
  const heard = {};
  const row = (_, at) => {
    const made = {style: {}, dataset: {at: String(at)}, closest: selector => (selector === "[data-at]" ? made : null)};
    made.focus = () => heard.focusin({target: made});
    return made;
  };
  const sheet = {style: {}, addEventListener: (kind, run) => { heard[kind] = run; }, remove: () => {},
    querySelectorAll: () => rows = rows.length ? rows : [...sheet.innerHTML.matchAll(/data-at=/g)].map(row)};
  const {context} = page(href, {
    local,
    window: {groveName: "desk", ...window},
    document: {
      readyState: "loading", addEventListener: (kind, run) => { if (kind === "keydown") keys = run; }, querySelector: () => null,
      documentElement: {style: {setProperty: () => {}}},
      createElement: () => sheet, body: {appendChild: () => {}},
    },
  });
  context.matchMedia = () => ({matches: true});
  await context.window.grovePick();
  return {
    sheet, context, local,
    press: (key, target) => keys({key, target, preventDefault: () => {}, stopImmediatePropagation: () => {}}),
    tab: at => rows[at].focus(),
    row: at => rows[at],
    lit: () => rows.findIndex(r => r.style.outline),
  };
}

const GROVES = [{name: "work", url: "http://work.local:8770/", mine: true}, {name: "home", url: "http://home-server:8770/", mine: true}, {name: "web", url: "http://web:8770/", mine: true}];
// The letter beside each grove in an open picker, by name, in the picker's order.
const lettersIn = sheet => Array.from(sheet.innerHTML.matchAll(/<b>([^<]*)<\/b><small style="float:right[^>]*>([^<]*)</g), m => `${m[1]} ${m[2]}`);
const carriedBy = context => decodeURIComponent(new URL(context.location.href).hash);

test("the picker shows the address of groves that share a name, and of no other", async () => {
  const shown = await picked("http://laptop:8770/groups", [
    {name: "work", url: "https://work.local:8770/"},
    {name: "Work", url: "https://192.0.2.7:8770/"},
    {name: "home", url: "http://home-server:8770/"},
    {name: "desk", url: "http://old-desk:8770/"},
  ]);

  for (const told of ["work.local:8770", "192.0.2.7:8770", "old-desk:8770", "(laptop:8770)"]) assert.ok(shown.includes(told), told);
  assert.ok(!shown.includes("home-server:8770"));
});

test("each grove keeps its letter in every grove it switches to", async () => {
  const first = await picker("http://laptop:8770/groups", {"lemonaid-groves": JSON.stringify(GROVES)});
  assert.deepEqual(lettersIn(first.sheet), ["home h", "work o", "web w"]);
  first.press("w");

  // The grove opened has no letters of its own yet, and lists the grove switched from too.
  const carried = carriedBy(first.context);
  const second = await picker(`http://work.local:8770/groups${carried}`, {}, {groveName: "work"});

  assert.deepEqual(lettersIn(second.sheet), ["desk d", "home h", "web w"]);
});

test("letters carried here stand over this browser's own", async () => {
  const carried = [{name: "home", url: "http://home-server:8770/", letter: "z"}];
  const local = {"lemonaid-grove-letters": JSON.stringify({"//home-server:8770/": "h", "//web:8770/": "z"})};

  const {sheet} = await picker(`http://laptop:8770/groups#groves=${encodeURIComponent(JSON.stringify(carried))}`, local);

  assert.deepEqual(lettersIn(sheet), ["home z"]);
});

test("a grove added later takes a free letter and moves no other", async () => {
  const local = {"lemonaid-groves": JSON.stringify(GROVES.slice(0, 1))};
  await picker("http://laptop:8770/groups", local);
  local["lemonaid-groves"] = JSON.stringify([{name: "wiki", url: "http://alpha:8770/", mine: true}, ...GROVES.slice(0, 1)]);

  const {sheet} = await picker("http://laptop:8770/groups", local);

  assert.deepEqual(lettersIn(sheet), ["wiki i", "work w"]);
});

test("the arrows move the highlight around the groves and Enter chooses it", async () => {
  const opened = await picker("http://laptop:8770/groups", {"lemonaid-groves": JSON.stringify(GROVES)});

  assert.equal(opened.lit(), 0);
  opened.press("ArrowUp");
  assert.equal(opened.lit(), 2);
  opened.press("ArrowDown");
  opened.press("ArrowDown");
  opened.press("1");  // numbers choose nothing
  assert.equal(opened.context.location.href, "http://laptop:8770/groups");
  opened.press("Enter");

  assert.ok(opened.context.location.href.startsWith("http://work.local:8770/groups#groves="));
});

test("a desktop window keeps the letters with its Python", async () => {
  let kept = {"//home-server:8770/": "q"};
  const groveNative = {groves: async () => [], letters: async () => kept, keep_letters: async given => { kept = given; }};
  const local = {"lemonaid-groves": JSON.stringify(GROVES.slice(0, 2))};

  const {sheet} = await picker("http://laptop:8770/grove", local, {groveNative});

  assert.deepEqual(lettersIn(sheet), ["home q", "work w"]);
  assert.deepEqual({...kept}, {"//home-server:8770/": "q", "//work.local:8770/": "w", "//laptop:8770/": "d"});
});

test("Enter chooses the grove that Tab moved to, and the arrows go on from there", async () => {
  const stored = {"lemonaid-groves": JSON.stringify(GROVES)};  // shown as home, work, web
  const tabbed = await picker("http://laptop:8770/groups", {...stored});
  tabbed.tab(1);
  assert.equal(tabbed.lit(), 1);
  tabbed.press("Enter", tabbed.row(1));
  assert.ok(tabbed.context.location.href.startsWith("http://work.local:8770/groups#groves="));

  const arrowed = await picker("http://laptop:8770/groups", {...stored});
  arrowed.tab(1);
  arrowed.press("ArrowDown", arrowed.row(1));
  arrowed.press("Enter", arrowed.row(2));
  assert.ok(arrowed.context.location.href.startsWith("http://web:8770/groups#groves="));
});

test("two groves never share a letter, and the window's map wins", async () => {
  let kept = {"//home-server:8770/": "h"};
  const groveNative = {groves: async () => [], letters: async () => kept, keep_letters: async given => { kept = given; }};
  const local = {"lemonaid-groves": JSON.stringify(GROVES.slice(0, 2)), "lemonaid-grove-letters": JSON.stringify({"//work.local:8770/": "h"})};

  const {sheet} = await picker("http://laptop:8770/grove", local, {groveNative});

  assert.deepEqual(lettersIn(sheet), ["home h", "work w"]);
  assert.equal(kept["//work.local:8770/"], "w");
});

test("letters carried for two groves alike are told apart", async () => {
  const carried = GROVES.slice(0, 2).map(g => ({...g, letter: "z"}));

  const {sheet} = await picker(`http://laptop:8770/groups#groves=${encodeURIComponent(JSON.stringify(carried))}`, {});

  assert.equal(new Set(lettersIn(sheet).map(l => l.slice(-1))).size, 2);
});

test("a window's letters aren't replaced before they were read", async () => {
  const given = [];
  const groveNative = {letters: async () => ({}), keep_letters: async map => given.push(map)};
  const {api} = page("http://laptop:8770/settings", {window: {groveNative}});
  api.add("home", "http://home-server:8770/");

  api.open(api.list()[0]);

  assert.deepEqual(given, []);
});

test("a switch from a lemon's page opens the overview last shown, or the other grove's own choice", () => {
  const local = {};
  const switched = () => {
    const {api, context} = page("http://work.local:8770/lemon", {local});
    api.add("home", "http://home-server:8770/");
    api.open(api.list()[0]);
    return new URL(context.location.href).pathname;
  };

  assert.equal(switched(), "/");
  for (const [shown, opened] of [["grove", "/grove"], ["groups", "/groups"]]) {
    page(`http://work.local:8770/${shown}`, {local}).show();
    page("http://work.local:8770/settings", {local}).show();  // no overview, so it changes nothing

    assert.equal(switched(), opened);
  }
  page("http://work.local:8770/", {local, window: {groveSettings: () => {}}}).show();
  assert.equal(switched(), "/grove");
});

test("Escape and Backspace close the picker, choosing nothing", async () => {
  for (const key of ["Escape", "Backspace"]) {
    const opened = await picker("http://laptop:8770/groups", {"lemonaid-groves": JSON.stringify(GROVES)});
    let closed = false;
    opened.sheet.remove = () => { closed = true; };

    opened.press(key);

    assert.ok(closed, key);
    assert.equal(opened.context.location.href, "http://laptop:8770/groups");
  }
});

test("another grove's lemon has the color this browser gave its grove, at any of its addresses, else the one it came with", () => {
  const t = {grove_color: "#4799eb", grove_ink: "#0b0e13", grove_at: ["https://orchard.tail.example/", "https://192.168.1.20:8770/"]};
  const chip = (...kept) => ({...page("http://maple:8770/groups", {local: {"lemonaid-groves": JSON.stringify(kept)}}).api.chipOf(t)});
  const given = {color: "#4799eb", ink: "#0b0e13"};
  const color = url => { const {api} = page("http://maple:8770/groups"); api.add("orchard", url); return api.list()[0].color; };

  for (const url of ["https://orchard.tail.example/", "http://192.168.1.20:8770/"]) {
    assert.deepEqual(chip({name: "orchard", url, color: "#7a1f2b", mine: true}), {color: "#7a1f2b", ink: "#f4f6fa"});
    assert.equal(chip({name: "orchard", url, color: ""}).color, color(url), "the default the picker shows");
  }
  assert.deepEqual(chip({name: "pear", url: "https://pear:8770/", color: "#7a1f2b"}), given);

  const learned = {name: "orchard", url: "https://192.168.1.20:8770/", color: "#c62828"}, chosen = {name: "orchard", url: "https://orchard.tail.example/", color: "#0d2b6b", mine: true};
  for (const kept of [[learned, chosen], [chosen, learned]]) assert.equal(chip(...kept).color, "#0d2b6b");
  assert.equal(chip(learned).color, "#c62828");
});

test("a grove's color is found when its address spells out the usual port, over one at another port", () => {
  for (const at of ["https://orchard.example:443/", "http://orchard.example:80/"]) {
    const {api} = page("http://maple:8770/groups");
    api.add("another", "https://orchard.example:8443/", "#c62828");
    api.add("orchard", at, "#0d2b6b");
    assert.equal(api.chipOf({grove_color: "#4799eb", grove_ink: "", grove_at: [at]}).color, "#0d2b6b");
  }
});

test("a pulled lemon's grove is found in the picker under another address of its machine, unless two are listed there", () => {
  const t = {grove_color: "#4799eb", grove_ink: "", grove_at: ["https://orchard.tail.example:8443/", "https://192.168.1.20:8770/"]};
  const chip = (...urls) => page("http://maple:8770/groups", {local: {"lemonaid-groves": JSON.stringify(urls.map((url, i) => ({name: `g${i}`, url, color: ["#0d2b6b", "#c62828"][i], mine: true})))}}).api.chipOf(t).color;

  assert.equal(chip("http://orchard:8770/"), "#0d2b6b");
  assert.equal(chip("https://192.168.1.20/"), "#0d2b6b");
  assert.equal(chip("http://orchard.local:8770/"), "#0d2b6b");
  assert.equal(chip("http://192.168.1.9:8770/"), "#4799eb", "another machine on that network");
  assert.equal(chip("https://orchard.other.example:8443/"), "#4799eb", "another machine of that name");
  assert.equal(chip("http://orchard:8770/", "http://orchard:8771/"), "#4799eb");
  assert.equal(chip("http://orchard:8770/", "https://orchard.tail.example:8443/"), "#c62828", "the same address is surer");
});

test("a pulled lemon's grove has the picker's color when only the desktop window lists it", async () => {
  const window = {pywebview: {api: {groves: async () => [{name: "orchard", url: "http://orchard:8770/"}]}}};
  const {api, context} = page("http://maple:8770/grove", {window}), t = {grove_color: "#4799eb", grove_ink: "", grove_at: ["https://orchard.tail.example/"]};
  const drawn = [];
  Object.assign(context, {CustomEvent: class { constructor(kind) { this.kind = kind; } }});
  context.document.dispatchEvent = ({kind}) => drawn.push([kind, api.chipOf(t).color]);
  const [shown] = await api.every();
  assert.equal(api.chipOf(t).color, "#4799eb");
  await new Promise(done => setTimeout(done));
  assert.deepEqual(drawn, [["grove-listed", shown.color]], "the view is told to draw again, once");
  assert.notEqual(shown.color, "#4799eb");
});

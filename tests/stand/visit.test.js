// Opening another grove's lemon and coming back (src/lemonaid/stand/visit.js, with groves.js and
// prefix.js as every served page has them), run by `node --test` with stand-ins for the browser.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const scripts = ["groves.js", "visit.js", "prefix.js"].map(name => fs.readFileSync(path.join(__dirname, "../../src/lemonaid/stand", name), "utf8")).join("\n");
const storage = (held = {}) => ({held, getItem: k => held[k] ?? null, setItem: (k, v) => { held[k] = String(v); }, removeItem: k => { delete held[k]; }});
const listing = (...groves) => ({"lemonaid-groves": JSON.stringify(groves.map(([name, url]) => ({name, url})))});
const FAR = "far:g1:codex:m2";

function page(href, {local = {}, session = {}, hopped = "", known = null, reached = () => true, state = null, entries = 3, referrer = ""} = {}) {
  const url = new URL(href), asked = [], did = [], timers = [], heard = {};
  const context = {
    URL, URLSearchParams, JSON, Set, Map, Number, String, Array, Object, Boolean, encodeURIComponent, decodeURIComponent, AbortSignal, Date, Math,
    location: {href, protocol: url.protocol, host: url.host, hostname: url.hostname, origin: url.origin, pathname: url.pathname, search: url.search, hash: url.hash},
    localStorage: storage(local), sessionStorage: storage({...session, ...(hopped && {"lemonaid-hop-hash": hopped})}),
    history: {state, length: entries, back: () => did.push("back"), replaceState: (to, _, at) => { context.history.state = to; did.push(at); }},
    document: {readyState: "loading", referrer, addEventListener() {}, querySelector: () => null, documentElement: {style: {setProperty() {}}}},
    addEventListener: (kind, run) => { (heard[kind] ||= new Set()).add(run); }, removeEventListener: (kind, run) => heard[kind]?.delete(run),
    setTimeout: (run, ms) => { run.ms = ms; return timers.push(run); }, clearTimeout: id => { if (id) timers[id - 1] = null; }, setInterval: () => {},
    fetch: async (at, sent) => {
      asked.push(String(at));
      if (at === "api/remote_visit") return {ok: true, json: async () => known || {pages: [JSON.parse(sent.body)[0]], channel: FAR, problem: ""}};
      if (!reached(new URL(at).origin)) throw new TypeError("Load failed");
    },
  };
  context.window = context;
  vm.createContext(context);
  vm.runInContext(scripts, context);
  return {context, asked, did, timers, hear: kind => [...(heard[kind] || [])].forEach(run => run({persisted: false}))};
}

const GROVE = "https://maple.local:8770/grove";
// A grove at *url* as a visit from it names it, with the color it shows *listed*, the grove visited, in.
const as = (name, url, listed) => {
  const {groveGroves} = page(url, {local: listing(["listed", listed || url])}).context;
  return encodeURIComponent(JSON.stringify({name, color: groveGroves.here().color, ...(listed && {there: groveGroves.list()[0].color})}));
};
const CHANNEL = "lemon?channel=c%3A1";

test("a page of a grove this browser lists opens in place, marked as visited, with the list", async () => {
  const {context, asked} = page(GROVE, {local: {"lemonaid-overview": "grove", ...listing(["orchard", "https://orchard:8770/"])}});

  assert.equal(await context.groveVisit(`https://orchard:8770/${CHANNEL}`), "");
  const [to, carried] = context.location.href.split(`#visit&from=${encodeURIComponent(`${GROVE}?home=1`)}&as=${as("maple.local", "https://maple.local:8770/", "https://orchard:8770/")}&groves=`);
  assert.deepEqual([to, asked], [`https://orchard:8770/${CHANNEL}`, ["api/remote_visit", "https://orchard:8770/icon.svg"]]);
  const last = JSON.parse(decodeURIComponent(carried)).at(-1);
  assert.deepEqual([last.url, last.view, context.groveLeaving], ["https://maple.local:8770/", "grove", true]);
});

test("a grove this device can't reach or trust says so and leaves the page as it is", async () => {
  const {context} = page(GROVE, {reached: () => false});

  assert.match(await context.groveVisit(`https://orchard:8770/${CHANNEL}`), /can't open orchard:8770/);
  assert.equal(context.location.href, GROVE);
  assert.equal(await page(GROVE, {known: {pages: [], channel: "", problem: "Orchard no longer has it"}}).context.groveVisit(FAR), "Orchard no longer has it");
});

test("a grove this browser doesn't list, at that very address, is told only the grove it was visited from", async () => {
  const local = listing(["private", "https://private:8770/"], ["orchard", "https://orchard.example/"]);
  for (const to of ["https://elsewhere:8770/lemon?channel=c", "http://orchard.example/lemon?channel=c", "https://orchard.example:8771/lemon?channel=c"]) {
    const {context} = page("http://maple.local:8770/grove", {local: {...local}});

    await context.groveVisit(to);
    const [at, told] = context.location.href.split(`#visit&from=${encodeURIComponent("http://maple.local:8770/grove?home=1")}&as=`);
    assert.deepEqual([at, JSON.parse(decodeURIComponent(told)).name, /private|orchard/.test(told)], [to, "maple.local", false]);
  }
});

test("a lemon opens at its grove's other address, or at the first when this device can't open that", async () => {
  const [tail, home, plain] = ["https://orchard.tail.example", "https://192.168.1.20:8770", "http://orchard:8000"].map(at => `${at}/lemon?channel=c`);
  const visiting = async (pages, reached, from = GROVE) => {
    const {context} = page(from, {known: {pages, channel: "", problem: ""}, reached: origin => reached.some(at => at.startsWith(origin))});
    return [await context.groveVisit(pages.at(-1)), context.location.href.split("#visit")[0]];
  };

  assert.deepEqual(await visiting([tail, home], [tail, home]), ["", tail]);
  assert.deepEqual(await visiting([tail, home], [home]), ["", home]);
  assert.match((await visiting([tail, home], []))[0], /can't open orchard.tail.example or 192.168.1.20:8770/);
  assert.deepEqual(await visiting([plain, home], [home]), ["", home], "one over HTTP can't be asked from HTTPS, so it is last");
  assert.deepEqual(await visiting([plain, home], []), ["", plain]);
  for (const bad of ["https://an orchard/lemon", "http://orchard:bad/lemon"]) assert.match((await visiting([bad, home], []))[0], /can't open 192.168.1.20:8770:/);
  assert.deepEqual(await visiting([plain, home], [home], "http://maple.local:8770/grove"), ["", home]);
});

test("a visit marked with no address goes back past an open note, and leaves the lemon's own grove as it was", () => {
  for (const arrival of [{at: "#visit"}, {hopped: "#visit"}, {state: {visited: true}}]) {
    const {context, did, hear, timers} = page(`https://orchard:8770/${CHANNEL}${arrival.at || ""}`, arrival);
    did.length = 0;

    context.groveKey();
    assert.deepEqual(did, ["back"]);
    hear("popstate");  // it only closed a note
    assert.deepEqual(did, ["back", "back"]);
    hear("pagehide");
    hear("popstate");
    assert.deepEqual([did.length, timers.filter(Boolean).length], [2, 0], "nothing is left to run if the page comes back");
    assert.deepEqual(context.sessionStorage.held, {});
  }
});

test("the visit's mark leaves the address, stays through a reload, and brings the list", () => {
  const list = encodeURIComponent(JSON.stringify([{name: "maple", url: "https://maple.local:8770/", view: "grove"}]));
  const {context, did} = page(`https://orchard:8770/${CHANNEL}#visit&groves=${list}`);

  assert.deepEqual([did[0], context.history.state.visited], [`/${CHANNEL}`, true]);
  assert.deepEqual(Array.from(context.groveGroves.list(), g => g.name), ["maple"]);
});

test("a visited lemon with nothing to go back to, and one not visited, go to their own grove", () => {
  for (const [hash, entries] of [["#visit", 1], ["", 3]]) {
    const {context, did} = page(`https://orchard:8770/${CHANNEL}${hash}`, {entries});
    context.groveKey();
    assert.equal(did.includes("back"), false);
    assert.equal(context.location.href, "https://orchard:8770/");
  }
});

const WHOLE = {"lemonaid-grove-home": "1"};

test("a visited lemon goes up to the whole grove it was opened from, whatever is beneath it", async () => {
  const at = "https://orchard:8770/";
  for (const view of ["groups", "grove"]) {
    const {context: before} = page("https://maple.local:8770/elsewhere", {local: {"lemonaid-overview": view}, session: {"lemonaid-group": "my group"}});
    await before.groveVisit(at + CHANNEL);
    const mark = new URL(before.location.href).hash, from = `https://maple.local:8770/${view}?home=1`;
    assert.equal(mark, `#visit&from=${encodeURIComponent(from)}&as=${as("maple.local", "https://maple.local:8770/")}`);

    for (const arrival of [{hash: mark}, {hopped: mark}, {state: {visited: from}}]) for (const entries of [1, 3]) {
      const {context, did} = page(at + CHANNEL + (arrival.hash || ""), {...arrival, entries}), went = [];
      context.location.replace = to => went.push(to);
      context.groveKey();
      assert.deepEqual([context.history.state.visited, did.includes("back"), went, context.sessionStorage.held], [from, false, [from], {}]);
    }

    const home = page(from, {session: {"lemonaid-group": "my group", "lemonaid-grove-zoomed": "6"}});
    assert.deepEqual([home.did, home.context.sessionStorage.held], [[`/${view}`], {"lemonaid-group": "my group", "lemonaid-grove-zoomed": "6", ...WHOLE}]);
    assert.deepEqual(page(`https://maple.local:8770/${view}`).context.sessionStorage.held, {});
  }
});

test("going up shows the first overview whole, and leaves the other's next group or block alone", () => {
  const read = (name, start, end) => {
    const text = fs.readFileSync(path.join(__dirname, "../../src/lemonaid", name), "utf8"), at = text.indexOf(start);
    return text.slice(at, text.indexOf(end, at));
  };
  const GROUPS = read("stand/groups.html", "const goUp", "// Back never returns"), CANVAS = read("grove/window/static/page.html", 'window.addEventListener("pageshow", () => {\n  let home', 'window.addEventListener("popstate"');
  const shows = (view, held, search = "") => {
    const did = [], {context, hear} = page(`https://maple.local:8770/${view}${search}`, {session: held});
    Object.assign(context, {DATA: {}, zoomedKey: "lemonaid-grove-zoomed", draw() {}, wholeGrove: () => did.push("whole"), remember: () => did.push("whole")});
    vm.runInContext(view === "groups" ? `${GROUPS}; addEventListener("pageshow", goUp);` : CANVAS, context);
    hear("pageshow");
    return [did, context.sessionStorage.held];
  };
  const kept = {"lemonaid-group": "mint", "lemonaid-grove-zoomed": "6"};
  for (const [first, then] of [["grove", "groups"], ["groups", "grove"]]) {
    const [did, held] = shows(first, kept, "?home=1");
    assert.deepEqual(did, ["whole"]);
    assert.deepEqual(held, first === "grove" ? {"lemonaid-group": "mint"} : kept);
    assert.deepEqual(shows(then, held), [[], held]);
  }

  assert.deepEqual(shows("groups", {...kept, "lemonaid-grove-home": "canvas"}), [[], kept], "a lemon that ended leaves a phone in its group");
  assert.deepEqual(shows("grove", {"lemonaid-grove-home": "canvas"}), [["whole"], {}]);
});

test("a mark that says no address goes to the lemon's own grove", () => {
  for (const from of ["javascript:alert(1)", "%", "https%3A%2F%2F%5B"]) {
    const {context} = page(`https://orchard:8770/${CHANNEL}#visit&from=${from}`, {entries: 1});
    context.groveKey();
    assert.equal(context.location.href, "https://orchard:8770/");
  }
});

test("the home keys on the grove go back to the lemon last visited", async () => {
  const {context} = page(GROVE);
  await context.groveVisit(`https://orchard:8770/${CHANNEL}`);
  context.location.href = GROVE;

  context.groveKey();
  assert.equal(context.location.href, `https://maple.local:8770/lemon?${new URLSearchParams({channel: FAR})}`);
});

test("a page reloaded with a note open still goes back where it was visited from", async () => {
  const reader = fs.readFileSync(path.join(__dirname, "../../src/lemonaid/stand/vault_reader.js"), "utf8");
  const {context: before} = page(`https://orchard:8770/${CHANNEL}#visit`), pushed = [];
  Object.assign(before, {
    from: null, asked: 0, onChat: () => false, pane: {scrollTop: 0, classList: {add() {}}}, reader: {}, unpanel() {}, toBrief() {}, draw() {},
    channel: "c", call: async () => ({}), Date,
  });
  before.history.pushState = state => pushed.push(state);
  const start = reader.indexOf("const open = async");
  vm.runInContext(`${reader.slice(start, reader.indexOf("const close = ", start))}; this.openNote = open;`, before);
  await before.openNote({vault: "v", file: "f"});

  const {context, did, hear} = page(`https://orchard:8770/${CHANNEL}`, {state: pushed[0]});
  context.groveKey();
  hear("popstate");
  assert.deepEqual(did, ["back", "back"]);
});

test("a lemon of this grove goes back to the grove, asked to show itself whole, past an open note", () => {
  const here = `https://maple.local:8770/${CHANNEL}`;
  for (const opened of [{referrer: GROVE}, {state: {lemonGroup: "on", lemonaidNote: "n"}}]) {
    const {context, did, hear, timers} = page(here, opened);
    context.groveKey();
    assert.deepEqual([did, timers[0].ms, context.sessionStorage.held], [["back"], 400, WHOLE]);
    hear("popstate");  // it only closed a note
    assert.deepEqual(did, ["back", "back"]);
    context.location.pathname = "/groups";  // the group's entry shares this document until it loads (up.js)
    hear("popstate");
    assert.deepEqual([did.length, timers.filter(Boolean).length], [2, 0]);
  }
});

test("a lemon opened from another lemon, or that back leaves standing, goes to its grove", () => {
  const here = `https://maple.local:8770/${CHANNEL}`;
  const jumped = page(here, {referrer: here});
  jumped.context.groveKey();
  assert.deepEqual([jumped.did, jumped.context.location.href], [[], "https://maple.local:8770/"]);

  const {context, timers} = page(here, {referrer: GROVE});
  context.groveKey();
  timers[0]();
  assert.equal(context.location.href, "https://maple.local:8770/");
});

// A tree drag over its cached frame (`drawDrag` in src/lemonaid/grove/window/static/page.html), run by
// `node --test` against the page's own functions with a recording stand-in for the canvas.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const withViews = require("./with_views.js");

const page = fs.readFileSync(path.join(__dirname, "../../../src/lemonaid/grove/window/static/page.html"), "utf8");
const source = name => page.match(new RegExp(`(?:async )?function ${name}\\([^]*?\\n\\}`))[0];

function dragging() {
  const page = {drawn: null};
  const noop = () => {};
  Object.assign(page, {
    ctx: new Proxy({drawImage: from => { page.drawn = from.position; }}, {get: (o, k) => o[k] || noop}),
    cv: {width: 100, height: 100}, dragBase: {position: "frame without the tree"}, still: {position: 1},
    DATA: {}, shown: true, zoomed: "1", hits: [{}], drag: {b: {plot: {x: 0, y: 0}}, t: {spot: [0, 0]}, fx: 2, fy: 0, problem: ""},
    pulsers: {dots: [{x: 0, y: 0, r: 1, base: "#111111"}], tags: [{}], crowns: []},
    drawTree: (_b, _t, x) => { page.drawn = x; return {x, y: 0, w: 1, groundY: 1}; },
    drawLabel: () => { page.hits.push({}); page.pulsers.tags.push({}); },
    drawPaths: () => {}, lastTrees: [],
    dragLayout: () => ({}), treeScale: () => 1, sx: x => x, sy: y => y, phase: () => 0, mix: () => "#111111", BG: "#000000", PULSE_DEPTH: 0.45,
  });
  vm.createContext(page);
  vm.runInContext(`${source("drawDrag")}\n${source("pulse")}\n${source("frame")}`, page);
  return page;
}

test("a pulse during a drag leaves the tree where the pointer has it", () => {
  const page = dragging();

  vm.runInContext("drawDrag()", page);
  assert.equal(page.drawn, 2);
  vm.runInContext("pulse()", page);
  assert.equal(page.drawn, 2, "a pulse painted the frame from before the drag over it");
});

test("a drag's overlay adds nothing to what the frame can be clicked or pulsed at", () => {
  const page = dragging();

  vm.runInContext("drawDrag(); drawDrag()", page);
  assert.equal(page.hits.length, 1);
  assert.equal(page.pulsers.tags.length, 1);
});

test("a dragged tree's label is drawn where a drop there would put it", () => {
  const t = {key: "k", spot: [2, 2]}, other = {key: "o", spot: [9, 9]}, b = {digit: "1", trees: [t, other]}, asked = [];
  const placeLabels = blocks => { asked.push(blocks[0].trees.map(u => u.spot)); return "placed"; };
  const page = vm.createContext({DATA: {blocks: [b]}, drag: {b, t, x: 5, y: 4}, placeLabels, under: {}});
  page.layout = () => page.under;
  vm.runInContext(source("dragLayout"), page);

  assert.equal(page.dragLayout(), "placed");
  page.dragLayout();
  assert.deepEqual(JSON.parse(JSON.stringify(asked)), [[[5, 4], [9, 9]]]);  // once for a spot
  assert.deepEqual(t.spot, [2, 2]);

  page.under = {};  // `S`, a resize or a new text size
  page.dragLayout();
  assert.equal(asked.length, 2, "the drag kept the old layout's label");
});

test("a refresh before the save answers keeps the same landing, so the answer can still end it", () => {
  const page = {moving: null};
  vm.createContext(page);
  vm.runInContext(source("landed"), page);
  const old = {digit: "1", trees: [{key: "ant", spot: [3, 3]}]};
  page.drag = {b: old, t: old.trees[0], x: 9, y: 3, landing: true};
  const landing = page.drag;

  vm.runInContext("landed(d)", Object.assign(page, {d: {blocks: [{digit: "1", trees: [{key: "ant", spot: [3, 3]}]}]}}));
  assert.equal(page.drag, landing, "the refresh replaced the landing");
  assert.notEqual(page.drag.t, old.trees[0], "the landing kept the old tree object");
  vm.runInContext("landed(d)", Object.assign(page, {d: {blocks: [{digit: "1", trees: [{key: "ant", spot: [9, 3]}]}]}}));
  assert.equal(page.drag, null);
});

const contextColor = page.match(/^const contextColor = .*$/m)[0];

test("a list's other page keeps PRs and branch clear of the model, however long", () => {
  const runs = [];
  const page = {CW: 8, TEXT: "#fff", BRANCH: "#d16ad8", txt: (s, x) => runs.push({s, x, end: x + s.length * 8})};
  vm.createContext(page);
  vm.runInContext(contextColor + source("otherPage"), page);
  const right = 60 * 8, model = right - 16 * 8;
  const lemon = {prs: [["6541", ""], ["6700", ""], ["6721", ""]], branch: "a/" + "b".repeat(80), model: "Sonnet 5.5", context: "42%", age: "4m ago"};

  vm.runInContext("otherPage(lemon, 7 * 8, right, 0)", Object.assign(page, {lemon, right}));
  const before = runs.filter(r => r.x < model);
  assert.ok(before.length >= 2, "nothing drawn before the model column");
  for (const r of before) assert.ok(r.end <= model - 8, `${r.s} runs to ${r.end}, into the model at ${model}`);
  assert.ok(runs.some(r => r.x === model && r.s === "Sonnet 5.5"));
  assert.ok(runs.some(r => r.s === "42%" && r.end === right), "the context is not drawn at the right edge");
  assert.ok(!runs.some(r => r.s === "4m"), "the age is drawn on the other page");
});

function usage(cached = () => Promise.resolve(null)) {
  const replies = [];
  const box = {style: {display: "none"}, innerHTML: ""};
  const backdrop = {style: {display: "none"}, listeners: {}, addEventListener: (name, handler) => { backdrop.listeners[name] = handler; }};
  const page = {
    usageAsked: 0, usageTimer: 0, timers: 0, setTimeout: () => ++page.timers, clearTimeout: () => {},
    document: {getElementById: id => id === "usage" ? box : backdrop},
    window: {pywebview: {api: {usage: () => new Promise(resolve => replies.push(resolve)), usage_cached: cached}}},
  };
  vm.createContext(page);
  vm.runInContext(`const usageOpen = () => document.getElementById("usage").style.display === "block";\n${source("drawUsage")}\n${source("showUsage")}\n${source("hideUsage")}\n${source("dismissUsage")}\n${source("setupUsageBackdrop")}\nsetupUsageBackdrop(document.getElementById("usage-backdrop"));`, page);
  return {page, box, backdrop, replies};
}

test("clicking or right-clicking the usage backdrop dismisses it before grove controls", async () => {
  const {page, box, backdrop, replies} = usage();
  const opening = vm.runInContext("showUsage()", page);
  replies[0]({weeklyCurve: false, rows: [], charts: []});
  await opening;
  assert.equal(backdrop.style.display, "block");
  assert.deepEqual(Object.keys(backdrop.listeners).sort(), ["click", "contextmenu"]);
  const click = {prevented: false, preventDefault() { this.prevented = true; }};

  backdrop.listeners.click(click);

  assert.equal(box.style.display, "none");
  assert.equal(backdrop.style.display, "none");
  assert.equal(click.prevented, true);

  const reopened = vm.runInContext("showUsage()", page);
  replies[1]({weeklyCurve: false, rows: [], charts: []});
  await reopened;
  const contextmenu = {prevented: false, preventDefault() { this.prevented = true; }};

  backdrop.listeners.contextmenu(contextmenu);

  assert.equal(box.style.display, "none");
  assert.equal(backdrop.style.display, "none");
  assert.equal(contextmenu.prevented, true);
});

test("a usage reply that comes after the box was dismissed leaves it closed", async () => {
  const {page, box, replies} = usage();

  const first = vm.runInContext("showUsage()", page);
  vm.runInContext("hideUsage()", page);
  replies[0]({weeklyCurve: false, rows: [], charts: []});
  await first;
  assert.equal(box.style.display, "none", "the first answer reopened a dismissed box");

  const opened = vm.runInContext("showUsage()", page);
  replies[1]({weeklyCurve: false, rows: [], charts: []});
  await opened;
  assert.equal(box.style.display, "block");
  const timers = page.timers;
  const refresh = vm.runInContext("showUsage()", page);  // the 30-second refresh
  vm.runInContext("hideUsage()", page);
  replies[2]({weeklyCurve: false, rows: [], charts: []});
  await refresh;
  assert.equal(box.style.display, "none", "a refresh's answer reopened a dismissed box");
  assert.equal(page.timers, timers, "a refresh's answer restarted the timer after dismissal");
});

test("fresh usage draws even when the cached figures are rejected or arrive late", async () => {
  const rejected = usage(() => Promise.reject(new Error("no cache")));
  const first = vm.runInContext("showUsage()", rejected.page);
  rejected.replies[0]({weeklyCurve: false, rows: [], charts: []});
  await first;
  assert.match(rejected.box.innerHTML, /No usage recorded yet/);

  let late;
  const slow = usage(() => new Promise(resolve => { late = resolve; }));
  const second = vm.runInContext("showUsage()", slow.page);
  assert.match(slow.box.innerHTML, /Reading usage/);
  slow.replies[0]({weeklyCurve: false, rows: [], charts: []});
  await second;
  late({weeklyCurve: false, rows: [{window: "stale", pace: "1x", used: "1%", elapsed: "1%", resets: "x"}], charts: []});
  await Promise.resolve();
  assert.doesNotMatch(slow.box.innerHTML, /stale/);
});

function letting(saved = "") {
  const calls = [];
  const answer = name => (...args) => { calls.push([name, ...args]); return Promise.resolve(saved); };
  const page = {
    calls, notes: [], drag: null, moving: null, setTimeout: () => {},
    note: (text, bad) => page.notes.push([text, bad]), draw: () => {}, drawDrag: () => {},
    window: {pywebview: {api: {plant: answer("plant"), stump_drop: answer("stump_drop"), reframe: answer("reframe")}}},
  };
  withViews(page);
  vm.runInContext(source("dropDragged"), page);
  return page;
}
const dragged = problem => ({b: {digit: "1"}, t: {key: "ant", letter: "a", spot: [3, 3]}, x: 9, y: 3, problem});

test("a tree let go before its spot is answered is still saved there", () => {
  const page = letting();

  vm.runInContext("dropDragged(d, null)", Object.assign(page, {d: dragged(null)}));

  assert.deepEqual(page.calls, [["plant", "1", "ant", 9, 3]]);
  assert.equal(page.drag.landing, true, "the tree went back to its old spot while the save ran");
});

test("a tree let go on a refused spot isn't saved", () => {
  const page = letting();

  vm.runInContext("dropDragged(d, null)", Object.assign(page, {d: dragged("on tree 1b")}));

  assert.deepEqual(page.calls, []);
  assert.deepEqual(page.notes, [["not moved: on tree 1b", true]]);
});

test("a block let go before its move is answered is still saved there", () => {
  const page = letting();
  const m = {b: {digit: "2"}, sides: [], dx: 4, dy: -1, problem: null};

  vm.runInContext("dropDragged(null, m)", Object.assign(page, {m}));

  assert.deepEqual(page.calls, [["reframe", "2", [], 4, -1]]);
});

function checking() {
  const asks = [];
  const noted = [];
  const page = {drag: null, moving: null, noted, window: {pywebview: {api: {}}, groveNote: (what, detail) => noted.push([what, detail.message])}};
  vm.createContext(page);
  vm.runInContext(`var checking = false, checkTimer = null, CHECK_PAUSE_MS = 80;\n${source("checkSoon")}\n${source("checkSpot")}`, page);
  const spot = name => {
    const said = [];
    return {name, said, problem: null, heard: problem => said.push(problem),
      ask: () => new Promise((resolve, reject) => asks.push({name, resolve, reject}))};
  };
  return {page, asks, spot};
}
const settled = () => new Promise(resolve => setImmediate(resolve));

test("a drag asks about one spot at a time, then about wherever it has got to", async () => {
  const {page, asks, spot} = checking();
  const first = spot("first"), second = spot("second"), third = spot("third");

  page.drag = first; vm.runInContext("checkSpot()", page);
  page.drag = second; vm.runInContext("checkSpot()", page);
  page.drag = third; vm.runInContext("checkSpot()", page);
  assert.deepEqual(asks.map(a => a.name), ["first"], "a spot was asked about before the last was answered");

  asks[0].resolve("");
  await settled();

  assert.deepEqual(asks.map(a => a.name), ["first", "third"]);
  assert.deepEqual(first.said, [], "an answer for a spot the drag left was shown");
  asks[1].resolve("on tree 1b");
  await settled();
  assert.equal(third.problem, "on tree 1b");
  assert.deepEqual(third.said, ["on tree 1b"]);
});

test("a question that fails is noted, and isn't asked again for the same spot", async () => {
  const {page, asks, spot} = checking();
  page.drag = spot("here");

  vm.runInContext("checkSpot()", page);
  asks[0].reject(new Error("refusal: HTTP 500"));
  await settled();

  assert.equal(asks.length, 1);
  assert.equal(page.drag.problem, null);
  assert.deepEqual(page.noted, [["problem", "spot check: Error: refusal: HTTP 500"]]);
});

test("a drag asks about a spot only once it has held it for a moment", () => {
  const {page, asks, spot} = checking();
  const timers = [];
  Object.assign(page, {setTimeout: (run, ms) => timers.push({run, ms}) - 1, clearTimeout: id => { if (timers[id]) timers[id].run = null; }});

  for (const name of ["first", "second", "third"]) { page.drag = spot(name); vm.runInContext("checkSoon()", page); }

  assert.deepEqual(asks, [], "a spot was asked about while the drag was still moving");
  assert.deepEqual(timers.filter(t => t.run).map(t => t.ms), [80]);
  timers.find(t => t.run).run();
  assert.deepEqual(asks.map(a => a.name), ["third"]);
});

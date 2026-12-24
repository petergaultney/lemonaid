// A block's short labels (src/lemonaid/grove/window/static/short_labels.js and short_view.js), run by
// `node --test` with stand-ins for the page.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const file = name => fs.readFileSync(path.join(__dirname, "../../../src/lemonaid/grove/window/static", name), "utf8");
const SCREEN = {W: 1600, H: 900, CW: 8, RH: 16, YS: 2};
const lemon = (name, more = {}) => ({name, session: name, brief_id: "RiverOak", age: "4m ago", status: "", hidden: false, unread: false, ...more});
const review = (name, more = {}) => lemon(name, {hidden: true, counts_unread: false, ...more});
const tree = (letter, spot, ...lemons) => ({letter, key: `work/${letter}`, label: `${lemons[0].name} work`, spot, lead: false, lemons});
const pure = vm.createContext({module: undefined});
vm.runInContext(`${file("layout.js")}\n${file("short_labels.js")}`, pure);
const own = value => JSON.parse(JSON.stringify(value));  // out of the other context, for deepEqual

function crowded() {
  const trees = [..."abcdefghijkmnop"].map((letter, i) =>
    tree(letter, [12 + 23 * (i % 4) + 3 * (i % 2), 6 + 10 * Math.floor(i / 4)], lemon(`retry the ${letter} queue`), review("REVIEW #12 the queue"), review("REVIEW #13 the queue")));
  return [{digit: "1", group: "billing", plot: {x: 0, y: 0, w: 95, h: 42}, trees}];
}
const boxes = (blocks, placed) => {
  const view = pure.homeView(blocks, "1", SCREEN);
  return [...placed].map(([id, at]) => ({id, x: (at.wx - view.x) * view.k, y: (at.wy - view.y) * view.k * SCREEN.YS, w: at.w, h: at.h}));
};

test("a reviewer is only counted, unless it has a status to show or counts as unread", () => {
  const t = tree("a", [0, 0], lemon("main"), review("quiet", {unread: true}), review("stuck", {status: "blocked"}), review("news", {unread: true, counts_unread: true}), review("over", {status: "done"}), lemon("helper"));

  const rows = pure.shortRows(t, false);
  assert.deepEqual(own(rows.map(r => [r.lemon.name, r.place])), [["main", 0], ["stuck", 2], ["news", 3], ["helper", 5]]);
  assert.deepEqual(own(rows[0].folded.map(l => l.name)), ["quiet", "over"]);
});

test("opened, a label lists every lemon by the number that chooses it", () => {
  const rows = pure.shortRows(tree("a", [0, 0], lemon("main"), review("one"), review("two")), true);

  assert.deepEqual(own(rows.map(r => [r.place, r.folded.length])), [[0, 0], [1, 0], [2, 0]]);
});

test("where a block's full lists overlap, its short labels cover neither each other nor a crown", () => {
  const blocks = crowded(), short = pure.layOutShort(blocks, "1", SCREEN, 0.7, false);

  assert.ok(pure.crowdedLists(blocks, "1", SCREEN, pure.layOut(blocks, "1", SCREEN, 0.7)) >= 8);
  assert.equal(short.size, blocks[0].trees.length);
  assert.equal(pure.crowdedLists(blocks, "1", SCREEN, short), 0);
  for (const b of boxes(blocks, short)) assert.ok(b.x >= 0 && b.x + b.w <= SCREEN.W && b.y + b.h <= SCREEN.H, `${b.id} runs off the screen`);
});

test("a main lemon's status, unread mark or age, or a new order, moves no short label", () => {
  const changed = crowded();
  changed[0].trees.reverse();
  changed[0].trees.forEach(t => Object.assign(t.lemons[0], {status: "blocked", unread: true, age: "just now"}));

  assert.deepEqual(own([...pure.layOutShort(changed, "1", SCREEN, 0.7, false)].sort()), own([...pure.layOutShort(crowded(), "1", SCREEN, 0.7, false)].sort()));
});

test("a short label's box is as wide as its text, by its tree, inside the room kept for it", () => {
  const quiet = {status: "", age: "5m ago"}, told = {status: "blocked", unread: true, age: "just now"};
  const room = {x: 50, w: 320};  // the trunk is at 0 in `painted`, so the room is moved to hold it
  for (const [side, edge] of [["right", b => b.x === room.x], ["left", b => b.x + b.w === room.x + room.w]]) {
    for (const main of [quiet, told]) assert.ok(edge(painted("short", {main, at: {side}}).box), side);
  }
  const under = main => painted("short", {main, at: {wx: -20}}).box;
  assert.ok(under(quiet).w < under(told).w);
  for (const main of [quiet, told]) assert.ok(Math.abs(under(main).x + under(main).w / 2) < 1e-6);
  const edge = painted("short", {main: quiet, at: {wx: -30}}).box;
  assert.ok(Math.abs(edge.x + edge.w - 20) < 1e-6);  // no further than the room goes
});

test("a reviewer leaving the count changes what the page places labels by", () => {
  const t = tree("a", [0, 0], lemon("main"), review("one")), before = pure.shortShape(t);

  t.lemons[1].status = "alert";
  assert.notEqual(pure.shortShape(t), before);
});

// What `drawLabel` paints for a working tree in a block, and the title a pulse paints again over it.
function painted(kind, {main = {status: "blocked", working: true}, at: where = {}} = {}) {
  const html = file("page.html"), source = name => html.match(new RegExp(`function ${name}\\([^]*?\\n\\}`))[0], titles = [], texts = [];
  const t = tree("a", [0, 0], lemon("main", main)), at = {kind, wx: 5, wy: 5, w: 320, h: 40, side: "", parts: {key: " a ", body: " main "}, ...where};
  let origin = 0;
  const context = vm.createContext({
    module: undefined, CW: 8, RH: 16, MIN_TEXT: 0.6, BG: "", TEXT: "", STATUS: {}, LIST_COLS: 40, view: {k: 10}, zoomed: "1", flipped: false, selecting: null, pending: null, raised: null, unfolded: null,
    hits: [], listMarks: [], pulsers: {tags: [], labels: []}, sx: x => x * 10, sy: y => y * 20, textScale: () => 1, scaleKey: () => "block", selectable: (_, parts) => parts, worst: () => "blocked",
    layout: () => Object.assign(new Map([["1/work/a", at]]), {k0: 10, ls: 1}), ctx: {save() {}, restore() {}, scale() {}, fillRect() {}, translate: x => { origin = x; }}, frame() {}, mix: a => a, txt: (text, _x, y) => texts.push([text, y]), markHits() {}, shownStatus: l => l.status,
    drawTag: (_b, _t, x) => titles.push(origin + x), document: {addEventListener() {}}, isHouse: () => false,
  });
  vm.runInContext([file("layout.js"), file("short_labels.js"), file("keys.js"), file("short_view.js").replace("let unfolded = null;", ""), html.match(/^const rowEnd = .*$/m)[0], "const boxEdge = () => '', unreadColor = () => '';", source("listTitle"), source("ageText"), source("listColumns"), source("drawBox"), source("titleTxt"), source("drawList"), source("drawLabel")].join("\n"), context);
  context.drawLabel({digit: "1", plot: {x: 0, y: 0}, color: ""}, t, 0, 0);
  return {title: titles[0], pulse: context.pulsers.tags[0]?.x, box: context.hits[0], texts: own(texts)};
}

test("a pulse paints a working tree's title where the label has it", () => {
  for (const kind of ["tag", "list", "short"]) {
    const {title, pulse} = painted(kind);
    assert.equal(pulse, title, kind);
  }
});

test("a short label's title ends in its main lemon's age, which its own line leaves out", () => {
  assert.deepEqual(painted("short", {main: {age: "just now"}}).texts, [["now", 0], ["RiverOak", 16]]);
});

function page(more = {}) {
  const timers = [], saved = [];
  const context = vm.createContext({
    module: undefined, DATA: {blocks: [{digit: "1", plot: {}, trees: []}, {digit: "0", plot: {texture: "house"}, trees: []}]},
    zoomed: "1", selecting: null, pending: null, drawn: 0, isHouse: b => b.plot.texture === "house", viewKey: d => `block:${d}`,
    document: {addEventListener() {}}, setTimeout: f => timers.push(f), clearTimeout: () => { timers.length = 0; }, keepSettings: () => saved.push(1), ...more,
  });
  vm.runInContext(`${file("short_labels.js")}\n${file("short_view.js")}\nfunction draw() { unfolded = wantsUnfolded(); drawn++; }`, context);
  return {context, timers, saved, run: code => vm.runInContext(code, context)};
}

test("a dot opens a short block's reviewers, a letter after it only that tree's, and dropping the key folds them", () => {
  const {timers, run} = page();

  run("toggleShort('1'); pending = {sigil: '.', letter: '', block: '1'}; refold()");
  assert.equal(run("unfolded"), null, "a key typed straight through opens nothing on the way");
  timers.shift()();
  assert.equal(run("unfolded"), "all");
  run("pending = {sigil: '', letter: 'e', block: '1'}; refold()");
  timers.shift()();
  assert.equal(run("unfolded"), "e");
  run("pending = null; refold()");
  assert.equal(run("unfolded"), null);
});

test("a dot opens nothing in a block showing its full lists", () => {
  const {timers, run} = page();

  run("pending = {sigil: '.', letter: '', block: '1'}; refold()");
  assert.equal(timers.length, 0);
});

test("switching a block keeps the choice for that block alone, and the packhouse has none", () => {
  const {saved, run} = page();

  run("toggleShort('1')");
  assert.deepEqual([run("isShort('1')"), run("isShort('0')"), saved.length], [true, false, 1]);
  assert.equal(run("canShorten(DATA.blocks[1])"), false);
  run("toggleShort('1')");
  assert.equal(run("isShort('1')"), false);
});

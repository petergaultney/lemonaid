// A block's short labels (src/lemonaid/grove/window/static/short_labels.js and short_view.js), run by
// `node --test` with stand-ins for the page.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const {groveStatuses} = require("./statuses_stand_in.js");

const file = name => fs.readFileSync(path.join(__dirname, "../../../src/lemonaid/grove/window/static", name), "utf8");
const SCREEN = {W: 1600, H: 900, CW: 8, RH: 16, YS: 2};
const lemon = (name, more = {}) => ({name, session: name, brief_id: "RiverOak", age: "4m ago", status: "", hidden: false, unread: false, ...more});
const review = (name, more = {}) => lemon(name, {hidden: true, counts_unread: false, ...more});
const tree = (letter, spot, ...lemons) => ({letter, key: `work/${letter}`, label: `${lemons[0].name} work`, spot, lead: false, lemons});
const pure = vm.createContext({module: undefined, groveStatuses: groveStatuses()});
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

// Short labels as the page sizes them, by their text.
const size = (t, parts) => ({cols: 2.5 + Math.max(parts.key.length + parts.body.length + 4, 20), h: 40});
const placed = blocks => pure.layOutShort(blocks, "1", SCREEN, 0.7, size);

test("where a block's full lists overlap, its short labels cover neither each other nor a crown", () => {
  const blocks = crowded(), short = placed(blocks);

  assert.ok(pure.crowdedLists(blocks, "1", SCREEN, pure.layOut(blocks, "1", SCREEN, 0.7)) >= 8);
  assert.equal(short.size, blocks[0].trees.length);
  assert.equal(pure.crowdedLists(blocks, "1", SCREEN, short), 0);
  for (const b of boxes(blocks, short)) assert.ok(b.x >= 0 && b.x + b.w <= SCREEN.W && b.y + b.h <= SCREEN.H, `${b.id} runs off the screen`);
});

test("a short label always hangs right under its own trunk, however crowded the block", () => {
  const blocks = crowded();
  blocks[0].trees.forEach((t, i) => { t.spot = [20 + 9 * (i % 4), 6 + 4 * Math.floor(i / 4)]; });  // too close for them all to fit
  const treeScale = vm.runInContext("treeScale", pure), view = pure.homeView(blocks, "1", SCREEN), cw = 0.75 * view.k, trees = new Map(blocks[0].trees.map(t => [`1/${t.key}`, t]));

  for (const b of boxes(blocks, placed(blocks))) {
    const t = trees.get(b.id), trunk = (t.spot[0] - view.x) * view.k;
    const {groundY} = pure.treeBox(t, pure.crownShape(t, treeScale(t, "1")), trunk, (t.spot[1] - view.y) * view.k * SCREEN.YS, cw, 2 * cw);
    assert.ok(trunk > b.x && trunk < b.x + b.w, `${b.id} is off to the side`);
    assert.ok(Math.abs(b.y - groundY) < 1e-6, `${b.id} hangs lower than its trunk`);
  }
});

test("a new order moves no short label", () => {
  const changed = crowded();
  changed[0].trees.reverse();

  assert.deepEqual(own([...placed(changed)].sort()), own([...placed(crowded())].sort()));
});

test("a short label opened wider or narrower than it was placed keeps its trunk over it", () => {
  for (const wx of [-30, -20, -5]) {
    const {box} = painted("short", {main: {status: "", age: "5m ago"}, at: {wx}});  // the trunk is at 0
    assert.ok(box.x < 0 && box.x + box.w > 0, `${wx}`);
  }
});

test("a reviewer leaving the count, or a new status, changes what the page places labels by", () => {
  const t = tree("a", [0, 0], lemon("main"), review("one")), before = pure.shortShape(t, () => 3);

  t.lemons[1].status = "alert";
  assert.notDeepEqual(own(pure.shortShape(t, () => 3)), own(before));
});

// What `drawLabel` paints for a working tree in a block, and the title a pulse paints again over it.
function painted(kind, {main = {status: "blocked", working: true}, others = [], at: where = {}} = {}) {
  const html = file("page.html"), source = name => html.match(new RegExp(`function ${name}\\([^]*?\\n\\}`))[0], titles = [], texts = [], borders = [], spots = [];
  const t = tree("a", [0, 0], lemon("main", main), ...others), at = {kind, wx: 5, wy: 5, w: 320, h: 40, side: "", parts: {key: " a ", body: " main "}, ...where};
  let origin = 0;
  const context = vm.createContext({
    module: undefined, CW: 8, RH: 16, MIN_TEXT: 0.6, BG: "", TEXT: "", groveStatuses: groveStatuses(), LIST_COLS: 40, view: {k: 10}, zoomed: "1", flipped: false, selecting: null, pending: null, raised: null, unfolded: null,
    hits: [], listMarks: [], pulsers: {tags: [], labels: []}, sx: x => x * 10, sy: y => y * 20, textScale: () => 1, scaleKey: () => "block", selectable: (_, parts) => parts, worst: () => "blocked",
    layout: () => Object.assign(new Map([["1/work/a", at]]), {k0: 10, ls: 1}), ctx: {save() {}, restore() {}, scale() {}, fillRect() {}, translate: x => { origin = x; }}, frame: (x, y, w, h) => borders.push({x, y, w, h}), mix: a => a, txt: (text, x, y) => { texts.push([text, y]); spots.push([text.trim(), x]); }, markHits() {}, shownStatus: l => l.status,
    drawTag: (_b, _t, x) => titles.push(origin + x), document: {addEventListener() {}}, isHouse: () => false,
  });
  vm.runInContext([file("layout.js"), file("short_labels.js"), file("keys.js"), file("short_view.js").replace("let unfolded = null;", ""), html.match(/^const rowEnd = .*$/m)[0], "const boxEdge = () => '', unreadColor = () => '';", source("listTitle"), source("ageText"), source("listColumns"), source("drawBox"), source("titleTxt"), source("drawList"), source("drawLabel")].join("\n"), context);
  context.drawLabel({digit: "1", plot: {x: 0, y: 0}, color: ""}, t, 0, 0);
  return {title: titles[0], pulse: context.pulsers.tags[0]?.x, box: context.hits[0], border: borders[0], spots, marks: own(vm.runInContext("listMarks", context)), shape: JSON.stringify(context.shortShape(t, vm.runInContext("ageCols", context))), texts: own(texts)};
}

test("a pulse paints a working tree's title where the label has it", () => {
  for (const kind of ["tag", "list", "short"]) {
    const {title, pulse} = painted(kind);
    assert.equal(pulse, title, kind);
  }
});

test("a box holding only its title has the same gap under it as beside its key", () => {
  for (const kind of ["list", "short"]) {
    const {border, box, title} = painted(kind, {main: {status: ""}}), line = 2, RH = 16;
    assert.equal(border.y + border.h - line - RH, title - box.x - border.x - line, kind);
  }
});

test("a short label's name is its tree's, and what follows it in the title its main lemon's", () => {
  const {marks, title, box} = painted("short", {main: {status: ""}, others: [lemon("helper")]}), after = title - box.x + 8 * " a  main ".length;

  assert.deepEqual(marks.map(m => [m.lemon.name, m.y]), [["main", 0], ["helper", 16]]);
  assert.equal(marks[0].x, after);
  assert.equal(marks[0].x + marks[0].w, box.w);
});

test("the Brief-IDs in a short label start in one column, and its ages end in one", () => {
  const {spots} = painted("short", {main: {status: "", brief_id: "OakTree", age: "4m ago"}, others: [lemon("helper", {brief_id: "RiverBend", age: "11h ago"}), lemon("a second helper", {brief_id: "Ash", age: "2d ago"})]});
  const at = text => spots.find(([shown]) => shown === text)[1], end = age => at(age) + 8 * age.length;

  assert.deepEqual([at("RiverBend"), at("Ash")], [at("OakTree"), at("OakTree")]);
  assert.deepEqual([end("11h"), end("2d")], [end("4m"), end("4m")]);
});

test("a main lemon's Brief-ID on its own line starts where the others' do, and follows its status when it is alone", () => {
  const helper = lemon("helper", {brief_id: "Ash"}), at = (spots, text) => spots.find(([shown]) => shown === text)[1];
  for (const [status, more] of [["blocked", []], ["", [review("one")]], ["blocked", [review("one")]]]) {
    const {spots} = painted("short", {main: {status, brief_id: "OakTree"}, others: [helper, ...more]});
    assert.equal(at(spots, "OakTree"), at(spots, "Ash"), `${status} ${more.length}`);
  }

  const {spots} = painted("short", {main: {status: "blocked", brief_id: "OakTree"}, others: [review("one")]});
  assert.equal(at(spots, "OakTree"), at(spots, "blocked") + 8 * "blocked ".length);
});

test("no lemon's age changes a short label's size without its labels being placed again", () => {
  const helped = age => ({main: {status: ""}, others: [lemon("helper with a long enough name", {age})]});
  const [nine, ten, hundred] = ["9m ago", "10m ago", "100d ago"].map(age => painted("short", helped(age)));

  assert.equal(nine.box.w, ten.box.w);
  assert.equal(nine.shape, ten.shape);
  assert.ok(hundred.box.w > ten.box.w);
  assert.notEqual(hundred.shape, ten.shape);
});

test("a short label's title ends in its main lemon's age, which its own line leaves out", () => {
  assert.deepEqual(painted("short", {main: {age: "just now", status: "blocked"}}).texts, [["now", 0], ["blocked", 16], ["RiverOak", 16]]);
});

test("a main lemon with no status and no reviewers to count has its Brief-ID in the title, and no line", () => {
  const {texts, box} = painted("short", {main: {age: "just now"}});

  assert.deepEqual(texts, [["RiverOak", 0], ["now", 0]]);
  assert.ok(box.h < painted("short", {main: {status: "blocked"}}).box.h);
});

function page(more = {}) {
  const timers = [], saved = [];
  const context = vm.createContext({
    module: undefined, DATA: {blocks: [{digit: "1", plot: {}, trees: []}, {digit: "0", plot: {texture: "house"}, trees: []}]},
    zoomed: "1", selecting: null, pending: null, drawn: 0, isHouse: b => b.plot.texture === "house", viewKey: d => `block:${d}`,
    document: {addEventListener() {}}, setTimeout: f => timers.push(f), clearTimeout: () => { timers.length = 0; }, keepSettings: () => saved.push(1), groveStatuses: groveStatuses(), ...more,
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

// Looking around another grove in the grove window's page (elsewhere.js), run by `node --test` against
// the page's own functions with stand-ins for Python, the drawing and the DOM.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const withViews = require("./with_views.js");

const here = path.join(__dirname, "../../../src/lemonaid/grove/window/static");
const read = name => fs.readFileSync(path.join(here, name), "utf8");
const page = read("page.html");
const source = name => page.match(new RegExp(`(?:async )?function ${name}\\([^]*?\\n\\}`))[0];
const settled = () => new Promise(setImmediate);

const lemon = (channel, name) => ({channel, name, session: name, status: "", lemon_id: `${name}.work`});
const grove = (group, ...lemons) => ({
  kinds: {citrus: {name: "citrus"}}, statuses: [group],
  blocks: [{digit: "1", group, uid: "uid-b", trees: [{key: `${group}-tree`, uid: "uid-t", letter: "a", kind: "citrus", spot: [4, 2], lemons}, {key: `${group}-near`, letter: "g", kind: "citrus", spot: [1, 6], lemons: [lemon("c:3", "three")]}]}, {digit: "2", group: `${group}-2`, trees: [{key: "far", letter: "b", kind: "citrus", spot: [1, 1], lemons: [lemon("c:4", "four")]}]}],
});
const match = {grove: "g1", groveName: "Orchard", offline: "", digit: "1", key: "orchard-tree", channel: "c:2", name: "two", url: "https://orchard/lemon?channel=c%3A2"};

function searching() {
  const did = [], answers = {search: async () => [], remote_search: async () => [match], remote_grove: async () => ({name: "Orchard", offline: "", heard: 0, page: "https://orchard/lemon?channel=", data: grove("orchard", lemon("c:1", "one"), lemon("c:2", "two"))})};
  const element = {textContent: "maple", style: {}, innerHTML: "", querySelector: () => ({addEventListener() {}}), querySelectorAll: () => []};
  const menus = {};
  const context = {
    module: undefined, console, performance, setInterval: () => 1, clearInterval: () => {}, did,
    document: {getElementById: id => (menus[id] ??= id === "menu" || id === "dialog" || id === "msg" || id === "help" ? {style: {}, contains: () => false, querySelectorAll: () => [], textContent: ""} : element), addEventListener() {}, body: {classList: {toggle() {}}}},
    DATA: grove("oak", lemon("h:1", "local")), view: {x: 5, y: 6, k: 7}, zoomed: "2", openTree: null, pending: null, selecting: null, typed: "", flipped: false,
    layouts: {}, bgKey: "", searchAsked: 0, jumps: 0, drag: null, moving: null, menuTarget: null,
    search: {text: "t", found: [{digit: "1"}], elsewhere: [match], chosen: 1},
    draw: () => {}, hideCard: () => {}, wholeGrove: () => {}, toast: text => { if (text) did.push(text); }, escaped: s => String(s), status: () => {}, cv: {getBoundingClientRect: () => ({left: 0, top: 0}), addEventListener: () => {}}, innerWidth: 900, innerHeight: 900,
    isFlipKey: () => false, raised: null, hits: [], goTo: d => { context.zoomed = d; context.view = {x: 0, y: 0, k: 1}; }, zoomTo: d => context.goTo(d),
    groveStatuses: {take: statuses => { context.statuses = statuses; }, text: () => ""},
    window: {pywebview: {api: {
      open_page: async url => { did.push(url); return ""; }, search: (...args) => answers.search(...args), remote_search: (...args) => answers.remote_search(...args),
      remote_grove: (...args) => answers.remote_grove(...args), jump: async channel => { did.push(`jump ${channel}`); return ""; },
    }}},
  };
  withViews(context);
  const names = ["focused", "searchKey", "askForMatches", "jumpTo", "jumpHere", "keepView", "keepOwnView", "takeData"];
  vm.runInContext(`${read("keys.js")}\n${read("elsewhere.js")}\n${read("menu.js")}\n${read("keep.js")}\n${names.map(source).join("\n")}\n${page.match(/window\.groveData = async[^]*?\n\};/)[0]}`, context);
  const type = async (...keys) => { for (const key of keys) { vm.runInContext(`menuOpen() ? menuKey({key: ${JSON.stringify(key)}}) : away ? awayKey({key: ${JSON.stringify(key)}}) : searchKey({key: ${JSON.stringify(key)}})`, context); await settled(); } };
  return {context, did, type, answers};
}

test("enter on another grove's match opens its page and jumps nowhere here", async () => {
  const {context, did, type} = searching();

  await type("Enter");
  assert.deepEqual(did, [match.url]);
  assert.equal(context.search, null);
});

test("the arrows go on from this grove's matches to the others' and round again", async () => {
  const {context, type} = searching();

  await type("ArrowDown");
  assert.equal(context.search.chosen, 0);
  await type("ArrowUp");
  assert.equal(context.search.chosen, 1);
});

test("tab shows the match's block with it marked, g its grove, and coming back restores the search, zoom and view", async () => {
  const {context, type} = searching();
  const {DATA, view, search} = context, chip = context.document.getElementById();

  await type("Tab");
  assert.deepEqual([context.away.name, chip.textContent], ["Orchard", "Orchard"]);
  assert.deepEqual([context.openTree, context.zoomed, context.away.channel, context.raised], [null, "1", "c:2", "1/orchard-tree"]);
  await type("Backspace");
  assert.equal(context.zoomed, null);
  await type("Escape");
  assert.deepEqual([context.away, context.selecting], [null, null]);
  assert.deepEqual([context.DATA, context.view, context.search, context.zoomed], [DATA, view, search, "2"]);
  assert.deepEqual([[...context.statuses], chip.textContent], [["oak"], "maple"]);
});

test("the arrows move the mark through every tree of the block and round again", async () => {
  const {context, type} = searching(), marked = async key => { await type(key); return context.away.channel; };

  await type("Tab");
  assert.deepEqual([await marked("ArrowDown"), await marked("ArrowDown"), await marked("ArrowUp"), await marked("ArrowRight"), await marked("ArrowRight")], ["c:3", "c:1", "c:3", "c:1", "c:3"]);
});

test("another block zoomed to has its first lemon marked", async () => {
  const {context, type} = searching();

  await type("Tab", "2");
  vm.runInContext("drawElsewhere()", context);
  assert.deepEqual([context.zoomed, context.away.channel], ["2", "c:4"]);
});

test("a marked lemon that has gone leaves none marked for enter to open", async () => {
  const {context, did, type} = searching();

  await type("Tab");
  context.away.channel = "c:gone";
  vm.runInContext("drawElsewhere()", context);
  await type("Enter");
  assert.deepEqual(did, []);
  await type("ArrowUp", "Enter", "o");
  assert.deepEqual(did, ["https://orchard/lemon?channel=c%3A3"]);
});

test("escape goes back to the search from a grove whose block has gone", async () => {
  const {context, type, answers} = searching();

  await type("Tab");
  answers.remote_grove = async () => ({name: "Orchard", offline: "", heard: 0, page: "", data: {...grove("orchard"), blocks: []}});
  await vm.runInContext("refreshAway()", context);
  await type("Escape");
  assert.deepEqual([context.away, context.search.text, context.zoomed], [null, "t", "2"]);
});

test("the mark is on the lemon's own row, and on the title for a tree's first", async () => {
  const {context, type} = searching();
  await type("Tab");
  const b = context.DATA.blocks[0], t = b.trees[0], at = {block: b, tree: t};
  context.hits = [{...at, x: 0, y: 0, w: 9, h: 9}, {...at, label: true, x: 1, y: 20, w: 50, h: 40}, {...at, label: true, lemon: t.lemons[0], x: 30, y: 20, w: 10, h: 10}, {...at, label: true, lemon: t.lemons[1], x: 2, y: 30, w: 48, h: 10}];
  const box = n => { const {x, y, w, h} = vm.runInContext(`lemonBox({b: DATA.blocks[0], t: DATA.blocks[0].trees[0], l: DATA.blocks[0].trees[0].lemons[${n}]})`, context); return [x, y, w, h]; };

  assert.deepEqual([box(0), box(1)], [[1, 20, 50, 10], [2, 30, 48, 10]]);
});

test("a lemon chosen on the other grove opens that grove's page for it", async () => {
  const {did, type} = searching();

  await type("Tab", "ArrowUp", "Enter", "Enter");
  assert.deepEqual(did, ["https://orchard/lemon?channel=c%3A1"]);
});

test("keys that search or arrange here choose nothing there, and the choosing goes on", async () => {
  const {context, type} = searching();

  await type("Tab");
  for (const key of ["/", "S", "T", "\\", "q", " ", "k"]) {
    await type(key);
    assert.deepEqual([context.zoomed, {...context.selecting}, vm.runInContext("menuOpen()", context)], ["1", {}, false], key);
  }
});

test("a letter, a place, a whole tree or the block opens the menu for what it chose, and marks it", async () => {
  const {context, type} = searching(), offered = () => vm.runInContext("menuItems.map(([action]) => action).join()", context);

  for (const [keys, marked, menu] of [[["g"], "c:3", "open,lemon"], [[".", "a", "1"], "c:2", "open,lemon"], [["$", "g"], "c:2", "tree"], [["#"], "c:2", "block"]]) {
    await type("Tab", ...keys);
    assert.deepEqual([context.away.channel, offered()], [marked, menu], keys.join(""));
    await type("Escape", "Escape");
  }
  assert.equal(context.away, null);
});

test("backspace takes back a key half typed before it steps out to the whole grove, then home", async () => {
  const {context, type} = searching();

  await type("Tab", ".", "Backspace");
  assert.deepEqual([context.zoomed, {...context.selecting}], ["1", {}]);
  await type("Backspace");
  assert.deepEqual([context.zoomed, context.away.name], [null, "Orchard"]);
  await type("Backspace");
  assert.equal(context.away, null);
});

test("a grove that answers after the search moved on isn't shown", async () => {
  const {context, type, answers} = searching();
  let answer;
  answers.remote_grove = () => new Promise(resolve => { answer = resolve; });

  await type("Tab", "x");
  answer({name: "Orchard", data: grove("orchard")});
  await settled();
  assert.equal(context.away, null);
});

test("a disconnected grove says so and leaves the search open", async () => {
  const {context, did, type, answers} = searching();
  answers.remote_grove = async () => null;

  await type("Tab");
  assert.deepEqual(did, ["Orchard is no longer connected"]);
  assert.ok(context.search);
});

const local = {digit: "1", key: "oak-tree", letter: "a", index: 0, channel: "h:1"};
const held = () => { let give; const answer = new Promise(resolve => { give = resolve; }); return {answer, give}; };

for (const first of ["search", "remote_search"]) test(`matches show together when ${first} answers first, and a key typed before waits`, async () => {
  const {context, did, type, answers} = searching(), late = {search: held(), remote_search: held()};
  answers.search = () => late.search.answer;
  answers.remote_search = () => late.remote_search.answer;
  const was = context.search.found;

  await type("x", "ArrowDown", "Enter");
  const give = {search: [local], remote_search: [match]};
  late[first].give(give[first]);
  await settled();
  assert.deepEqual([context.search.found, did.length], [was, 0]);
  const other = first === "search" ? "remote_search" : "search";
  late[other].give(give[other]);
  await settled();
  assert.deepEqual([...did], [match.url]);
});

test("typing on drops the keys that waited for older matches", async () => {
  const {context, did, type, answers} = searching(), late = held();
  answers.search = () => late.answer;

  await type("x", "Enter", "y");
  late.give([local]);
  await settled();
  assert.deepEqual([did.length, context.search.text], [0, "txy"]);
});

test("coming back shows what changed meanwhile, with the same lemon chosen", async () => {
  const {context, type, answers} = searching();
  await type("Tab");
  answers.remote_search = async () => [{...match, channel: "c:9"}, {...match, offline: "gone"}];

  await type("Escape");
  assert.equal(context.search.chosen, 2);
  assert.equal(context.search.elsewhere[1].offline, "gone");
});

test("a chosen lemon that has gone leaves nothing chosen, until the arrows choose again", async () => {
  for (const [key, chosen] of [["ArrowDown", 0], ["ArrowUp", 1]]) {
    const {context, did, type, answers} = searching();
    await type("Tab");
    answers.remote_search = async () => [{...match, channel: "c:9"}];

    await type("Escape", "Enter");
    assert.deepEqual([context.search?.chosen, did.length], [-1, 0]);
    await type(key);
    assert.equal(context.search.chosen, chosen);
  }
});

test("a search needs no other grove's side to answer: enter jumps to this grove's match", async () => {
  const {context, did, type} = searching();
  delete context.window.pywebview.api.remote_search;
  context.setInterval = () => did.push("a timer");
  context.window.pywebview.api.search = async () => [local];
  context.DATA.blocks[0].trees[0].lemons = [lemon("h:1", "local")];

  vm.runInContext("followElsewhere()", context);
  await type("x", "Enter");
  assert.deepEqual([did, context.search], [["jump h:1"], null]);
});

test("this grove's refreshes reach its own view while another shows, which writes nothing here", async () => {
  const {context, type} = searching(), wrote = [], {api} = context.window.pywebview, {search, view} = context;
  const run = code => vm.runInContext(code, context);
  Object.assign(context, {views: {}, sizeKey: () => "s", viewKey: d => d || "grove", W: () => 9, H: () => 9, keepSettings: () => wrote.push("view"), shortKept: {}, shortShape: () => [], ageCols: 0, shortSizes: "", summoned: true});
  for (const name of ["edit", "plant", "reframe", "stump_drop"]) api[name] = async () => { wrote.push(name); return ""; };
  await type("Tab");
  const theirs = context.DATA;

  const fresh = grove("oak", lemon("h:1", "renamed"));
  fresh.blocks[1].digit = "3";  // the block this grove shows trades its number
  api.data = async () => fresh;
  await context.window.groveData();
  assert.deepEqual([context.DATA, context.zoomed, [...context.statuses]], [theirs, "1", ["orchard"]]);
  for (const name of ["edit", "plant", "reframe", "stump_drop"]) assert.match(await run(`active().write("${name}")`), /can't be changed/);
  run("view = {x: 1, y: 1, k: 2}; keepView()");
  assert.deepEqual([wrote, context.views], [[], {}]);

  await type("Escape");
  assert.deepEqual([context.DATA, context.zoomed, context.search, [...context.statuses]], [fresh, "3", search, ["oak"]]);
  assert.equal(await run('active().write("edit")'), "");
  run("keepView()");
  assert.deepEqual(wrote, ["edit", "view"]);
  assert.notEqual(view, context.view);  // refitted for the block's new number, not the other grove's
});

// The same, with the group asked for answered by *answers*.
function keeping() {
  const page = searching(), {context} = page, asked = [], kept = [];
  Object.assign(context, {asked, answers: []});
  vm.runInContext("askGroup = (names, done) => { asked.push(names); done(answers.shift()); };", context);
  const api = context.window.pywebview.api;
  api.remote_offers = async () => ({problem: "", groups: ["herbs"]});
  api.remote_keep = async (...args) => { kept.push(JSON.parse(JSON.stringify(args))); return {said: "showing it", done: true}; };
  return {...page, asked, kept};
}

test("a lemon is pulled in, and a tree or block followed, in the group chosen, without leaving the block", async () => {
  const {context, did, type, kept, asked} = keeping(), seen = {chosen: ["c:1", "one.work"], tree: "uid-t", block: "uid-b"};
  context.answers.push("herbs", "\0no group", "no group");

  await type("Tab", "a", "p", "$", "a", "f", "#", "f");
  assert.deepEqual(kept, [["g1", seen, "lemon", "herbs"], ["g1", seen, "tree", ""], ["g1", seen, "block", "no group"]]);
  assert.deepEqual([...asked[0]], ["\0no group", "herbs"]);
  assert.deepEqual([did.length, did[0], context.zoomed], [3, "showing it", "1"]);
});

test("typing narrows the groups and offers a new one unless a group is called exactly that", () => {
  const {context} = keeping();
  const choices = text => JSON.parse(JSON.stringify(context.groupChoices(["\0no group", "herbs"], text))).map(([value]) => value);

  assert.deepEqual(choices(""), ["\0no group", "herbs"]);
  assert.equal(context.groupChoices(["\0no group"], "")[0][1], "no group (the packhouse, or block 0)");
  assert.deepEqual(choices("pack"), ["pack"], "only the name is matched, not where it says no group is");
  assert.deepEqual(choices("her"), ["herbs", "her"]);
  assert.deepEqual(choices("herbs"), ["herbs"]);
  const same = context.groupChoices(["\0no group", "no group"], "no group");
  assert.deepEqual(JSON.parse(JSON.stringify(same)), [["\0no group", "no group (the packhouse, or block 0)"], ["no group", "no group"]], "a group may be called that");
});

test("a lemon shown here is looked around with no search, and coming back leaves none", async () => {
  const {context, did, type} = keeping();
  context.search = null;
  const far = channel => ({digit: "1", key: "oak-tree", channel, at: context.DATA.blocks[0].trees[0].lemons = [{channel, grove: "Orchard"}]});

  context.lookFrom(far("far:g1:c:2"));
  await settled();
  assert.deepEqual([context.away.id, context.away.channel], ["g1", "c:2"]);
  await type("Tab");
  assert.deepEqual([context.away, context.search], [null, null]);
  context.lookFrom(far("far:g1:gone:tree:t"));
  assert.deepEqual(did, ["Orchard no longer has it"]);
});

test("what no longer matches its grove is said, and nothing is kept", async () => {
  const {context, did, type, kept} = keeping();
  context.window.pywebview.api.remote_offers = async () => ({problem: "that has changed"});

  await type("Tab", "a", "p");
  assert.deepEqual([did, kept], [["that has changed"], []]);
});

test("removing names the choices the lemons were drawn by when the menu opened", () => {
  const {context} = keeping();
  const lemons = ["g1:tree:t", "g1:tree:t", "g1:block:b"].map(shown_by => ({channel: "far:g1:c", name: "x", far: true, grove: "Orchard", shown_by}));
  const block = {digit: "1", group: "oak"}, tree = {key: "k", letter: "a", label: "l", lemons};

  assert.equal(context.editTarget({block, tree}).shownBy, "g1:tree:t\ng1:block:b");
  assert.equal(context.editTarget({block, tree, lemon: lemons[2]}).shownBy, "g1:block:b");
  assert.equal(context.editTarget({block, tree: {...tree, lemons: [{channel: "c", name: "y"}]}}).far, false);
});

// The page's search and dialog keys (src/lemonaid/grove/window/static/page.html), run by `node --test`
// against the page's own functions with stand-ins for Python and the DOM.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const withViews = require("./with_views.js");

const page = fs.readFileSync(path.join(__dirname, "../../../src/lemonaid/grove/window/static/page.html"), "utf8");
const keys = fs.readFileSync(path.join(__dirname, "../../../src/lemonaid/grove/window/static/keys.js"), "utf8");
const {lemonKey} = require("../../../src/lemonaid/grove/window/static/keys.js");
const {cutLabel, groveEnd, tagParts} = require("../../../src/lemonaid/grove/window/static/layout.js");
const {groveStatuses} = require("./statuses_stand_in.js");
const source = name => page.match(new RegExp(`function ${name}\\([^]*?\\n\\}`))[0];

function searching() {
  const replies = [];
  const context = {
    search: {text: "", found: [], chosen: 0}, searchAsked: 0, zoomed: null, DATA: {blocks: []},
    draw: () => {}, goTo: () => {}, jumpTo: () => {}, module: undefined,
    chosenElsewhere: () => undefined, searchElsewhere: async () => [],
    window: {pywebview: {api: {search: () => new Promise(resolve => replies.push(resolve))}}},
  };
  withViews(context);
  vm.runInContext(`${keys}\n${source("openSearch")}\n${source("searchKey")}\nasync ${source("askForMatches")}`, context);
  return {context, replies};
}

test("choosing among matches, or an ignored key, while Python answers keeps the answer", async () => {
  for (const key of ["ArrowDown", "Shift"]) {
    const {context, replies} = searching();

    vm.runInContext("searchKey({key: 'a'})", context);
    vm.runInContext(`searchKey({key: '${key}'})`, context);
    replies[0]([{digit: "1"}]);
    await new Promise(setImmediate);
    assert.equal(context.search.found.length, 1, `${key} lost the search's answer`);
  }
});

test("an answer to text since changed is dropped", async () => {
  const {context, replies} = searching();

  vm.runInContext("searchKey({key: 'a'}); searchKey({key: 'b'})", context);
  replies[0]([{digit: "1"}, {digit: "2"}]);
  await new Promise(setImmediate);
  assert.equal(context.search.found.length, 0);
  replies[1]([{digit: "1"}]);
  await new Promise(setImmediate);
  assert.equal(context.search.found.length, 1);
});

test("Escape closes a dialog that has no field to take it", () => {
  const closed = [];
  const context = {dialogOpen: () => true, closeMenus: () => closed.push(true), window: {}};
  withViews(context);
  vm.runInContext(source("onKey"), context);

  vm.runInContext("onKey({key: 'Escape', preventDefault() {}})", context);
  vm.runInContext("onKey({key: 'x', preventDefault() {}})", context);
  assert.equal(closed.length, 1);
});

test("an answer for a search closed since doesn't reach the next one", async () => {
  const {context, replies} = searching();

  vm.runInContext("searchKey({key: 'a'}); searchKey({key: 'Escape'}); openSearch()", context);
  replies[0]([{digit: "1"}]);
  await new Promise(setImmediate);
  assert.equal(context.search.found.length, 0);
});

const menuJs = fs.readFileSync(path.join(__dirname, "../../../src/lemonaid/grove/window/static/menu.js"), "utf8");
const fromMenu = name => menuJs.match(new RegExp(`function ${name}\\([^]*?\\n\\}`))[0];
const lemon = (channel, name) => ({channel, name, session: name});

function choosing() {
  const shown = [];
  const block = {digit: "2", group: "lemonaid", trees: [
    {key: "ant", letter: "a", label: "ant", lemons: [lemon("c:1", "one"), lemon("c:2", "two")]},
    {key: "bee", letter: "b", label: "bee", lemons: [lemon("c:3", "three")]},
  ]};
  const context = {
    selecting: {}, zoomed: "2", typed: "", DATA: {blocks: [block]}, module: undefined,
    draw: () => {}, status: () => {}, said: () => {}, back: () => {}, zoomTo: () => {},
    menuBeside: target => shown.push(target),
  };
  withViews(context);
  vm.runInContext(`${keys}\n${menuJs.match(/^const farPart = .*$/m)[0]}\n${fromMenu("selectKey")}\n${fromMenu("menuForLemon")}`, context);
  const type = (...ks) => ks.forEach(k => vm.runInContext(`selectKey({key: ${JSON.stringify(k)}})`, context));
  return {context, shown, type};
}

test("tab's keys choose a tree's first lemon, another lemon, the whole tree, or the block", () => {
  const {shown, type} = choosing();

  type("a");
  type(".", "a", "1");
  type("$", "b");
  type("#");
  assert.deepEqual(shown.map(t => [t.key, t.channel, !!t.block]), [["ant", "c:1", false], ["ant", "c:2", false], ["bee", "", false], ["", "", true]]);
});

test("tab's comma reaches a tree with a comma letter: its first lemon, another, or the whole tree", () => {
  const {context, shown, type} = choosing();
  context.DATA.blocks[0].trees.push({key: "cow", letter: ",a", label: "cow", lemons: [lemon("c:4", "four"), lemon("c:5", "five")]});

  type(",", "a");
  type(".", ",", "a", "1");
  type("Shift", "$", ",", "a");
  assert.deepEqual(shown.map(t => [t.key, t.channel]), [["cow", "c:4"], ["cow", "c:5"], ["cow", ""]]);
});

test("a key tab's choosing doesn't take leaves select mode, so the next letter picks no tree", () => {
  for (const keys of [["!"], ["A"], ["ArrowDown"], ["z"], [",", "1"], [",", ","], [".", "b"], [".", "a", "7"], ["9"]]) {
    const {context, shown, type} = choosing();

    type(...keys);
    assert.equal(context.selecting, null, keys.join(" "));
    assert.deepEqual(shown, [], keys.join(" "));
  }

  const {context, shown, type} = choosing();
  context.said = () => {};
  vm.runInContext("selectKey({key: 'a', metaKey: true})", context);
  assert.equal(context.selecting, null);
  assert.deepEqual(shown, []);
});

test("a block number only begun, or one there is no block for, picks no tree in the block still shown", () => {
  for (const keys of [["1", "a"], ["1", "2"], ["1", "$"]]) {
    const {context, shown, type} = choosing();
    context.DATA.blocks.push({digit: "14", group: "far", trees: []});
    context.zoomTo = d => { if (context.DATA.blocks.some(b => b.digit === d)) context.zoomed = d; };

    type(...keys);
    assert.equal(context.selecting, null, keys.join(" "));
    assert.deepEqual(shown, [], keys.join(" "));
  }

  const {context, type} = choosing();
  context.DATA.blocks.push({digit: "14", group: "far", trees: []});
  context.zoomTo = d => { context.zoomed = d; };
  type("1", "4");
  assert.equal(context.zoomed, "14");
});

test("tab's choosing takes no shortcut, though Alt may type its symbols", () => {
  for (const event of [{key: "a", altKey: true}, {key: "a", ctrlKey: true}, {key: "Backspace", ctrlKey: true}, {key: "Backspace", altKey: true}]) {
    const {context, shown} = choosing();

    vm.runInContext(`selecting = {comma: true}; selectKey(${JSON.stringify(event)})`, context);
    assert.equal(context.selecting, null, JSON.stringify(event));
    assert.deepEqual(shown, []);
  }

  const {context} = choosing();
  vm.runInContext(`selectKey({key: "$", altKey: true})`, context);
  assert.equal(context.selecting.sigil, "$");
});

test("a block's menu recolors it and changes its number, block 0's gives back its home group's, and a lemon's or a tree's does neither, and a lemon can be ended alone or with its tree", () => {
  const context = {EDITS: null};
  withViews(context);
  const line = name => menuJs.match(new RegExp(`const ${name} = [^\\n]*`))[0];
  vm.runInContext(`const shortEdit = () => [];\n${line("EDITS")}\n${line("BLOCK_EDITS")}\n${line("HOME_EDITS")}\nconst editsFor = ${menuJs.match(/const editsFor = ([^\n]*)/)[1]}`, context);

  assert.deepEqual(JSON.parse(vm.runInContext("JSON.stringify(editsFor({block: true}).map(e => e[0]))", context)), ["color", "earlier", "later", "home"]);
  assert.deepEqual(JSON.parse(vm.runInContext("JSON.stringify(editsFor({block: true, home: true}).map(e => e[0]))", context)), ["home"]);
  assert.deepEqual(JSON.parse(vm.runInContext("JSON.stringify(editsFor({}).map(e => e[0]))", context)), ["rename", "snooze", "archive", "pin", "group", "graft", "end", "end_tree"]);
});

test("an edit's letter chooses it from the menu with or without Shift", () => {
  const chosen = [];
  const context = {menu: {style: {}}, menuTarget: {}, menuAt: 0, drawMenu: () => {}, begin: action => chosen.push(action)};
  withViews(context);
  vm.runInContext(`${menuJs.match(/const EDITS = [^\n]*/)[0]}\nvar menuItems = EDITS;\n${fromMenu("choose")}\n${fromMenu("menuKey")}`, context);

  for (const key of ["t", "T", "R", "x"]) vm.runInContext(`menuKey({key: ${JSON.stringify(key)}})`, context);
  assert.deepEqual(chosen, ["graft", "graft", "rename"]);
});

// The graft dialog, with stand-ins for its field and its trees, and the trees Enter sent to Python.
async function grafting(trees) {
  const sent = [];
  const element = () => ({style: {}, dataset: {}, classList: {on: false, toggle(_, on) { this.on = on; }}, addEventListener() {}, scrollIntoView() {}});
  const input = {...element(), value: "", focus() {}, select() {}};
  const items = trees.map(([value, label]) => ({...element(), dataset: {value}, textContent: label}));
  const dialog = {style: {}, querySelector: () => input, querySelectorAll: () => items};
  const context = {
    dialog, dialogOpen: () => true, closeMenus: () => {}, said: () => {},
    window: {pywebview: {api: {edit_info: async () => ({what: "Put it on another lemon's tree", trees, presets: [], groups: []}), edit: async (...args) => sent.push(args[4])}}},
  };
  withViews(context);
  vm.runInContext(`${menuJs.match(/const escaped = [^\n]*/)[0]}\n${fromMenu("edit")}\nasync ${fromMenu("begin")}`, context);
  await context.begin("graft", {digit: "5", key: "g", channel: "c:1"});
  const press = key => dialog.onkeydown({key, preventDefault() {}, stopPropagation() {}});
  const type = text => { input.value = text; input.oninput(); };
  const on = () => items.filter(item => item.classList.on).map(item => item.dataset.value);
  return {sent, press, type, on};
}

test("the graft dialog marks the tree Enter picks, and arrows move the mark among those the typing leaves", async () => {
  const {sent, press, type, on} = await grafting([["c:a", "5a ant"], ["c:b", "5b bee"], ["c:c", "6a bear"]]);

  assert.deepEqual(on(), ["c:a"]);
  press("ArrowUp");
  assert.deepEqual(on(), ["c:c"]);
  type("be");
  assert.deepEqual(on(), ["c:b"]);
  press("ArrowDown");
  assert.deepEqual(on(), ["c:c"]);
  press("Enter");
  assert.deepEqual(sent, ["c:c"]);
});

test("the end dialog opens on No, arrows move between No and Yes, and Enter picks", () => {
  const element = on => ({classList: {on, toggle(_, to) { this.on = to; }}, addEventListener() {}});
  for (const [keys, ends] of [[["Enter"], false], [["ArrowDown", "Enter"], true], [["ArrowUp", "Enter"], true], [["ArrowDown", "ArrowUp", "Enter"], false], [["y"], true], [["ArrowDown", "Escape"], false]]) {
    const no = element(true), yes = element(false), did = [];
    const dialog = {style: {}, focus() {}, querySelector: which => which === "[data-no]" ? no : yes};
    const context = {dialog, dialogOpen: () => true, closeMenus: () => did.push("closed"), edit: () => did.push("ended")};
    withViews(context);
    vm.runInContext(`${menuJs.match(/const escaped = [^\n]*/)[0]}\n${fromMenu("confirmEnd")}`, context);
    context.confirmEnd("end", {}, {what: "End it", lines: [], confirm: "c"});
    let onYes = false;
    for (const key of keys) {
      dialog.onkeydown({key, preventDefault() {}, stopPropagation() {}});
      if (key.startsWith("Arrow")) onYes = !onYes;
      assert.deepEqual([no.classList.on, yes.classList.on], [!onYes, onYes], keys.join(" "));
    }
    assert.deepEqual(did, [ends ? "ended" : "closed"], keys.join(" "));
  }
});

test("tab's digits build a block's number, so 1 then 2 chooses in block 12", () => {
  const shown = [];
  const block = digit => ({digit, group: `g${digit}`, trees: [{key: `t${digit}`, letter: "a", label: "a", lemons: [lemon(`c:${digit}`, digit)]}]});
  const context = {
    selecting: {}, zoomed: null, typed: "", DATA: {blocks: [block("1"), block("2"), block("12")]}, module: undefined,
    draw: () => {}, status: () => {}, said: () => {}, back: () => {}, menuBeside: target => shown.push(target),
  };
  context.zoomTo = d => { context.zoomed = d; };
  withViews(context);
  vm.runInContext(`${keys}\n${menuJs.match(/^const farPart = .*$/m)[0]}\n${fromMenu("selectKey")}\n${fromMenu("menuForLemon")}`, context);

  for (const k of ["1", "2", "a"]) vm.runInContext(`selectKey({key: ${JSON.stringify(k)}})`, context);
  assert.equal(shown[0].channel, "c:12");
  for (const k of ["2", "a"]) vm.runInContext(`selectKey({key: ${JSON.stringify(k)}})`, context);
  assert.equal(shown[1].channel, "c:2");  // a letter in between starts the number afresh
});

test("backspace in select mode backs out to where it began, then leaves it", () => {
  for (const [from, path] of [[null, [null, "leave"]], ["2", ["leave"]], ["1", ["1", "leave"]]]) {
    const context = {selecting: {}, selectFrom: from, zoomed: "2", DATA: {blocks: [{digit: "1"}, {digit: "2"}]}, draw: () => {}};
    context.goTo = d => { context.zoomed = d; };
    withViews(context);
    vm.runInContext(`${keys}\n${menuJs.match(/^const farPart = .*$/m)[0]}\n${fromMenu("selectKey")}\n${fromMenu("menuForLemon")}`, context);
    const seen = [];
    for (let i = 0; i < path.length; i++) {
      vm.runInContext("selectKey({key: 'Backspace'})", context);
      seen.push(context.selecting ? context.zoomed : "leave");
    }
    assert.deepEqual(seen, path, `select mode begun in ${from}`);
  }
});

test("a block number backed out of with backspace doesn't begin the next one", () => {
  const shown = [];
  const block = digit => ({digit, group: `g${digit}`, trees: [{key: `t${digit}`, letter: "a", label: "a", lemons: [lemon(`c:${digit}`, digit)]}]});
  const context = {
    selecting: {}, selectFrom: null, zoomed: null, typed: "", DATA: {blocks: [block("1"), block("2"), block("12")]}, module: undefined,
    draw: () => {}, status: () => {}, said: () => {}, back: () => {}, menuBeside: target => shown.push(target),
  };
  context.zoomTo = context.goTo = d => { context.zoomed = d; };
  withViews(context);
  vm.runInContext(`${keys}\n${menuJs.match(/^const farPart = .*$/m)[0]}\n${fromMenu("selectKey")}\n${fromMenu("menuForLemon")}`, context);

  for (const k of ["1", "Backspace", "2", "a"]) vm.runInContext(`selectKey({key: ${JSON.stringify(k)}})`, context);
  assert.equal(shown[0].channel, "c:2");
});

test("a lemon with a jump problem still asks Python, which may resume it", () => {
  const asked = [];
  const context = {
    hideCard: () => {}, wholeGrove: () => {}, draw: () => {}, toast: () => {}, performance,
    window: {pywebview: {api: {jump: channel => { asked.push(channel); return Promise.resolve(""); }}}},
  };
  withViews(context);
  vm.runInContext(`let jumps = 0;\n${source("jumpHere")}`, context);

  vm.runInContext("jumpHere({channel: 'claude:gone', jump_problem: 'Recorded tmux pane is gone or ambiguous; no jump made'})", context);
  assert.deepEqual(asked, ["claude:gone"]);
});

test("a jump that works goes back to the whole grove; one that fails stays to say why", async () => {
  const told = [], whole = [];
  const context = {
    hideCard: () => {}, wholeGrove: () => whole.push(true), draw: () => {}, toast: text => { if (text) told.push(text); }, performance,
    window: {pywebview: {api: {jump: channel => Promise.resolve(channel === "claude:here" ? "" : "Can't jump")}}},
  };
  withViews(context);
  vm.runInContext(`let jumps = 0;\n${source("jumpHere")}`, context);

  vm.runInContext("jumpHere({channel: 'claude:here'})", context);
  await new Promise(setImmediate);
  assert.equal(whole.length, 1);
  vm.runInContext("jumpHere({channel: 'claude:gone'})", context);
  await new Promise(setImmediate);
  assert.equal(whole.length, 1);
  assert.deepEqual(told, ["Can't jump"]);
});

test("a slow jump is logged", async () => {
  const logged = [];
  let now = 0;
  const context = {
    hideCard: () => {}, wholeGrove: () => {}, draw: () => {}, toast: () => {}, performance: {now: () => now},
    window: {pywebview: {api: {jump: async () => { now = 2400; return ""; }, log: line => logged.push(line)}}},
  };
  withViews(context);
  vm.runInContext(`let jumps = 0;\n${source("jumpHere")}`, context);

  vm.runInContext("jumpHere({channel: 'claude:ada'})", context);
  await new Promise(setImmediate);
  assert.deepEqual(logged, ["slow jump 2400ms"]);
});

test("a jump answered after a newer one changes nothing on the page", async () => {
  const told = [], whole = [], answers = [];
  const context = {
    hideCard: () => {}, wholeGrove: () => whole.push(true), draw: () => {}, toast: text => { if (text) told.push(text); }, performance,
    window: {pywebview: {api: {jump: () => new Promise(resolve => answers.push(resolve)), log: () => {}}}},
  };
  withViews(context);
  vm.runInContext(`let jumps = 0;\n${source("jumpHere")}`, context);

  vm.runInContext("jumpHere({channel: 'claude:old'}); jumpHere({channel: 'claude:new'})", context);
  answers[1]("");
  answers[0]("Can't jump");
  await new Promise(setImmediate);
  assert.equal(whole.length, 1);
  assert.deepEqual(told, []);
});

test("a toast goes after its time, and a newer one gets its own time", () => {
  const box = {style: {}}, timers = new Map();
  let last = 0;
  const context = {
    document: {getElementById: () => box},
    setTimeout: run => { timers.set(++last, run); return last; }, clearTimeout: id => timers.delete(id),
  };
  withViews(context);
  vm.runInContext(`let toastTimer = 0;\n${source("toast")}`, context);

  context.toast("Can't jump to ada");
  context.toast("Can't jump to bea");
  assert.deepEqual([box.style.display, box.textContent, timers.size], ["block", "Can't jump to bea", 1]);
  timers.get(last)();
  assert.equal(box.style.display, "none");

  context.toast("This device can't open orchard", "stays");
  assert.deepEqual([box.style.display, timers.size], ["block", 0], "one that stays gets no timer");
  context.toast("showing ada in herbs", "done");
  assert.deepEqual([box.className, timers.size], ["done", 1]);
  context.toast("Can't jump to ada");
  assert.equal(box.className, "", "a problem is red again");
});

test("a message stays through a screenshot's keys, and goes at the next other key", () => {
  const told = [];
  const context = {
    toast: text => told.push(text), awayKey: () => true, away: {}, window: {}, dialogOpen: () => false,
    menuOpen: () => false, helpOpen: () => false, MODIFIERS: ["Shift", "Meta"],
  };
  vm.createContext(context);
  vm.runInContext(source("onKey"), context);
  for (const [key, metaKey] of [["Meta", true], ["Shift", true], ["4", true], ["Shift", false]]) context.onKey({key, metaKey, preventDefault() {}});
  assert.deepEqual(told, []);
  context.onKey({key: "a", metaKey: false, preventDefault() {}});
  assert.deepEqual(told, [""]);
});

function listing(more = {}, real = []) {
  const painted = [];
  const context = {
    CW: 8, RH: 16, BG: "#0d1117", TEXT: "#e6ebf2", groveStatuses: groveStatuses(), flipped: false, listMarks: [],
    ctx: {fillRect: () => {}}, listHeight: () => 52, BOX_IN: 1, drawBox: () => {}, mix: a => a, frame: () => {}, boxEdge: () => "", unreadColor: l => l.fresh_text, shownStatus: l => l.status,
    drawTag: (_b, _t, x, y, parts) => painted.push([parts.key + parts.body, "", x, y]), otherPage: (l, x, _right, y) => painted.push(["other page", "", x, y]),
    lemonKey, txt: (text, x, y, color) => painted.push([text, color, x, y]), ...more,
  };
  context.cutLabel = cutLabel;
  withViews(context);
  vm.runInContext([page.match(/^const rowEnd = .*$/m)[0], page.match(/^const contextColor = .*$/m)[0], ...[...real, "ageText", "listTitle", "titleTxt", "listColumns", "drawList"].map(source)].join("\n"), context);
  const draw = (t, w = 480) => context.drawList({color: ""}, t, 0, 0, w, context.listTitle(t, {key: ` ${t.letter} `, body: ` ${t.label} `}, w / 8));
  return {draw, painted, marks: context.listMarks};
}

test("a list's top line stops only behind its title row's text", () => {
  const gaps = [], {draw} = listing({ctx: {fillRect: (x, _y, w, h) => h === 4 && gaps.push([x, w])}});
  const lemon = {name: "Ada", status: "blocked", brief_id: "FirBark", age: "7m ago"};
  draw({letter: "a", label: "Ada", lemons: [lemon, {...lemon, name: "Bea"}]});
  const right = 480 - 12;
  assert.deepEqual(gaps, [[right - 200 - 8, 9.5 * 8], [right - 128 - 8, 8.5 * 8], [right - 16 - 8, 3.5 * 8]]);
});

test("a list's title row is its main lemon's, and each other lemon's key takes its status's color", () => {
  const {draw, painted, marks} = listing();
  const main = {status: "blocked", name: "billing browser grove", brief_id: "RiverOak", context: "40%", age: "just now", unread: true, fresh: "#d8f25a", fresh_ink: "#0d1117", fresh_text: "#7a8eb1"}, other = {status: "done", name: "Review", brief_id: "MossFern", context: "12%", age: "2h ago", fresh_text: "#5f7396"};

  draw({key: "grove/richer-rendering", letter: "r", label: "browser grove", lemons: [main, other]});
  const row = y => painted.filter(p => p[3] === y).map(([text]) => text);
  assert.deepEqual(row(0), [" r  browser grove ", "◉", "blocked ", "RiverOak", "now"]);
  assert.deepEqual(row(16), [".r1", "Review", "MossFern", "2h"]);
  assert.deepEqual(["now", "2h"].map(age => painted.find(([text]) => text === age)[1]), ["#0d1117", "#5f7396"]);  // in its bubble while unread
  assert.equal(painted.find(([text]) => text === ".r1")[1], "#6f9fe0");
  assert.ok(!painted.some(([text]) => text.includes("richer-rendering")));
  assert.deepEqual(marks.map(m => [m.lemon, m.x, m.y]), [[main, 8 + 8 * 18, 0], [other, 4, 16]]);  // the title itself stays the tree's
});

test("a list's rows share its title's columns", () => {
  const {draw, painted} = listing(), row = {status: "blocked", brief_id: "RiverOak", age: "40m ago"};

  draw({key: "k", letter: ",a", label: "billing", lemons: [{...row, name: "billing"}, {...row, name: "Review"}, {...row, name: "Retry", emoji: "*"}]});
  const xs = text => painted.filter(p => p[0] === text).map(p => p[2]), [title, , , , key, name] = painted;
  assert.equal(key[2], title[2]);
  assert.equal(name[2], title[2] + 8 * (title[0].length - " billing ".length + 1));  // under the title's name, past its padding
  assert.equal(xs("*")[0], name[2]);
  for (const text of ["blocked ", "RiverOak", "40m"]) assert.equal(new Set(xs(text)).size, 1, text);
});

test("a long title is cut before the rest of its row, on either page", () => {
  for (const flipped of [false, true]) for (const unread of [false, true]) for (const status of ["", "blocked"]) for (const w of [320, 432, 576]) {
    const {draw, painted} = listing({flipped});
    draw({key: "k", letter: "r", label: "retry the whole billing export ".repeat(3), lemons: [{status, unread, name: "main", brief_id: "RiverOak", age: "just now"}]}, w);

    const [title, ...rest] = painted, end = title[2] + title[0].length * 8;
    assert.ok(title[0].endsWith("… "));
    assert.ok(rest.every(([, , x]) => x >= end), JSON.stringify({flipped, unread, status, w}));
  }
});

test("a long title leaves every PR link of its row on the flipped page", () => {
  const prs = [["7291", "https://example.org/7291"], ["7302", "https://example.org/7302"]];
  for (const unread of [false, true]) for (const w of [320, 432, 576]) {
    const {draw, marks} = listing({flipped: true, BRANCH: "", otherPage: undefined}, ["otherPage"]);
    draw({key: "k", letter: "r", label: "retry the whole billing export ".repeat(3), lemons: [{status: "", unread, name: "main", prs, branch: "billing/retry", model: "Sonnet 5.6", age: "4m ago"}]}, w);

    assert.deepEqual(marks.filter(m => m.url).map(m => m.url), prs.map(([, url]) => url), JSON.stringify({unread, w}));
  }
});

test("esc and backspace back out of a block, then go back to the terminal rather than closing", () => {
  const asked = [];
  const context = {
    zoomed: "3", goTo: d => { context.zoomed = d; }, draw: () => {},
    window: {pywebview: {api: {to_terminal: () => asked.push("terminal"), dismiss: () => asked.push("dismiss")}}},
  };
  withViews(context);
  vm.runInContext(source("back"), context);

  context.back();
  assert.deepEqual(asked, []);
  context.back();
  assert.deepEqual(asked, ["terminal"]);
});

test("a lemon hanging in a crown is a tap target of its own on a touch screen only", () => {
  const lemon = {channel: "claude:a"}, tree = {key: "t", lemons: [lemon]}, box = {fruit: [{x: 1, y: 2, w: 12, h: 12, lemon}]};
  for (const web of [true, false]) {  // a touch screen, then a mouse
    const context = {window: {matchMedia: () => ({matches: web})}, hits: []};
    withViews(context);
    vm.runInContext('const touch = () => window.matchMedia?.("(pointer: coarse)").matches;\n' + source("fruitHits"), context);
    context.fruitHits({digit: "1"}, box, () => tree);
    assert.deepEqual(context.hits.map(h => [h.lemon, h.tree]), web ? [[lemon, tree]] : []);
  }
});

for (const many of [12, 20]) test(`each of ${many} lemons in a tree opened on a short touch screen has its own row on the screen to tap`, () => {
  const lemons = Array.from({length: many}, (_, i) => ({channel: `claude:${i}`, name: `lemon ${i}`, status: "merge"}));
  const tree = {key: "t", label: "billing", letter: "t", lemons};
  const context = {
    W: () => 500, H: () => 269, RH: 18, CW: 9, BG: "#000", TEXT: "#fff", TAG: "#333", groveStatuses: groveStatuses(),
    view: {treeZ: 1}, hits: [], openTree: {digit: "6", key: "t"}, lemonKey,
    ctx: {fillRect() {}, beginPath() {}, moveTo() {}, lineTo() {}, stroke() {}},
    focused: () => ({b: {digit: "6", group: many === 20 ? "billing" : ""}, t: tree, each: () => tree}),
    crownShape: () => ({extent: {left: -4, right: 4, top: -6, bottom: 0}}),
    drawTree: (b, t, cx, cy) => ({groundY: cy + 18 * context.view.treeZ, fruit: []}),
    fruitHits: () => {}, txtAt: () => {}, mix: c => c,
  };
  withViews(context);
  vm.runInContext(page.match(/const shortParty = [^\n]*\nconst shownStatus = [^\n]*/)[0] + "\n" + source("drawFocus"), context);
  assert.equal(context.drawFocus(), true);
  const rows = context.hits.filter(h => h.lemon);
  assert.equal(rows.length, many);
  assert.equal(context.hits.filter(h => h.blockMenu).length, many === 20 ? 1 : 0);  // a group's title opens its block's menu
  assert.ok(rows.every(h => h.y >= 0 && h.y + h.h <= 269 && h.x >= 0 && h.x + h.w <= 500), rows.map(h => [h.x, h.y, h.y + h.h]).join(" "));
  const overlaps = (a, b) => a.x + 0.01 < b.x + b.w && b.x + 0.01 < a.x + a.w && a.y + 0.01 < b.y + b.h && b.y + 0.01 < a.y + a.h;  // rows meet edge to edge
  assert.ok(rows.every((a, i) => rows.every((b, j) => i === j || !overlaps(a, b))));
});

test("the browser's back button closes an open tree, then the block, and the page leaves no entry behind", () => {
  const listeners = {}, stack = [null];
  const history = {
    get state() { return stack[stack.length - 1]; },
    pushState: s => stack.push(s),
    back: () => { stack.pop(); listeners.popstate(); },
  };
  const context = {history, window: {addEventListener: (n, f) => { listeners[n] = f; }}, zoomed: null, openTree: null};
  context.goTo = d => { context.zoomed = d; };
  withViews(context);
  vm.runInContext(page.match(/let leaving = false;[^]*?\n\}\);(?=\nfunction back)/)[0] + "\nfunction draw() { inHistory(); }", context);
  const at = () => [vm.runInContext("zoomed", context), Boolean(vm.runInContext("openTree", context)), stack.length];

  vm.runInContext('zoomed = "6"; draw(); openTree = {digit: "6", key: "t"}; draw()', context);
  assert.deepEqual(at(), ["6", true, 2]);
  history.back();
  assert.deepEqual(at(), ["6", false, 2]);
  history.back();
  assert.deepEqual(at(), [null, false, 1]);
  vm.runInContext('zoomed = "6"; draw(); zoomed = null; draw()', context);  // a tap back out to the whole grove
  assert.deepEqual(at(), [null, false, 1]);
});

for (const loaded of [true, false]) test(`a home key return ${loaded ? "to a restored page" : "before its data arrives"} shows the whole grove and keeps the zoom's history entry as a plain one`, () => {
  const listeners = {}, stack = [null, {grove: "inside"}], store = {"lemonaid-grove-home": "1", "lemonaid-grove-zoomed": "6"}, calls = [];
  const history = {
    get state() { return stack[stack.length - 1]; },
    replaceState: s => { stack[stack.length - 1] = s; },
    back: () => calls.push("back"),
  };
  const sessionStorage = {getItem: k => store[k] ?? null, removeItem: k => { delete store[k]; }};
  const context = {history, sessionStorage, zoomedKey: "lemonaid-grove-zoomed", window: {addEventListener: (n, f) => { listeners[n] = f; }}, DATA: loaded ? {} : null, zoomed: "6", openTree: null};
  context.wholeGrove = () => { context.zoomed = null; calls.push("whole"); };
  context.draw = () => calls.push("draw");
  withViews(context);
  vm.runInContext(page.match(/let leaving = false;[^]*?\n\}\);(?=\nfunction back)/)[0], context);
  listeners.pageshow();
  assert.deepEqual(calls, loaded ? ["whole", "draw"] : []);
  assert.equal(history.state, null);
  assert.deepEqual(store, {});
  listeners.pageshow();  // an ordinary restore afterwards leaves the grove as it is
  assert.deepEqual(calls, loaded ? ["whole", "draw"] : []);
});

function prefixPresses(presses) {
  let now = 0;
  const context = {prefixAt: null, performance: {now: () => now}};
  withViews(context);
  vm.runInContext(`${source("prefixTwice")}`, context);
  return presses.map(([at, repeat]) => {
    now = at;
    return context.prefixTwice({repeat: !!repeat});
  });
}

test("two physical prefix presses within 800 ms count as a double press", () => {
  assert.deepEqual(prefixPresses([[1000], [1100]]), [false, true]);
  assert.deepEqual(prefixPresses([[1000], [1900]]), [false, false]);
});

test("a first prefix press just after startup, or a held key's repeat, is not a double press", () => {
  assert.deepEqual(prefixPresses([[500]]), [false]);
  assert.deepEqual(prefixPresses([[1000], [1500, true]]), [false, false]);
});

function zooming(native) {
  const saved = [], storage = {};
  const context = {
    window: {pywebview: {api: native}, groveNative: null}, location: {origin: "http://grove:1"},
    localStorage: {getItem: k => storage[k] ?? null, setItem: (k, v) => { storage[k] = v; }},
    views: {}, labelScales: {}, pathsKept: null, shortKept: {}, savingViews: 0, DATA: {}, zoomed: null, layouts: {}, store: null, setTimeout: f => f(), clearTimeout: () => {},
    goTo: () => {}, draw: () => {},
  };
  withViews(context);
  vm.runInContext(`${source("zoomStore")}\nasync ${source("loadZoom")}\nasync ${source("adoptNative")}\n${source("keepSettings")}`, context);
  return {context, storage, saved};
}

test("a remote window whose own Python arrives after the page loaded takes up what Python kept, before saving anything", async () => {
  const kept = {views: {"1720x920": {grove: {x: 1, y: 2, k: 9}}}, labelScales: {"1720x920": {grove: 1, block: 1}}};
  const written = [];
  const {context} = zooming(null);

  await vm.runInContext("loadZoom()", context);  // the page started on the shim's calls, so on browser storage
  assert.deepEqual(JSON.parse(JSON.stringify(context.views)), {});

  context.window.groveNative = {zoom: async () => kept, keep_zoom: (grove, now) => written.push([grove, now])};
  await vm.runInContext("adoptNative()", context);
  assert.deepEqual(JSON.parse(JSON.stringify(context.views)), kept.views);

  vm.runInContext("labelScales['1720x920'].grove = 1.2; keepSettings()", context);
  assert.equal(written.length, 1);
  assert.equal(written[0][0], "http://grove:1");
  assert.deepEqual(JSON.parse(JSON.stringify(written[0][1].views)), kept.views, "what Python kept came back with the save");
});

test("a save that fires while the window's own Python is still being read goes to the storage the views came from", async () => {
  const written = [];
  let answer;
  const {context, storage} = zooming(null);

  await vm.runInContext("loadZoom()", context);
  context.window.groveNative = {zoom: () => new Promise(resolve => { answer = resolve; }), keep_zoom: (grove, now) => written.push(now)};
  const adopting = vm.runInContext("adoptNative()", context);
  vm.runInContext("keepSettings()", context);  // a save pending or an edit made while the read is out
  assert.deepEqual(written, [], "browser-loaded views reached the window's file before its own were read");
  assert.ok(storage["lemonaid-grove-zoom"]);

  answer({views: {"1720x920": {}}});
  await adopting;
  vm.runInContext("keepSettings()", context);
  assert.equal(written.length, 1);
});

test("a remote window too old to keep zoom leaves the views in browser storage", async () => {
  const {context, storage} = zooming(null);
  context.window.groveNative = {next_grove: () => true};  // a window from before zoom was kept

  await vm.runInContext("loadZoom()", context);
  vm.runInContext("views['500x480'] = {grove: {x: 0, y: 0, k: 3}}; keepSettings()", context);
  assert.deepEqual(JSON.parse(storage["lemonaid-grove-zoom"]).views, {"500x480": {grove: {x: 0, y: 0, k: 3}}});
});

test("a browser keeps its views in its own storage and never reaches for the window's", async () => {
  const {context, storage} = zooming(undefined);
  delete context.window.pywebview;
  context.window.pywebview = {};

  await vm.runInContext("loadZoom()", context);
  vm.runInContext("views['500x480'] = {grove: {x: 0, y: 0, k: 3}}; keepSettings(); adoptNative()", context);
  assert.deepEqual(JSON.parse(storage["lemonaid-grove-zoom"]).views, {"500x480": {grove: {x: 0, y: 0, k: 3}}});
});

test("a window or browser keeps its own paths choice, and has none until the key makes one", async () => {
  const {context, storage} = zooming(undefined);
  context.window.pywebview = {};

  await vm.runInContext("loadZoom()", context);
  vm.runInContext("keepSettings()", context);
  assert.equal(JSON.parse(storage["lemonaid-grove-zoom"]).paths, null, "the config's default holds until the key is pressed");

  vm.runInContext("pathsKept = false; keepSettings(); pathsKept = null", context);
  await vm.runInContext("loadZoom()", context);
  assert.equal(context.pathsKept, false);
});

test("the blocks shown with short labels come back with the views", async () => {
  const {context, storage} = zooming(undefined);
  context.window.pywebview = {};

  vm.runInContext("store = zoomStore(); shortKept = {'block:billing': true}; keepSettings(); shortKept = {}", context);
  assert.deepEqual(JSON.parse(storage["lemonaid-grove-zoom"]).short, {"block:billing": true});
  await vm.runInContext("loadZoom()", context);
  assert.deepEqual(JSON.parse(JSON.stringify(context.shortKept)), {"block:billing": true});
});

test("a block keeps the view when its group trades digits", async () => {
  const body = page.match(/window\.groveData = async \(\) => \{[^]*?\n\};\nfunction takeData[^]*?\n\}/)[0];
  const shown = [];
  const block = (digit, group) => ({digit, group, plot: {}, trees: []});
  const context = {
    zoomed: "2", DATA: {blocks: [block("1", "a"), block("2", "b")]}, views: {}, shortKept: {}, shortSizes: "", shortShape: () => [], ageCols: () => 3, summoned: false, selecting: null,
    drag: null, moving: null, draw: () => {}, landed: () => {}, keptZoom: () => null,
    goTo: digit => shown.push(digit), JSON, Set, Object, groveStatuses: groveStatuses(),
    window: {pywebview: {api: {data: async () => ({blocks: [block("1", "b"), block("2", "a")], kinds: {}, open: [], named: []})}}},
  };
  withViews(context);
  vm.runInContext(body, context);

  await context.window.groveData();
  assert.deepEqual(shown, ["1"]);
});

test("label text follows the label size even in a view zoomed far past its layout", () => {
  const context = {MIN_TEXT: 0.62, MAX_TEXT: 1};
  withViews(context);
  vm.runInContext(source("textScale"), context);
  const at = (f, ls) => vm.runInContext(`textScale(${f}, ${ls})`, context);

  assert.ok(at(3, 1.05) > at(3, 0.99), "a step up must change the text when zoomed in");
  assert.ok(at(3, 0.5) < at(3, 0.56), "and when the label size is at its smallest");
  assert.equal(at(1, 0.85), 0.85);
});

test("the packhouse's label text is its own size at any zoom", () => {
  const context = {MIN_TEXT: 0.62, MAX_TEXT: 1};
  withViews(context);
  vm.runInContext(source("textScale"), context);

  for (const f of [0.1, 1, 5]) assert.equal(vm.runInContext(`textScale(${f}, 2.5, true)`, context), 2.5);
});

test("the packhouse's text shrinks until its bays fit the window's height", () => {
  const context = {CW: 8, RH: 16, LIST_COLS: 40};
  withViews(context);
  vm.runInContext(source("houseBays") + source("houseText") + page.match(/const baySlots = [^\n]*/)[0], context);
  const bottom = k => vm.runInContext(`(() => { const b = houseBays(${k}, 1200, 1280); return Math.ceil(6 / b.cols) * 16 * ${k} * 7.5 + 16 * 1.6; })()`, context);
  const k = vm.runInContext("houseText(2.5, 1200, 640, 6, 1280)", context);

  assert.ok(bottom(2.5) > 640, "the full size would not fit");
  assert.ok(k < 2.5 && bottom(k) <= 640, "the text is cut back until it does");
  assert.equal(vm.runInContext("houseText(1, 1200, 640, 1, 1280)", context), 1);
  assert.equal(vm.runInContext("baySlots([{bay: 3}, {}])", context), 4, "a sparse saved bay still takes its place in the grid");
});

test("the packhouse's label size is its own once changed, else the shared block size", () => {
  const context = {
    DEFAULT_SCALES: {grove: 0.85, block: 0.95}, zoomed: "0", sizeKey: () => "s",
    DATA: {blocks: [{digit: "0", plot: {texture: "house"}}, {digit: "2", plot: {}}]},
    isHouse: b => b.plot.texture === "house",
    labelScales: {s: {grove: 0.85, block: 0.95, packhouse: 1.2}},
  };
  withViews(context);
  vm.runInContext(page.match(/const scaleKey = [^\n]*/)[0] + page.match(/const labelScale = [^\n]*/)[0], context);

  assert.equal(vm.runInContext("labelScale()", context), 1.2);
  context.zoomed = "2";
  assert.equal(vm.runInContext("labelScale()", context), 0.95);
  context.zoomed = null;
  assert.equal(vm.runInContext("labelScale()", context), 0.85);
});

test("taking the focus back keeps the block, and only a summon or a hide returns to the whole grove", () => {
  const listeners = {}, shown = [];
  const context = {
    zoomed: "2", DATA: {}, summoned: true, shown: false, drawn: 0, typed: "x", drag: {}, press: {}, moving: {}, search: {text: "q"}, selecting: {mode: "a"},
    fitW: 1, fitH: 1, DPR: 1, innerWidth: 1, innerHeight: 1, devicePixelRatio: 1, refit: () => {}, draw: () => { context.drawn++; },
    wholeGrove: () => shown.push("whole"), window: {addEventListener: (n, f) => { listeners[n] = f; }},
  };
  withViews(context);
  vm.runInContext(page.match(/window\.setShown = v => \{[^]*?\n\};/)[0], context);
  vm.runInContext(page.match(/window\.addEventListener\("focus",[^]*?\n\}\);/)[0], context);

  listeners.focus();
  assert.deepEqual(shown, [], "a click or cmd+tab back to the window keeps its view");
  assert.equal(context.zoomed, "2");
  assert.deepEqual([context.typed, context.drag, context.press, context.moving], ["", null, null, null], "a press whose release went elsewhere is dropped");
  assert.equal(context.search.text, "q");
  assert.equal(context.drawn, 1, "the frame is redrawn without the cancelled drag");

  context.summoned = false;
  listeners.focus();
  assert.equal(context.search, null, "a browser page still clears a search and select mode");
  assert.equal(context.selecting, null);
  context.summoned = true;

  context.window.setShown(true);
  context.window.setShown(false);
  assert.deepEqual(shown, ["whole", "whole"], "a summon and a hide both open on the whole grove");

  context.summoned = false;
  context.window.setShown(true);
  assert.deepEqual(shown, ["whole", "whole"], "a page that stays open keeps its block when shown");
});

test("a refresh that moves the zoomed block leaves select mode, so a half-made choice picks nothing", async () => {
  const body = page.match(/window\.groveData = async \(\) => \{[^]*?\n\};\nfunction takeData[^]*?\n\}/)[0];
  const block = (digit, group) => ({digit, group, plot: {}, trees: []});
  const context = {
    zoomed: "2", DATA: {blocks: [block("2", "b")]}, views: {}, shortKept: {}, shortSizes: "", shortShape: () => [], ageCols: () => 3, summoned: false, selecting: {comma: true}, typed: "",
    drag: null, moving: null, draw: () => {}, said: () => {}, landed: () => {}, keptZoom: () => null, goTo: () => {}, JSON, Set, Object, groveStatuses: groveStatuses(),
    window: {pywebview: {api: {data: async () => ({blocks: [block("3", "b")], kinds: {}, open: [], named: []})}}},
  };
  withViews(context);
  vm.runInContext(body, context);

  await context.window.groveData();
  assert.equal(context.selecting, null);
});

test("a packhouse bay draws lemons of a kind with only one sprite, in the middle of its row", () => {
  const drawn = [], sprite = ["hf", "fs"], noop = () => {};
  const tree = {key: "t", label: "ada", letter: "a", lemons: [{}, {}], kind: {fruit: {sprites: [sprite]}}};
  const context = {
    zoomed: null, CW: 8, RH: 16, YS: 2, view: {k: 8}, sx: x => x, sy: y => y, hits: [], groveStatuses: groveStatuses(), ROOF: "", BG: "", FLOOR: "", TEXT: "", TAG: "",
    ctx: {fillRect: noop}, mix: noop, frame: noop, txtAt: noop, cutLabel, worst: () => "",
    drawPixels: (x, y, px, color, flip, shape) => drawn.push({y, h: shape.length * px, shape}),
  };
  withViews(context);
  vm.runInContext(source("spriteAt") + "\n" + source("drawHouse"), context);
  context.drawHouse({digit: "0", plot: {x: 0, y: 0, w: 60, h: 20}, trees: [tree]}, {reserve: noop}, 1);
  const row = context.hits.find(h => h.tree);
  assert.deepEqual(drawn.map(d => d.shape), [sprite, sprite]);
  assert.ok(drawn.every(d => Math.abs(d.y + d.h / 2 - (row.y + row.h / 2)) <= 0.5));
});

test("a bare tree is drawn in its kind's bark, and a kind with an outline leaves a taller one", () => {
  const layout = fs.readFileSync(path.join(__dirname, "../../../src/lemonaid/grove/window/static/layout.js"), "utf8");
  const drawn = outline => {
    const context = {
      zoomed: null, CW: 8, RH: 16, view: {treeZ: 1}, BG: "bg", TRUNK: "", TRUNK_SHADE: "", treeScale: () => 1, shadow: () => {}, stamp: () => {}, txtAt: () => {},
      mix: color => color, hex: color => { seen.add(color); return [0, 0, 0]; }, ImageData: class { constructor(w, h) { this.data = {set: (_c, at) => { top = Math.min(top, Math.floor(at / 4 / w) - h); }}; } },
    };
    let top = 0; const seen = new Set();
    withViews(context);
    vm.runInContext(layout + "\nconst DEAD_LEAVES = ['leaf', 'leaf', 'leaf'];\n" + source("drawStump"), context);
    context.drawStump({key: "t", label: "", kind: {outline, boughs: true, bark: ["lit", "dark"]}}, 100, 100, 1);
    return {top, seen};
  };
  const round = drawn([]), snag = drawn([[0, 0.05], [1, 0.6]]);
  assert.ok(snag.top < round.top - 3);
  assert.ok([round, snag].every(d => d.seen.has("lit") && d.seen.has("dark")));
});

test("a lemon's key and its status word take the colors the config gives its status", () => {
  const {draw, painted} = listing({groveStatuses: groveStatuses([{name: "blocked", fill: "#ffffff", text: "#fafafa", on_fill: "#000000", rank: 20}, {name: "done", fill: "#285995", text: "#6f9fe0", on_fill: "#ffffff", rank: 1000}])});
  const row = {status: "blocked", brief_id: "RiverOak", age: "4m ago"};

  draw({key: "k", letter: "a", label: "billing", lemons: [{...row, name: "billing"}, {...row, name: "Review"}]});
  assert.equal(painted.find(([text]) => text === ".a1")[1], "#fafafa");
  assert.ok(painted.filter(([text]) => text === "blocked ").every(([, color]) => color === "#fafafa"));
});

test("a tree's tag writes its key's status and its name in the ink the config gives the status's fill", () => {
  const painted = [];
  const context = {
    CW: 8, RH: 16, BG: "#000", TEXT: "#e6ebf2", TAG: "#4a5260", PULSE_DEPTH: 0.45, flipped: false, zoomed: null, ctx: {fillRect() {}}, mix: a => a, phase: () => 0,
    worst: () => "merge", txt: (text, x, y, color, fill) => painted.push([text, color, fill]),
    groveStatuses: groveStatuses([{name: "merge", fill: "#1b5e20", text: "#43a047", on_fill: "#ffffff", rank: 40}]),
  };
  withViews(context);
  vm.runInContext(source("drawTag"), context);
  context.drawTag({}, {lemons: [{status: "merge"}]}, 0, 0, {key: " a ", body: " billing "});
  assert.deepEqual(painted.find(([text]) => text === " billing ").slice(1), ["#ffffff", "#1b5e20"]);
});

test("another grove's name is painted in its color at the end of a tree's title, and outlasts the tree's own name", () => {
  const t = {letter: "a", label: "a long session name · Orchard", grove: "Orchard", grove_color: "#eba147", grove_ink: "#0b0e13", lemons: [{status: ""}]};
  const parts = tagParts({digit: "1"}, t, null, false, 20), painted = [];
  assert.equal(parts.body, " a long se… · Orchard ");
  const context = {
    CW: 8, RH: 16, BG: "#000", TEXT: "#e6ebf2", TAG: "#4a5260", PULSE_DEPTH: 0.45, flipped: false, zoomed: null, ctx: {fillRect() {}}, mix: a => a, phase: () => 0,
    worst: () => "", txt() {}, txtAt: (text, x, _y, color, bg) => painted.push([text, x, color, bg]), groveStatuses: groveStatuses(), groveEnd,
    window: {groveGroves: {chipOf: t => ({color: t.grove_color, ink: t.grove_ink})}},
  };
  vm.createContext(context);
  vm.runInContext([source("groveChip"), source("drawTag")].join("\n"), context);
  context.drawTag({}, t, 0, 0, parts);
  const end = (parts.key + parts.body).length * 8;
  assert.deepEqual(painted, [["  ", end - 11 * 8, "#e6ebf2", "#4a5260"], [" Orchard ", end - 9 * 8, "#0b0e13", "#eba147"]]);

  painted.length = 0;
  context.drawTag({}, t, 0, 0, {key: " a ", body: " 1/1 · 40% "});  // the flip key's figures
  assert.deepEqual(painted, []);
});

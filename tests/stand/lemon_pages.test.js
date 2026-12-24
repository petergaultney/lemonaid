// The chips that swap a lemon's brief for one of its pages (src/lemonaid/stand/lemon_pages.js), run by `node --test`.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const script = ["page_menu.js", "lemon_pages.js"].map(name => fs.readFileSync(path.join(__dirname, "../../src/lemonaid/stand", name), "utf8")).join("\n");

const element = () => {
  const classes = new Set(), heard = {};
  return {
    hidden: false, shown: true, getClientRects() { return this.shown ? [{}] : []; }, style: {kept: {}, setProperty(name, value) { this.kept[name] = value; }}, offsetLeft: 0, offsetWidth: 0, scrollLeft: 0, open: false, showModal() { this.open = true; }, close() { this.open = false; }, getBoundingClientRect: () => ({bottom: 0, right: 0}), contentWindow: {asked: 0, sheets: [], postMessage(sent) { if (sent.lemonaidAsks) this.asked += 1; if (sent.lemonaidSheet) this.sheets.push(sent.lemonaidSheet); }}, attributes: {}, children: [], dataset: {},
    classList: {toggle: (name, on) => (on ? classes.add(name) : classes.delete(name)), contains: name => classes.has(name)},
    addEventListener: (kind, run) => { heard[kind] = run; },
    click: () => heard.click(),
    loaded: () => heard.load(),
    getAttribute(name) { return this.attributes[name] ?? null; },
    setAttribute(name, value) { this.attributes[name] = value; },
    removeAttribute(name) { delete this.attributes[name]; },
    cloneNode() { return {...element(), attributes: {...this.attributes}, hidden: this.hidden}; },
    replaceWith(next) { this.replacedBy = next; },
    replaceChildren(...children) { this.children = children; },
  };
};

const page = (search = "") => {
  const observed = [], heard = {}, timers = [];
  const context = {
    location: {search}, URLSearchParams, innerWidth: 1024,
    localStorage: {kept: {}, getItem(k) { return this.kept[k] ?? null; }, setItem(k, v) { this.kept[k] = v; }},
    document: {createElement: element, hidden: false, addEventListener: (kind, run) => { heard[kind] = run; if (kind === "keydown") context.document.keys = run; }},
    addEventListener: (kind, run) => { heard[kind] = run; },
    setTimeout: run => timers.push(run), clearTimeout: id => { if (id) timers[id - 1] = null; },
    ResizeObserver: class { constructor(run) { observed.push(run); } observe() {} },
  };
  context.window = context;
  vm.runInNewContext(script, context);
  const pane = {...element(), clientWidth: 400}, chips = element(), frame = element(), tab = element(), told = [];
  const pages = context.grovePages("claude:abc", pane, chips, frame, tab, (token, latest) => told.push(`${token}:${latest}`));
  const live = () => { let each = frame; while (each.replacedBy) each = each.replacedBy; return each; };
  const say = (comments, source = live().contentWindow) => heard.message({source, data: {lemonaidComments: {page: live().getAttribute("src").split("/")[1], ...comments}}});
  const reload = (version, scroll = [0, 0]) => heard.message({source: live().contentWindow, data: {lemonaidReload: {page: live().getAttribute("src").split("/")[1], version: String(version), root: true, scroll}}});
  const waited = () => timers.splice(0, timers.length, ...timers.map(() => null)).forEach(run => run?.());
  const row = () => chips.children[0].children;
  return {pages, row, reload, pane, chips, frame, live, tab, told, context, heard, say, waited, resized: () => observed.forEach(run => run())};
};

const listed = [{name: "cost", title: "Cost by week", token: "t1", changed: "5", latest: "5", new: true}, {name: "form", title: "Form", token: "t2", changed: "7", latest: "7", new: true}];

test("without pages there are no chips and the brief stays", () => {
  const {pages, chips, pane, frame} = page();
  pages.show([]);

  assert.equal(chips.hidden, true);
  assert.equal(pane.classList.contains("paged"), false);
  assert.equal(frame.hidden, true);
});

test("a chip shows its page in the brief's place, and the brief chip goes back", () => {
  const {pages, row, pane, live, context} = page();
  pages.show(listed);
  assert.deepEqual(row().map(c => c.textContent), ["brief", "cost", "form"]);

  row()[2].click();
  assert.equal(live().getAttribute("src"), "p/t2/?v=7");
  assert.equal(pane.classList.contains("paged"), true);
  assert.equal(context.localStorage.kept["lemonaid-page:claude:abc"], "form");

  row()[0].click();
  assert.equal(pane.classList.contains("paged"), false);
  assert.equal(live().hidden, true);
});

test("the address picks a page, a replaced page loads again, and a hidden pane waits to load it", () => {
  const {pages, pane, live, resized, say} = page("?page=cost");
  pane.clientWidth = 0;
  pages.show(listed);
  assert.equal(live().getAttribute("src"), null);

  pane.clientWidth = 400;
  resized();
  assert.equal(live().getAttribute("src"), "p/t1/?v=5");

  say({off: true});  // a page without comments has no way to offer the new version
  pages.show([{...listed[0], changed: "6"}, listed[1]]);
  assert.equal(live().getAttribute("src"), "p/t1/?v=6");
});

test("switching pages replaces the frame, since a changed src on a loaded frame adds back-history entries", () => {
  const {pages, row, frame, live} = page();
  pages.show(listed);
  row()[1].click();
  assert.equal(frame.getAttribute("src"), "p/t1/?v=5");
  assert.equal(frame.replacedBy, undefined);  // the first load reuses the frame

  row()[2].click();
  assert.equal(frame.getAttribute("src"), "p/t1/?v=5");
  assert.equal(live().getAttribute("src"), "p/t2/?v=7");
  assert.notEqual(live(), frame);
});

test("a page no device has opened is marked new until this one opens it, which tells the stand", () => {
  const {pages, row, tab, pane, told, say, reload} = page("?page=cost");
  pane.clientWidth = 0;
  pages.show(listed);
  assert.equal(tab.getAttribute("data-pages"), "2");
  assert.equal(tab.classList.contains("fresh"), true);
  assert.deepEqual(row().slice(0, 3).map(c => c.classList.contains("new")), [false, true, true]);
  assert.deepEqual(told, []);

  pane.clientWidth = 400;
  row()[1].click();
  assert.deepEqual(told, []);  // not before its comments are drawn
  say({writing: false, answer: ""});
  assert.deepEqual(told, ["t1:5"]);
  assert.deepEqual(row().slice(0, 3).map(c => c.classList.contains("new")), [false, false, true]);

  pages.show([{...listed[0], new: false}, {...listed[1], new: false}]);  // opened on another device
  assert.equal(tab.classList.contains("fresh"), false);

  pages.show([{...listed[0], changed: "6", latest: "6", new: true}, {...listed[1], new: false}]);
  say({writing: false, answer: ""});
  assert.equal(tab.classList.contains("fresh"), true);  // the page offers the new version, which isn't opened until it is loaded
  reload(6);
  say({writing: false, answer: ""});
  assert.equal(tab.classList.contains("fresh"), false);
  assert.deepEqual(told, ["t1:5", "t1:6"]);
  pages.show([]);
  assert.equal(tab.getAttribute("data-pages"), null);
});

const drafting = {writing: true, answer: ""}, done = {writing: false, answer: ""};

test("a page someone is writing a comment on keeps its version, and its dot, until they are done", () => {
  const {pages, row, live, told, say, reload} = page("?page=cost");
  pages.show(listed);
  say(done);
  say(drafting);
  pages.show([{...listed[0], changed: "6", latest: "6"}, listed[1]]);
  assert.equal(live().getAttribute("src"), "p/t1/?v=5");
  assert.equal(row()[1].classList.contains("new"), true);

  say(done, {});  // another window has no say
  assert.equal(live().getAttribute("src"), "p/t1/?v=5");

  say(done);
  assert.equal(live().getAttribute("src"), "p/t1/?v=5");  // the page offers the new version, it isn't loaded under the reader
  reload(6);
  assert.equal(live().getAttribute("src"), "p/t1/?v=6");
  say(done);
  assert.deepEqual(told, ["t1:5", "t1:6"]);

  say(drafting);
  row()[2].click();  // another page is the person's own choice
  assert.equal(live().getAttribute("src"), "p/t2/?v=7");
});

test("a draft lost to a document without comments stops holding the page back", () => {
  const {pages, live, say, waited} = page("?page=cost");
  pages.show(listed);
  live().loaded();
  say(drafting);
  pages.show([{...listed[0], changed: "6", latest: "6"}, listed[1]]);

  live().loaded();
  assert.equal(live().contentWindow.asked, 2);
  say(drafting);  // the document still has it, as after going back
  waited();
  assert.equal(live().getAttribute("src"), "p/t1/?v=5");

  live().loaded();
  waited();
  assert.equal(live().getAttribute("src"), "p/t1/?v=6");
});

test("a page without comments is opened once it has loaded", () => {
  const {pages, live, told, waited} = page("?page=cost");
  pages.show(listed);
  live().loaded();
  assert.deepEqual(told, []);

  waited();
  assert.deepEqual(told, ["t1:5"]);
});

test("an answer stays marked when a page loads without saying what it drew", () => {
  const {pages, live, told, waited} = page("?page=cost");
  pages.show([{...listed[0], latest: "5:k7f"}, listed[1]]);
  live().loaded();
  waited();
  assert.deepEqual(told, []);
});

test("a page that turned comments off is opened without its answers, but not by a file it links to", () => {
  const {pages, row, told, say} = page("?page=cost");
  pages.show([{...listed[0], latest: "5:k7f"}, {...listed[1], latest: "7:m2x"}]);
  say({off: true});
  say({off: true});
  assert.deepEqual(told, ["t1:5:k7f"]);

  row()[2].click();
  say({off: false});  // a file with comments off, before the page's first one said anything
  assert.deepEqual(told, ["t1:5:k7f"]);
});

test("another page that a link shows in the frame doesn't speak for this one, but may hold a draft", () => {
  const {pages, live, told, say} = page("?page=cost");
  pages.show([{...listed[0], latest: "5:k7f"}, listed[1]]);
  say({page: "t2", off: true});
  say({page: "t2", writing: false, answer: "k7f"});
  assert.deepEqual(told, []);

  say({page: "t2", writing: true, answer: ""});
  pages.show([{...listed[0], changed: "6", latest: "6:k7f"}, listed[1]]);
  assert.equal(live().getAttribute("src"), "p/t1/?v=5");
});

test("a document without comments that a page links to doesn't open the page's answers", () => {
  const {pages, live, told, say, waited} = page("?page=cost");
  pages.show(listed);
  live().loaded();
  say(done);
  live().loaded();
  waited();
  pages.show([{...listed[0], latest: "5:k7f"}, listed[1]]);
  assert.deepEqual(told, ["t1:5"]);
});

test("an answer stays marked when the reader leaves before the page has drawn it", () => {
  const {pages, row, live, told, say} = page("?page=cost");
  pages.show(listed);
  say(done);
  const left = live().contentWindow;
  pages.show([{...listed[0], latest: "5:k7f"}, listed[1]]);
  row()[2].click();
  say({writing: false, answer: "k7f"}, left);
  assert.equal(row()[1].classList.contains("new"), true);
  assert.deepEqual(told, ["t1:5"]);

  row()[1].click();
  say({writing: false});  // its comments haven't been fetched
  assert.deepEqual(told, ["t1:5"]);
  say({writing: false, answer: "k7f"});
  assert.equal(row()[1].classList.contains("new"), false);
  assert.deepEqual(told, ["t1:5", "t1:5:k7f"]);
});

test("an answer drawn out of sight is marked until the window and the pane are looked at", () => {
  const {pages, pane, row, told, heard, context, say, resized} = page("?page=cost");
  pages.show(listed);
  say(done);
  context.document.hidden = true;
  pane.clientWidth = 0;
  pages.show([{...listed[0], latest: "5:k7f"}, listed[1]]);
  say({writing: false, answer: "k7f"});
  context.document.hidden = false;
  heard.visibilitychange();
  assert.equal(row()[1].classList.contains("new"), true);

  pane.clientWidth = 400;
  resized();
  assert.equal(row()[1].classList.contains("new"), false);
  assert.deepEqual(told, ["t1:5", "t1:5:k7f"]);
});

const token = "0123456789abcdef0123456789abcdef";

const click = (href, extra = {}) => ({target: {closest: () => ({href})}, defaultPrevented: false, button: 0, ...extra});

const withPage = () => {
  const made = page();
  made.context.location.href = "https://grove.example/lemon";
  made.context.URL = URL;
  made.pages.show([{name: "cost", title: "Cost", token, changed: "1", latest: "1", new: false}]);
  return made;
};

test("a plain click on the root of one of the lemon's pages shows it in the frame", () => {
  const {pages, frame} = withPage();

  assert.equal(pages.follow(click(`https://grove.example/p/${token}/`)), true);
  assert.match(frame.getAttribute("src"), new RegExp(`^p/${token}/`));
});

test("a link to a page's other file, query or fragment, or another lemon's page, is left to the browser", () => {
  const {pages} = withPage();

  for (const href of [`https://grove.example/p/${token}/b.html`, `https://grove.example/p/${token}/?r=w`,
    `https://grove.example/p/${token}/#x`, `https://grove.example/p/${"f".repeat(32)}/`]) {
    assert.equal(pages.follow(click(href)), false, href);
  }
});

test("a modified click on a page link is left to the browser", () => {
  const {pages} = withPage();

  for (const extra of [{metaKey: true}, {ctrlKey: true}, {shiftKey: true}, {altKey: true}, {button: 1}]) {
    assert.equal(pages.follow(click(`https://grove.example/p/${token}/`, extra)), false);
  }
});

test("the stand keeps the comments sheet's height a page reports, and gives it to each page it loads", () => {
  const {pages, live, heard, context} = page("?page=cost");
  pages.show(listed);
  live().loaded();
  assert.deepEqual(live().contentWindow.sheets, []);

  heard.message({source: {}, data: {lemonaidSheet: 30}});  // not the frame's own page
  heard.message({source: live().contentWindow, data: {lemonaidSheet: 70}});
  assert.equal(String(context.localStorage.kept["lemonaid-comments-sheet"]), "70");

  live().loaded();
  assert.deepEqual(live().contentWindow.sheets, [70]);
});

const menuOf = chips => {
  const [sizes, choices, alone] = chips.children[2].children;
  const [, smaller, shown, larger] = sizes.children;
  return {sizes, choices: choices.children, alone, smaller, shown, larger};
};

test("the page menu lists every page, and a choice there shows it", () => {
  const {pages, chips, live} = page();
  pages.show(listed);
  assert.deepEqual(menuOf(chips).choices.map(c => c.textContent), ["brief", "cost", "form"]);
  assert.equal(menuOf(chips).sizes.hidden, true);  // the brief has no text size

  menuOf(chips).choices[2].click();
  assert.equal(live().getAttribute("src"), "p/t2/?v=7");
  assert.equal(menuOf(chips).alone.href, "p/t2/");
});

test("a text size is kept for each page and scales its frame", () => {
  const {pages, chips, pane, row} = page("?page=cost");
  pages.show(listed);
  menuOf(chips).smaller.click();
  menuOf(chips).smaller.click();
  assert.equal(menuOf(chips).shown.textContent, "80%");
  assert.equal(pane.style.kept["--pagesize"], 0.8);

  row()[2].click();
  assert.equal(pane.style.kept["--pagesize"], 1);
  row()[1].click();
  assert.equal(pane.style.kept["--pagesize"], 0.8);
});

test("removing the last page closes an open menu", () => {
  const {pages, chips} = page("?page=cost");
  pages.show(listed);
  chips.children[1].click();
  assert.equal(chips.children[2].open, true);

  pages.show([]);
  assert.equal(chips.children[2].open, false);
});

test("the menu ends under its button, unless that would put it off the left edge", () => {
  const {pages, chips, context} = page("?page=cost");
  const [, button, dialog] = chips.children;
  context.innerWidth = 1024;
  dialog.offsetWidth = 360;
  pages.show(listed);
  for (const [edge, right] of [[600, "424px"], [150, "656px"]]) {
    button.getBoundingClientRect = () => ({bottom: 80, right: edge});
    button.click();
    assert.equal(dialog.style.kept["--right"], right);
  }

});

test("reloading a page loads the version it names and gives the new frame the reader's place", () => {
  const {pages, frame, live, say, reload} = page("?page=cost");
  pages.show(listed);
  frame.loaded();
  say(done);
  pages.show([{...listed[0], changed: "6", latest: "6"}, listed[1]]);
  assert.equal(live().getAttribute("src"), "p/t1/?v=5");

  reload(6, [0, 340]);
  assert.equal(live().getAttribute("src"), "p/t1/?v=6");
  const sent = [];
  live().contentWindow.postMessage = message => sent.push(message);
  live().loaded();
  assert.deepEqual(JSON.parse(JSON.stringify(sent.filter(m => m.lemonaidScroll))), [{lemonaidScroll: [0, 340]}]);

  live().loaded();
  assert.equal(sent.filter(m => m.lemonaidScroll).length, 1);  // only the load it was for
});

test("a reload that names no version, or one of another page, is ignored", () => {
  const {pages, live, say, heard} = page("?page=cost");
  pages.show(listed);
  say(done);
  heard.message({source: live().contentWindow, data: {lemonaidReload: {page: "t1", version: "../x", scroll: [0, 1]}}});
  heard.message({source: live().contentWindow, data: {lemonaidReload: {page: "t2", version: "9", scroll: [0, 1]}}});
  assert.equal(live().getAttribute("src"), "p/t1/?v=5");
});

test("a document a page links to reloads itself, and so does one from another page", () => {
  const {pages, live, say, heard} = page("?page=cost");
  pages.show(listed);
  say(done);
  const sent = [];
  live().contentWindow.postMessage = message => sent.push(message);
  const send = reload => heard.message({source: live().contentWindow, data: {lemonaidReload: {page: "t1", version: "6", scroll: [0, 1], ...reload}}});
  send({root: false});
  send({page: "t9", root: true});
  assert.equal(sent.filter(m => m.lemonaidReloadHere).length, 2);
  assert.equal(live().getAttribute("src"), "p/t1/?v=5");
});

test("the version a document says it drew is the one that opens the page, whatever was asked for", () => {
  const {pages, live, told, say} = page("?page=cost");
  pages.show(listed);  // asked for 5
  say({writing: false, answer: "", version: "7"});
  assert.deepEqual(told, []);

  pages.show([{...listed[0], changed: "7", latest: "7"}, listed[1]]);
  assert.deepEqual(told, ["t1:7"]);  // the report it already made is enough
  assert.equal(live().getAttribute("src"), "p/t1/?v=5");  // nothing was loaded again
});

test("Shift+R in the stand is passed to the page's frame, unless it is typing or the frame is hidden", () => {
  const {pages, live, say, context, row} = page("?page=cost");
  const heard = [];
  pages.show(listed);
  say(done);
  live().contentWindow.postMessage = message => heard.push(message);
  const press = (target, extra = {}) => context.document.keys({key: "R", code: "KeyO", shiftKey: true, target, preventDefault() { this.prevented = true; }, ...extra});
  press({tagName: "DIV"});
  press({tagName: "TEXTAREA"});
  press({tagName: "DIV"}, {altKey: true});
  assert.equal(heard.filter(m => m.lemonaidReloadKey).length, 1);

  live().shown = false;  // behind a vault note, which hides the pane's contents with CSS
  press({tagName: "DIV"});
  live().shown = true;
  row()[0].click();  // the brief is showing
  press({tagName: "DIV"});
  assert.equal(heard.filter(m => m.lemonaidReloadKey).length, 1);
});

test("only the shown page hands the stand its keys, and never as events of the stand's own", () => {
  const {pages, live, context, heard} = page("?page=cost");
  const taken = [];
  context.grovePassedKeys = {prefix: {ctrl: false, key: "`"}, take: key => taken.push(key), drop: () => taken.push("drop")};
  pages.show(listed);
  heard.message({source: {}, data: {lemonaidKey: {key: "`", ctrlKey: false}}});
  heard.message({source: live().contentWindow, data: {lemonaidKey: {key: "`", ctrlKey: false}}});  // not focused
  context.document.activeElement = live();
  heard.message({source: live().contentWindow, data: {lemonaidKey: {key: "`", ctrlKey: false}}});
  context.document.activeElement = null;
  heard.message({source: live().contentWindow, data: {lemonaidKeyDrop: true}});
  assert.equal(JSON.stringify(taken), JSON.stringify([{key: "`", ctrlKey: false}, "drop"]));
});

test("a page that is replaced, reloads or is taken away leaves no prefix pending", () => {
  const {pages, live, context, waited} = page("?page=cost");
  let drops = 0;
  context.grovePassedKeys = {prefix: {ctrl: false, key: "`"}, drop: () => { drops += 1; }};
  pages.show(listed);
  live().loaded();
  waited();  // it has no comments, so a new version is loaded at once
  const before = drops;
  pages.show([{...listed[0], changed: "6", latest: "6"}, listed[1]]);
  assert.equal(drops, before + 1);

  live().loaded();  // as when a document reloads itself in its frame
  assert.equal(drops, before + 2);

  pages.show([]);
  assert.equal(drops, before + 3);
});

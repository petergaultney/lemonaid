// The chips that swap a lemon's brief for one of its pages (src/lemonaid/stand/lemon_pages.js), run by `node --test`.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const script = fs.readFileSync(path.join(__dirname, "../../src/lemonaid/stand/lemon_pages.js"), "utf8");

const element = () => {
  const classes = new Set(), heard = {};
  return {
    hidden: false, attributes: {}, children: [], dataset: {},
    classList: {toggle: (name, on) => (on ? classes.add(name) : classes.delete(name)), contains: name => classes.has(name)},
    addEventListener: (kind, run) => { heard[kind] = run; },
    click: () => heard.click(),
    getAttribute(name) { return this.attributes[name] ?? null; },
    setAttribute(name, value) { this.attributes[name] = value; },
    removeAttribute(name) { delete this.attributes[name]; },
    cloneNode() { return {...element(), attributes: {...this.attributes}, hidden: this.hidden}; },
    replaceWith(next) { this.replacedBy = next; },
    replaceChildren(...children) { this.children = children; },
  };
};

const page = (search = "") => {
  const observed = [];
  const context = {
    location: {search}, URLSearchParams,
    localStorage: {kept: {}, getItem(k) { return this.kept[k] ?? null; }, setItem(k, v) { this.kept[k] = v; }},
    document: {createElement: element},
    ResizeObserver: class { constructor(run) { observed.push(run); } observe() {} },
  };
  context.window = context;
  vm.runInNewContext(script, context);
  const pane = {...element(), clientWidth: 400}, chips = element(), frame = element(), tab = element(), told = [];
  const pages = context.grovePages("claude:abc", pane, chips, frame, tab, (token, changed) => told.push(`${token}:${changed}`));
  const live = () => { let each = frame; while (each.replacedBy) each = each.replacedBy; return each; };
  return {pages, pane, chips, frame, live, tab, told, context, resized: () => observed.forEach(run => run())};
};

const listed = [{name: "cost", title: "Cost by week", token: "t1", changed: "5", new: true}, {name: "form", title: "Form", token: "t2", changed: "7", new: true}];

test("without pages there are no chips and the brief stays", () => {
  const {pages, chips, pane, frame} = page();
  pages.show([]);

  assert.equal(chips.hidden, true);
  assert.equal(pane.classList.contains("paged"), false);
  assert.equal(frame.hidden, true);
});

test("a chip shows its page in the brief's place, and the brief chip goes back", () => {
  const {pages, chips, pane, live, context} = page();
  pages.show(listed);
  assert.deepEqual(chips.children.map(c => c.textContent), ["brief", "cost", "form"]);

  chips.children[2].click();
  assert.equal(live().getAttribute("src"), "p/t2/?v=7");
  assert.equal(pane.classList.contains("paged"), true);
  assert.equal(context.localStorage.kept["lemonaid-page:claude:abc"], "form");

  chips.children[0].click();
  assert.equal(pane.classList.contains("paged"), false);
  assert.equal(live().hidden, true);
});

test("the address picks a page, a replaced page loads again, and a hidden pane waits to load it", () => {
  const {pages, pane, live, resized} = page("?page=cost");
  pane.clientWidth = 0;
  pages.show(listed);
  assert.equal(live().getAttribute("src"), null);

  pane.clientWidth = 400;
  resized();
  assert.equal(live().getAttribute("src"), "p/t1/?v=5");

  pages.show([{...listed[0], changed: "6"}, listed[1]]);
  assert.equal(live().getAttribute("src"), "p/t1/?v=6");
});

test("switching pages replaces the frame, since a changed src on a loaded frame adds back-history entries", () => {
  const {pages, chips, frame, live} = page();
  pages.show(listed);
  chips.children[1].click();
  assert.equal(frame.getAttribute("src"), "p/t1/?v=5");
  assert.equal(frame.replacedBy, undefined);  // the first load reuses the frame

  chips.children[2].click();
  assert.equal(frame.getAttribute("src"), "p/t1/?v=5");
  assert.equal(live().getAttribute("src"), "p/t2/?v=7");
  assert.notEqual(live(), frame);
});

test("a page no device has opened is marked new until this one opens it, which tells the stand", () => {
  const {pages, chips, tab, pane, told} = page("?page=cost");
  pane.clientWidth = 0;
  pages.show(listed);
  assert.equal(tab.getAttribute("data-pages"), "2");
  assert.equal(tab.classList.contains("fresh"), true);
  assert.deepEqual(chips.children.slice(0, 3).map(c => c.classList.contains("new")), [false, true, true]);
  assert.deepEqual(told, []);

  pane.clientWidth = 400;
  chips.children[1].click();
  assert.deepEqual(told, ["t1:5"]);
  assert.deepEqual(chips.children.slice(0, 3).map(c => c.classList.contains("new")), [false, false, true]);

  pages.show([{...listed[0], new: false}, {...listed[1], new: false}]);  // opened on another device
  assert.equal(tab.classList.contains("fresh"), false);

  pages.show([{...listed[0], changed: "6", new: true}, {...listed[1], new: false}]);
  assert.equal(tab.classList.contains("fresh"), false);  // shown at once: the frame has it open
  assert.deepEqual(told, ["t1:5", "t1:6"]);
  pages.show([]);
  assert.equal(tab.getAttribute("data-pages"), null);
});

const token = "0123456789abcdef0123456789abcdef";

const click = (href, extra = {}) => ({target: {closest: () => ({href})}, defaultPrevented: false, button: 0, ...extra});

const withPage = () => {
  const made = page();
  made.context.location.href = "https://grove.example/lemon";
  made.context.URL = URL;
  made.pages.show([{name: "cost", title: "Cost", token, changed: "1", new: false}]);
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

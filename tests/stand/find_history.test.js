// Search as a history entry (src/lemonaid/stand/find_history.js), run by `node --test` against a
// model of the browser's session history.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const script = fs.readFileSync(path.join(__dirname, "../../src/lemonaid/stand/find_history.js"), "utf8");
const context = {};
context.window = context;
vm.runInNewContext(script, context);

// Back is asynchronous, as in a browser: it moves the position and then fires popstate.
function page(entries = [null], active = true) {
  const listeners = {};
  let at = entries.length - 1, open = false;
  const win = {
    location: {href: "list"},
    navigator: {userActivation: {hasBeenActive: active}},
    addEventListener: (name, f) => { (listeners[name] ||= []).push(f); },
    removeEventListener: (name, f) => { listeners[name] = (listeners[name] || []).filter(g => g !== f); },
    history: {
      get state() { return entries[at]; },
      pushState: state => { entries.splice(at + 1); entries.push(state); at++; },
      back: () => queueMicrotask(() => { at--; fire("popstate"); }),
      forward: () => queueMicrotask(() => { at++; fire("popstate"); }),
    },
  };
  const fire = (name, event = {}) => [...(listeners[name] || [])].forEach(f => f(event));
  const finding = context.groveFindHistory.create(win, {isOpen: () => open, show: () => { open = true; }, hide: () => { open = false; }, note: () => {}});
  return {win, finding, fire, entries, at: () => at, isOpen: () => open};
}
const settle = () => new Promise(r => setTimeout(r, 0));

test("opening search adds one entry, and back closes it on the same page", async () => {
  const p = page();
  p.finding.open();
  p.finding.open();
  assert.equal(p.entries.length, 2);
  assert.equal(p.isOpen(), true);

  p.win.history.back();
  await settle();
  assert.equal(p.isOpen(), false);
  assert.equal(p.at(), 0);
});

test("closing search by its button takes its entry off", async () => {
  const p = page();
  p.finding.open();
  p.finding.close();
  await settle();
  assert.equal(p.isOpen(), false);
  assert.equal(p.at(), 0);
});

test("opening a result navigates from the entry beneath the search's", async () => {
  const p = page();
  p.finding.open();
  p.finding.leave("lemon?channel=a");
  await settle();
  assert.equal(p.win.location.href, "lemon?channel=a");
  assert.equal(p.at(), 0);
});

test("search, then another page, then back twice: no extra press", () => {
  const p = page();
  p.finding.open();
  p.fire("pagehide");
  assert.equal(p.isOpen(), false);

  const returned = page([null, {find: true}]);  // the list again, restored on its search entry
  returned.fire("pageshow", {persisted: false});
  return settle().then(() => assert.equal(returned.at(), 0));
});

test("forward into a search entry shows the search again", async () => {
  const p = page([null, {find: true}]);
  p.win.history.back();
  await settle();
  assert.equal(p.isOpen(), false);

  p.win.history.pushState({find: true}, "");
  p.fire("popstate");
  assert.equal(p.isOpen(), true);
});

test("a swipe on a page with no tap yet opens search without an entry, and adds it at the first tap", async () => {
  const p = page([null], false);
  p.finding.open();
  assert.equal(p.isOpen(), true);
  assert.equal(p.entries.length, 1);

  p.win.navigator.userActivation.hasBeenActive = true;
  p.fire("click");
  assert.equal(p.entries.length, 2);

  p.win.history.back();
  await settle();
  assert.equal(p.isOpen(), false);
  assert.equal(p.at(), 0);
});

test("with no entry yet, closing search or opening a result adds no back", async () => {
  const p = page([null], false);
  p.finding.open();
  p.finding.close();
  assert.equal(p.isOpen(), false);
  p.fire("click");
  assert.equal(p.entries.length, 1);

  p.finding.open();
  p.finding.leave("lemon?channel=a");
  await settle();
  assert.equal(p.win.location.href, "lemon?channel=a");
  assert.equal(p.at(), 0);
});

test("after back, a swipe reopen waits for fresh input even though the page was tapped before", async () => {
  const p = page();
  p.finding.open();
  p.win.history.back();
  await settle();
  assert.equal(p.at(), 0);

  p.finding.open();
  assert.equal(p.isOpen(), true);
  assert.equal(p.entries.length, 2);  // the old forward entry is still there, none pushed
  assert.equal(p.at(), 0);

  p.fire("keydown", {key: "Escape"});
  assert.equal(p.at(), 0);
  p.fire("click", {isTrusted: false});
  assert.equal(p.at(), 0);
  p.fire("click", {isTrusted: true});
  assert.equal(p.at(), 1);
});

test("back before any tap closes search and returns to the view it was on", async () => {
  const p = page([null, "group"], false);
  p.finding.open();
  p.win.history.back();
  await settle();
  assert.equal(p.isOpen(), false);
  assert.equal(p.at(), 1);
  p.fire("click");
  assert.equal(p.entries.length, 2);
});

test("forward into an old search entry while waiting for a tap keeps search open and does not forward again", async () => {
  const p = page();
  p.finding.open();
  p.win.history.back();
  await settle();
  p.finding.open();  // no fresh input since the back: no entry pushed
  let forwards = 0;
  const forward = p.win.history.forward;
  p.win.history.forward = () => { forwards++; forward(); };

  p.win.history.forward();
  await settle();
  assert.equal(forwards, 1);
  assert.equal(p.isOpen(), true);
  assert.equal(p.at(), 1);
});

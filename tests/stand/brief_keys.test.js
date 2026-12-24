// The keys of a lemon's page (src/lemonaid/stand/brief_keys.js), run by `node --test`.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const script = fs.readFileSync(path.join(__dirname, "../../src/lemonaid/stand/brief_keys.js"), "utf8");
const KEYS = {new_thread: "t", next_thread: "v", fold_thread: "ctrl+k", delete_thread: ""};

const page = ({can = true, keys = KEYS} = {}) => {
  const heard = {}, done = [], panel = {hidden: true, innerHTML: "", contains: () => false};
  const context = {document: {addEventListener: (kind, run) => { (heard[kind] ??= []).push(run); }}};
  context.window = context;
  vm.runInNewContext(script, context);
  context.groveBriefKeys({
    keys, stand: {prefix: "`", home: "prefix", literal: "h", brief: "b"}, panel, can: () => can, escape: s => s.replace(/</g, "&lt;"),
    button: {addEventListener() {}},
    actions: Object.fromEntries(Object.keys(KEYS).map(each => [each, () => done.push(each)])),
  });
  const press = (key, more = {}) => {
    const event = {
      key, ctrlKey: false, altKey: false, metaKey: false, shiftKey: false, target: {tagName: "SECTION"}, defaultPrevented: false, stopped: false,
      preventDefault() { event.defaultPrevented = true; }, stopImmediatePropagation() { event.stopped = true; }, ...more,
    };
    for (const run of heard.keydown) if (!event.stopped) run(event);
    return event;
  };
  return {done, panel, press, prefixed: detail => heard["grove-prefixed"].forEach(run => run({detail}))};
};

test("a key acts on the brief unless a text box has it", () => {
  const p = page();
  assert.ok(p.press("t").defaultPrevented);
  assert.ok(!p.press("t", {target: {tagName: "TEXTAREA"}}).defaultPrevented);
  p.press("t", {metaKey: true});
  p.press("v", {repeat: true});
  p.press("k");
  p.press("k", {ctrlKey: true});
  assert.deepEqual(p.done, ["new_thread", "fold_thread"]);
});

test("a key after the prefix works from a text box", () => {
  const p = page();
  p.prefixed({key: "v", ctrlKey: false, altKey: false, metaKey: false, shiftKey: false});
  assert.deepEqual(p.done, ["next_thread"]);
});

test("? lists the bound keys, and the next key only closes the list", () => {
  const p = page();
  p.press("?", {shiftKey: true});
  assert.ok(!p.panel.hidden);
  assert.match(p.panel.innerHTML, /<th>t<\/th>.*<th>ctrl\+k<\/th>.*<th>\?<\/th>.*<th>` then b<\/th>/s);
  assert.doesNotMatch(p.panel.innerHTML, /delete that thread/);

  p.press("t");
  assert.ok(p.panel.hidden);
  assert.deepEqual(p.done, []);
});

test("a lemon with no brief to ask lists only the page's own keys", () => {
  const p = page({can: false});
  p.press("t");
  p.press("?");
  assert.deepEqual(p.done, []);
  assert.doesNotMatch(p.panel.innerHTML, /ask the lemon/);
});

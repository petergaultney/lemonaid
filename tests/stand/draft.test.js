// The kept draft (src/lemonaid/stand/draft.js), run by `node --test` with a stand-in storage.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const stand = path.join(__dirname, "../../src/lemonaid/stand");
const script = fs.readFileSync(path.join(stand, "draft.js"), "utf8");
const page = fs.readFileSync(path.join(stand, "lemon.html"), "utf8");

function draft() {
  const kept = new Map(), context = {};
  context.window = context;
  vm.runInNewContext(script, context);
  const storage = {setItem: (k, v) => kept.set(k, v), removeItem: k => kept.delete(k), getItem: k => kept.get(k) ?? null};
  return {drafts: context.window.groveDraft(storage, "k"), kept};
}

test("typed text is kept and read back, and an empty box forgets it", () => {
  const {drafts, kept} = draft();
  drafts.keep("half a thought");
  assert.equal(drafts.read(), "half a thought");
  drafts.keep("");
  assert.equal(kept.has("k"), false);
});

test("the text just sent is not kept when a keyboard puts it back in the emptied box", () => {
  const {drafts, kept} = draft();
  drafts.keep("hello there");
  drafts.sent("hello there");
  drafts.keep("hello there ");
  assert.equal(kept.has("k"), false);
  assert.equal(drafts.read(), "");
});

test("text that differs from the one just sent is kept, and typing something else lets the sent text be kept again", () => {
  const {drafts} = draft();
  drafts.sent("hello there");
  drafts.keep("something else");
  assert.equal(drafts.read(), "something else");
  drafts.keep("hello there");
  assert.equal(drafts.read(), "hello there");
});

test("pasting the sent text back by hand keeps it", () => {
  const {drafts} = draft();
  drafts.sent("hello there");
  drafts.edited();
  drafts.keep("hello there");
  assert.equal(drafts.read(), "hello there");
});

test("the page ends the guard in the capture phase, before compose.js inserts a paste or drop", () => {
  assert.match(page, /addEventListener\("paste", drafts\.edited, true\)/);
  assert.match(page, /insertFrom\(Paste\|Drop\)\$\/\.test\(event\.inputType\)\) drafts\.edited\(\); \}, true\)/);
});

test("the page marks what it sends, and a refused send hands it back", () => {
  assert.match(page, /drafts\.sent\(text\);\s*\$\("text"\)\.value = "";/);
  assert.match(page, /const backToBox = \(\) => \{\s*drafts\.sent\(""\);/);
});

// Keeping a block's sideways scroll when the page redraws it (src/lemonaid/stand/sideways.js), run by `node --test`.
const test = require("node:test");
const assert = require("node:assert/strict");
const {redraw} = require("../../src/lemonaid/stand/sideways.js");

const blocks = (...texts) => texts.map(textContent => ({textContent, scrollLeft: 0}));
const page = shown => ({shown, querySelectorAll() { return this.shown; }});

test("a block keeps its sideways scroll when others come before and after it", () => {
  const root = page(blocks("old", "wide"));
  root.shown[1].scrollLeft = 120;
  redraw(root, () => { root.shown = blocks("new", "wide", "newer"); });

  assert.deepEqual(root.shown.map(each => each.scrollLeft), [0, 120, 0]);
});

test("of two blocks with the same text, only the one scrolled is scrolled again", () => {
  const root = page(blocks("same", "same"));
  root.shown[1].scrollLeft = 40;
  redraw(root, () => { root.shown = blocks("same", "same"); });

  assert.deepEqual(root.shown.map(each => each.scrollLeft), [0, 40]);
});

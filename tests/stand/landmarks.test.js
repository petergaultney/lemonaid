// The chat's pin and rail (src/lemonaid/stand/landmarks.js), its layout run by `node --test`.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const script = fs.readFileSync(path.join(__dirname, "../../src/lemonaid/stand/landmarks.js"), "utf8");
const context = {};
context.window = context;
vm.runInNewContext(script, context);
const {layout, mineBefore, mineAfter, nearest, pinnedAt} = context.groveLandmarks;

// Ten messages 100px tall, every third yours, in a log showing 200px from *top*.
const spots = Array.from({length: 10}, (_, i) => ({top: i * 100, height: 100, mine: i % 3 === 0}));
const at = top => ({top, height: 200});

test("marks are spaced evenly by their order, whatever each message's height", () => {
  const tall = spots.map((s, i) => ({...s, height: i === 2 ? 5000 : 100}));
  const marks = layout(tall, at(400));

  assert.deepEqual(marks.map(m => m.at), [0.05, 0.15, 0.25, 0.35, 0.45, 0.55, 0.65, 0.75, 0.85, 0.95]);
  assert.deepEqual(marks.map(m => m.mine), spots.map(s => s.mine));
});

test("marks widen for messages in view and less for those within a screen of it", () => {
  assert.deepEqual(layout(spots, at(400)).map(m => m.near), [0, 0, 1, 1, 2, 2, 1, 1, 0, 0]);
});

test("the arrows go to your message before the view's top or after it", () => {
  assert.equal(mineBefore(spots, at(400)), 3);
  assert.equal(mineAfter(spots, at(400)), 6);
  assert.equal(mineAfter(spots, at(300)), 6);  // the one it just went to, at the top, isn't next
  assert.equal(mineBefore(spots, at(0)), -1);
  assert.equal(mineAfter(spots, at(900)), -1);
});

test("a tap on the rail goes to the mark nearest it", () => {
  const marks = layout(spots, at(0));

  assert.equal(nearest(marks, 0.33), 3);
  assert.equal(nearest(marks, 1), 9);
  assert.equal(nearest([], 0.5), -1);
});

test("the pin shows yours that the message at the view's top answers, not your latest", () => {
  assert.equal(pinnedAt(spots, at(400)), 3);  // the lemon's message 4 is at the top; yours before it is 3
  assert.equal(pinnedAt(spots, at(150)), 0);  // yours scrolled partly past stays pinned
  assert.equal(pinnedAt(spots, at(700)), 6);
});

test("nothing is pinned when yours starts the view, or none comes before the top", () => {
  assert.equal(pinnedAt(spots, at(300)), -1);
  assert.equal(pinnedAt(spots, at(292)), -1);  // where a jump to it leaves it
  assert.equal(pinnedAt(spots.map(s => ({...s, mine: s.top > 500})), at(400)), -1);
});

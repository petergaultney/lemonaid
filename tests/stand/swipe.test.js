// The phone lists' swipe-up gesture (src/lemonaid/stand/swipe.js), run by `node --test`.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const script = fs.readFileSync(path.join(__dirname, "../../src/lemonaid/stand/swipe.js"), "utf8");
const context = {};
context.window = context;
vm.runInNewContext(script, context);

const touch = (x, y) => ({clientX: x, clientY: y});
function swipe({scrollTop = 0, endScrollTop = scrollTop, from = [100, 400], to = [100, 230], fingers = 1}) {
  const handlers = {}, list = {scrollTop, style: {}, addEventListener: (name, f) => { handlers[name] = f; }};
  let swiped = 0;
  context.groveSwipe.create(list, {swiped: () => { swiped++; }, show: () => {}, hide: () => {}});
  handlers.touchstart({touches: Array(fingers).fill(touch(...from))});
  list.scrollTop = endScrollTop;
  handlers.touchend({changedTouches: [touch(...to)]});
  return swiped;
}

test("an upward swipe on a list resting at its bottom opens search", () => {
  assert.equal(swipe({}), 1);
});

test("a short or sideways swipe does not", () => {
  assert.equal(swipe({to: [100, 300]}), 0);
  assert.equal(swipe({to: [300, 230]}), 0);
});

test("a downward swipe does not", () => {
  assert.equal(swipe({to: [100, 500]}), 0);
});

test("a swipe that starts scrolled up the list does not, even if it reaches the bottom", () => {
  assert.equal(swipe({scrollTop: -300, endScrollTop: 0}), 0);
});

test("a swipe that scrolled the list does not", () => {
  assert.equal(swipe({endScrollTop: -50}), 0);
});

test("a two-finger swipe does not", () => {
  assert.equal(swipe({fingers: 2}), 0);
});

test("the list stretches with the finger and springs back on release", () => {
  const handlers = {}, list = {scrollTop: 0, style: {}, addEventListener: (name, f) => { handlers[name] = f; }};
  const shown = [];
  let hidden = 0;
  context.groveSwipe.create(list, {swiped: () => {}, show: p => shown.push(p), hide: () => { hidden++; }});
  handlers.touchstart({touches: [touch(100, 400)]});
  handlers.touchmove({touches: [touch(100, 330)]});
  assert.equal(list.style.transform, "translateY(-28px)");
  assert.equal(shown[0], 0.5);

  handlers.touchend({changedTouches: [touch(100, 330)]});
  assert.equal(list.style.transform, "");
  assert.equal(hidden, 1);
});

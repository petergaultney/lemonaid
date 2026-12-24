// Where the grove window lets a dragged tree stand (src/lemonaid/grove/window/static/footing.js), run by
// `node --test`.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const dir = path.join(__dirname, "../../../src/lemonaid/grove/window/static");
const file = name => fs.readFileSync(path.join(dir, name), "utf8");
const page = file("page.html"), source = name => page.match(new RegExp(`(?:async )?function ${name}\\([^]*?\\n\\}`))[0];
const pure = vm.createContext({});
vm.runInContext(`${file("layout.js")}\n${file("footing.js")}`, pure);

const YS = 2, tree = (letter, x, y, lemons = 1) => ({key: `tree-${letter}`, letter, label: letter, spot: [x, y], lemons: Array(lemons).fill({})});
const ground = (w, h) => (x, y) => x >= 0 && y >= 0 && x <= w && y <= h;
const problem = (t, others, x, y) => pure.standProblem(t, others, x, y, ground(60, 20), YS);

test("a tree stands on quarters of a grove unit", () => {
  assert.deepEqual([7.1, 7.13, 7.4, -0.2].map(v => pure.stepped(v)), [7, 7.25, 7.5, -0.25]);
});

test("a tree may stand beside another with their crowns touching, but not hide it", () => {
  const other = tree("b", 30, 10), t = tree("a", 5, 5);

  assert.equal(problem(t, [other], 30, 10), "tree b stands there");
  assert.equal(problem(t, [other], 30.5, 10), "tree b stands there");
  assert.equal(problem(t, [other], 33, 10), "");
  assert.equal(problem(t, [other], 30, 12), "");
});

test("a small tree can't stand hidden in a big one's crown", () => {
  assert.equal(problem(tree("a", 5, 5), [tree("b", 30, 10, 5)], 32, 10), "tree b stands there");
});

test("a tree's trunk stays on the block, down to its foot, and its crown may reach past it", () => {
  const t = tree("a", 5, 5);

  assert.equal(problem(t, [], 1, 10), "");
  assert.equal(problem(t, [], 59, 10), "");
  for (const [x, y] of [[-1, 10], [61, 10], [30, -1], [30, 19.75], [30, 21]]) assert.equal(problem(t, [], x, y), "its trunk would be off the block", `${x},${y}`);
  assert.equal(problem(t, [], 30, 18.5), "");
});

function drag(what) {
  const asked = [], noted = [], b = {digit: "1", plot: {x: 10, y: 10}, trees: [tree("a", 5, 5), tree("b", 30, 10)]};
  const context = vm.createContext({
    press: {at: [0, 0], tree: {block: b, ...what(b)}}, drag: null, YS, pointer: [0, 0], worldAt: () => context.pointer,
    inside: (_p, x, y) => ground(60, 20)(x - 10, y - 10), note: (text, bad) => noted.push([text, bad]),
    draw: () => {}, drawDrag: () => {}, checkSoon: () => asked.push([context.drag.x, context.drag.y]),
  });
  vm.runInContext(`${file("layout.js")}\n${file("footing.js")}\n${source("dragTo")}`, context);
  return {context, asked, noted, to: (x, y) => { context.pointer = [x, y]; context.dragTo({}); return context.drag; }};
}

test("dragging a tree answers at once, without asking Python", () => {
  const {asked, noted, to} = drag(b => ({tree: b.trees[0]}));

  const there = to(2.1, 1.3);
  assert.deepEqual([there.x, there.y, there.problem], [7, 6.25, ""]);
  assert.deepEqual(noted.at(-1), ["drop 1a at 7,6.25", false]);
  assert.equal(to(25, 5).problem, "tree b stands there");
  assert.deepEqual(noted.at(-1), ["can't drop here: tree b stands there", true]);
  assert.deepEqual(asked, []);
});

test("a bare tree left on part of a grove unit moves by whole ones, as Python is asked", () => {
  const {asked, context, to} = drag(() => ({stump: {key: "gone", label: "", spot: [5.25, 5.5]}})), calls = [];

  const there = to(2.1, 1.3);
  assert.deepEqual([there.x, there.y, there.problem], [7.25, 6.5, null]);
  assert.equal(asked.length, 1);
  context.drag.ask({stump_refusal: (...args) => calls.push(args)});
  assert.deepEqual(calls, [["1", "gone", 2, 1]]);
});

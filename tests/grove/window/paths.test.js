// How a parent's footpaths share ground (`stretches` in src/lemonaid/grove/window/static/paths.js),
// run by `node --test` against the page's own function.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const page = fs.readFileSync(path.join(__dirname, "../../../src/lemonaid/grove/window/static/paths.js"), "utf8");
const split = page.match(/const SPLIT = [^\n]*/)[0], body = page.match(/function\* stretches\([^]*?\n\}/)[0];
const sandbox = {};
vm.createContext(sandbox);
vm.runInContext(`${split}\n${body}\nthis.stretches = stretches;`, sandbox);
const route = kids => [...sandbox.stretches([0, 0], kids.map(at => ({at, n: 1})))];
const fan = n => [...Array(n).keys()].map(i => [100 * Math.cos(i * 0.05), 100 * Math.sin(i * 0.05) + 10 * i]);
const ring = n => [...Array(n).keys()].map(i => [100 * Math.cos(2 * Math.PI * i / n), 100 * Math.sin(2 * Math.PI * i / n)]);

test("children in one direction share a stretch that forks further on", () => {
  const stretches = route(fan(5));
  assert.equal(stretches.filter(([a]) => a[0] === 0 && a[1] === 0).length, 1);
  assert.equal(stretches[0][2], 5);
});

test("every child is reached, and no more than 11 paths leave the parent", () => {
  const kids = ring(24), stretches = route(kids);
  assert.ok(stretches.filter(([a]) => a[0] === 0 && a[1] === 0).length <= 11);
  for (const kid of kids) assert.ok(stretches.some(([, b]) => b === kid));
});

test("children in opposite directions get paths of their own", () => {
  const stretches = route([[100, 0], [-100, 0]]);
  assert.deepEqual(stretches.map(([, b, n]) => [b, n]), [[[-100, 0], 1], [[100, 0], 1]]);
});

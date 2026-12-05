// A frame that fails while the background is drawn must not leave the page drawing into the background canvas.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const page = fs.readFileSync(path.join(__dirname, "../../../src/lemonaid/grove/window/static/page.html"), "utf8");
const drawBackground = page.match(/function drawBackground\([^]*?\n\}/)[0];

function drawing(terrainFor) {
  const bgContext = {setTransform() {}}, main = {};
  const context = {
    DPR: 1, view: {x: 0, y: 0, k: 1}, cv: {width: 4, height: 4}, window: {groveShape: ""}, bgKey: "", DATA: {open: []},
    bg: {getContext: () => bgContext}, ctx: main, terrainFor, drawLayer() {}, drawStars() {}, drawOpen() {},
  };
  vm.createContext(context);
  let thrown = null;
  try { vm.runInContext(`${drawBackground}\ndrawBackground()`, context); } catch (e) { thrown = e; }
  return {context, main, thrown};
}

test("a background that fails to draw leaves the page's canvas as the one drawn on", () => {
  const {context, main, thrown} = drawing(() => { throw new Error("no terrain"); });

  assert.equal(thrown.message, "no terrain");
  assert.equal(context.ctx, main);
});

test("a background that fails to draw is drawn again by the next frame", () => {
  const {context} = drawing(() => { throw new Error("no terrain"); });

  assert.equal(context.bgKey, "");
});

test("returning to a view after a failed redraw of another draws it again", () => {
  let fail = false;
  const context = {
    DPR: 1, view: {x: 0, y: 0, k: 1}, cv: {width: 4, height: 4}, window: {groveShape: ""}, bgKey: "", DATA: {open: []},
    bg: {getContext: () => ({setTransform() {}})}, ctx: {}, terrainFor: () => { if (fail) throw new Error("no terrain"); return {}; },
    drawLayer() {}, drawStars() {}, drawOpen() {}, drawn: 0,
  };
  context.drawLayer = () => context.drawn++;
  vm.createContext(context);
  const run = () => { try { vm.runInContext(`${drawBackground}\ndrawBackground()`, context); } catch {} };
  run();
  context.view.k = 2; fail = true; run();
  context.view.k = 1; fail = false; const before = context.drawn; run();

  assert.ok(context.drawn > before);
});

test("a background that fails to draw is logged with its stack", () => {
  const logged = [], context = {
    DPR: 1, view: {x: 0, y: 0, k: 1}, cv: {width: 4, height: 4}, bgKey: "", DATA: {open: []},
    window: {groveShape: "", pywebview: {api: {log: line => logged.push(line)}}},
    bg: {getContext: () => ({setTransform() {}})}, ctx: {}, terrainFor: () => { throw new Error("no terrain"); },
  };
  vm.createContext(context);
  assert.throws(() => vm.runInContext(`${drawBackground}\ndrawBackground()`, context));

  assert.match(logged[0], /background failed: .*no terrain/s);
});

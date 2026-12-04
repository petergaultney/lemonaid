// A pulse frame repaints working tags over the saved frame; a label drawn after one it overlaps is painted again on top.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const page = fs.readFileSync(path.join(__dirname, "../../../src/lemonaid/grove/window/static/page.html"), "utf8");
const pulse = page.match(/function pulse\([^]*?\n\}/)[0];

function pulsing(order, chained = false) {
  const painted = [], box = (x, w) => ({x, y: 0, w, h: 10});
  const context = {
    DATA: {}, shown: true, drag: null, resting: 0, still: {}, cv: {width: 1, height: 1}, phase: () => 0,
    ctx: {save() {}, restore() {}, setTransform() {}, clearRect() {}, drawImage() {}, translate() {}, scale() {}},
    drawTag: () => painted.push("working tag"), drawPixels: () => {}, mix: () => 0, BG: 0, PULSE_DEPTH: 0,
    pulsers: {
      dots: [], tags: [{b: {}, t: {}, x: 0, y: 0, scale: 1, parts: {}, box: box(0, 20), order}],
      labels: [
        {box: box(0, 20), paint: () => {}}, {box: box(10, 20), paint: () => painted.push("later label")},
        ...(chained ? [{box: box(25, 20), paint: () => painted.push("label behind the later one")}] : []),
      ],
    },
  };
  vm.createContext(context);
  vm.runInContext(`${pulse}\npulse()`, context);
  return painted;
}

test("a label drawn after an overlapped working tag is painted over it", () => {
  assert.deepEqual(pulsing(0), ["working tag", "later label"]);
});

test("a label drawn before the working tag stays behind it", () => {
  assert.deepEqual(pulsing(1), ["working tag"]);
});

test("a label that overlaps only a label painted again is painted again too", () => {
  assert.deepEqual(pulsing(0, true), ["working tag", "later label", "label behind the later one"]);
});

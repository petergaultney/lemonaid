// The phone pages' bottom bar (src/lemonaid/stand/bar.js), run by `node --test` with stand-ins for the browser.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const {groveStatuses} = require("../grove/window/statuses_stand_in.js");

const bar = fs.readFileSync(path.join(__dirname, "../../src/lemonaid/stand/bar.js"), "utf8");

const lemon = (channel, updated) => ({channel, updated, name: channel, emoji: "", status: "", unread: 0, working: false});

function draw(lemons, pins, width = 400) {
  const context = {
    innerWidth: width, localStorage: {getItem: () => null, setItem: () => {}},
    encodeURIComponent, window: {groveStatuses: groveStatuses()},
  };
  vm.createContext(context);
  vm.runInContext(bar, context);
  const {lemons: shown} = context.window.groveBar.draw([{trees: [{lemons}]}], pins, "");
  return Array.from(shown, l => l && l.channel);
}

test("pins the grove doesn't show leave their places to recent lemons", () => {
  const lemons = [lemon("a", 1), lemon("b", 5), lemon("c", 3), lemon("d", 4)];
  assert.deepEqual(draw(lemons, ["gone1", "a", "gone2"]), ["a", "b", "d"]);
});

test("shown pins come first in the inbox's order", () => {
  const lemons = [lemon("a", 1), lemon("b", 5), lemon("c", 3)];
  assert.deepEqual(draw(lemons, ["c", "a"]), ["c", "a", "b"]);
});

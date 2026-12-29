// The phone pages' bottom bar (src/lemonaid/stand/bar.js), run by `node --test` with stand-ins for the browser.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const {groveStatuses} = require("../grove/window/statuses_stand_in.js");

const bar = fs.readFileSync(path.join(__dirname, "../../src/lemonaid/stand/bar.js"), "utf8");

const lemon = (channel, updated) => ({channel, updated, name: channel, emoji: "", status: "", unread: 0, working: false});

function load(width = 400) {
  const context = {
    innerWidth: width, localStorage: {getItem: () => null, setItem: () => {}},
    encodeURIComponent, window: {groveStatuses: groveStatuses(), groveGroves: {chipOf: t => ({color: t.grove_color, ink: t.grove_ink})}},
  };
  vm.createContext(context);
  vm.runInContext(bar, context);
  return context;
}
const draw = (lemons, pins) => Array.from(load().window.groveBar.draw([{trees: [{lemons}]}], pins, "").lemons, l => l && l.channel);

test("pins the grove doesn't show leave their places to recent lemons", () => {
  const lemons = [lemon("a", 1), lemon("b", 5), lemon("c", 3), lemon("d", 4)];
  assert.deepEqual(draw(lemons, ["gone1", "a", "gone2"]), ["a", "b", "d"]);
});

test("shown pins come first in the inbox's order", () => {
  const lemons = [lemon("a", 1), lemon("b", 5), lemon("c", 3)];
  assert.deepEqual(draw(lemons, ["c", "a"]), ["c", "a", "b"]);
});

test("another grove's lemon is marked with that grove's name in its color, in the bar and in a list", () => {
  const far = {...lemon("far:g1:codex:m2", 2), far: true, grove: "Ada's <grove>", grove_color: "#eba147", grove_ink: "#0b0e13"}, own = lemon("a", 1);
  const context = load(), chip = '<span class="of" style="background:#eba147;color:#0b0e13">Ada\'s &lt;grove&gt;</span>';
  const {html} = context.window.groveBar.draw([{trees: [{lemons: [far, own]}]}], [], "");
  assert.equal(html.split(chip).length, 2);
  assert.match(html, /class="lemon far"/);

  const list = fs.readFileSync(path.join(__dirname, "../../src/lemonaid/stand/groups.html"), "utf8");
  Object.assign(context, {esc: s => String(s ?? "").replace(/</g, "&lt;"), ageCell: () => "[age]", colorOf: () => "", statusTip: () => "", shownStatus: l => l.status, contextColor: () => "", MODEL: {}});
  vm.runInContext(list.match(/^function lemonRow[^]*?^}/m)[0], context);
  assert.ok(context.lemonRow({...far, offline: true}, "", "").includes(`</span>${chip}[age]`));
  assert.match(context.lemonRow({...far, offline: true}, "", ""), />offline</);
  assert.ok(!/class="of"|offline/.test(context.lemonRow(own, "", "")));
});

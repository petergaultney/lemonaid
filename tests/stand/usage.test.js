// The settings page's usage section (src/lemonaid/stand/usage.js), run by `node --test` with the
// grove window's chart (usage_chart.js) loaded first, as pages.py does.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const src = path.join(__dirname, "../../src/lemonaid");
const context = {window: {}};
vm.createContext(context);
vm.runInContext(fs.readFileSync(path.join(src, "grove/window/static/usage_chart.js"), "utf8"), context);
vm.runInContext(fs.readFileSync(path.join(src, "stand/usage.js"), "utf8"), context);
const html = (view, width = 300) => context.window.groveUsage.html(view, width);

const HOUR = 3600, start = Date.UTC(2026, 0, 5) / 1000;
const row = (window, week) => ({window, pace: "0.94x", paceColor: "#00ff00", used: "67%", usedColor: "#ffff00", elapsed: "71%", resets: "in 2d 0h", week});
const week = {pace: {text: "1.17x", color: "#ff8800"}, elapsed: "57%", projected: "117% (100-135%)", projectedColor: "#ff0000"};
const chart = {
  window: "claude seven_day", start, end: start + 168 * HOUR, now: start + 42 * HOUR, used: 30,
  points: [...Array(169).keys()].map(h => [start + h * HOUR, 30 * h / 42, 30 * h / 42, 25 * h / 42, 160 * h / 168]),
};

test("each window shows the clock's figures, and the typical week's when it has them", () => {
  const shown = html({rows: [row("claude seven_day", week), row("claude five_hour", null)], charts: []});
  assert.equal((shown.match(/<div class="use">/g) || []).length, 2);
  assert.match(shown, /used <span style="color:#ffff00">67%<\/span> · pace <span style="color:#00ff00">0.94x/);
  assert.match(shown, /typical week: pace <span style="color:#ff8800">1.17x<\/span> · elapsed 57% · projected <span style="color:#ff0000">117% \(100-135%\)/);
  assert.equal((shown.match(/typical week:/g) || []).length, 1);
});

test("each 7-day window's chart follows the windows, at the given width", () => {
  const shown = html({rows: [row("claude seven_day", week)], charts: [chart]}, 320);
  assert.ok(shown.indexOf("<svg") > shown.indexOf("resets in 2d 0h"));
  assert.match(shown, /<svg width="320" height="150"/);
});

test("no windows say so", () => {
  assert.match(html({rows: [], charts: []}), /No usage recorded yet/);
});

test("a window's name can't add markup", () => {
  assert.doesNotMatch(html({rows: [row("<b>x</b>", null)], charts: []}), /<b><b>/);
});

// The usage box's chart (`usageChartSvg` in src/lemonaid/grove/window/static/usage_chart.js), run by
// `node --test` against the page's own function.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const source = fs.readFileSync(path.join(__dirname, "../../../src/lemonaid/grove/window/static/usage_chart.js"), "utf8");
const sandbox = {};
vm.createContext(sandbox);
vm.runInContext(`${source}\nthis.usageChartSvg = usageChartSvg; this.usageChartLegend = usageChartLegend;`, sandbox);

const HOUR = 3600, start = Date.UTC(2026, 0, 5) / 1000, now = start + 42 * HOUR;
const chart = {
  window: "claude seven_day", start, end: start + 168 * HOUR, now, used: 30,
  points: [...Array(169).keys()].map(h => [start + h * HOUR, 30 * h / 42, 30 * h / 42, 25 * h / 42, 160 * h / 168]),
};

test("the chart scales to the highest projection and marks the current use", () => {
  const svg = sandbox.usageChartSvg(chart, 560, 150);
  assert.match(svg, /^<svg width="560" height="150"/);
  assert.match(svg, />175%<\/text>/);  // the highest past week ends at 160%, rounded up to 175
  assert.equal((svg.match(/<polyline /g) || []).length, 2);
  assert.match(svg, /<circle cx="[\d.]+" cy="[\d.]+" r="4"/);
});

test("the legend gives each projection at reset", () => {
  assert.match(sandbox.usageChartLegend(chart), /typical week 120% \(100%-160%\).*clock 120%.*now 30%/);
});

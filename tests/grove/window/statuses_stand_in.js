// The page's `groveStatuses` (src/lemonaid/grove/window/static/statuses.js), holding *list*, for a
// test's stand-in page.
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const SOURCE = fs.readFileSync(path.join(__dirname, "../../../src/lemonaid/grove/window/static/statuses.js"), "utf8");
const DEFAULTS = [
  {name: "alert", fill: "#c62828", text: "#ff5c5c", on_fill: "#ffffff", rank: 10},
  {name: "blocked", fill: "#e3cf65", text: "#e3cf65", on_fill: "#000000", rank: 20},
  {name: "running", fill: "#00838f", text: "#4fc3cc", on_fill: "#ffffff", rank: 30},
  {name: "merge", fill: "#4fb35a", text: "#4fb35a", on_fill: "#000000", rank: 40},
  {name: "approve", fill: "#7e57c2", text: "#b39ddb", on_fill: "#ffffff", rank: 50},
  {name: "outside", fill: "#8a5a2b", text: "#c08a52", on_fill: "#ffffff", rank: 60},
  {name: "done", fill: "#285995", text: "#6f9fe0", on_fill: "#ffffff", rank: 1000},
];

function groveStatuses(list = DEFAULTS) {
  const context = vm.createContext({window: {}});
  vm.runInContext(SOURCE, context);
  context.window.groveStatuses.take(list);
  return context.window.groveStatuses;
}

module.exports = {groveStatuses, DEFAULTS};

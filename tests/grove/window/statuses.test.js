// The pages' brief statuses (src/lemonaid/grove/window/static/statuses.js), run by `node --test`.
const test = require("node:test");
const assert = require("node:assert/strict");
const {groveStatuses} = require("./statuses_stand_in.js");

test("a status the server sends is drawn in its colors, and one it doesn't send in none", () => {
  const statuses = groveStatuses([
    {name: "blocked", fill: "#ffffff", text: "#ffffff", on_fill: "#000000", rank: 20},
    {name: "merge", fill: "#1b5e20", text: "#43a047", on_fill: "#ffffff", rank: 40},
    {name: "done", fill: "#285995", text: "#6f9fe0", on_fill: "#ffffff", rank: 1000},
  ]);

  assert.deepEqual([statuses.fill("merge"), statuses.text("merge"), statuses.onFill("merge")], ["#1b5e20", "#43a047", "#ffffff"]);
  assert.deepEqual([statuses.fill("alert"), statuses.text("alert"), statuses.known("alert")], ["", "", false]);
  assert.deepEqual([statuses.asks("blocked"), statuses.asks("done")], [true, false]);
  assert.deepEqual(Array.from(statuses.order()), ["blocked", "merge", "done"]);
});

test("a page kept from before the server sent statuses keeps the ones it has", () => {
  const statuses = groveStatuses();
  statuses.take(undefined);
  assert.equal(statuses.text("done"), "#6f9fe0");
});

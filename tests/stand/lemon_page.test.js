// A lemon's page (src/lemonaid/stand/lemon.html), run by `node --test`.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const page = fs.readFileSync(path.join(__dirname, "../../src/lemonaid/stand/lemon.html"), "utf8");

test("what you sent is rendered with its line breaks, and a lemon's text is not", () => {
  assert.match(page, /const rich = \(text, breaks = false\) =>[^;]*marked\.parse\(text, \{gfm: true, breaks\}\)/);
  assert.ok(page.includes('rich(said.text, e.role === "user")'));
  assert.ok(page.includes("rich(p.text, true)"));
});

test("a refresh's reads have a deadline and a send does not, so a stalled read releases the refresh guard", () => {
  assert.match(page, /const signal = read \? AbortSignal\.timeout\(READ_SECONDS \* 1000\) : undefined;/);
  assert.ok(page.includes('timedRead("talk", [channel])'));
  assert.ok(!page.includes('call("talk", [channel])'));
});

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

test("a send nothing answered waits for a read of the conversation before its text comes back", () => {
  assert.ok(page.includes('settle({sending: false, unsure: true, check: Date.now()});\n  }'));
  assert.ok(page.includes('checked(pending, unrecorded(pending, c.entries), $("text").value, c.asked)'));
});

test("a send's echo from the keyboard is noted in the stand's log and left in the box", () => {
  assert.ok(page.includes("$(\"text\").focus(); }  // the keyboard lets go of the words it holds\n  keepSent(text);"));
  assert.ok(page.includes('noteEcho("load");'));
  assert.ok(page.includes('$("text").addEventListener("input", event => { noteEcho(event.inputType || "input"); keepDraft(); });'));
  assert.ok(page.includes('return how === "load" || keepSent("");\n\n  if (window.groveNote) window.groveNote("sent-echo", {how});\n};'));
  assert.ok(page.includes("const backToBox = () => {\n    keepSent(\"\");"));
  assert.ok(page.includes('if (after.back) keepSent("");'));
});

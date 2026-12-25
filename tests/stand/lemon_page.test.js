// A lemon's page (src/lemonaid/stand/lemon.html), run by `node --test`.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const page = fs.readFileSync(path.join(__dirname, "../../src/lemonaid/stand/lemon.html"), "utf8");

test("what you sent is rendered with its line breaks, and a lemon's text is not", () => {
  assert.match(page, /const rich = \(text, breaks = false\) =>[^;]*full\.parse\(text, \{breaks\}\)/);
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

// The page's own send handler, from its source, with stand-ins for what it touches.
const sending = async (text, ids, answer) => {
  const source = page.slice(page.indexOf("const switchModel = async"), page.indexOf("\nlet sending = false;"));
  const own = {text: {value: text, dispatchEvent() {}}, said: {textContent: ""}}, calls = [];
  const context = {
    $: id => own[id], channel: "claude:abc", shownView: {switches: true}, Event, refresh() {},
    attached: {busy: () => false, files: () => ids, ids: () => ids},
    call: async (name, args) => { calls.push([name, ...args]); return answer; },
  };
  await vm.runInNewContext(`${source}\npost()`, context);
  return {calls: JSON.parse(JSON.stringify(calls)), box: own.text.value, said: own.said.textContent};
};

test("/model goes to the lemon's switch, never to its terminal as text", async () => {
  const sent = await sending("/model gpt-6-luna", [], {problem: "", said: "GPT-6-Luna from its next turn"});

  assert.deepEqual(sent, {calls: [["switch_model", "claude:abc", "gpt-6-luna"]], box: "", said: "GPT-6-Luna from its next turn"});
});

test("a refused model stays in the box", async () => {
  const sent = await sending("/model nope", [], {problem: "no model named nope", said: ""});

  assert.deepEqual([sent.box, sent.said], ["/model nope", "not switched: no model named nope"]);
});

test("/model with files attached sends nothing and keeps both", async () => {
  const sent = await sending("/model opus", ["file-1"], {});

  assert.deepEqual(sent, {calls: [], box: "/model opus", said: "/model takes no files; remove them to switch its model"});
});

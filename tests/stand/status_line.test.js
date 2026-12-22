// The status line under a lemon page's box (src/lemonaid/stand/status_line.js), run by `node --test`.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const script = fs.readFileSync(path.join(__dirname, "../../src/lemonaid/stand/status_line.js"), "utf8");

const element = () => ({
  children: [], style: {},
  append(...more) { this.children.push(...more); },
  replaceChildren(...children) { this.children = children; },
});
const text = root => typeof root === "string" ? root : (root.textContent || "") + (root.children || []).map(text).join("");

const page = (now = Date.parse("2026-12-21T20:00:10Z")) => {
  const context = {document: {createElement: element}, Boolean, setInterval: () => 1, clearInterval: () => {}};
  context.Date = class extends Date { static now() { return now; } toLocaleTimeString() { return this.toISOString().slice(11, 19); } };
  context.window = context;
  vm.runInNewContext(script, context);
  const box = element(), line = context.groveStatusLine(box);
  return {line, shown: () => box.children.map(text)};
};

const shown = {cwd: "/w/thing", place: "thing", branch: "fix/it", context: "18%", context_color: "#00c864", context_detail: "", model: "Opus 5.5", model_color: "#d88760", asked: 0};
const entries = [
  {role: "user", at: "2026-12-21T20:00:00Z"},
  {role: "lemon", at: "2026-12-21T20:00:04Z"},
];

test("between turns, the time and the seconds stand at the conversation's last entry", () => {
  const {line, shown: drawn} = page();
  line.view(shown, false);
  line.talk(entries);

  assert.deepEqual(drawn(), ["<20:00:04 4s>", "thing", "fix/it", "18%", "Opus 5.5"]);
});

test("mid-turn, the clock runs from the time the server recorded your message", () => {
  const {line, shown: drawn} = page();
  line.view({...shown, asked: Date.parse("2026-12-21T19:59:00Z") / 1000}, true);
  line.talk(entries);

  assert.equal(drawn()[0], "<20:00:10 70s>");
});

test("mail is not your message", () => {
  const {line, shown: drawn} = page();
  const mail = {role: "other", at: "2026-12-21T20:00:03Z"};
  line.view(shown, false);

  line.talk([entries[0], mail, entries[1]]);
  assert.equal(drawn()[0], "<20:00:04 4s>");

  line.talk([mail, entries[1]]);
  assert.equal(drawn()[0], "<20:00:04>");
});

test("what nothing knows is left out", () => {
  const {line, shown: drawn} = page();
  line.view({...shown, branch: "", context: "", model: ""}, false);
  line.talk([]);

  assert.deepEqual(drawn(), ["thing"]);
});

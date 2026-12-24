// What a comment or reply on a brief is sent with, when the brief changes while it is written.
const {test, beforeEach} = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const {pathToFileURL} = require("node:url");

const STAND = path.join(__dirname, "../../src/lemonaid/stand");
const PAGE = fs.mkdtempSync(path.join(os.tmpdir(), "brief-comments-"));
fs.writeFileSync(path.join(PAGE, "package.json"), '{"type": "module"}');
fs.writeFileSync(path.join(PAGE, "comments.js"), "export const start = given => given;\n");  // the panel's own options

global.window = {groveThreadIds: require(path.join(STAND, "thread_ids.js")).threadIds};
global.location = {href: pathToFileURL(path.join(PAGE, "lemon")).href};
global.NodeFilter = {SHOW_TEXT: 4, FILTER_ACCEPT: 1, FILTER_REJECT: 2};
global.document = {
  createTreeWalker: block => { const left = [...block.texts]; return {nextNode: () => left.shift()}; },
  querySelectorAll: () => [],
};
require(path.join(STAND, "brief_comments.js"));

const block = {nodeType: 1, closest: kinds => kinds.includes("pre.drawn") ? null : block};
const words = {nodeType: 3, data: "Run tests", parentElement: block};
block.texts = [words];
const within = {contains: () => true, querySelectorAll: () => [block], closest: () => null};
const range = {startContainer: words, endContainer: words, comparePoint: () => 0, toString: () => "Run tests"};
const thread = (id, ...bodies) => ({id, plugin: "fake", span: null, comments: bodies.map(body => ({author: "Ada", at: "1", body}))});

let sent, now, brief, notes, panel;
beforeEach(async () => {
  sent = [];
  brief = "/a.md";
  notes = [];
  now = {comments: true, author: "Ada", brief: "/a.md", digest: "1", threads: [thread("first", "why?")]};
  const call = async (name, args) => {
    if (name === "brief_comment") sent.push(args[1]);
    return name === "brief_comment" ? {} : now;
  };
  panel = await window.groveBriefComments({within, call, channel: "c", drawn: () => 1, shown: () => ({brief, notes}), say: () => {}});
});

test("a comment goes to the brief its words were selected in, whatever is drawn by the time it is typed", async () => {
  const placed = panel.place(range);
  brief = "/b.md";
  now = {...now, brief: "/b.md", digest: "2"};
  await panel.ask({...placed, since: panel.begin(undefined), body: "ok", name: "Ada"});

  assert.deepStrictEqual(sent, [{brief: "/a.md", source: "", where: {block: "Run tests", start: 0, end: 9}, body: "ok", confirmed: "Ada"}]);
});

test("a comment on words drawn from a note says which section they were in, whatever is drawn later", async () => {
  notes = [{id: "v/a.md#Pick", blocks: ["Other"]}, {id: "v/b.md#Pick", blocks: ["Run tests"]}];
  const placed = panel.place(range);
  notes = [];
  await panel.ask({...placed, body: "ok", name: "Ada"});

  assert.strictEqual(sent[0].source, "v/b.md#Pick");
});

test("nothing is placed in a brief that changed as it was drawn", () => {
  notes = null;
  assert.ok(panel.place(range).unplaced);
});

test("a reply answers the thread as it was when it was begun, though a poll has shown it changed", async () => {
  const [{id}] = (await panel.ask(null, "")).threads;
  const since = panel.begin(id);
  now = {...now, digest: "2", threads: [thread("second", "why?", "because")]};
  assert.strictEqual((await panel.ask(null, "stale")).threads[0].id, id);  // the panel keeps the card
  await panel.ask({thread: id, since, body: "ok", name: "Ada"});

  assert.deepStrictEqual(sent, [{brief: "/a.md", thread: "first", body: "ok", confirmed: "Ada"}]);
});

test("resolving names the thread as it was last shown, and only a thread its plugin resolves offers it", async () => {
  const [{id}] = (await panel.ask(null, "")).threads;
  await panel.ask({do: "resolve", thread: id, name: "Ada"});

  assert.deepStrictEqual(sent, [{brief: "/a.md", thread: "first", resolve: true, confirmed: "Ada"}]);
  assert.deepStrictEqual([{resolvable: true}, {}].map(panel.settle).map(Boolean), [true, false]);
});

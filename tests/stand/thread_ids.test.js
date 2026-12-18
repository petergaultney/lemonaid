// How the vault comment panel keeps a thread's id across readings (src/lemonaid/stand/thread_ids.js).
const test = require("node:test");
const assert = require("node:assert/strict");
const {threadIds} = require("../../src/lemonaid/stand/thread_ids.js");

const thread = (id, span, ...bodies) => ({
  id, plugin: "fake", span, comments: bodies.map(body => ({author: "Bo", at: "", body})),
});
const counter = () => { let n = 0; return () => `new-${++n}`; };
const read = (before, now, fresh) => Object.fromEntries([...threadIds(before, now, fresh)].map(([id, t]) => [id, t.id]));

test("a thread keeps its id while its key is unchanged, even when a like thread comes before it", () => {
  const fresh = counter();
  const first = threadIds(new Map(), [thread("fake:a", [10, 15], "why?")], fresh);

  const now = read(first, [thread("fake:b", [30, 35], "why?"), thread("fake:a", [10, 15], "why?")], fresh);

  assert.deepEqual(now, {"new-2": "fake:b", "new-1": "fake:a"});
});

test("after a reply, a thread keeps its id by its first comment and passage", () => {
  const fresh = counter();
  const first = threadIds(new Map(), [thread("fake:a", [10, 15], "why?"), thread("fake:c", [30, 35], "why?")], fresh);

  const now = read(first, [thread("fake:a2", [10, 15], "why?", "because"), thread("fake:c", [30, 35], "why?")], fresh);

  assert.deepEqual(now, {"new-1": "fake:a2", "new-2": "fake:c"});
});

test("a thread that can't be told apart from another gets a new id rather than another's", () => {
  const fresh = counter();
  const first = threadIds(new Map(), [thread("fake:a", null, "why?"), thread("fake:c", null, "why?")], fresh);

  const now = read(first, [thread("fake:a2", null, "why?", "x"), thread("fake:c2", null, "why?", "y")], fresh);

  assert.deepEqual(now, {"new-3": "fake:a2", "new-4": "fake:c2"});
});

test("a thread that is gone leaves its id unused", () => {
  const fresh = counter();
  const first = threadIds(new Map(), [thread("fake:a", [10, 15], "why?")], fresh);

  assert.deepEqual(read(first, [], fresh), {});
});

test("a thread whose passage moved gets a new id, even with the same key", () => {
  const fresh = counter();
  const first = threadIds(new Map(), [thread("marj:a", [10, 15], "why?")], fresh);

  assert.deepEqual(read(first, [thread("marj:a", [20, 25], "why?")], fresh), {"new-2": "marj:a"});
});

test("a thread that moved onto a removed like thread's passage doesn't take that thread's id", () => {
  const fresh = counter();
  const first = threadIds(new Map(), [thread("marj:a", [10, 15], "why?"), thread("marj:b", [20, 25], "why?")], fresh);

  assert.deepEqual(read(first, [thread("marj:a", [20, 25], "why?")], fresh), {"new-3": "marj:a"});
});

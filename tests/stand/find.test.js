// The phone's lemon search (src/lemonaid/stand/find.js), run by `node --test`.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const script = fs.readFileSync(path.join(__dirname, "../../src/lemonaid/stand/find.js"), "utf8");
const context = {};
context.window = context;
vm.runInNewContext(script, context);
const {create} = context.groveFind;

const deferred = () => { let resolve; const promise = new Promise(r => { resolve = r; }); return {promise, resolve}; };

test("Go right after typing waits for the new text's answer, not the old one's", async () => {
  const answers = {ada: ["a"], bo: ["b"]}, pending = {ada: deferred(), bo: deferred()};
  const search = create(text => pending[text].promise, () => {});
  search.type("ada");
  pending.ada.resolve(answers.ada);
  await pending.ada.promise;
  search.type("bo");
  assert.equal(search.waiting(), true);

  const best = search.best();
  pending.bo.resolve(answers.bo);
  assert.equal(await best, "b");
  assert.equal(search.waiting(), false);
});

test("a slow answer for earlier text doesn't replace a newer one", async () => {
  const pending = {ada: deferred(), bo: deferred()};
  const search = create(text => pending[text].promise, () => {});
  search.type("ada");
  search.type("bo");
  pending.bo.resolve(["b"]);
  pending.ada.resolve(["a"]);
  assert.equal(await search.best(), "b");
  assert.deepEqual([...search.found()], ["b"]);
});

test("a failed search finds nothing, and Go opens nothing", async () => {
  const search = create(() => Promise.reject(new Error("offline")), () => {});
  search.type("ada");
  assert.equal(await search.best(), "");
});

test("closing drops what was found", async () => {
  const search = create(async () => ["a"], () => {});
  search.type("ada");
  assert.equal(await search.best(), "a");
  search.close();
  assert.equal(await search.best(), "");
});

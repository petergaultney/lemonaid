// The keys a framed page passes up to the stand (src/lemonaid/pages/comments/pass_prefix.js), run by `node --test`.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const script = fs.readFileSync(path.join(__dirname, "../../../src/lemonaid/pages/comments/pass_prefix.js"), "utf8").replace("export const", "const");

const framed = () => {
  const heard = [], sent = [];
  const parent = {postMessage: message => sent.push(message.lemonaidKey?.key ?? "drop")};
  const context = {parent, addEventListener: (kind, run, capture) => heard.push({kind, run, capture: Boolean(capture)})};
  context.window = context;
  vm.runInNewContext(script, context);
  for (const {kind, run} of heard) if (kind === "message") run({source: parent, data: {lemonaidPrefix: {ctrl: false, key: "`"}}});
  // As the browser runs them: the capture listener, then the page's own handler, then the rest.
  const press = (key, {into = {tagName: "BODY"}, taken = false} = {}) => {
    let stopped = false;
    const event = {
      key, ctrlKey: false, defaultPrevented: false, composedPath: () => [into],
      preventDefault() { this.defaultPrevented = true; }, stopImmediatePropagation() { stopped = true; },
    };
    for (const each of heard) if (each.kind === "keydown" && each.capture) each.run(event);
    if (stopped) return event;

    if (taken) event.preventDefault();
    for (const each of heard) if (each.kind === "keydown" && !each.capture) each.run(event);
    return event;
  };
  const blur = () => { for (const each of heard) if (each.kind === "blur") each.run(); };
  return {press, blur, sent};
};

test("the prefix and the one key after it go up, and nothing else", () => {
  const {press, sent} = framed();
  press("a");
  assert.equal(press("`").defaultPrevented, true);
  press("Shift");
  assert.equal(press("b").defaultPrevented, true);
  assert.equal(press("b").defaultPrevented, false);
  assert.deepEqual(sent, ["`", "b"]);
});

test("a text field, and a page that takes the prefix itself, keep it", () => {
  const {press, sent} = framed();
  press("`", {into: {tagName: "TEXTAREA"}});
  press("`", {into: {tagName: "INPUT", type: "text"}});
  press("`", {taken: true});
  assert.deepEqual(sent, []);

  press("`", {into: {tagName: "INPUT", type: "checkbox"}});
  assert.deepEqual(sent, ["`"]);
});

test("losing focus before the second key takes the prefix back", () => {
  const {press, blur, sent} = framed();
  blur();
  press("`");
  blur();
  press("x");
  assert.deepEqual(sent, ["`", "drop"]);
});

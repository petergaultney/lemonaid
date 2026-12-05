// The message box (src/lemonaid/stand/compose.js), run by `node --test` with a stand-in element.
// Typing, Enter and caret behaviour need a real browser; these cover what reaches the box and what doesn't.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const script = fs.readFileSync(path.join(__dirname, "../../src/lemonaid/stand/compose.js"), "utf8");
const page = fs.readFileSync(path.join(__dirname, "../../src/lemonaid/stand/lemon.html"), "utf8");

const text = data => ({nodeType: 3, nodeName: "#text", data, childNodes: []});
const el = (nodeName, ...childNodes) => ({nodeType: 1, nodeName, childNodes});

function compose(...childNodes) {
  const listeners = {}, attrs = new Set(), files = [];
  const box = {
    childNodes, ownerDocument: {}, dataset: {},
    toggleAttribute: (name, on) => attrs[on ? "add" : "delete"](name),
    addEventListener: (name, listener) => { listeners[name] = listener; },
  };
  const context = {document: {}, Event};
  context.window = context;
  vm.runInNewContext(script, context);
  context.window.groveCompose(box, got => files.push(...got.map(f => f.name)));
  return {box, listeners, files, attrs};
}

const fire = (listeners, name, event) => {
  const e = {...event, prevented: false, preventDefault() { this.prevented = true; }};
  listeners[name](e);
  return e;
};

test("the value is the text as typed, with lines from browser <div>s and <br>s", () => {
  const {box} = compose(text("a"), el("DIV", el("BR")), el("DIV", text("b")), el("IMG"));
  assert.equal(box.value, "a\n\nb");
});

test("a pasted image attaches and never enters the box", () => {
  const {listeners, files} = compose();
  const e = fire(listeners, "paste", {clipboardData: {files: [{name: "pic.png"}], getData: () => ""}});
  assert.ok(e.prevented);
  assert.deepEqual(files, ["pic.png"]);
});

test("an image inserted from the keyboard attaches", () => {
  const {listeners, files} = compose();
  const e = fire(listeners, "beforeinput", {inputType: "insertFromPaste", dataTransfer: {files: [{name: "kb.gif"}]}});
  assert.ok(e.prevented);
  assert.deepEqual(files, ["kb.gif"]);
});

test("the placeholder shows only while the box is empty", () => {
  assert.ok(compose().attrs.has("data-empty"));
  assert.ok(!compose(text("hi")).attrs.has("data-empty"));
});

test("the page's message box is a contenteditable that sends nothing mid-composition", () => {
  assert.ok(!page.includes("<textarea"));
  assert.ok(page.includes('<div id="text" contenteditable="true"'));
  assert.ok(page.includes('window.groveCompose($("text")'));
  assert.ok(page.includes("if (!event.isComposing) keepDraft()"));
  assert.ok(page.includes("!event.isComposing) { event.preventDefault(); send(); }"));
});

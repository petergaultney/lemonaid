// The command menu over a lemon's message box (src/lemonaid/stand/slash.js), run by
// `node --test` with stand-ins for the box, the menu and the page.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const script = fs.readFileSync(path.join(__dirname, "../../src/lemonaid/stand/slash.js"), "utf8");

class Element {
  constructor() { this.listeners = {}; this.hidden = false; this.innerHTML = ""; this.style = {}; }
  addEventListener(name, listener) { (this.listeners[name] ||= []).push(listener); }
  querySelectorAll() { return []; }
  querySelector() { return null; }
  prepend() {}
}

class Box extends Element {
  constructor() { super(); this.value = ""; this.selectionStart = this.selectionEnd = 0; this.form = new Element(); }
  setSelectionRange(start, end) { this.selectionStart = start; this.selectionEnd = end; }
  dispatchEvent(event) { for (const l of this.listeners[event.type] || []) l(event); }
  focus() {}
}

const COMMANDS = [{text: "/compact", hint: "", about: "Free up context", note: ""}, {text: "/context", hint: "", about: "Show usage", note: ""},
  {text: "/model", hint: "<model>", about: "Switch", note: "", choices: [{name: "gpt-6-sol", label: "GPT-6-Sol", about: "Everyday"}, {name: "gpt-6-luna", label: "GPT-6-Luna", about: "Fast"}, {name: "default", label: "Default (recommended)", about: "Opus 5.6", resolved: "claude-opus-5-6"}, {name: "opus", label: "Opus 5.6", about: "Complex work", resolved: "claude-opus-5-6"},
    {name: "anthropic/claude-opus-5-5", label: "Claude Opus 5.5", about: ""}, {name: "anthropic/claude-opus-5", label: "Claude Opus 5", about: ""}]}];

function page() {
  const box = new Box();
  const context = {document: {head: {insertAdjacentHTML() {}}, createElement: () => new Element(), activeElement: box}, Event, setTimeout};
  context.window = context;
  vm.runInNewContext(script, context);
  context.window.groveSlash(box, async () => ({commands: COMMANDS, problem: ""}));
  const settled = () => new Promise(r => setImmediate(r));
  return {
    box,
    type: async text => {
      box.value = text;
      box.setSelectionRange(text.length, text.length);
      box.dispatchEvent({type: "input"});
      await settled();
    },
    key: key => {
      const event = {type: "keydown", key, defaultPrevented: false, preventDefault() { this.defaultPrevented = true; }, stopImmediatePropagation() {}};
      box.dispatchEvent(event);
      return event.defaultPrevented;
    },
    settled,
  };
}

test("Tab fills in the closest command", async () => {
  const p = page();
  await p.type("/comp");

  assert.equal(p.key("Tab"), true);
  assert.equal(p.box.value, "/compact ");
});

test("Enter in a box a send emptied is a newline, not a completion", async () => {
  const p = page();
  await p.type("/com");
  p.box.value = "";  // what a send does, with no input event
  p.box.setSelectionRange(0, 0);

  assert.equal(p.key("Enter"), false);
  assert.equal(p.box.value, "");
});

test("Enter with the caret moved before the command is left to the box", async () => {
  const p = page();
  await p.type("/com");
  p.box.setSelectionRange(0, 0);  // Home, with no input event

  assert.equal(p.key("Enter"), false);
  assert.equal(p.box.value, "/com");
});

test("a key with Cmd held, as the page's send, passes through the open menu", async () => {
  const p = page();
  await p.type("/com");

  const event = {type: "keydown", key: "Enter", metaKey: true, preventDefault() { throw new Error("taken"); }};
  p.box.dispatchEvent(event);
  assert.equal(p.box.value, "/com");
});

test("after /model, the menu offers its models and fills in the one marked", async () => {
  const p = page();
  await p.type("/model lun");

  assert.equal(p.key("Tab"), true);
  assert.equal(p.box.value, "/model gpt-6-luna ");
});

test("a model shows for the full name its alias stands for", async () => {
  const p = page();
  await p.type("/model claude-opus-5-6");

  assert.equal(p.key("Tab"), true);
  assert.equal(p.box.value, "/model opus ");
});

test("a model typed in full comes before longer names that start with it", async () => {
  const p = page();
  await p.type("/model claude-opus-5");

  assert.equal(p.key("Tab"), true);
  assert.equal(p.box.value, "/model anthropic/claude-opus-5 ");
});

test("a command without choices offers nothing for its argument", async () => {
  const p = page();
  await p.type("/compact mod");

  assert.equal(p.key("Tab"), false);
});

// The colors of code blocks (src/lemonaid/stand/code_colors.js), run by `node --test`.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const script = fs.readFileSync(path.join(__dirname, "../../src/lemonaid/stand/code_colors.js"), "utf8");

const block = (className, textContent) => ({className, textContent, innerHTML: "plain"});
const painted = (blocks, hljs) => {
  const context = {window: {}};
  vm.runInNewContext(script, context);
  const paint = context.window.groveCodeColors(hljs);
  paint({querySelectorAll: () => blocks});
  paint({querySelectorAll: () => blocks});
  return blocks.map(b => b.innerHTML);
};
const library = () => {
  const calls = [];
  return {
    calls,
    getLanguage: name => name === "python" || undefined,
    highlight: (code, {language}) => { calls.push(code); return {value: `<b>${language}</b>`}; },
  };
};

test("a block is colored in the language it names, once however often it is drawn", () => {
  const hljs = library();
  assert.deepEqual(painted([block("language-Python", "x = 1")], hljs), ["<b>python</b>"]);
  assert.deepEqual(hljs.calls, ["x = 1"]);
});

test("a language it doesn't know, and a very long block, stay plain", () => {
  const blocks = [block("language-klingon", "x"), block("language-python", "x".repeat(60000))];
  assert.deepEqual(painted(blocks, library()), ["plain", "plain"]);
});

test("code stays plain when the browser couldn't load the library", () => {
  assert.deepEqual(painted([block("language-python", "x")], undefined), ["plain"]);
});

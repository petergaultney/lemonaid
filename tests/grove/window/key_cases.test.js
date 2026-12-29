// The grove window's side of ../key_cases.json: what typed keys jump to, through the page's own key
// handler, and what they choose in select mode. The terminal grove's side is ../test_key_cases.py.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const withViews = require("./with_views.js");

const read = file => fs.readFileSync(path.join(__dirname, "../../../src/lemonaid/grove/window/static", file), "utf8");
const page = read("page.html"), keys = read("keys.js"), menu = read("menu.js");
const source = (text, name) => text.match(new RegExp(`function ${name}\\([^]*?\\n\\}`))[0];
const table = require("../key_cases.json");

const blocks = table.blocks.map(b => ({...b, trees: b.trees.map(t => ({
  key: t.letter, letter: t.letter, label: t.letter, lemons: t.lemons.map(name => ({channel: name, name})),
}))}));

function grove(selecting) {
  const jumped = [], chosen = [];
  const context = {
    DATA: {blocks}, zoomed: null, typed: "", pending: null, selecting, search: null, drag: null, moving: null,
    usageKey: "u", summonPrefix: null, module: undefined, homeView: () => null, screen: () => null, keepView: () => {},
    window: {pywebview: {api: {}}}, document: {getElementById: () => ({})},
    dialogOpen: () => false, menuOpen: () => false, helpOpen: () => false, usageOpen: () => false, isFlipKey: () => false,
    toast: () => {}, draw: () => {}, status: () => {}, said: () => {}, back: () => {},
    jumpTo: lemon => jumped.push(lemon.channel), menuBeside: target => chosen.push(target.channel || `$${target.key}`),
  };
  context.zoomTo = digit => { if (blocks.some(b => b.digit === digit)) context.zoomed = digit; };
  withViews(context);
  vm.runInContext([keys, source(page, "treeStep"), source(page, "onKey"), menu.match(/^const farPart = .*$/m)[0], source(menu, "selectKey"), source(menu, "menuForLemon")].join("\n"), context);
  const type = typed => typed.forEach(key => vm.runInContext(`onKey({key: ${JSON.stringify(key)}, preventDefault() {}})`, context));
  return {context, jumped, chosen, type};
}

for (const c of table.cases) {
  if ("jumps" in c) test(`${c.keys.join(" ")} jumps`, () => {
    const {jumped, type} = grove(null);

    type(c.keys);
    assert.equal(jumped[0] ?? null, c.jumps);
  });

  test(`${c.keys.join(" ")} selects`, () => {
    const {context, chosen, type} = grove({});

    type(c.keys);
    assert.equal(context.selecting ? chosen[0] ?? "nothing yet" : null, c.selects);
  });
}

// Where the window jumps otherwise than the terminal grove, so no row of the table holds both.
for (const [keys, jumps] of [["1 . a . a 1", "a0"], ["1 . d 0 . a 1", "a0"], ["1 . a .", null], ["1 , Shift c", null], ["1 . , . c", null]]) test(`${keys} jumps in the window`, () => {
  const {jumped, type} = grove(null);

  type(keys.split(" "));
  assert.equal(jumped[0] ?? null, jumps);
});

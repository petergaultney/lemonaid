// A phone's sheets for another grove's lemon (src/lemonaid/stand/edit.js), and how its search lists one
// (groups.html), run by `node --test` with stand-ins for the browser.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const read = name => fs.readFileSync(path.join(__dirname, "../../src/lemonaid/stand", name), "utf8");
const FOUND = {grove: "g1", seen: {chosen: ["codex:m2", "Ada.work"], tree: "t", block: "b"}, lemon: {channel: "far:g1:codex:m2", name: "Ada", grove: "<maple>", shown_by: ""}};
const settle = () => new Promise(r => setImmediate(r));

function sheets(answers) {
  const asked = [], sheet = {hidden: true, innerHTML: "", found: {}, addEventListener() {}};
  const element = (at, dataset = {}) => sheet.found[at] ||= {dataset, value: "", focus() {}};
  sheet.querySelector = at => element(at);
  sheet.querySelectorAll = at => at !== "[data-group]" ? [] : [...sheet.innerHTML.matchAll(/data-group="([^"]*)"/g)].map(([, group]) => element(`group ${group}`, {group}));
  const context = {
    document: {createElement: () => sheet, body: {appendChild() {}}, addEventListener() {}}, setTimeout, clearTimeout,
    fetch: async (url, {body}) => { asked.push([url, JSON.parse(body)]); return {ok: true, json: async () => answers[url]}; },
  };
  context.window = context;
  vm.runInNewContext(read("edit.js"), context);
  return {context, sheet, asked};
}

test("a found lemon is pulled into the group tapped, a new one that is named, or none", async () => {
  for (const [group, choose] of [
    ["mint", s => s.found["group mint"].onclick()],
    ["", s => s.found["group "].onclick()],
    ["barley", s => { s.found.input.value = " barley "; s.found["[data-go]"].onclick(); }],
  ]) {
    const {context, sheet, asked} = sheets({"api/remote_offers": {problem: "", groups: ["mint"]}, "api/remote_keep": {said: "showing Ada", done: true}});
    await context.grovePull(FOUND);
    assert.match(sheet.innerHTML, /Pull Ada from &lt;maple&gt; into/);
    choose(sheet);
    await settle();
    assert.deepEqual(asked.at(-1), ["api/remote_keep", ["g1", FOUND.seen, "lemon", group]]);
    assert.match(sheet.innerHTML, /class="said">showing Ada/);
  }
});

test("a new group with no name pulls nothing, and one that can't be pulled says why", async () => {
  const {context, sheet, asked} = sheets({"api/remote_offers": {problem: "", groups: []}});
  await context.grovePull(FOUND);
  sheet.found["[data-go]"].onclick();
  assert.equal(asked.length, 1);

  const refused = sheets({"api/remote_offers": {problem: "it has no brief"}});
  await refused.context.grovePull(FOUND);
  assert.match(refused.sheet.innerHTML, /said problem">it has no brief/);
});

test("one already here is removed by the choice that shows it", async () => {
  const {context, sheet, asked} = sheets({"api/lemon_edit": {said: "removed Ada from this view", gone: true}});
  context.groveRemove({...FOUND.lemon, shown_by: "g1:lemon:Ada.work"});
  sheet.found["[data-remove]"].onclick();
  assert.match(sheet.innerHTML, />Remove from this view</);
  await settle();
  assert.deepEqual(asked, [["api/lemon_edit", ["remove", "far:g1:codex:m2", "g1:lemon:Ada.work"]]]);
});

test("removing one that a followed tree or block shows says that the follow ends", () => {
  const {context, sheet} = sheets({});
  for (const kind of ["tree", "block"]) {
    context.groveRemove({...FOUND.lemon, shown_by: `g1:${kind}:uid`});
    assert.match(sheet.innerHTML, new RegExp(`>Stop following its ${kind}<`));
  }
});

test("a search lists connected groves' lemons after this one's, each once, and this one's alone when they can't be asked", async () => {
  const page = read("groups.html"), code = page.slice(page.indexOf("async function matches("), page.indexOf("}, () => {\n  if (FOUND === null)")) + "});";
  const search = async there => {
    let ask;
    const context = {
      groveFind: {create: f => { ask = f; }},
      fetch: async url => url === "api/search" ? {ok: true, json: async () => [{channel: "a"}, {channel: "far:g1:x"}]} : {ok: Boolean(there), status: 500, json: async () => there},
    };
    context.window = context;
    vm.runInNewContext(code, context);
    return (await ask("ada")).map(m => m.channel);
  };
  assert.deepEqual([...await search([FOUND, {...FOUND, lemon: {channel: "far:g1:x"}}])], ["a", "far:g1:x", "far:g1:codex:m2"]);
  assert.deepEqual([...await search(null)], ["a", "far:g1:x"]);
});

test("with the search open, a match pulled in or removed stays listed, holds the right sheet, and is what Go opens", async () => {
  const page = read("groups.html"), cut = (from, to) => page.slice(page.indexOf(from), page.indexOf(to));
  const heard = {}, did = [], one = {...FOUND.lemon, far: true, channel: "far:g1:one"}, two = {...FOUND.lemon, channel: "far:g1:two"};
  let rows = [], held;
  const q = {value: "ada", addEventListener() {}}, list = {classList: {toggle() {}}};
  const context = {
    esc: String, lemonsOf: b => b.lemons, lemonRow: l => `[${l.channel}]`, refresh() {}, PINS: [], finding: {},
    document: {
      getElementById: id => ({q, list, find: {addEventListener: (_, f) => { heard.go = f; }}})[id],
      querySelectorAll: () => rows.map(channel => ({dataset: {channel}, click: () => did.push(["opens", channel])})),
    },
    fetch: async url => ({ok: true, json: async () => url === "api/search" ? [{channel: one.channel}] : [{...FOUND, lemon: one}, {...FOUND, lemon: two}]}),
    groveHold: f => { held = f; }, grovePull: m => did.push(["pull", m.lemon.channel]), groveRemove: l => did.push(["remove", l.channel]),
  };
  context.window = context;
  vm.createContext(context);
  vm.runInContext(read("find.js"), context);
  vm.runInContext(`var DATA; let FOUND = []; const draw = () => {};
    ${cut("function findRows()", "function closeSearch()")}
    ${cut('document.getElementById("find").addEventListener("submit"', "function draw()")}
    ${cut("window.groveHold(", "try {\n  const kept")}
    globalThis.type = text => searching.type(text); globalThis.listed = findRows;`, context);
  const shows = lemons => { context.DATA = {blocks: [{lemons}]}; rows = [...context.listed().matchAll(/\[(.*?)\]/g)].map(m => m[1]); };
  const go = () => heard.go({preventDefault() {}});

  context.type("ada");
  await settle();
  for (const [here, sheet] of [[[one], "remove"], [[], "pull"], [[one], "remove"]]) {
    shows(here);
    assert.deepEqual(rows, [one.channel, two.channel]);
    held({dataset: {channel: one.channel}});
    await go();
    assert.deepEqual(did.splice(0), [[sheet, one.channel], ["opens", one.channel]]);
  }
});

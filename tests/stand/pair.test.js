// The pairing page's own script (src/lemonaid/stand/pair.html), run by `node --test` with stand-ins
// for the browser.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const html = fs.readFileSync(path.join(__dirname, "../../src/lemonaid/stand/pair.html"), "utf8");
const script = html.slice(html.indexOf("<script>") + "<script>".length, html.indexOf("</script>"));
const HOP = "lemonaid-hop-hash";

const carried = (...groves) => `#groves=${encodeURIComponent(JSON.stringify(groves))}`;
const HOME = {name: "home", url: "http://home-server:8770/"};

// The page at *href*, where an earlier hop kept *hopped*, in a desktop window showing *shows*.
async function page(href, {hopped = "", shows = null, paired = false, takes = false} = {}) {
  const url = new URL(href);
  const kept = hopped ? {[HOP]: hopped} : {};
  const sent = [], shown = [], keys = [], went = [];
  const elements = {
    at: {}, back: {buttons: [], replaceChildren(...buttons) { this.buttons = buttons; }},
    said: {}, code: {}, form: {addEventListener: () => {}},
  };
  const context = {
    URL, URLSearchParams, JSON, String, Number, Date, encodeURIComponent, decodeURIComponent,
    location: {href, host: url.host, pathname: url.pathname, search: url.search, hash: url.hash, replace: to => went.push(to)},
    history: {replaceState: () => {}},
    sessionStorage: {getItem: k => kept[k] ?? null, setItem: (k, v) => { kept[k] = v; }},
    fetch: async (to, {body}) => {
      if (to === "/api/named") return {ok: paired, status: paired ? 200 : 401};

      sent.push(JSON.parse(body).code);
      return takes ? {ok: true} : {ok: false, status: 403};
    },
    document: {
      getElementById: id => elements[id],
      createElement: () => ({addEventListener(_, run) { this.click = run; }}),
      addEventListener: (_, run) => keys.push(run),
    },
    window: {
      addEventListener: () => {},
      pywebview: shows && {api: {groves: async () => shows, show_grove: async to => shown.push(to)}},
    },
  };
  vm.createContext(context);
  vm.runInContext(script, context);
  await new Promise(setImmediate);
  return {context, kept, sent, shown, went, at: elements.at.textContent, buttons: elements.back.buttons, escape: () => keys.forEach(run => run({key: "Escape"}))};
}

const labels = buttons => Array.from(buttons, b => b.textContent);

test("a switch's list is no pairing code, and is kept for the grove's next page", async () => {
  const fragment = carried({name: "other", url: "http://other:8770/"}, HOME);

  const {sent, kept, buttons} = await page(`http://laptop.local:8770/pair${fragment}`);

  assert.deepEqual(sent, []);
  assert.equal(kept[HOP], fragment);
  assert.deepEqual(labels(buttons), ["Back to home"]);
});

test("after the gate's hop, the button and Escape go back to the grove switched from", async () => {
  for (const leave of [p => p.buttons[0].click(), p => p.escape()]) {
    const opened = await page("http://laptop.local:8770/pair", {hopped: carried(HOME)});

    leave(opened);

    assert.equal(opened.context.location.href, HOME.url);
  }
});

test("a QR code's fragment still pairs", async () => {
  const {sent, buttons} = await page("http://laptop.local:8770/pair#BCDF-GHJK");

  assert.deepEqual(sent, ["BCDF-GHJK"]);
  assert.deepEqual(labels(buttons), []);
});

test("no way back is offered to this grove or to what is no web address", async () => {
  for (const from of [{name: "me", url: "https://laptop.local:8770/"}, {name: "bad", url: "javascript:alert(1)"}, {name: "window", url: ""}]) {
    const {buttons} = await page("http://laptop.local:8770/pair", {hopped: carried(HOME, from)});

    assert.deepEqual(labels(buttons), [], from.name);
  }
});

test("the local window goes back to its own grove, which has no address", async () => {
  const opened = await page("http://laptop.local:8770/pair", {
    hopped: carried({name: "desk", url: ""}),
    shows: [{name: "desk", url: ""}],
  });

  opened.escape();

  assert.deepEqual(labels(opened.buttons), ["Back to desk"]);
  assert.deepEqual(opened.shown, [""]);
});

test("a window of several groves shows the one switched from, once, and offers the rest", async () => {
  const opened = await page("http://laptop.local:8770/pair", {
    hopped: carried(HOME),
    shows: [
      {name: "laptop.local:8770", url: "http://laptop.local:8770/"},
      {name: "other:8770", url: "http://other:8770/"},
      {name: "home-server:8770", url: HOME.url},
    ],
  });

  opened.escape();

  assert.deepEqual(labels(opened.buttons), ["Back to home-server:8770", "Switch to other:8770"]);
  assert.deepEqual(opened.shown, [HOME.url]);
});

test("a browser that is paired already goes straight in, once", async () => {
  const first = await page(`http://laptop.local:8770/pair${carried(HOME)}`, {paired: true});

  assert.deepEqual(first.went, ["/"]);
  assert.equal(first.kept[HOP], carried(HOME));
  first.context.location.hash = "";
  vm.runInContext(`{${script}}`, first.context);
  await new Promise(setImmediate);
  assert.deepEqual(first.went, ["/"]);
});

test("an unpaired browser stays, and is told which grove's computer makes the code", async () => {
  const {went, at} = await page("http://laptop.local:8770/pair");

  assert.deepEqual(went, []);
  assert.equal(at, "laptop.local:8770");
});

test("the pairing page keeps the overview the switch was after, going on or back", async () => {
  const hopped = carried({...HOME, view: "grove"});
  const paired = await page("http://laptop.local:8770/pair", {hopped, paired: true});
  const unpaired = await page("http://laptop.local:8770/pair", {hopped});

  unpaired.escape();

  assert.deepEqual(paired.went, ["/grove"]);
  assert.equal(unpaired.context.location.href, `${HOME.url}grove`);
});

test("pairing goes on to the lemon asked for, and only ever to a lemon's page here", async () => {
  for (const [asked, to] of [["codex:m2", "/lemon?channel=codex%3Am2"], ["//evil.example/&x=1", "/lemon?channel=%2F%2Fevil.example%2F%26x%3D1"]]) {
    const href = `http://laptop.local:8770/pair?channel=${encodeURIComponent(asked)}`;
    const typed = await page(href, {takes: true, hopped: carried({...HOME, view: "grove"})});
    await vm.runInContext('pair("BCDF-GHJK")', typed.context);

    assert.deepEqual(typed.went, [to]);
    assert.deepEqual((await page(href, {paired: true})).went, [to]);
  }
});

test("a visit that has to pair first keeps its mark, and the way back when it brought the list", async () => {
  for (const mark of ["#visit", `#visit&${carried(HOME).slice(1)}`]) {
    const {context, kept} = await page(`http://laptop.local:8770/pair?channel=c${mark}`);
    assert.equal(kept[HOP], mark, "not taken for a code");
    assert.equal(context.location.hash === mark, true);
  }
  const listed = await page("http://laptop.local:8770/pair?channel=c", {hopped: `#visit&${carried(HOME).slice(1)}`});
  listed.escape();
  assert.deepEqual(labels(listed.buttons), ["Back to home"]);
});

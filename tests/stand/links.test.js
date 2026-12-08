// How the stand's links open (src/lemonaid/stand/links.js), run by `node --test` with stand-ins for the browser.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const links = fs.readFileSync(path.join(__dirname, "../../src/lemonaid/stand/links.js"), "utf8");

function click(href, window = {}) {
  let handler = null;
  const link = {href, target: "", rel: ""};
  const context = {
    URL, location: {href: "https://grove.example/lemon?channel=x", origin: "https://grove.example"},
    document: {addEventListener: (type, then) => { handler = then; }, querySelectorAll: () => [], documentElement: {}},
    MutationObserver: class { observe() {} },
    fetch: async () => ({ok: false}),
    window,
  };
  vm.createContext(context);
  vm.runInContext(links, context);
  const event = {target: {closest: () => link}, defaultPrevented: false, prevented: false, preventDefault() { this.prevented = true; }};
  handler(event);
  return {link, event};
}

test("an external link in a browser opens in a new tab", () => {
  const {link, event} = click("https://github.com/x/y/pull/1", {groveNative: null});

  assert.equal(link.target, "_blank");
  assert.equal(link.rel, "noopener noreferrer");
  assert.equal(event.prevented, false);
});

test("a custom-scheme link opens in a new tab too", () => {
  assert.equal(click("obsidian://open?vault=v", {}).link.target, "_blank");
});

test("the stand's own links stay in the tab", () => {
  const {link} = click("https://grove.example/groups", {});

  assert.equal(link.target, "");
});

test("a pywebview window hands an external link to its Python", () => {
  const opened = [];
  const {link, event} = click("https://github.com/x", {pywebview: {api: {open_link: url => opened.push(url)}}});

  assert.deepEqual(opened, ["https://github.com/x"]);
  assert.equal(event.prevented, true);
  assert.equal(link.target, "");
});

const token = "0123456789abcdef0123456789abcdef";

// The script's page scan, with the serving stand answering for the given routes.
async function scanned(href, owned, window = {}) {
  let handler = null;
  const link = {href, target: "", rel: ""};
  const context = {
    URL, location: {href: "https://grove.example/lemon?channel=x", origin: "https://grove.example"},
    document: {
      addEventListener: (type, then) => { handler = then; },
      querySelectorAll: () => [link],
      documentElement: {},
    },
    MutationObserver: class { observe() {} },
    fetch: async url => ({ok: owned.includes(new URL(url).pathname)}),
    window,
  };
  vm.createContext(context);
  vm.runInContext(links, context);
  await new Promise(resolve => setImmediate(resolve));
  const event = {target: {closest: () => link}, defaultPrevented: false, prevented: false, preventDefault() { this.prevented = true; }};
  handler(event);
  return {link, event};
}

test("a page link to the machine's loopback stand opens on the serving stand that has the page", async () => {
  const {link} = await scanned(`http://127.0.0.1:8771/p/${token}/?a=1#frag`, [`/p/${token}/`]);

  assert.equal(link.href, `https://grove.example/p/${token}/?a=1#frag`);
  assert.equal(link.target, "_blank");
});

test("a page link whose token the serving stand doesn't have is left alone", async () => {
  const {link} = await scanned(`http://127.0.0.1:8771/p/${token}/`, []);

  assert.equal(link.href, `http://127.0.0.1:8771/p/${token}/`);
});

test("a loopback link outside the page route is left alone", async () => {
  const {link} = await scanned("http://127.0.0.1:8771/groups", ["/groups"]);

  assert.equal(link.href, "http://127.0.0.1:8771/groups");
  assert.equal(link.target, "_blank");
});

test("a rewritten page link in a pywebview window opens through its Python, not in the window", async () => {
  const opened = [];
  const {event} = await scanned(`http://127.0.0.1:8771/p/${token}/`, [`/p/${token}/`],
    {pywebview: {api: {open_link: url => opened.push(url)}}});

  assert.deepEqual(opened, [`https://grove.example/p/${token}/`]);
  assert.equal(event.prevented, true);
});

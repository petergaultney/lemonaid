// The files a sent message shows (src/lemonaid/stand/sent_files.js), run by `node --test`.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const context = {};
context.window = context;
vm.runInNewContext(fs.readFileSync(path.join(__dirname, "../../src/lemonaid/stand/sent_files.js"), "utf8"), context);
const escape = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/"/g, "&quot;");
const thumb = "data:image/jpeg;base64,abc=";
const id = "20261201-122342-fbe8042c", other = "20261201-122343-0123abcd";
const sentFiles = context.groveSentFiles({escape, thumbs: {[id]: thumb}});

test("a kept image is a thumbnail that links to the whole file", () => {
  const html = sentFiles([{id: other, name: "a shot.png"}], new Set([other]));
  assert.match(html, new RegExp(`<a class="shot" href="attachments/${other}/a%20shot.png"`));
  assert.match(html, new RegExp(`<img src="attachments/${other}/a%20shot.png"`));
  assert.match(sentFiles([{id, name: "a shot.png"}], new Set([id])), /<img src="data:image\/jpeg/);
});

test("another kept file is a link with its name", () => {
  assert.match(sentFiles([{id, name: "notes.pdf"}], new Set([id])), /<a class="card" href="attachments\/.*<b>PDF<\/b>notes.pdf<\/a>/);
});

test("a file no longer kept is its name without a link", () => {
  const html = sentFiles([{id, name: "mine.png"}], new Set());
  assert.doesNotMatch(html, /<a |<img /);
  assert.match(html, /mine\.png/);
});

test("another file's thumbnail never stands in for one of the same name and size", () => {
  const same = {name: "mine.png", size: 3};
  assert.doesNotMatch(sentFiles([{...same, id: other}], new Set([other])), /data:/);
  assert.match(sentFiles([{...same, id: ""}], new Set()), /^<div class="sent-files"><span class="card">/);
});

test("a pending message's file shows the thumbnail it brings", () => {
  assert.match(sentFiles([{id: "", name: "x.png", thumb}], new Set()), /^<div class="sent-files"><img src="data:/);
});

test("a file a lemon sent links to its own url, and one gone is marked", () => {
  const html = sentFiles([{name: "a.png", size: 3, id: "", url: "lemon-files/c/t/0/a.png"}], new Set());
  assert.match(html, /<a class="shot" href="lemon-files\/c\/t\/0\/a.png".*<img src="lemon-files/);
  assert.match(sentFiles([{name: "a.png", size: -1, id: "", url: ""}], new Set()), /<span class="card">.*\(gone\)/);
});

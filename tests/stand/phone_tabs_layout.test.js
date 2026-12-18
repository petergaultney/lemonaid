// On a phone, the lemon page shows its brief or its chat, one tab at a time, whatever the brief pane
// holds: laid out by a real Chrome (src/lemonaid/stand/lemon.html with phone.css).
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const {spawnSync} = require("node:child_process");

const stand = path.join(__dirname, "../../src/lemonaid/stand");
const CHROMES = [
  process.env.CHROME_BIN,
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  "/usr/bin/google-chrome", "/usr/bin/google-chrome-stable", "/usr/bin/chromium", "/usr/bin/chromium-browser",
].filter(Boolean);
const chrome = CHROMES.find(each => fs.existsSync(each));
const skip = !chrome ? "no Chrome installed"
  : process.env.CODEX_SANDBOX ? "Chrome aborts inside a Codex sandbox" : false;

// Each case is the body's tab and the brief pane's classes.
const CASES = [["chat-tab", ""], ["chat-tab", "paged"], ["chat-tab", "paged reading"],
               ["brief-tab", "paged"], ["brief-tab", "paged reading"]];
const MEASURE = `<script>addEventListener("load", () => {
  const brief = document.querySelector("#brief"), chat = document.querySelector("#chat");
  const shown = ${JSON.stringify(CASES)}.map(([tab, classes]) => {
    document.body.className = tab;
    brief.className = classes;
    return [getComputedStyle(brief).display, getComputedStyle(chat).display];
  });
  document.title = "M" + JSON.stringify(shown);
});</script></body>`;

let shown;

function laidOut() {
  if (shown) return shown;
  const css = fs.readFileSync(path.join(stand, "phone.css"), "utf8");
  const html = fs.readFileSync(path.join(stand, "lemon.html"), "utf8")
    .replace("<style>", `<style>\n${css}</style>\n<style>`)
    .replace(/<script>[\s\S]*?<\/script>/g, "")
    .replace("</body>", MEASURE);
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "tabs-"));
  fs.writeFileSync(path.join(dir, "page.html"), html);
  const run = spawnSync(chrome, [
    "--headless=new", "--disable-gpu", "--no-sandbox", `--user-data-dir=${path.join(dir, "profile")}`,
    "--window-size=392,820", "--dump-dom", "--virtual-time-budget=2000", `file://${path.join(dir, "page.html")}`,
  ], {encoding: "utf8"});
  shown = JSON.parse(/<title>M(.*?)<\/title>/.exec(run.stdout)[1]);
  return shown;
}

test("the chat tab hides the brief pane, with or without a page or a note open in it", {skip}, () => {
  for (const [brief] of laidOut().slice(0, 3)) assert.equal(brief, "none");
});

test("the brief tab shows a page as a column and a note as ordinary scrolling text", {skip}, () => {
  const [[page, pageChat], [note, noteChat]] = laidOut().slice(3);
  assert.deepEqual([page, pageChat, noteChat], ["flex", "none", "none"]);
  assert.notEqual(note, "flex");
  assert.notEqual(note, "none");
});

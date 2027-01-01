// The chat beside the message box as it grows: a real Chrome runs the lemon page's own scrolling and
// fitting code (src/lemonaid/stand/lemon.html) over a log long enough to scroll.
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

const SIZES = {desktop: "1200,800", phone: "392,820"};

// How far the log is from its end, after each keystroke in a box of several lines.
const measure = script => `<script>
const $ = id => document.getElementById(id);
const landmarks = {draw: () => {}};
${script}
addEventListener("load", () => {
  const log = $("log"), box = $("text");
  log.innerHTML = Array.from({length: 200}, (_, i) => "<div class=entry>line " + i + "</div>").join("");
  const type = value => { box.value = value; fit(); };
  const below = () => Math.round(log.scrollHeight - log.scrollTop - log.clientHeight);
  type("one");
  toEnd();
  const height = log.clientHeight;
  type("one\\ntwo\\nthree\\nfour");
  const grown = {below: below(), taken: height - log.clientHeight};
  type("one\\ntwo\\nthree\\nfour!");
  const typed = below();
  type("");
  const emptied = below();
  log.scrollTop -= 20;  // a reader just above the end, before the page hears of the scroll
  following = false;
  const top = log.scrollTop;
  type("one\\ntwo\\nthree\\nfour");
  type("one\\ntwo\\nthree\\nfour!");
  document.title = "M" + JSON.stringify({grown, typed, emptied, moved: log.scrollTop - top});
});
</script></body>`;

function measured(name) {
  const html = fs.readFileSync(path.join(stand, "lemon.html"), "utf8");
  const script = [/^let following = true;\n(?:const (?:followEnd|toEnd) = .*\n)+/m, /^const fit = [\s\S]*?\n\};\n/m]
    .map(each => each.exec(html)[0]).join("");
  const css = name === "phone" ? fs.readFileSync(path.join(stand, "phone.css"), "utf8") : "";
  const page = html
    .replace("<style>", () => `<style>\n${css}</style>\n<style>`)
    .replace(/<script>[\s\S]*?<\/script>/g, "")
    .replace("</body>", () => measure(script));
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "compose-"));
  fs.writeFileSync(path.join(dir, "page.html"), page);
  const run = spawnSync(chrome, [
    "--headless=new", "--disable-gpu", "--no-sandbox", `--user-data-dir=${path.join(dir, "profile")}`,
    `--window-size=${SIZES[name]}`, "--dump-dom", "--virtual-time-budget=2000", `file://${path.join(dir, "page.html")}`,
  ], {encoding: "utf8"});
  return JSON.parse(/<title>M(.*?)<\/title>/.exec(run.stdout)[1]);
}

for (const name of Object.keys(SIZES))
  test(`on ${name}, the chat's end stays above a growing message box, and a reader's place stays put`, {skip}, () => {
    const m = measured(name);
    assert.ok(m.grown.taken > 40, `the box took only ${m.grown.taken}px from the log`);
    assert.deepEqual([m.grown.below, m.typed, m.emptied, m.moved], [0, 0, 0, 0]);
  });

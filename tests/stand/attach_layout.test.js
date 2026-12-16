// The message box's attach buttons laid out by a real Chrome (src/lemonaid/stand/lemon.html with
// phone.css), measured rather than read from the CSS.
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
// Under Codex's macOS sandbox Chrome cannot register with the window server and aborts, which
// shows the user a crash dialog for each launch.
const skip = !chrome ? "no Chrome installed"
  : process.env.CODEX_SANDBOX ? "Chrome aborts inside a Codex sandbox" : false;

const MEASURE = `<script>addEventListener("load", () => {
  const box = selector => { const b = document.querySelector(selector).getBoundingClientRect(); return {left: b.left, right: b.right, top: b.top, bottom: b.bottom, width: b.width, height: b.height}; };
  // Each icon's drawn shapes, stroke included, as how far they reach past the svg's viewBox on each side.
  const overshoot = selector => {
    const svg = document.querySelector(selector), v = svg.viewBox.baseVal, half = parseFloat(svg.getAttribute("stroke-width")) / 2;
    const shapes = [...svg.children].map(each => each.getBBox());
    const [l, t] = [Math.min(...shapes.map(b => b.x)) - half, Math.min(...shapes.map(b => b.y)) - half];
    const [r, b] = [Math.max(...shapes.map(b => b.x + b.width)) + half, Math.max(...shapes.map(b => b.y + b.height)) + half];
    return {left: v.x - l, top: v.y - t, right: r - (v.x + v.width), bottom: b - (v.y + v.height)};
  };
  document.title = "M" + JSON.stringify({photosOver: overshoot("#attachPhotos svg"), clipOver: overshoot("#attach svg"), compose: box(".compose"), photos: box("#attachPhotos"), clip: box("#attach"), photosIcon: box("#attachPhotos svg"), clipIcon: box("#attach svg"), text: box("#text")});
});</script></body>`;

let page;

function measured() {
  if (page) return page;
  const css = fs.readFileSync(path.join(stand, "phone.css"), "utf8");
  const html = fs.readFileSync(path.join(stand, "lemon.html"), "utf8")
    .replace("<style>", `<style>\n${css}</style>\n<style>`)
    .replace(/<script>[\s\S]*?<\/script>/g, "")
    .replace("</body>", MEASURE);
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "layout-"));
  fs.writeFileSync(path.join(dir, "page.html"), html);
  const run = spawnSync(chrome, [
    "--headless=new", "--disable-gpu", "--no-sandbox", `--user-data-dir=${path.join(dir, "profile")}`,
    "--window-size=392,820", "--dump-dom", "--virtual-time-budget=2000", `file://${path.join(dir, "page.html")}`,
  ], {encoding: "utf8"});
  page = JSON.parse(/<title>M(.*?)<\/title>/.exec(run.stdout)[1]);
  return page;
}

test("the attach buttons are small, touch each other almost, and sit close to the box's edge and text", {skip}, () => {
  const m = measured();
  assert.equal(m.photos.width, 28);
  assert.equal(m.clip.width, 28);
  assert.ok(m.clip.left - m.photos.right <= 2, `buttons ${m.clip.left - m.photos.right}px apart`);
  const inset = m.photos.left - m.compose.left;
  assert.ok(inset >= 8 && inset <= 12, `first button ${inset}px from the box's edge`);
  assert.ok(m.text.left - m.clip.right <= 9, `text ${m.text.left - m.clip.right}px from the paperclip`);
  assert.ok(m.photosIcon.width >= 24, "the icon fills its button");
});

test("both icons are the same size and sit level with each other and with a one-line message box", {skip}, () => {
  const m = measured(), middle = b => (b.top + b.bottom) / 2;
  assert.equal(m.photosIcon.width, m.clipIcon.width);
  assert.equal(m.photosIcon.height, m.clipIcon.height);
  assert.ok(Math.abs(middle(m.photosIcon) - middle(m.clipIcon)) < 0.5, "the icons are not level");
  assert.ok(Math.abs(middle(m.photosIcon) - middle(m.text)) <= 1, `icons ${middle(m.photosIcon) - middle(m.text)}px off the box's middle`);
});

test("neither icon's drawing is cut off by its svg", {skip}, () => {
  const m = measured();
  for (const [name, over] of [["picture", m.photosOver], ["paperclip", m.clipOver]])
    for (const side of ["left", "top", "right", "bottom"])
      assert.ok(over[side] <= 0.01, `the ${name} icon reaches ${over[side]}px past its ${side} edge`);
});

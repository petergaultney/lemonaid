// The page's two attach buttons and their file inputs (src/lemonaid/stand/lemon.html).
// Chrome on Android opens its photo picker, with recent photos, only for an input that accepts
// nothing but images and video, so photos and other files are separate inputs.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const page = fs.readFileSync(path.join(__dirname, "../../src/lemonaid/stand/lemon.html"), "utf8");

test("the photos input takes only images and video, and the files input takes anything", () => {
  assert.match(page, /<input type="file" id="pickPhotos" accept="image\/\*,video\/\*" multiple hidden>/);
  assert.match(page, /<input type="file" id="pick" multiple hidden>/);
});

test("each attach button opens its own input and attaches what it picks", () => {
  assert.match(page, /\[\[\$\("attachPhotos"\), \$\("pickPhotos"\)\], \[\$\("attach"\), \$\("pick"\)\]\]/);
  assert.match(page, /button\.addEventListener\("click", \(\) => input\.click\(\)\)/);
  assert.match(page, /attached\.add\(input\.files\); input\.value = ""/);
});

test("both buttons hide together when the lemon takes no files", () => {
  assert.match(page, /\$\("attach"\)\.hidden = \$\("attachPhotos"\)\.hidden = v\.attach === false/);
});

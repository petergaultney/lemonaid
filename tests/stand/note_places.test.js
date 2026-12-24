// Where a place in a rendered note is in its Markdown (src/lemonaid/stand/note_places.js), run by
// `node --test` with a small stand-in for the renderer.
const test = require("node:test");
const assert = require("node:assert/strict");
const {places} = require("../../src/lemonaid/stand/note_places.js");

// Fenced code, list markers, code spans, bold, links, backslash escapes and `&lt;`, as pieces of text.
const shownOf = markdown => {
  const pieces = [], inline = (text, holder) => {
    const token = /(`+)(.+?)\1|\*\*(.+?)\*\*|\[([^\]]*)\]\(([^)\s]*)\)|\\([*_`])|&lt;/gs;
    let last = 0;
    for (const m of text.matchAll(token)) {
      pieces.push({text: text.slice(last, m.index), holder});
      if (m[2]) pieces.push({text: m[2], holder: {}});
      else if (m[3]) inline(m[3], {});
      else if (m[4] !== undefined) inline(m[4], {});
      else pieces.push({text: m[6] ?? "<", holder});
      last = m.index + m[0].length;
    }
    pieces.push({text: text.slice(last), holder});
  };
  let fence = null;
  for (const line of markdown.split("\n")) {
    if (fence && line === "```") fence = null;
    else if (fence) pieces.push({text: `${line}\n`, holder: fence});
    else if (/^```\w*$/.test(line)) fence = {};
    else inline(`${line.replace(/^(?:- |#+ )/, "")}\n`, {});
  }
  return pieces.filter(each => each.text);
};

const NOTE = `# Plan to write

- Two writers **write** here
- see [the write guide](https://example.org/write/write) and \\*this\\* &lt;b

\`\`\`python
shared = runner.shared()
write = use(shared)
results = [write(file) for file in files]
\`\`\`

Then run \`write it\` once more, and write.
`;
const TEXT = shownOf(NOTE).map(each => each.text).join("");
const at = (before, passage) => {
  const start = TEXT.indexOf(before + passage) + before.length;
  assert.ok(start >= before.length);
  return [start, start + passage.length];
};
const source = (before, passage) => {
  const [from, to] = places(shownOf)(NOTE).source(...at(before, passage));
  return `${NOTE.slice(from - 8, from)}<${NOTE.slice(from, to)}>${NOTE.slice(to, to + 5)}`;
};

test("a word is found at the copy selected, in prose, code and links", () => {
  assert.equal(source("shared()\n", "write"), "hared()\n<write> = us");
  assert.equal(source("[", "write"), "ults = [<write>(file");
  assert.equal(source("writers ", "write"), "iters **<write>** he");
  assert.equal(source("see the ", "write"), "see [the <write> guid".slice(1));
  assert.equal(source("more, and ", "write"), "re, and <write>.\n");
});

test("every stretch of the text shown comes back as itself", () => {
  const found = places(shownOf)(NOTE);
  for (let from = 0; from < TEXT.length; from += 3) {
    for (const size of [1, 4, 17, 60]) {
      const selected = TEXT.slice(from, from + size);
      if (!selected.trim()) continue;

      const span = found.source(from, Math.min(from + size, TEXT.length));
      assert.ok(span, `not found: ${JSON.stringify(selected)}`);
      assert.equal(TEXT.slice(...found.shown(...span)), selected.trim());
    }
  }
});

test("a selection that ends in markup takes in its closing mark", () => {
  assert.equal(source("Then ", "run write it"), "`\n\nThen <run `write it`> once");
});

test("a span around a whole code block shows as its code, wherever it is", () => {
  const from = NOTE.indexOf("```python"), to = NOTE.indexOf("```\n\nThen") + 4;

  const [start, end] = places(shownOf)(NOTE).shown(from, to);

  assert.equal(TEXT.slice(start, end), TEXT.slice(TEXT.indexOf("shared ="), TEXT.indexOf("\nThen")));
});

test("a span in a link's address shows nowhere", () => {
  const from = NOTE.indexOf("example.org");

  assert.equal(places(shownOf)(NOTE).shown(from, from + 7), null);
});

// A lemon's page's sent messages (src/lemonaid/stand/sent.js), run by `node --test`.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const script = fs.readFileSync(path.join(__dirname, "../../src/lemonaid/stand/sent.js"), "utf8");
const context = {Date};
context.window = context;
vm.runInNewContext(script, context);
const {matching, unrecorded, checked, echoes, inTime, withoutAttached} = context.groveSent;

const order = (items, sent) => Array.from(inTime(items, sent), ([, html]) => html);  // in this realm, for deepEqual
const you = text => ({role: "user", text, at: "2026-11-27T18:44:08Z"});
const logs = Array.from({length: 200}, (_, i) => `2026-11-27 10:47 - line ${i} of a long paste`).join("\n");

test("a message recorded whole, or inside a wrapper, counts", () => {
  assert.equal(matching("hello", [you("hello")]), 1);
  assert.equal(matching("  hello\n", [you("[from the web] hello")]), 1);
  assert.equal(matching("hello", [{role: "lemon", text: "hello"}]), 0);
});

test("a long message the conversation recorded cut short counts", () => {
  const cut = `${logs.slice(0, 4000)}\n...(truncated)...`;
  assert.equal(matching(logs, [you(cut)]), 1);
  assert.equal(matching(`${logs} and more`, [you(cut)]), 1);
});

test("a cut-short record of a different message doesn't count", () => {
  const cut = `${logs.slice(0, 4000)}\n...(truncated)...`;
  assert.equal(matching(`other ${logs}`, [you(cut)]), 0);
  assert.equal(matching("2026", [you(cut)]), 0);
});

test("a record cut short to whitespace, or a short message ending in the marker, is no cut", () => {
  assert.equal(matching("unrecorded", [you(`${" ".repeat(8000)}\n...(truncated)...`)]), 0);
  assert.equal(matching("hello world", [you("hello\n...(truncated)...")]), 0);
  assert.equal(matching("hello\n...(truncated)...", [you("hello\n...(truncated)...")]), 1);
});

const texts = list => Array.from(list, p => p.text);  // in this realm, for deepEqual
const cut = `${logs.slice(0, 4000)}\n...(truncated)...`;

test("one record clears only the oldest of two sends it could be", () => {
  const first = {text: `${logs} first`, seen: 0}, second = {text: `${logs} second`, seen: 0};
  const left = unrecorded([first, second], [you(cut)]);
  assert.deepEqual(texts(left), [second.text]);
  assert.deepEqual(texts(unrecorded(left, [you(cut)])), [second.text]);
  assert.deepEqual(texts(unrecorded(left, [you(cut), you(cut)])), []);
});

test("a send waits for a record after those that held its text when it was sent", () => {
  const p = {text: "again", seen: 1};
  assert.deepEqual(texts(unrecorded([p], [you("again")])), ["again"]);
  assert.deepEqual(texts(unrecorded([p], [you("again"), you("again")])), []);
});

test("a sent message goes before the first entry later than it", () => {
  const items = [["2026-11-27T18:40:00Z", "a"], ["2026-11-27T18:56:40Z", "b"], ["2026-11-27T18:57:00Z", "c"]];
  const sent = [["2026-11-27T18:44:08Z", "sent"]];
  assert.deepEqual(order(items, sent), ["a", "sent", "b", "c"]);
});

test("sent messages after every entry, or before all of them, keep their own order", () => {
  const items = [["2026-11-27T18:40:00Z", "a"]];
  const sent = [["2026-11-27T18:50:00Z", "late2"], ["2026-11-27T18:45:00Z", "late1"], ["2026-11-27T18:00:00Z", "early"]];
  assert.deepEqual(order(items, sent), ["early", "a", "late1", "late2"]);
});

test("an entry without a time stays in its place", () => {
  const items = [["2026-11-27T18:40:00Z", "a"], ["", "untimed"], ["2026-11-27T18:50:00Z", "b"]];
  const sent = [["2026-11-27T18:45:00Z", "sent"]];
  assert.deepEqual(order(items, sent), ["a", "untimed", "sent", "b"]);
});

const pasted = "first paragraph.\n\nsecond paragraph.";
const kept = "/Users/sam/.local/state/lemonaid/attachments/20260105-093000-1a2b3c4d/Screenshot at 10.39.56_PM.png";

test("a message sent with a file counts when a terminal recorded it with its line breaks gone and the file's path after it", () => {
  assert.equal(matching(pasted, [you(`first paragraph. second paragraph.Attached file:- ${kept}`)]), 1);
  assert.equal(matching(pasted, [you(`${pasted}\n\nAttached file:\n- ${kept}`)]), 1);
});

test("the paths a message's files were given as come off its text, each as its name and attachment id", () => {
  const two = withoutAttached(`hi.Attached files:- ${kept}- /tmp/attachments/20260105-093001-5e6f7a8b/notes.txt`);

  assert.equal(two.text, "hi.");
  assert.deepEqual(JSON.parse(JSON.stringify(two.files)), [
    {name: "Screenshot at 10.39.56_PM.png", id: "20260105-093000-1a2b3c4d"},
    {name: "notes.txt", id: "20260105-093001-5e6f7a8b"},
  ]);
});

test("an OpenClaw lemon's files come off its text by their places in the folder it was given", () => {
  const list = "Attached files, in /home/sam/.local/state/lemonaid/attachments/. Open the ones you need. They are deleted after 7 days, and you may delete these sooner:\n- 20260105-093000-1a2b3c4d/a b.jpg\n- 20260105-093001-5e6f7a8b/c.jpg";
  const files = [{name: "a b.jpg", id: "20260105-093000-1a2b3c4d"}, {name: "c.jpg", id: "20260105-093001-5e6f7a8b"}];

  assert.deepEqual(JSON.parse(JSON.stringify(withoutAttached(`look\n\n${list}`))), {text: "look", files});
  assert.deepEqual(JSON.parse(JSON.stringify(withoutAttached(list))), {text: "", files});
  assert.equal(matching("look", [you(`look\n\n${list}`)], true), 1);
  assert.equal(matching("", [you(list)], true, files), 1);
  assert.equal(withoutAttached(`${list}\nwhat is this list?`).files.length, 0);
});

const typed = "Please inspect this report:\nAttached files:\n- /tmp/config.toml\nExplain why this path is missing.";

test("a list of paths someone typed stays their text, and their record still counts", () => {
  assert.deepEqual(JSON.parse(JSON.stringify(withoutAttached(typed))), {text: typed, files: []});
  assert.equal(withoutAttached("Attached files: none of them").files.length, 0);
  assert.equal(unrecorded([{text: typed, seen: 0}], [you(typed)]).length, 0);
});

test("only the list after a typed one comes off", () => {
  const sent = withoutAttached(`${typed}\n\nAttached file:\n- ${kept}`);

  assert.equal(sent.text, typed);
  assert.equal(sent.files.map(f => f.name).join(), "Screenshot at 10.39.56_PM.png");
  assert.equal(matching(typed, [you(`${typed}\n\nAttached file:\n- ${kept}`)]), 1);
});

const unsure = {key: "k", text: "go on", seen: 0, exactly: 0, unsure: true, check: 100};
const after = (before, entries, box, asked) => {
  const {pending, box: text} = checked(before, unrecorded(before, entries), box, asked);
  return {pending: JSON.parse(JSON.stringify(pending)), box: text};  // in this realm, for deepEqual
};

test("an unsure send the conversation recorded never comes back to the box", () => {
  assert.deepEqual(after([unsure], [you("go on")], "", 200), {pending: [], box: ""});
});

test("an unsure send waits for a read asked after it gave up, then comes back once if unrecorded", () => {
  assert.deepEqual(after([unsure], [], "", 50), {pending: [{...unsure}], box: ""});
  const back = after([unsure], [], "more", 200);
  assert.deepEqual(back, {pending: [{...unsure, restored: {at: 200, box: "go on\nmore", rest: "more"}}], box: "go on\nmore"});
  assert.deepEqual(after(back.pending, [], back.box, 300), back);
});

test("a send that came back leaves the box once recorded, only if the box is as it left it", () => {
  const back = after([unsure], [], "more", 200);
  assert.deepEqual(after(back.pending, [you("go on")], back.box, 300), {pending: [], box: "more"});
  assert.deepEqual(after(back.pending, [you("go on")], "go on vacation\nmore", 300).box, "go on vacation\nmore");
});

test("two sends that came back together each leave the box when recorded, in either order", () => {
  const other = {...unsure, key: "o", text: "and more"};
  const back = after([unsure, other], [], "", 200);
  assert.equal(back.box, "go on\nand more");
  const first = after(back.pending, [you("go on")], back.box, 300);
  assert.equal(first.box, "and more");
  assert.equal(after(first.pending, [you("go on"), you("and more")], first.box, 400).box, "");
  const inner = after(back.pending, [you("and more")], back.box, 300);
  assert.equal(inner.box, "go on");
  assert.equal(after(inner.pending, [you("and more"), you("go on")], inner.box, 400).box, "");
});

test("an unsure send counts only a record that is exactly it, or it with a mail header", () => {
  const ok = {...unsure, text: "ok"};
  assert.equal(after([ok], [you("ok, look at this")], "", 200).box, "ok");
  assert.equal(after([ok], [you("From: Ada (web grove)\nSent: 2026-12-13T23:00:00Z\n\nok\n")], "", 200).box, "");
  assert.equal(after([ok], [you("From: ok (web grove)\nSent: 2026-12-13T23:00:00Z\n\nlook\n")], "", 200).box, "ok");
  assert.equal(after([{...unsure, text: "a\nb"}], [you("a b")], "", 200).box, "");
});

test("a send still waiting on the server counts only an exact record, so a failure can still bring it back", () => {
  const sending = {key: "k", text: "ok", seen: 0, exactly: 0, sending: true};
  assert.equal(texts(unrecorded([sending], [you("ok, look at this")])).length, 1);
  assert.equal(texts(unrecorded([sending], [you("ok")])).length, 0);
  assert.equal(texts(unrecorded([{...sending, sending: false}], [you("ok, look at this")])).length, 0);
});

test("a send without a check, or one the server answered, never comes to the box", () => {
  const sent = {key: "s", text: "hi", seen: 0};
  assert.deepEqual(after([sent, {...unsure, check: undefined}], [], "", 200).box, "");
});

test("a message counts only as whole words of a record, around any wrapper", () => {
  assert.equal(matching("ok", [you("look at this")]), 0);
  assert.equal(matching("ok", [you("ok, look at this")]), 1);
  assert.equal(matching("ok", [you("ok, look at this")], true), 0);
  assert.equal(matching("a\nb", [you("ab")]), 1);
  assert.equal(matching("(see #12)", [you("x(see #12)y")]), 1);
});

test("the whole message last sent arriving at once in an empty box as unfinished keyboard words is its echo", () => {
  const last = {text: "go on\n", at: 1000};
  assert.equal(echoes("", "go on", "insertCompositionText", last, 2000), true);
  assert.equal(echoes("", "go on", "load", last, 2000), true);
  assert.equal(echoes("go o", "go on", "insertText", last, 2000), false);  // typed again
  assert.equal(echoes("", "go on", "insertFromPaste", last, 2000), false);
  assert.equal(echoes("", "go on and on", "insertCompositionText", last, 2000), false);
  assert.equal(echoes("", "go on", "insertCompositionText", last, 1000 + 11 * 60 * 1000), false);
  assert.equal(echoes("", "go on", "insertCompositionText", null, 2000), false);
  assert.equal(echoes("", "2", "insertText", {text: "2", at: 1000}, 2000), false);  // a one-key reply again
});

test("a read that puts a send back says so, so its text is a draft again", () => {
  assert.equal(checked([unsure], [unsure], "", 200).back, true);
  assert.equal(checked([unsure], [unsure], "", 50).back, false);
});

test("a send of files alone is recorded by the record naming the same files", () => {
  const shot = {name: "shot.png"}, files = [shot];
  const mine = (text, names) => ({...you(text), files: names.map(name => [name, 10, "id"])});
  const sent = {key: "k", text: "", files, seen: 5, exactly: 5};
  assert.equal(matching("", [you("hi"), mine("", ["shot.png"])], false, files), 1);
  assert.equal(matching("", [you("hi"), mine("", ["other.png"])], false, files), 0);
  assert.deepEqual(unrecorded([sent], [you("hi")]).length, 1);
  const seen = [you("a"), you("b"), mine("", ["shot.png"])];
  assert.equal(unrecorded([{...sent, seen: 0, exactly: 0}], seen).length, 0);
  const paths = you("Attached files:\n- /x/20261227-170900-abcdef12/shot.png");
  assert.equal(unrecorded([{...sent, seen: 0, exactly: 0, sending: true}], [paths]).length, 0);
});

test("files-only sends of a reused name are told apart by upload id, and a caption isn't exact", () => {
  const mine = (text, id) => ({...you(text), files: [["image.png", 10, id]]});
  const files = [{name: "image.png", id: "new"}];
  assert.equal(matching("", [mine("", "old")], false, files), 0);
  assert.equal(matching("", [mine("", "new")], false, files), 1);
  assert.equal(matching("", [mine("", "")], false, files), 1);
  assert.equal(matching("", [mine("look", "new")], true, files), 0);
  assert.equal(matching("", [mine("look", "new")], false, files), 1);
});

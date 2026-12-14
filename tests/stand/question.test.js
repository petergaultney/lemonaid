// The question a lemon waits on, on its page (src/lemonaid/stand/question.js), run by `node --test`.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const script = fs.readFileSync(path.join(__dirname, "../../src/lemonaid/stand/question.js"), "utf8");

const element = tag => {
  const heard = {};
  return {
    tag, hidden: false, children: [], value: "", checked: false, disabled: false,
    append(...more) { this.children.push(...more); },
    replaceChildren(...children) { this.children = children; },
    addEventListener: (kind, run) => { heard[kind] = run; },
    fire: kind => heard[kind](),
    querySelectorAll(tags) { return tags.split(", ").flatMap(tag => all(this, tag)); },
  };
};
const all = (root, tag) => [root, ...root.children.flatMap(child => all(child, tag))].filter(e => e.tag === tag);
const text = root => [root.textContent || "", ...root.children.map(text)].join(" ");

const page = (reply = async () => "") => {
  const context = {document: {createElement: element}, String};
  context.window = context;
  vm.runInNewContext(script, context);
  const box = element("div"), sent = [];
  const show = context.groveQuestion(box, async (id, answers) => { sent.push({id, answers: JSON.parse(JSON.stringify(answers))}); return reply(); });
  return {box, sent, show};
};

const asked = {
  id: "toolu_1", answerable: true, why: "",
  questions: [
    {text: "<b>Which</b> color?", header: "Color", multi: false, options: [{label: "Red", description: "warm"}, {label: "Blue", description: ""}]},
    {text: "Which pets?", header: "", multi: true, options: [{label: "Cat", description: ""}, {label: "Dog", description: ""}]},
  ],
};

test("the question is drawn as text, never as HTML", () => {
  const {box, show} = page();
  show(asked);

  assert.equal(box.hidden, false);
  assert.ok(text(box).includes("<b>Which</b> color?"));
  assert.ok(!JSON.stringify(box).includes("innerHTML"));
});

test("picks and typed text go back as each question's answer", async () => {
  const {box, sent, show} = page();
  show(asked);
  const inputs = all(box, "input");
  inputs[1].checked = true;  // Blue
  const typed = inputs.filter(i => i.type === "text")[1];
  inputs[4].checked = true;  // Cat, after the first question's other choice and its text
  typed.value = "kiwi";
  typed.fire("input");
  await all(box, "button")[0].fire("click");

  assert.deepEqual(sent, [{id: "toolu_1", answers: [{picked: [1], other: ""}, {picked: [0], other: "kiwi"}]}]);
});

test("a refresh keeps the picks, and a lemon no longer asking hides it", () => {
  const {box, show} = page();
  show(asked);
  all(box, "input")[0].checked = true;
  show({...asked});

  assert.equal(all(box, "input")[0].checked, true);
  show(null);
  assert.equal(box.hidden, true);
});

test("where its terminal can't be answered, it says why and offers no answer", () => {
  const {box, show} = page();
  show({...asked, answerable: false, why: "answer it there"});

  assert.ok(text(box).includes("answer it there"));
  assert.equal(all(box, "button")[0].hidden, true);
  assert.ok(all(box, "input").every(i => i.disabled));
});

test("a warning stays up when a refresh says the lemon stopped asking during the answer", async () => {
  let done;
  const {box, show} = page(() => new Promise(resolve => { done = resolve; }));
  show(asked);
  all(box, "input")[0].checked = true;
  all(box, "input")[2].checked = true;
  const answering = all(box, "button")[0].fire("click");
  show(null);
  assert.equal(box.hidden, false);
  done("Claude hasn't recorded taking them");
  await answering;

  assert.equal(box.hidden, false);
  assert.match(text(box), /hasn't recorded taking them/);
  assert.ok(all(box, "input").every(each => each.disabled));
  show(null);
  assert.equal(box.hidden, false);
  show({...asked, id: "toolu_2"});
  assert.doesNotMatch(text(box), /hasn't recorded/);
});

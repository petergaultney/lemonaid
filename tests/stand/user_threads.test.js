// The threads started from a lemon's brief (src/lemonaid/stand/user_threads.js), run by `node --test`.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const script = fs.readFileSync(path.join(__dirname, "../../src/lemonaid/stand/user_threads.js"), "utf8");

let focused = null;
const element = (found = {}) => {
  const heard = {}, classes = new Set();
  return {
    hidden: false, value: "", textContent: "", dataset: {},
    classList: {add: c => classes.add(c), remove: c => classes.delete(c), toggle: (c, on) => (on ? classes.add(c) : classes.delete(c)), contains: c => classes.has(c)},
    querySelector: each => found[each],
    querySelectorAll: () => [],
    addEventListener: (kind, run) => { heard[kind] = run; },
    focus() { focused = this; },
    append(...added) { for (const each of added) each.parent = this; },
    scrollIntoView() {},
    setSelectionRange(...ends) { [this.selectionStart, this.selectionEnd] = ends; },
    fire: (kind, event = {}) => heard[kind]({preventDefault() {}, ...event}),
  };
};

const page = (reply = async () => "") => {
  const box = element(), send = element(), cancel = element(), said = element();
  const form = element({textarea: box, "button.go": send, "button.quiet": cancel});
  const ask = element(), go = element(), within = element(), sent = [];
  const bar = element({"button.ask": ask, "button.threads": go, form, ".said": said});
  let changes = 0, now = 0;
  const context = {Date: {now: () => now}, setTimeout: () => 0, clearTimeout() {}, document: {get activeElement() { return focused; }}};
  context.window = context;
  vm.runInNewContext(script, context);
  const threads = context.groveBriefThreads({
    bar, within, changed: () => { changes += 1; },
    call: async (name, args) => { sent.push([name, ...args]); return reply(); },
  });
  return {ask, bar, box, form, go, said, sent, show: threads.show, threads, within, changes: () => changes, wait: ms => { now += ms; }};
};
const settled = () => new Promise(resolve => setImmediate(resolve));

test("Enter asks what is typed, and the box closes empty once it went", async () => {
  const p = page();
  p.ask.fire("click");
  p.box.value = "Why?";
  p.box.fire("keydown", {key: "Enter"});
  await settled();

  assert.deepEqual(p.sent, [["start_thread", "Why?"]]);
  assert.deepEqual([p.box.value, p.form.hidden, p.changes()], ["", true, 1]);
});

test("a refused question stays in the box, with why", async () => {
  const p = page(async () => "this lemon has no brief");
  p.box.value = "Why?";
  p.form.fire("submit");
  await settled();

  assert.deepEqual([p.box.value, p.said.textContent, p.changes()], ["Why?", "this lemon has no brief", 0]);
});

test("what you type while a question is sent stays in the box", async () => {
  let answer;
  const p = page(() => new Promise(resolve => { answer = resolve; }));
  p.ask.fire("click");
  p.box.value = "Why?";
  p.form.fire("submit");
  p.box.value = "Why? And when?";
  answer("");
  await settled();

  assert.deepEqual([p.box.value, p.form.hidden, p.changes()], ["Why? And when?", false, 1]);
});

const clicked = (entry, on) => ({preventDefault() {}, target: {closest: each => ({".thread-entry": entry, [on.is]: on.element})[each] || null}});

test("deleting takes a second tap, and a double tap is one", async () => {
  const p = page(), entry = {...element(), dataset: {number: "3", question: "Why?"}};
  const button = clicked(entry, {is: ".thread-delete", element: element()});
  p.within.fire("click", button);
  p.wait(100);
  p.within.fire("click", button);
  assert.deepEqual(p.sent, []);

  p.wait(500);
  p.within.fire("click", button);
  await settled();
  assert.deepEqual(p.sent, [["delete_thread", 3, "Why?"]]);
});

test("a tap on an open answer's question collapses it", async () => {
  const p = page(), entry = {...element(), open: true, dataset: {number: "1", question: "Why?"}};
  p.within.fire("click", clicked(entry, {is: "summary", element: element()}));
  await settled();

  assert.deepEqual(p.sent, [["fold_thread", 1, "Why?", true]]);
});

test("a thread still waiting for an answer is kept collapsed too", async () => {
  const p = page(), entry = {...element(), open: true, dataset: {number: "2", question: "Which?"}};
  entry.classList = {...entry.classList, contains: name => name === "waiting"};
  p.within.fire("click", clicked(entry, {is: "summary", element: element()}));
  await settled();

  assert.deepEqual(p.sent, [["fold_thread", 2, "Which?", true]]);
});

test("the bar counts the questions still waiting, and hides without a brief", () => {
  const p = page();
  p.show({sections: [{askable: true, asked: [{waiting: false}, {waiting: true}]}]});
  assert.deepEqual([p.bar.hidden, p.go.textContent], [false, "Threads 2 \u00b7 1 waiting"]);

  p.show({sections: [{askable: false}]});
  assert.deepEqual([p.bar.hidden, p.go.hidden], [true, true]);
});

test("a key asks again before deleting a question you went away from", async () => {
  const p = page();
  const entries = ["1", "2"].map(number => {
    const button = element(), summary = {scrollIntoView() {}};
    const entry = {...element({summary, ".thread-delete": button}), dataset: {number, question: "Why?"}, scrollIntoView() {}};
    button.click = () => p.within.fire("click", clicked(entry, {is: ".thread-delete", element: button}));
    return {entry, button};
  });
  p.within.querySelectorAll = each => (each === ".thread-entry" ? entries.map(e => e.entry)
    : entries.map(e => e.button).filter(b => b.classList.contains("armed")));
  p.threads.next();
  p.threads.remove();
  p.wait(500);
  p.threads.next();
  p.threads.next();
  p.threads.remove();
  assert.deepEqual(p.sent, []);

  p.wait(6000);
  p.threads.remove();  // asked too long ago
  assert.deepEqual(p.sent, []);

  p.threads.remove();
  p.wait(500);
  p.threads.remove();
  await settled();
  assert.deepEqual(p.sent, [["delete_thread", 1, "Why?"]]);
});

test("Reply puts what is typed in that thread, and the next question starts its own", async () => {
  const p = page(), entry = {...element(), dataset: {number: "2", question: "Which?"}};
  p.within.fire("click", clicked(entry, {is: ".thread-reply", element: element()}));
  assert.equal(p.form.querySelector("button.go").textContent, "Reply in T2");
  p.box.value = "The second";
  p.form.fire("submit");
  await settled();

  p.ask.fire("click");
  p.box.value = "Why?";
  p.form.fire("submit");
  await settled();

  assert.deepEqual(p.sent, [["reply_thread", 2, "Which?", "The second"], ["start_thread", "Why?"]]);
});

test("what you typed for one thread never goes to another, and waits for you there", async () => {
  const p = page();
  const reply = number => p.within.fire("click", clicked({...element(), dataset: {number, question: `Q${number}`}}, {is: ".thread-reply", element: element()}));
  reply("1");
  p.box.value = "Yes to Q1";
  p.box.fire("keydown", {key: "Escape"});
  reply("2");
  assert.equal(p.box.value, "");
  p.form.fire("submit");
  p.box.value = "No to Q2";
  p.form.fire("submit");
  await settled();
  reply("1");

  assert.equal(p.box.value, "Yes to Q1");
  assert.deepEqual(p.sent, [["reply_thread", 2, "Q2", "No to Q2"]]);
});

test("a reply still being sent leaves the next thread's draft alone", async () => {
  let answer;
  const p = page(() => new Promise(resolve => { answer = resolve; }));
  const reply = number => p.within.fire("click", clicked({...element(), dataset: {number, question: "Q"}}, {is: ".thread-reply", element: element()}));
  reply("1");
  p.box.value = "One";
  p.form.fire("submit");
  reply("2");
  p.box.value = "Two";
  answer("");
  await settled();

  assert.deepEqual([p.box.value, p.form.hidden], ["Two", false]);
  reply("1");
  assert.equal(p.box.value, "");
});

test("the reply box opens in its thread, which is marked, and stays there with your cursor when the brief is redrawn", () => {
  const p = page();
  const drawn = () => { const entry = {...element(), open: false, dataset: {number: "2", question: "Which?"}}; p.within.querySelectorAll = each => (each === ".thread-entry" ? [entry] : []); return entry; };
  const first = drawn();
  p.within.fire("click", clicked(first, {is: ".thread-reply", element: element()}));
  assert.deepEqual([p.form.parent === first, first.open, first.classList.contains("current"), p.ask.hidden], [true, true, true, false]);

  p.box.setSelectionRange(3, 5);
  p.threads.hold();
  focused = null;
  const second = drawn();
  p.show({sections: [{askable: true, asked: [{}]}]});
  assert.deepEqual([p.form.parent === second, second.open, focused === p.box, p.box.selectionStart], [true, true, true, 3]);

  p.box.fire("keydown", {key: "Escape"});
  assert.equal(p.form.parent, p.bar);
});

test("collapsing the thread you are replying in closes the box and keeps what you typed", async () => {
  const p = page(), entry = {...element(), open: false, dataset: {number: "2", question: "Which?"}};
  p.within.querySelectorAll = each => (each === ".thread-entry" ? [entry] : []);
  const reply = () => p.within.fire("click", clicked(entry, {is: ".thread-reply", element: element()}));
  reply();
  p.box.value = "The sec";
  p.within.fire("click", clicked(entry, {is: "summary", element: element()}));
  entry.open = false;
  p.show({sections: [{askable: true, asked: [{}]}]});
  await settled();
  assert.deepEqual([entry.open, p.form.hidden, p.sent], [false, true, [["fold_thread", 2, "Which?", true]]]);

  reply();
  assert.deepEqual([p.box.value, entry.open], ["The sec", true]);
});

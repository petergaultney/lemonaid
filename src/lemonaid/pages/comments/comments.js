// Comments on a lemon's page (docs/pages.md#comments). The stand adds this script to each HTML file
// it serves, with who is reading in the script element's data. It draws in a shadow root of its
// own, and marks text with the browser's highlights, so the page's elements stay as they were.
import {passPrefix} from "./pass_prefix.js";
import {t as annotate} from "./penciled.js";

const POLL_MS = 4000;
const MARKS = `
::highlight(lemonaid-comment-open) { background-color:#fce59e; color:#382800; }
::highlight(lemonaid-comment-active) { background-color:#fac964; color:#241606; }
`;
const STYLE = `
:host { all:initial; position:static; --lift:0px; color-scheme:light dark; --bg:light-dark(#fff,#1d2226); --fg:light-dark(#1c2225,#e6eaec); --dim:light-dark(#5c686e,#9aa7ad); --line:light-dark(#d5dcdf,#3a4348); --go:light-dark(#14504f,#8fd0cc); --on:light-dark(#fff,#0c2423); }
@media print { :host { display:none; } }
[hidden] { display:none !important; }
* { box-sizing:border-box; }
button, textarea, input, #panel { font:15px/1.45 system-ui,sans-serif; color:var(--fg); }
button { min-height:36px; padding:0 14px; border:0; border-radius:18px; background:var(--go); color:var(--on); font-weight:600; cursor:pointer; }
button:disabled { opacity:.5; }
button.plain { background:none; color:var(--go); padding:0 8px; }
:focus-visible { outline:2px solid var(--go); outline-offset:2px; }
#open, #add { position:fixed; z-index:2147483646; box-shadow:0 2px 10px #0004; }
#open { right:14px; bottom:calc(14px + var(--lift) + env(safe-area-inset-bottom)); background:var(--bg); color:var(--go); border:1px solid var(--line); }
#add { width:36px; height:36px; padding:0; display:grid; place-items:center; background:#fac964; color:#241606; border-radius:50%; }
#add svg { width:20px; height:20px; }
#panel { scroll-padding-top:64px; position:fixed; z-index:2147483647; inset:0 0 var(--lift) auto; width:min(360px,100vw); overflow-y:auto; overscroll-behavior:contain; padding:12px 14px; background:var(--bg); border-left:1px solid var(--line); box-shadow:-4px 0 18px #0002; }
header { display:flex; align-items:center; justify-content:space-between; position:sticky; top:-12px; z-index:1; margin:-12px -14px 0; padding:12px 14px 4px; background:var(--bg); }
#grip { display:none; }
#close { font-size:22px; line-height:1; min-width:40px; min-height:40px; }
h2 { margin:0; font-size:17px; }
blockquote { margin:0 0 8px; padding:2px 0 2px 10px; border-left:3px solid #dda63a; font-size:14px; max-height:6em; overflow:hidden; overflow-wrap:anywhere; cursor:pointer; }
blockquote.whole { color:var(--dim); cursor:default; }
article, #draft:not(:empty) { margin:12px 0; padding:12px; border:1px solid var(--line); border-radius:10px; }
article.active { border-color:#dda63a; }
.said { margin:8px 0; }
.said.lemon { padding-left:10px; border-left:2px solid var(--go); }
.said p { margin:2px 0 0; white-space:pre-wrap; overflow-wrap:anywhere; }
time, .note, summary { color:var(--dim); font-size:13px; }
.note { margin:0 0 6px; }
.note:empty { display:none; }
textarea, input { display:block; width:100%; margin:6px 0; padding:8px; border:1px solid var(--line); border-radius:8px; background:var(--bg); font-size:16px; }
textarea { resize:vertical; }
.row { display:flex; gap:6px; align-items:center; }
#stale { position:fixed; z-index:2147483647; top:10px; left:50%; transform:translateX(-50%); display:flex; gap:10px; align-items:center; max-width:calc(100vw - 20px); padding:6px 8px 6px 14px; border:1px solid var(--line); border-radius:22px; background:var(--bg); box-shadow:0 2px 12px #0004; font:14px/1.45 system-ui,sans-serif; color:var(--fg); }
#trouble, .problem { margin:6px 0; color:light-dark(#a32020,#ff9d94); font-size:14px; }
@media (max-width:600px) { #stale { top:auto; bottom:calc(58px + var(--lift) + env(safe-area-inset-bottom)); } #panel:not([hidden]) ~ #stale { top:10px; bottom:auto; } #panel { scroll-padding-top:80px; inset:auto 0 var(--lift) 0; width:100%; height:var(--sheet, auto); max-height:min(var(--sheet, 65vh), calc(100vh - var(--lift) - 8px)); border-left:0; border-top:1px solid var(--line); border-radius:14px 14px 0 0; padding-bottom:calc(12px + max(0px, env(safe-area-inset-bottom) - var(--lift))); }
  header { flex-wrap:wrap; }
  #grip { display:block; flex-basis:100%; height:18px; margin-top:-6px; touch-action:none; cursor:ns-resize; }
  #grip::before { content:""; display:block; width:44px; height:5px; margin:6px auto 0; border-radius:3px; background:var(--line); } }
@media (pointer:coarse) { #add { width:44px; height:44px; } button { min-height:44px; } }
`;
const tag = document.querySelector("script[data-lemonaid-comments]");
const off = document.querySelector('meta[name="lemonaid-comments"]')?.content === "off"
  || location.ancestorOrigins?.[0] === "null";  // a frame inside a page, which has its own comments
const onAsk = answer => addEventListener("message", event => { if (event.source === parent && event.data?.lemonaidAsks) answer(); });
const token = import.meta.url.match(/\/p\/([0-9a-f]+)\//)?.[1];  // a link can show another page in the same frame
const toStand = report => { if (parent !== window) parent.postMessage({lemonaidComments: {...report, page: token}}, "*"); };
// A new version of the page is loaded again by the stand, which hands back where the reader was. A document that
// reloads itself keeps the place in `window.name`, the one thing a sandboxed page keeps across its own reload
// (its history state and storage are lost), and puts the page's own name back.
const KEPT = "lemonaid-scroll:";
const restore = ([x, y]) => {
  const began = performance.now(), moved = new AbortController();  // the browser or the page may still move to the top as it loads, so it keeps putting the reader back until they scroll
  for (const type of ["wheel", "touchstart", "keydown", "pointerdown"]) addEventListener(type, () => moved.abort(), {once: true, passive: true, signal: moved.signal});
  const step = () => {
    if (moved.signal.aborted || performance.now() - began > 1500) return;

    if (Math.abs(scrollY - y) > 2 || Math.abs(scrollX - x) > 2) scrollTo(x, y);
    setTimeout(step, 50);
  };
  step();
};
const reloadHere = () => {
  window.name = KEPT + JSON.stringify({name: window.name, scroll: [scrollX, scrollY]});
  location.reload();
};
if (window.name.startsWith(KEPT)) {
  try {
    const {name, scroll} = JSON.parse(window.name.slice(KEPT.length));
    window.name = name;
    restore(scroll.map(Number));
  } catch (error) {
    window.name = "";
    console.warn("lemonaid: could not restore the scroll position", error);
  }
}
// A document the page links to reloads itself, as the stand doesn't know which one the frame shows.
const reload = version => {
  const root = location.pathname.endsWith(`/p/${token}/`) || location.pathname.endsWith(`/p/${token}/index.html`);
  if (parent === window) reloadHere();
  else parent.postMessage({lemonaidReload: {page: token, version, root, scroll: [scrollX, scrollY]}}, "*");
};
if (parent !== window) addEventListener("message", event => {
  if (event.source === parent && event.data?.lemonaidReloadHere) reloadHere();

  const scroll = event.source === parent && event.data?.lemonaidScroll;
  if (!Array.isArray(scroll)) return;

  restore(scroll.map(Number));
});
if (tag && !off) start({file: tag.dataset.lemonaidComments, at: new URL("comments", import.meta.url), pass: tag.dataset.pass, name: tag.dataset.name, toStand, version: tag.dataset.version, reload});
else if (tag) {  // the stand would otherwise wait for an answer to be drawn on the page it opens
  const report = () => toStand({off: tag.dataset.lemonaidComments === "index.html", version: tag.dataset.version});
  report();
  onAsk(report);
}

// The stand's vault reader (vault_reader.js) starts it on a note too: *within* is the element whose
// text it marks, *ask* stands in for the page's own requests, *place* adds to a new comment what the
// stand needs to find its text, and a thread may come with the `range` it is on in place of an anchor.
// *settle* says whether a thread can be resolved, or reopened once it is, and *lift* (pixels, or a
// function measuring them) raises its buttons and a phone's sheet above a bar at the foot of the window. *named* puts the reader's name on each send button.
// *holder* is the element its buttons and panel go in, and leave the screen with. *openers* are
// buttons of the page's own that open the panel in place of the one it floats over the page;
// one marked data-short shows only the count.
// *version* is the version of the page drawn, and *reload* loads the newest one, which the stand's answers
// offer at the top of the page when they name another; a note has neither.
// It answers with a function that takes it off again.
export function start({file, at, pass, name: given, toStand = () => {}, within = document.body, ask: asked, version = "", reload = () => {},
                       place = () => ({}), whole: wholeText = "The whole page", settle: settles = () => true, lift = 0, named = false,
                       begin = () => undefined, holder = document.documentElement, openers = []}) {
  let name = pass ? given : "", stamp = "", threads = [], picked = null, active = "";
  const quit = new AbortController(), signal = quit.signal;

  const el = (kind, props = {}, ...children) => {
    const made = Object.assign(document.createElement(kind), props);
    made.append(...children);
    return made;
  };
  const host = el("lemonaid-comments");
  host.setAttribute("data-penciled", "");  // Penciled leaves our own text out of the page's
  let raised = 0;
  const lifted = () => {
    raised = typeof lift === "function" ? lift() : lift;
    host.style.setProperty("--lift", `${raised}px`);
  };
  lifted();
  const root = host.attachShadow({mode: "open"});
  root.addEventListener("keydown", passPrefix);  // the stop below would keep it from the window
  for (const type of ["keydown", "keyup", "keypress", "input", "paste", "pointerdown", "mousedown", "click", "wheel"])
    root.addEventListener(type, event => event.stopPropagation());  // the page's shortcuts stay its own
  // The stand (lemon_pages.js) holds back a new version of the page while there is unsent text here,
  // and takes the lemon's last answer for seen once it is drawn. It asks whenever its frame has loaded.
  let told = "", answer;
  const unsent = () => [...root.querySelectorAll("textarea")].some(each => each.value.trim());
  const report = asked => {
    const now = {writing: unsent(), answer, version};
    const text = JSON.stringify(now);
    if (!asked && text === told) return;

    told = text;
    toStand(now);
  };
  if (!asked) onAsk(() => report(true));
  root.addEventListener("input", () => { report(); offer(); });
  root.append(el("style", {textContent: STYLE}));
  holder.append(host);
  const marks = new CSSStyleSheet();
  marks.replaceSync(MARKS);
  document.adoptedStyleSheets = [...document.adoptedStyleSheets, marks];
  const engine = annotate(within, {storage: "memory", documentId: "lemonaid", colors: ["open"]});

  const open = el("button", {id: "open", type: "button"});
  const add = el("button", {id: "add", type: "button", title: "Add comment", hidden: true});
  add.setAttribute("aria-label", "Add comment");
  add.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M4 3h16a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2H9l-5 4v-4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2zm7 4v3H8v2h3v3h2v-3h3v-2h-3V7z"/></svg>';
  const list = el("div", {id: "threads"});
  const done = el("details", {id: "done"}, el("summary"), el("div"));
  const trouble = el("p", {id: "trouble", hidden: true});
  trouble.setAttribute("role", "status");
  const close = el("button", {id: "close", type: "button", className: "plain", textContent: "\u00d7", title: "Close"});
  close.setAttribute("aria-label", "Close");
  const draft = el("div", {id: "draft"});
  const grip = el("div", {id: "grip", title: "Drag to resize"});
  const panel = el("section", {id: "panel", hidden: true}, el("header", {}, grip, el("h2", {textContent: "Comments"}), close), trouble, draft, list, done);
  panel.setAttribute("aria-label", "Comments");
  root.append(add, ...openers.length ? [] : [open], panel);
  const shownOpeners = openers.length ? openers : [open];

  const SHEET = "lemonaid-comments-sheet";
  const sized = vh => panel.style.setProperty("--sheet", `${Math.min(95, Math.max(20, vh))}vh`);
  // A page the stand serves is sandboxed without storage, so the stand keeps the height for it.
  try { const kept = Number(localStorage.getItem(SHEET)); if (kept) sized(kept); } catch {}
  addEventListener("message", event => {
    const kept = Number(event.data?.lemonaidSheet);
    if (event.source === parent && kept) sized(kept);
  }, {signal});
  grip.addEventListener("pointerdown", event => {
    event.preventDefault();
    grip.setPointerCapture(event.pointerId);
    let vh;
    const move = moved => sized(vh = Math.round(Math.min(95, Math.max(20, 100 * (innerHeight - raised - moved.clientY) / innerHeight))));
    grip.addEventListener("pointermove", move);
    grip.addEventListener("lostpointercapture", () => {
      grip.removeEventListener("pointermove", move);
      if (!vh) return;

      try { localStorage.setItem(SHEET, vh); } catch {}
      if (parent !== window) parent.postMessage({lemonaidSheet: vh}, "*");
    }, {once: true});
  });
  const show = shown => {
    if (shown) lifted();
    panel.hidden = !shown;
    open.hidden = shown;
    for (const each of openers) each.setAttribute("aria-expanded", String(shown));
    if (!shown && active && !picked) engine.blur();  // an unmarked selection stays the engine's, so the button follows it
    if (!shown) active = "";
    beside();
  };
  open.addEventListener("click", () => show(true));
  const leave = () => { if (!writing()) discard(); show(false); };
  for (const each of openers) {
    each.hidden = false;
    each.addEventListener("click", () => panel.hidden ? show(true) : leave(), {signal});
  }
  close.addEventListener("click", leave);
  panel.addEventListener("keydown", event => { if (event.key === "Escape") leave(); });

  const say = problem => { trouble.textContent = problem; trouble.hidden = !problem; };
  const ask = async (sent, seen = stamp) => {
    if (asked) return asked(sent && {pass, name, ...sent}, seen);

    const url = new URL(at);
    if (!sent) url.searchParams.set("stamp", seen);
    const answer = await fetch(url, sent && {
      method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({pass, name, ...sent}),
    });
    if (!answer.ok) throw new Error(await answer.text());
    return answer.json();
  };
  let newer = "";
  const offered = el("span");
  const stale = el("div", {id: "stale", hidden: true}, offered, el("button", {type: "button", textContent: "Reload (Shift+R)"}));
  stale.setAttribute("role", "status");
  root.append(stale);
  stale.lastElementChild.addEventListener("click", () => reload(newer));
  const reloadKey = event => {  // Shift+R, with the focus in the page or in the stand around it; by the character, since layouts put R on different keys
    if (stale.hidden || event.defaultPrevented || event.key?.toLowerCase() !== "r" || !event.shiftKey || event.altKey || event.ctrlKey || event.metaKey) return;

    const typing = event.composedPath()[0];  // a letter typed into a field is not a reload
    if (typing?.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(typing?.tagName)) return;

    event.preventDefault();
    reload(newer);
  };
  addEventListener("keydown", reloadKey, {capture: true, signal});  // ahead of the page's own key handlers
  addEventListener("message", event => {
    if (event.source === parent && event.data?.lemonaidReloadKey && !stale.hidden) reload(newer);
  }, {signal});
  function offer() {
    stale.hidden = !newer;
    const said = `A new version of this page is ready.${unsent() ? " Reloading discards your unsent comment." : ""}`;
    if (offered.textContent !== said) offered.textContent = said;  // an unchanged write would still be a mutation, and loop
  }
  const changing = new MutationObserver(offer);  // a box that is sent or discarded leaves the warning with nothing to warn of
  changing.observe(root, {childList: true, subtree: true});
  const take = found => {
    stamp = found.stamp;
    if (version && found.version && found.version !== version && found.version !== newer) {
      newer = found.version;
      offer();
    }
    if (!found.threads) return;

    threads = found.threads;
    draw();
    answer = found.answer;
    report();
  };
  let polling = false;
  const poll = async () => {
    if (document.hidden || polling) return;

    polling = true;
    try {
      take(await ask());
      say("");
    } catch {
      say("Can't reach the stand. Trying again.");
    }
    polling = false;
  };

  // A box to write in, which keeps its text and its key until the stand has the comment, so a
  // failed send can be sent again without a second copy.
  const box = (label, send, sent) => {
    const text = el("textarea", {rows: label === "Reply" ? 1 : 3, placeholder: label});
    text.addEventListener("focus", () => { text.rows = 3; });
    text.setAttribute("aria-label", label);
    const typed = el("input", {placeholder: "Your name (optional)", maxLength: 40, hidden: Boolean(pass), value: name});
    typed.setAttribute("aria-label", "Your name");
    const button = el("button", {type: "button", textContent: named && name ? `${send} as ${name}` : send});
    const problem = el("p", {className: "problem", hidden: true});
    // *begin* notes, when the box is first written in, what the writer had in front of them, and
    // every send of that text goes with it; only clearing the box lets new text start afresh.
    let key = "", since;
    text.addEventListener("input", () => {
      if (!text.value.trim()) since = undefined;
      else if (!since) since = begin(sent("", "").thread);
    });
    const go = async () => {
      if (!text.value.trim() || button.disabled) return;

      key ||= Array.from(crypto.getRandomValues(new Uint8Array(12)), b => b.toString(16).padStart(2, "0")).join("");
      if (!pass) name = typed.value;
      const held = [...made.querySelectorAll("button")];  // nothing may change what is being sent
      for (const each of held) each.disabled = true;
      text.readOnly = true;
      try {
        const found = await ask({...sent(text.value, key), ...(since === undefined ? {} : {since})});
        text.value = key = "";
        since = undefined;
        problem.hidden = true;
        take(found);
        made.dispatchEvent(new Event("sent"));
        report();
      } catch (error) {
        problem.textContent = `Not sent: ${error.message}`;
        problem.hidden = false;
      }
      text.readOnly = false;
      for (const each of held) each.disabled = false;
    };
    button.addEventListener("click", go);
    text.addEventListener("input", () => { key = ""; });
    text.addEventListener("keydown", event => { if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) go(); });
    const made = el("div", {className: "box"}, text, typed, problem, el("div", {className: "row"}, button));
    return made;
  };

  const discard = () => {
    if (draft.dataset.id) engine.remove(draft.dataset.id);
    draft.dataset.id = "";
    draft.replaceChildren();
    report();
  };
  const compose = about => {
    discard();
    draft.dataset.id = about?.id || "";
    const anchor = about && Object.fromEntries(["quote", "prefix", "suffix", "start", "end"].map(k => [k, about[k]]));
    const range = about && engine.getRange(about.id);
    const placed = range ? place(range) : {};  // now: a redraw while the comment is written empties the range
    const made = box("Write a comment", "Comment", (body, key) => ({do: "comment", body, key, file, anchor: anchor || null, ...placed}));
    const cancel = el("button", {type: "button", className: "plain", textContent: "Cancel"});
    cancel.addEventListener("click", discard);
    made.addEventListener("sent", discard);
    made.querySelector(".row").append(cancel);
    draft.replaceChildren(el("blockquote", {textContent: about ? about.quote : wholeText, className: about ? "" : "whole"}), made);
    show(true);
    draft.scrollIntoView({block: "nearest"});
    made.querySelector("textarea").focus();
  };
  const writing = () => Boolean(draft.querySelector("textarea")?.value.trim());
  const resume = () => {
    show(true);
    draft.scrollIntoView({block: "nearest"});
    draft.querySelector("textarea").focus();
  };

  // Selecting text offers a comment on it with an icon just past the text column's right edge, level with the
  // selection's first line, clear of the text and of a phone's own selection menu.
  const scroller = () => {
    for (let each = within; each; each = each.parentElement) {
      if (/auto|scroll/.test(getComputedStyle(each).overflowY)) return each;
    }
  };
  // The right edge of the text column the selection is in, so the icon sits by the text and not at the far edge of a wide window.
  const columnEdge = range => {
    const wide = within.getBoundingClientRect().right;
    let each = range.startContainer.nodeType === 1 ? range.startContainer : range.startContainer.parentElement;
    for (; each && each !== within; each = each.parentElement) {
      const style = getComputedStyle(each);
      if (!/^(block|list-item|table-cell|flow-root)$/.test(style.display)) continue;

      const box = each.getBoundingClientRect();
      return Math.min(wide, box.right - parseFloat(style.paddingRight) - parseFloat(style.borderRightWidth));
    }
    return wide;
  };
  const beside = () => {
    if (!picked) return;

    const line = picked.getClientRects()[0] ?? picked.getBoundingClientRect();
    const seen = scroller()?.getBoundingClientRect() ?? {top: 0, bottom: innerHeight};
    add.style.visibility = line.bottom < seen.top || line.top > seen.bottom ? "hidden" : "";  // scrolled away with its text
    const cover = panel.hidden ? 0 : panel.getBoundingClientRect().left;  // a side panel is over the page's right edge; a sheet starts at 0
    const right = Math.min(cover > 0 ? cover : innerWidth, seen.right ?? innerWidth);  // nor past the reading pane, beside a chat
    add.style.left = `${Math.max(8, Math.min(right - add.offsetWidth - 8, columnEdge(picked) + 12))}px`;
    add.style.top = `${line.top + (line.height - add.offsetHeight) / 2}px`;
  };
  engine.on("select", found => {
    picked = found && !found.annotation ? found.range.cloneRange() : null;
    add.hidden = !picked;
    beside();
  });
  document.addEventListener("scroll", beside, {capture: true, passive: true, signal});
  addEventListener("resize", beside, {signal});
  addEventListener("resize", lifted, {signal});
  // A long press can select text and only then be cancelled. Penciled ignores a selection made during
  // a press, and reads it when a press is lifted but not when it is cancelled.
  document.addEventListener("pointercancel", () => document.dispatchEvent(new Event("selectionchange")), {signal});
  add.addEventListener("pointerdown", event => event.preventDefault());  // keeps the selection
  add.addEventListener("click", () => {
    if (!picked) return;

    add.hidden = true;
    if (writing()) {
      resume();
      return;
    }

    const made = engine.create(picked);
    getSelection()?.removeAllRanges();
    if (cards.has(made?.id)) reveal(made.id);  // exactly the text of a thread there already is
    else if (made) compose(made);
  });
  document.addEventListener("click", event => {
    if (event.target.closest?.("a, button, input, select, textarea, label, summary")) return;


    const found = engine.annotationAt(event.clientX, event.clientY);
    if (found && found.id === draft.dataset.id) resume();
    else if (found && cards.has(found.id)) reveal(found.id);
  }, {signal});

  const cards = new Map();
  const when = at => new Date(at).toLocaleString([], {month: "short", day: "numeric", hour: "numeric", minute: "2-digit"});
  const reveal = id => {
    active = id;
    show(true);
    for (const [each, card] of cards) card.top.classList.toggle("active", each === id);
    const card = cards.get(id).top;
    if (done.contains(card)) done.open = true;
    card.scrollIntoView({block: "nearest"});
  };
  const card = id => {
    const quote = el("blockquote"), moved = el("p", {className: "note"}), said = el("div");
    const settle = el("button", {type: "button", className: "plain"});
    const reply = box("Reply", "Reply", (body, key) => ({do: "comment", thread: id, body, key}));
    const top = el("article", {}, quote, moved, said, reply);
    reply.querySelector(".row").append(settle);
    quote.addEventListener("click", () => { if (engine.getRange(id)) { engine.focus(id); reveal(id); } });
    settle.addEventListener("click", async () => {
      settle.disabled = true;
      try { take(await ask({do: settle.dataset.act, thread: id})); } catch (error) { say(`Not done: ${error.message}`); }
      settle.disabled = false;
    });
    return {top, quote, moved, said, settle, reply};
  };
  const note = thread => {
    if (thread.file !== file) return `On another file of this page: ${thread.file}`;
    if (thread.anchor && !thread.resolved && !engine.getRange(thread.id)) return "This text has changed or is gone from the page.";
    return "";
  };
  const draw = () => {
    for (const t of threads) {
      if (t.anchor || !t.range) continue;

      const made = engine.create(t.range, {id: t.id, color: "open"});
      t.anchor = made && Object.fromEntries(["quote", "prefix", "suffix", "start", "end"].map(k => [k, made[k]]));
    }
    const mine = threads.filter(t => t.anchor && !t.resolved && t.file === file);
    const drafted = draft.querySelector("textarea") && engine.get(draft.dataset.id);
    const now = new Date().toISOString();
    engine.import([
      ...mine.map(t => ({version: 1, color: "open", createdAt: now, updatedAt: now, ...t.anchor, id: t.id})),
      ...(drafted ? [drafted] : []),
    ], {mode: "replace"});
    for (const [id, c] of [...cards]) {
      if (threads.some(t => t.id === id)) continue;

      // a thread that went while a reply to it was being typed keeps its card, so the text can be copied
      if (c.reply.querySelector("textarea").value.trim()) {
        c.moved.textContent = "This thread has changed or gone, so your reply can't be sent here. Copy it before you clear it.";
        c.reply.querySelector(".row button").disabled = true;
        continue;
      }
      c.top.remove();
      cards.delete(id);
    }
    for (const thread of threads) {
      if (!cards.has(thread.id)) cards.set(thread.id, card(thread.id));
      const c = cards.get(thread.id), into = thread.resolved ? done.lastElementChild : list;
      c.quote.textContent = thread.anchor ? thread.anchor.quote : wholeText;
      c.quote.classList.toggle("whole", !thread.anchor);
      c.moved.textContent = note(thread);
      c.said.replaceChildren(...thread.comments.map(r => el("div", {className: r.by === "lemon" ? "said lemon" : "said"},
        el("b", {textContent: r.author}), " ", r.at ? el("time", {textContent: when(r.at), dateTime: r.at}) : "", el("p", {textContent: r.body}))));
      c.settle.textContent = thread.resolved ? "Reopen" : "Resolve";
      c.settle.dataset.act = thread.resolved ? "reopen" : "resolve";
      c.settle.hidden = !settles(thread);
      // a resolved thread takes no reply until it is reopened, but a reply already typed stays to copy
      const shut = thread.resolved && !settles(thread), typed = c.reply.querySelector("textarea").value.trim();
      c.reply.hidden = shut && !typed;
      c.reply.querySelector(".row button").disabled = shut;
      if (shut && typed) c.moved.textContent = "This thread is resolved, so your reply can't be sent. Copy it before you clear it.";
      if (c.top.parentNode !== into) into.append(c.top);  // moving a card would take the focus from its box
    }
    const left = threads.filter(t => !t.resolved).length;
    const answered = threads.filter(t => !t.resolved && t.comments.at(-1).by === "lemon").length;
    const label = left ? `Comments (${left}${answered ? `, ${answered} answered` : ""})` : "Comments";
    for (const each of shownOpeners) {
      each.textContent = "short" in each.dataset ? `\u{1F4AC}${left ? ` ${left}` : ""}` : label;  // a narrow bar's button keeps only the count
      each.title = label;
      each.setAttribute("aria-label", label);
      each.classList.toggle("answered", answered > 0);
    }
    done.hidden = left === threads.length;
    done.firstElementChild.textContent = `Resolved (${threads.length - left})`;
  };
  // The page may redraw its text long after it loaded, which finds or loses what a comment is on.
  let noting = 0;
  const watching = new MutationObserver(() => {
    clearTimeout(noting);
    noting = setTimeout(() => { for (const t of threads) cards.get(t.id).moved.textContent = note(t); }, 1500);
  });
  watching.observe(within, {childList: true, subtree: true, characterData: true});

  draw();
  engine.ready.then(poll);
  const polls = setInterval(poll, POLL_MS);
  document.addEventListener("visibilitychange", poll, {signal});
  return () => {
    quit.abort();
    clearInterval(polls);
    changing.disconnect();
    clearTimeout(noting);
    watching.disconnect();
    engine.destroy();
    host.remove();
    for (const each of openers) each.hidden = true;
    document.adoptedStyleSheets = document.adoptedStyleSheets.filter(sheet => sheet !== marks);
  };
}

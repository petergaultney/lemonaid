// The web grove's prefix key (`[stand]` in lemonaid's config): the prefix and then the home key (the
// prefix again, by default) go back to the grove from anywhere, a text box included; the prefix and
// then the literal key type the prefix; the prefix and then the brief key focus a lemon's brief, on
// a page that has one. A lemon's page takes any other key after the prefix (brief_keys.js), but
// only `?` from a page in its frame. On the grove itself, the home key
// goes back to the lemon last shown, as closing the grove window does. A phone's list of groups
// is the grove: a group's list goes up to the groups, and the groups to the last lemon. A phone's
// home button (the lemonaid icon) does what the keys do. The prefix and then `g` switches groves:
// in a desktop window that holds several (`grove window remote`), to the next one; anywhere else, it
// opens the picker (groves.js).
(() => {
  // The lemon page last shown in this browser, for the grove to go back to.
  const lastKey = "lemonaid-last-lemon";
  const onLemon = location.pathname.endsWith("/lemon");
  // `tab` (brief or chat, on a phone) is kept with it, so the grove goes back to the brief or page being read.
  window.groveLastTab = tab => {
    const search = new URLSearchParams(location.search);
    search.set("tab", tab);
    try { localStorage.setItem(lastKey, `?${search}`); } catch {}
  };
  if (onLemon) { try { localStorage.setItem(lastKey, location.search); } catch {} }
  // The overview that shows next reads this once: "1" shows it whole, the grove's canvas and a phone's list alike,
  // and "canvas" keeps the list in the group the lemon was opened from.
  const ask = how => { try { sessionStorage.setItem("lemonaid-grove-home", how); } catch {} };
  // Going up from a lemon on another grove comes back here so (`origin` in groves.js).
  if (location.search === "?home=1") {
    ask("1");
    history.replaceState(history.state, "", location.pathname);
  }
  // To the grove by Back, when what this page was opened from is beneath it, so the browser shows that page as it
  // was rather than loading it again; else to the grove itself. A visited lemon goes to the grove it was visited from.
  window.groveHome = (how = "canvas") => {
    const toGrove = () => { location.href = new URL("./", location.href).href; };
    if (window.groveVisited) return window.groveVisitReturn(toGrove);

    ask(how);
    const from = document.referrer ? new URL(document.referrer) : null;
    const fromHere = from && from.origin === location.origin && !from.pathname.endsWith("/lemon");
    if (fromHere || history.state?.lemonGroup === "on") window.groveReturn(toGrove, 0.4);
    else toGrove();
  };
  window.groveBack = () => {
    let last = null;
    try { last = localStorage.getItem(lastKey); } catch {}
    if (last) location.href = new URL(`lemon${last}`, location.href).href;
  };
  window.groveKey = () => {  // what the home keys do here
    if (onLemon) window.groveHome("1");
    else if (!(window.groveUp && window.groveUp())) window.groveBack();
  };

  const {prefix, home, literal, brief} = window.groveKeys || {};
  if (!prefix) return;

  const parse = name => {
    const ctrl = name.match(/^C-(.)$/);
    return ctrl ? {ctrl: true, key: ctrl[1].toLowerCase()} : {ctrl: false, key: name === "Space" ? " " : name.toLowerCase()};
  };
  const p = parse(prefix), typed = parse(literal), toBrief = parse(brief || "b");
  const back = home === "prefix" ? p : parse(home);
  const is = (event, k) => event.key.toLowerCase() === k.key && event.ctrlKey === k.ctrl;
  const typeIn = text => {
    const box = document.activeElement;
    if (box && (box.tagName === "TEXTAREA" || box.tagName === "INPUT")) {
      box.setRangeText(text, box.selectionStart, box.selectionEnd, "end");
      box.dispatchEvent(new Event("input", {bubbles: true}));
    }
  };
  // The window's own Python, when a desktop window put it there. The canvas's shim.js puts its own
  // calls to the server in its place and keeps the window's as `groveNative`; other pages leave it.
  const switchGroves = async () => {
    const native = "groveNative" in window ? window.groveNative : window.pywebview && window.pywebview.api;
    if (!(native && native.next_grove && await native.next_grove())) window.grovePick();
  };
  let armed = false, framed = false;  // framed: it was a lemon page's key that armed it
  const take = event => {
    if (event.isComposing || ["Shift", "Control", "Alt", "Meta"].includes(event.key)) return;
    if (!armed && !is(event, p)) return;

    event.preventDefault();
    event.stopImmediatePropagation();
    if (!armed) { armed = true; return; }

    armed = false;
    if (window.groveNote) window.groveNote("prefix", {then: event.key});
    if (is(event, back)) window.groveKey();
    else if (is(event, typed) && !p.ctrl) typeIn(prefix);
    else if (is(event, toBrief)) document.dispatchEvent(new CustomEvent("grove-brief"));
    else if (event.key === "g" && !event.ctrlKey) switchGroves();
    else if (!framed || event.key === "?") document.dispatchEvent(new CustomEvent("grove-prefixed", {detail: {
      key: event.key, ctrlKey: event.ctrlKey, altKey: Boolean(event.altKey), shiftKey: Boolean(event.shiftKey), metaKey: Boolean(event.metaKey),
    }}));
  };
  document.addEventListener("keydown", event => { framed = false; take(event); }, true);
  // For a lemon's page in a frame (lemon_pages.js). Its keys are handed to this handler alone, not
  // dispatched as events, so a page can't press any other key of the stand's.
  window.grovePassedKeys = {
    prefix: p,
    take: ({key, ctrlKey}) => {
      framed = true;
      take({key, ctrlKey, preventDefault() {}, stopImmediatePropagation() {}});
      framed = armed;
    },
    drop: () => { if (framed) armed = framed = false; },  // a prefix pressed in the stand itself stays
  };
})();

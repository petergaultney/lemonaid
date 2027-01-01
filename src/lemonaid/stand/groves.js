// The groves this browser can switch between, each served from its own address (`stand serve`), and
// the picker that switches. A switch navigates to the other grove's own pages, so each grove keeps
// its own version, cookie and pairing. Browser storage belongs to one address, so each grove keeps
// its own copy of the list; a switch hands the list over in the address's fragment, which never
// reaches a server. The grove it opens adds every grove it has no entry for, the one it came from
// included, and itself too, so a name and color given to a grove anywhere reach that grove's own
// pages. A later switch updates what an earlier one taught, but never what was added or edited here.
// Removing a grove removes it here only. Each grove gets a letter for the picker and keeps it: the
// switch carries the letters too, and the grove it opens takes them, so they read the same in every
// grove. A desktop window keeps them with its Python, which all its pages share. A desktop grove window also offers the groves it shows
// itself (`groves` on its Python side): `grove window remote`'s other windows, or the window's own
// grove once it shows another's pages; the picker shows those as they are rather than navigating.
(() => {
  const KEY = "lemonaid-groves";  // [{name, url, color, mine}], url the grove's base address, ending in "/"; mine when added or edited here
  const LETTERS_KEPT = "lemonaid-grove-letters";  // {address without its scheme: letter}
  const VIEW = "lemonaid-overview";  // the overview last shown here, "grove" (the canvas) or "groups"
  const HOP = "lemonaid-hop-hash";  // the fragment a pairing gate's hop kept (pairing/gate.py)
  const PREFIX = "#groves=";
  const VISIT = "#visit";  // before the list, or alone: another grove opened this lemon's page (visit.js)
  const ZOOMED = ["lemonaid-grove-zoomed", "lemonaid-group"];  // the block the canvas, and the group the phone's list, last showed in this tab
  const ASK_SECONDS = 10;  // how often a served page asks for the grove's name and color
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"})[c]);

  // A grove's base address from what someone typed: "work.local:8770" or a page's whole address.
  const base = typed => {
    const text = String(typed || "").trim();
    try { return new URL("./", /^https?:\/\//i.test(text) ? text : `http://${text}`).href; } catch { return ""; }
  };
  // A color for a grove nobody gave one, from its address, so two groves differ at a glance.
  const hued = url => {
    let h = 0;
    for (const c of url) h = (h * 31 + c.charCodeAt(0)) % 360;
    const f = n => { const k = (n + h / 30) % 12; return Math.round(255 * (0.6 - 0.32 * Math.max(-1, Math.min(k - 3, 9 - k, 1)))); };
    return `#${[0, 8, 4].map(n => f(n).toString(16).padStart(2, "0")).join("")}`;
  };
  // The local grove window's page keeps nothing between runs, so it puts Python's store here.
  const store = window.groveStore || {get: () => localStorage.getItem(KEY), set: text => localStorage.setItem(KEY, text)};
  const read = () => {
    let found = [];
    try { found = JSON.parse(store.get()) || []; } catch {}
    return Array.isArray(found) ? found : [];
  };
  const write = groves => { try { store.set(JSON.stringify(groves)); } catch {} };
  // Read leniently: another grove's page, of another version, made what a fragment carries.
  const clean = given => (Array.isArray(given) ? given : [])
    .filter(g => g && typeof g.name === "string" && typeof g.url === "string")
    .map(g => ({name: g.name.trim().slice(0, 60), url: base(g.url), color: /^#[0-9a-f]{6}$/i.test(g.color) ? g.color : "", mine: g.mine === true}))
    .filter(g => g.name && g.url);
  const shown = g => ({...g, color: g.color || hued(g.url)});

  const LETTERS = "abcdefghijklmnopqrstuvwxyz";
  const address = url => url.replace(/^https?:/i, "");
  const only = given => Object.fromEntries(Object.entries(given || {}).filter(([, letter]) => /^[a-z]$/.test(letter)));
  let windowLetters = {}, windowRead = false;  // as the desktop window's Python last gave them
  const readWindowLetters = async () => {
    const api = native();
    if (!api || !api.letters) return;

    try { windowLetters = only(await api.letters()); windowRead = true; } catch {}
  };
  const heldLetters = () => {
    let found = {};
    try { found = only(JSON.parse(localStorage.getItem(LETTERS_KEPT))); } catch {}
    return {...found, ...windowLetters};
  };
  const keepLetters = held => {
    try { localStorage.setItem(LETTERS_KEPT, JSON.stringify(held)); } catch {}
    const api = native();
    if (windowRead && api && api.keep_letters) { windowLetters = held; api.keep_letters(held); }
  };
  // Each of *groves*' letter by its address: the one it holds, else the first free one from its
  // name, as the terminal grove gives its trees (`pick_letter` in grove/layout/labels.py). New ones
  // are given in address order, so two groves that never exchanged letters still tend to agree.
  const lettered = groves => {
    const held = heldLetters(), owners = new Map();
    let given = false;
    // Two maps made apart can give one letter to two addresses. The window's keeps it.
    for (const [at, letter] of [...Object.entries(windowLetters), ...Object.entries(held)]) if (!owners.has(letter)) owners.set(letter, at);
    for (const [at, letter] of Object.entries(held)) {
      if (owners.get(letter) === at) continue;

      delete held[at];
      given = true;
    }
    const taken = new Set(Object.values(held));
    for (const {name, url} of [...groves].sort((a, b) => address(a.url).localeCompare(address(b.url)))) {
      const at = address(url);
      if (held[at]) continue;

      const lowered = name.toLowerCase();
      const found = [...lowered.split(/\s+/).map(w => w[0] || ""), ...lowered, ...LETTERS].find(c => LETTERS.includes(c) && !taken.has(c));
      if (!found) continue;

      held[at] = found;
      taken.add(found);
      given = true;
    }
    if (given) keepLetters(held);
    return held;
  };
  // Another grove's letters, which stand over this browser's: they are what was just on screen.
  const adopt = given => {
    const theirs = only(Object.fromEntries((Array.isArray(given) ? given : []).filter(g => g && typeof g.url === "string").map(g => [address(g.url ? base(g.url) : ""), g.letter])));
    if (!Object.keys(theirs).length) return;

    const claimed = new Set(Object.values(theirs));
    keepLetters({...Object.fromEntries(Object.entries(heldLetters()).filter(([, letter]) => !claimed.has(letter))), ...theirs});
  };

  // "" for the local grove window's own page, which has no address another grove could open.
  const self = () => ("groveSelf" in window ? window.groveSelf : base(location.href));
  // A grove is the same over `http` and `https`, so an entry made under one still names it under the other.
  const same = (a, b) => a.replace(/^https?:/i, "") === b.replace(/^https?:/i, "");
  // Whether this page is on the grove's own machine: the window's, or a browser's over loopback.
  const local = () => !self() || ["localhost", "127.0.0.1", "[::1]"].includes(location.hostname);
  // This grove as a browser elsewhere named it for itself, else as its server does (the name and
  // color its creator gave it, `grove_name.py`), else as another grove taught this browser, else
  // by its host.
  const mine = () => clean(read()).filter(g => same(g.url, self()));
  const own = () => {
    const entries = mine(), kept = entries.find(g => g.url === self()) || entries.find(g => g.mine) || entries[0];
    const served = {name: window.groveName || window.groveHost || location.hostname, url: self(), color: window.groveColor || ""};
    if (kept?.mine && !local()) return kept;
    if (window.groveName || window.groveColor) return served;

    return kept || served;
  };
  // One entry per grove, the one saved here (`mine`) in preference to one another grove taught.
  const others = () => clean(read()).filter(g => !same(g.url, self())).filter((g, i, all) => all.find(o => same(o.url, g.url) && (o.mine || !all.some(m => m.mine && same(m.url, g.url)))) === g);
  const here = () => shown(own());
  const list = () => others().map(shown);
  // Whether a page's title names the grove: once someone named or colored it, here or on its
  // server, or the browser knows another grove to tell it from.
  const titled = () => Boolean(window.groveName || window.groveColor || mine().length || others().length);
  const merge = given => {
    const own = clean(read());
    const taught = new Map(clean(given).map(g => [g.url, {...g, mine: false}]));
    const kept = own.map(g => (!g.mine && taught.has(g.url) ? taught.get(g.url) : g));
    const known = new Set(own.map(g => g.url));
    write([...kept, ...[...taught.values()].filter(g => !known.has(g.url))]);
  };
  const named = (name, url, color) => {
    if (!url) return "That isn't an address, such as http://home-server:8770/";
    if (!name.trim()) return "Give it a name";
    const own = clean(read()), at = own.findIndex(g => same(g.url, url)), entry = {name: name.trim().slice(0, 60), url, color: color || "", mine: true};
    write(at < 0 ? [...own, entry] : own.map((g, i) => i === at ? entry : g));
    return "";
  };
  const add = (name, typed, color = "") => {
    const url = base(typed);
    if (url && same(url, self())) return "That's this grove; edit it above";
    if (list().some(g => same(g.url, url))) return "That grove is listed already; edit it above";
    return named(name, url, color);
  };
  const remove = url => {
    if (same(url, self())) return;

    write(clean(read()).filter(g => !same(g.url, url)));
    const {[address(url)]: _, ...rest} = heldLetters();
    keepLetters(rest);
  };
  const repainting = change => (...args) => { const said = change(...args); paint(); return said; };

  // The desktop window's own Python, which shim.js keeps as `groveNative` on the canvas.
  const native = () => ("groveNative" in window ? window.groveNative : window.pywebview && window.pywebview.api);
  // A call to the machine that serves this page: the window's own Python for its local page, which
  // has no address, else the page's server. A desktop window showing a remote grove has the local
  // Python as `native()` too, which would save there instead.
  const call = async (name, args) => {
    if (!self()) return native()[name](...args);
    const r = await fetch(`api/${name}`, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(args)});
    if (!r.ok) throw new Error(await r.text());
    return r.json();
  };
  // A page on the grove's own machine names the grove for every view of it, and drops what this
  // browser kept for it before. A page from elsewhere names it for this browser only, as it names
  // any other grove.
  const rename = async (name, color) => {
    if (!name.trim()) return "Give it a name";
    if (!local()) return named(name, self(), color);

    let said;
    try { said = await call("name_grove", [name.trim(), color || ""]); } catch (error) { said = String(error.message || error); }
    if (said) return said;
    write(clean(read()).filter(g => !same(g.url, self())));
    window.groveName = name.trim();
    window.groveColor = color || "";
    return "";
  };
  const edit = async (url, name, color) => {
    const said = same(url, self()) ? await rename(name, color) : named(name, url, color);
    paint();
    return said;
  };

  // Which overview this page is, if it is one: the canvas, whose switcher.js sets `groveSettings`, or
  // the list of groups. The grove's root is either, by the device.
  const shownView = () => {
    const path = location.pathname;
    if (window.groveSettings || path.endsWith("/grove")) return "grove";

    return path.endsWith("/groups") || path.endsWith("/") ? "groups" : "";
  };
  addEventListener("pageshow", () => {
    const view = shownView();
    if (view) try { localStorage.setItem(VIEW, view); } catch {}
  });
  // The overview to switch to: this one, else the last shown here, else "" for the other grove's
  // root, which its server picks by the device.
  const overview = () => {
    if (window.groveSettings || /\/(grove|groups)$/.test(location.pathname)) return shownView();

    let kept = "";
    try { kept = localStorage.getItem(VIEW); } catch {}
    return kept === "grove" || kept === "groups" ? kept : "";
  };

  // A switch keeps you in the overview you use. The list carries only colors someone chose, since a default color comes from
  // the address alike on every grove.
  const handed = view => {
    const carried = [...others(), own()], letters = lettered([...others(), here()]);
    // The grove switched from goes last, with the view, for a pairing page to read (pair.html).
    const told = carried.map(({name, url, color}, i) => ({name, url, color, letter: letters[address(url)], ...(i === carried.length - 1 && {view})}));
    return `${PREFIX}${encodeURIComponent(JSON.stringify(told))}`;
  };
  // A grove is always opened whole: its tab's kept zoom goes when the tab leaves it, and again when
  // the other grove's page takes the switch in, so neither a zoom of this visit nor an older one shows.
  const wholly = () => { try { for (const key of ZOOMED) sessionStorage.removeItem(key); } catch {} };
  const open = grove => { wholly(); const view = overview(); location.href = `${grove.url}${view}${handed(view)}`; };
  // Where going up from a visit started here leads: the overview it starts from, whole (prefix.js reads `home`);
  // "" in the local window, whose page nothing else can open.
  const origin = () => self() && `${base(location.href)}${overview()}?home=1`;
  // How the visited page shows itself as part of this grove (`came`): this one's name and color, and the color its own
  // name has here, at whichever of its *addresses*.
  const told = addresses => {
    const {name, color} = here();
    return JSON.stringify({name, color, there: chipOf({grove_at: addresses}).color});
  };
  // *page*, of another grove, marked as visited from this one, and told where that was: a phone may open it in
  // another app, with nothing beneath it. The list goes only to a grove this browser lists: the
  // stand may know this one where the browser doesn't.
  const visiting = (page, addresses = [page]) => page + VISIT + (from => from && `&from=${encodeURIComponent(from)}&as=${encodeURIComponent(told(addresses))}`)(origin()) + (clean(read()).some(g => g.url === base(page)) ? handed(overview()).replace("#", "&") : "");
  const take = hash => {
    if (!hash.startsWith(PREFIX)) return false;

    try { const given = JSON.parse(decodeURIComponent(hash.slice(PREFIX.length))); merge(given); adopt(given); } catch {}
    return true;
  };
  // Every grove to switch to: this browser's list, then the ones the window shows itself that it
  // lacks, each marked `windowed` when the window shows it.
  const every = async () => {
    const api = native();
    let shows = [];
    try { shows = api && api.groves ? await api.groves() : []; } catch {}
    await readWindowLetters();
    const theirs = (Array.isArray(shows) ? shows : []).filter(g => g && typeof g.url === "string" && !same(g.url, self()));
    const urls = new Set(theirs.map(g => g.url)), kept = list();
    return [
      ...kept.map(g => ({...g, saved: true, windowed: urls.has(g.url)})),
      ...theirs.filter(g => !kept.some(k => k.url === g.url)).map(g => shown({name: String(g.name || g.url || "this machine"), url: g.url, color: "", saved: false, windowed: true})),
    ];
  };
  const go = grove => (grove.windowed ? native().show_grove(grove.url) : open(grove));

  let hopped = "";
  try { hopped = sessionStorage.getItem(HOP) || ""; sessionStorage.removeItem(HOP); } catch {}
  // `true`, or where it was visited from.
  const markOf = hash => {
    if (hash !== VISIT && !hash.startsWith(`${VISIT}&`)) return false;

    try { return new URL(decodeURIComponent(hash.match(/&from=(https?%3A%2F%2F[^&]*)/i)[1])).href; } catch { return true; }
  };
  const visited = markOf(location.hash) || markOf(hopped);
  const asOf = hash => { try { return JSON.parse(decodeURIComponent(hash.match(/^#visit&from=[^&]*&as=([^&]*)/)[1])); } catch { return null; } };
  const visitedAs = asOf(location.hash) || asOf(hopped);
  const listOf = hash => hash.replace(/^#visit(&from=[^&]*)?(&as=[^&]*)?&?/, "#");
  // A visit to a lemon's page carries the list too, but it is not a switch: the grove's own zoom stays.
  if (hopped.startsWith(PREFIX) || location.hash.startsWith(PREFIX)) wholly();
  take(listOf(hopped));
  if (take(listOf(location.hash)) || visited) history.replaceState(visited ? {...history.state, visited, visitedAs} : history.state, "", location.pathname + location.search);
  // The grove this page was visited from, as it showed itself there, else as listed here; null when it was not visited,
  // or nothing says from which.
  const came = () => {
    const {visited: from, visitedAs: as} = history.state || {};
    if (typeof from !== "string") return null;

    const [told] = clean([{...as, url: from}]);
    return (told && shown(told)) || list().find(g => same(g.url, base(from))) || null;
  };
  // A visited page's own grove, in the color it has in the one the visit came from.
  const visitedGrove = () => {
    const there = history.state?.visitedAs?.there;
    return {...here(), ...(/^#[0-9a-f]{6}$/i.test(there) && {color: there})};
  };

  const dot = g => `<i style="display:inline-block;flex:0 0 auto;width:14px;height:14px;border-radius:50%;background:${esc(g.color)};margin-right:10px;vertical-align:-1px"></i>`;

  // What tells apart groves that share a name.
  const host = url => (url ? new URL(url).host : "this machine");
  const shared = groves => {
    const names = groves.map(g => g.name.toLowerCase());
    return g => (names.indexOf(g.name.toLowerCase()) !== names.lastIndexOf(g.name.toLowerCase()) ? host(g.url) : "");
  };

  // The picker: this grove, then each other one to switch to.
  let sheet = null;
  const close = () => { if (sheet) { sheet.remove(); sheet = null; } };
  let choices = [], letters = [], lit = 0;  // the row Enter chooses
  const mark = at => {
    lit = at;
    sheet.querySelectorAll("[data-at]").forEach((row, i) => { row.style.outline = i === lit ? "2px solid var(--text,#e6e9ef)" : ""; });
  };
  // Focus goes with the highlight, so Tab and the arrows move the same thing.
  const light = at => {
    mark((at + choices.length) % choices.length);
    sheet.querySelectorAll("[data-at]")[lit]?.focus?.();
  };
  const pick = async () => {
    close();
    // A visited lemon's page is still in the grove it was opened from; its own is one to switch to.
    const from = came(), me = from || here(), all = await every();
    const found = from ? [visitedGrove(), ...all.filter(g => !same(g.url, from.url))] : all;
    const held = lettered([me, ...found]);
    const letter = g => held[address(g.url)] || "";
    choices = found.sort((a, b) => letter(a).localeCompare(letter(b)));
    letters = choices.map(letter);
    const apart = shared([me, ...choices]);
    const under = g => (apart(g) ? `<small style="display:block;opacity:0.6;margin-left:24px;overflow-wrap:anywhere">${esc(apart(g))}</small>` : "");
    sheet = document.createElement("div");
    sheet.id = "groves";
    sheet.style.cssText = "position:fixed;inset:0;z-index:1000;background:rgba(0,0,0,0.45);display:flex;justify-content:center;font:16px system-ui,sans-serif;align-items:" + (matchMedia("(pointer: fine)").matches ? "center" : "flex-end");
    const row = "display:block;width:100%;box-sizing:border-box;min-height:52px;padding:12px 16px;margin-top:6px;border:0;border-radius:10px;text-align:left;font:inherit;color:inherit;text-decoration:none";
    const rows = choices.map((g, i) => `<button data-at="${i}" style="${row};background:var(--raised,#2a3140);border-left:6px solid ${esc(g.color)}">${dot(g)}<b>${esc(g.name)}</b>${letters[i] ? `<small style="float:right;opacity:0.5">${letters[i]}</small>` : ""}${under(g)}</button>`);
    sheet.innerHTML = `<div style="width:min(480px,100%);box-sizing:border-box;padding:16px 16px calc(16px + env(safe-area-inset-bottom));border-radius:14px;background:var(--surface,#161b24);color:var(--text,#e6e9ef)">`
      + `<div style="opacity:0.75;padding:0 4px 4px">${dot(me)}In <b>${esc(me.name)}</b>${apart(me) ? ` (${esc(apart(me))})` : ""}. Switch to:</div>`
      + (rows.length ? rows.join("") : `<div style="margin-top:10px;padding:0 4px">No other groves yet.</div>`)
      + (window.groveSettings ? `<button data-settings style="${row};background:transparent;opacity:0.8">Add or edit groves</button>` : `<a href="settings" style="${row};background:transparent;opacity:0.8">Add or edit groves in settings</a>`)
      + `<button data-close style="${row};background:transparent;text-align:center">Cancel</button></div>`;
    sheet.addEventListener("click", e => {
      const chosen = e.target.closest("[data-at]");
      if (chosen) { close(); return go(choices[Number(chosen.dataset.at)]); }
      if (e.target.closest("[data-settings]")) { close(); return window.groveSettings(); }
      if (e.target === sheet || e.target.closest("[data-close]")) close();
    });
    sheet.addEventListener("focusin", e => {
      const row = e.target.closest("[data-at]");
      if (row) mark(Number(row.dataset.at));
    });
    document.body.appendChild(sheet);
    if (choices.length) light(0);
  };
  document.addEventListener("keydown", e => {
    if (!sheet) return;
    const plain = !e.ctrlKey && !e.metaKey && !e.altKey;
    // Enter on the sheet's own Cancel or settings row, reached by Tab, presses that instead.
    const at = e.key === "Enter" ? (e.target?.closest?.("[data-close], [data-settings], a") ? -1 : lit) : letters.indexOf(e.key.toLowerCase());
    if (e.key === "Escape" || (plain && e.key === "Backspace")) close();
    else if (plain && choices.length && (e.key === "ArrowDown" || e.key === "ArrowUp")) light(lit + (e.key === "ArrowDown" ? 1 : -1));
    else if (plain && at >= 0 && at < choices.length) { close(); go(choices[at]); }
    else return;
    e.preventDefault();
    e.stopImmediatePropagation();
  }, true);

  // Ink that reads on *color*: dark on a light color, light on a dark one.
  const ink = color => {
    const [r, g, b] = [1, 3, 5].map(i => parseInt(color.slice(i, i + 2), 16) / 255);
    return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.5 ? "#0b0e13" : "#f4f6fa";
  };
  // Which grove a page is in, once it is `titled`: its name in the phone pages' title bar, the
  // canvas's tab and the chip at the canvas's top left, in the grove's own color, the one settings
  // shows beside it, chosen or not. The phone pages' bar takes that color even untitled.
  // A group's page marks the bar with the group's color but keeps the grove's (groups.html).
  // A lemon visited from another grove is shown in that one, which the prefix key pressed twice goes back to. Its
  // own grove's name comes next, before its group and name, which are that grove's.
  function paint() {
    const from = came(), me = from || here(), on = from || titled();
    const root = document.documentElement.style;
    if (from) root.setProperty("--home-ring", me.color);
    root.setProperty("--grove-accent", me.color);
    root.setProperty("--grove-ink", ink(me.color));
    document.querySelector?.('meta[name="theme-color"]')?.setAttribute("content", me.color);  // the phone's own bar above the page
    const chip = document.getElementById?.("groves-chip");
    if (chip) {
      chip.textContent = on ? me.name : "LEMON GROVE";
      chip.style.background = on ? me.color : "";
      chip.style.color = on ? ink(me.color) : "";
    }
    if (location.pathname.endsWith("/grove")) { document.title = me.name; return; }

    const bar = document.querySelector("body > header");
    if (!bar) return;

    let name = bar.querySelector(".grove-name");
    if (!on) { name?.remove(); return; }

    if (!name) {
      name = document.createElement("span");
      name.className = "grove-name";
      const home = bar.querySelector("a.home");
      bar.insertBefore(name, home ? home.nextSibling : bar.firstChild);
    }
    name.textContent = me.name;
    if (!from || !bar.querySelector("h1")) return;

    let of = bar.querySelector(".of");
    if (!of) {
      of = document.createElement("span");
      of.className = "of";
      bar.insertBefore(of, name.nextSibling);
      const into = document.createElement("span");
      into.className = "into";
      into.textContent = "\u203a";
      bar.insertBefore(into, of);
    }
    const {name: runsOn, color} = visitedGrove();
    of.textContent = runsOn;
    of.title = `runs on ${runsOn}`;
    of.style.background = color;
    of.style.color = ink(color);
    document.querySelectorAll("a.home").forEach(each => { each.title = `back to ${me.name}`; });
  }
  if (document.readyState === "loading") addEventListener("DOMContentLoaded", paint); else paint();
  addEventListener("pywebviewready", readWindowLetters);

  // The name and color the server sends with the grove's data (`named`), so a page shows a change
  // made from another view without loading again.
  const heard = given => {
    if (!given || (given.name === (window.groveName || "") && given.color === (window.groveColor || ""))) return;
    window.groveName = given.name || "";
    window.groveColor = given.color || "";
    paint();
  };

  // A served page asks now and then too, so a page that never fetches the grove's data, such as a
  // lemon's or settings, repaints as well. The window's own page hears it with its data.
  const ask = async () => {
    if (!self() || document.hidden) return;
    try {
      const r = await fetch("api/named", {method: "POST", headers: {"Content-Type": "application/json"}, body: "[]"});
      if (r.ok) heard(await r.json());
    } catch {}
  };
  if (typeof setInterval === "function") setInterval(ask, ASK_SECONDS * 1000);
  document.addEventListener?.("visibilitychange", ask);

  // The groves only the desktop window lists, asked for again now and then. Its Python may come after the page has
  // drawn, so each view with a pulled lemon's grove on it draws again on `grove-listed`.
  let windowed = [], askedAt = 0;
  const askWindow = () => {
    if (!native() || Date.now() - askedAt < 5000) return;

    askedAt = Date.now();
    every().then(found => {
      const before = JSON.stringify(windowed);
      windowed = found.filter(g => !g.saved && g.url);
      if (JSON.stringify(windowed) !== before) document.dispatchEvent(new CustomEvent("grove-listed"));
    }, () => {});
  };
  addEventListener("pywebviewready", askWindow);
  // Whether two addresses are one machine's, whatever the port: the same host, or its bare name (`orchard`,
  // `orchard.local`) and its full one. Two full names that differ are two machines.
  const oneMachine = (a, b) => {
    const [x, y] = [a, b].map(url => new URL(url).hostname.replace(/\.local$/, ""));
    return x === y || (!x.includes(".") && y.startsWith(`${x}.`)) || (!y.includes(".") && x.startsWith(`${y}.`));
  };
  // How to draw the name of the grove that *t*, a tree or lemon pulled in from it, runs on: in the color the picker
  // shows for it, else in the one its data came with. The picker may have it at an address the stand wasn't told,
  // so with none the same, the one grove it lists on that machine is taken for it.
  const chipOf = t => {
    askWindow();
    const at = (t.grove_at || []).map(base).filter(Boolean);
    const listed = [...others(), ...windowed];
    const exact = listed.filter(g => at.some(a => same(a, g.url)));
    const near = listed.filter(g => at.some(a => oneMachine(a, g.url)));
    const found = exact.length ? exact : new Set(near.map(g => address(g.url))).size === 1 ? near : [];
    const known = found.find(g => g.mine && g.color) || found.find(g => g.color && g.saved !== false) || found[0];
    if (!known) return {color: t.grove_color, ink: t.grove_ink};

    const {color} = shown(known);
    return {color, ink: ink(color)};
  };

  window.groveGroves = {chipOf, lettered, here, list, titled, every, add: repainting(add), edit, remove: repainting(remove), open, visiting, call, base, go, merge, dot, heard};
  window.grovePick = pick;
})();

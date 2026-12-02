// The groves this browser can switch between, each served from its own address (`stand serve`), and
// the picker that switches. A switch navigates to the other grove's own pages, so each grove keeps
// its own version, cookie and pairing. Browser storage belongs to one address, so each grove keeps
// its own copy of the list; a switch hands the list over in the address's fragment, which never
// reaches a server. The grove it opens adds every grove it has no entry for, the one it came from
// included, and itself too, so a name and color given to a grove anywhere reach that grove's own
// pages. A later switch updates what an earlier one taught, but never what was added or edited here.
// Removing a grove removes it here only.
(() => {
  const KEY = "lemonaid-groves";  // [{name, url, color, mine}], url the grove's base address, ending in "/"; mine when added or edited here
  const HOP = "lemonaid-hop-hash";  // the fragment a pairing gate's hop kept (pairing/gate.py)
  const PREFIX = "#groves=";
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
  const read = () => {
    let found = [];
    try { found = JSON.parse(localStorage.getItem(KEY)) || []; } catch {}
    return Array.isArray(found) ? found : [];
  };
  const write = groves => { try { localStorage.setItem(KEY, JSON.stringify(groves)); } catch {} };
  // Read leniently: another grove's page, of another version, made what a fragment carries.
  const clean = given => (Array.isArray(given) ? given : [])
    .filter(g => g && typeof g.name === "string" && typeof g.url === "string")
    .map(g => ({name: g.name.trim().slice(0, 60), url: base(g.url), color: /^#[0-9a-f]{6}$/i.test(g.color) ? g.color : "", mine: g.mine === true}))
    .filter(g => g.name && g.url);
  const shown = g => ({...g, color: g.color || hued(g.url)});

  const self = () => base(location.href);
  // A grove is the same over `http` and `https`, so an entry made under one still names it under the other.
  const same = (a, b) => a.replace(/^https?:/i, "") === b.replace(/^https?:/i, "");
  // This grove as this browser names it, else as its server does (`stand serve --name` and
  // `--color`, given only when set), else by its host.
  const own = () => {
    const entries = clean(read()).filter(g => same(g.url, self()));
    return entries.find(g => g.url === self()) || entries.find(g => g.mine) || entries[0]
      || {name: window.groveName || location.hostname, url: self(), color: window.groveColor || ""};
  };
  const others = () => clean(read()).filter(g => !same(g.url, self()));
  const here = () => shown(own());
  const list = () => others().map(shown);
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
    const own = clean(read()), at = own.findIndex(g => g.url === url), entry = {name: name.trim().slice(0, 60), url, color: color || "", mine: true};
    write(at < 0 ? [...own, entry] : own.map((g, i) => i === at ? entry : g));
    return "";
  };
  const add = (name, typed, color = "") => {
    const url = base(typed);
    if (url && same(url, self())) return "That's this grove; edit it above";
    if (list().some(g => g.url === url)) return "That grove is listed already; edit it above";
    return named(name, url, color);
  };
  const edit = (url, name, color) => named(name, url, color);
  const remove = url => write(clean(read()).filter(g => g.url !== url || same(url, self())));

  // The other grove's list of groups on a phone, its canvas from the canvas. The list carries only
  // colors someone chose, since a default color comes from the address alike on every grove.
  const open = grove => {
    const page = location.pathname.endsWith("/grove") ? "grove" : "groups";
    location.href = `${grove.url}${page}${PREFIX}${encodeURIComponent(JSON.stringify([...others(), own()].map(({name, url, color}) => ({name, url, color}))))}`;
  };

  const take = hash => {
    if (!hash.startsWith(PREFIX)) return false;
    try { merge(JSON.parse(decodeURIComponent(hash.slice(PREFIX.length)))); } catch {}
    return true;
  };
  let hopped = "";
  try { hopped = sessionStorage.getItem(HOP) || ""; sessionStorage.removeItem(HOP); } catch {}
  take(hopped);
  if (take(location.hash)) history.replaceState(history.state, "", location.pathname + location.search);

  const dot = g => `<i style="display:inline-block;flex:0 0 auto;width:14px;height:14px;border-radius:50%;background:${esc(g.color)};margin-right:10px;vertical-align:-1px"></i>`;

  // The picker: this grove, then each other one to switch to, by tap or by its number.
  let sheet = null;
  const close = () => { if (sheet) { sheet.remove(); sheet = null; } };
  const pick = () => {
    close();
    const others = list(), me = here();
    sheet = document.createElement("div");
    sheet.id = "groves";
    sheet.style.cssText = "position:fixed;inset:0;z-index:1000;background:rgba(0,0,0,0.45);display:flex;align-items:flex-end;justify-content:center;font:16px system-ui,sans-serif";
    const row = "display:block;width:100%;box-sizing:border-box;min-height:52px;padding:12px 16px;margin-top:6px;border:0;border-radius:10px;text-align:left;font:inherit;color:inherit;text-decoration:none";
    const rows = others.map((g, i) => `<button data-at="${i}" style="${row};background:var(--raised,#2a3140);border-left:6px solid ${esc(g.color)}">${dot(g)}<b>${esc(g.name)}</b>${i < 9 ? `<small style="float:right;opacity:0.5">${i + 1}</small>` : ""}</button>`);
    sheet.innerHTML = `<div style="width:min(480px,100%);box-sizing:border-box;padding:16px 16px calc(16px + env(safe-area-inset-bottom));border-radius:14px 14px 0 0;background:var(--surface,#161b24);color:var(--text,#e6e9ef)">`
      + `<div style="opacity:0.75;padding:0 4px 4px">${dot(me)}In <b>${esc(me.name)}</b>. Switch to:</div>`
      + (rows.length ? rows.join("") : `<div style="margin-top:10px;padding:0 4px">No other groves yet.</div>`)
      + `<a href="settings" style="${row};background:transparent;opacity:0.8">Add or edit groves in settings</a>`
      + `<button data-close style="${row};background:transparent;text-align:center">Cancel</button></div>`;
    sheet.addEventListener("click", e => {
      const chosen = e.target.closest("[data-at]");
      if (chosen) return open(others[Number(chosen.dataset.at)]);
      if (e.target === sheet || e.target.closest("[data-close]")) close();
    });
    document.body.appendChild(sheet);
  };
  document.addEventListener("keydown", e => {
    if (!sheet) return;
    const at = Number(e.key) - 1, others = list();
    if (e.key === "Escape") close();
    else if (at >= 0 && at < others.length) open(others[at]);
    else return;
    e.preventDefault();
    e.stopImmediatePropagation();
  }, true);

  // Ink that reads on *color*: dark on a light color, light on a dark one.
  const ink = color => {
    const [r, g, b] = [1, 3, 5].map(i => parseInt(color.slice(i, i + 2), 16) / 255);
    return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.5 ? "#0b0e13" : "#f4f6fa";
  };
  // Which grove a page is in, once the browser knows more than one: its name in the phone pages'
  // title bar and the canvas's tab, and the bar in the grove's own color, the one settings shows
  // beside it, chosen or not.
  // A group's color, on a page that has one, still takes the bar (phone.css's `--accent`).
  const paint = () => {
    const me = here();
    const root = document.documentElement.style;
    root.setProperty("--grove-accent", me.color);
    root.setProperty("--grove-ink", ink(me.color));
    document.querySelector?.('meta[name="theme-color"]')?.setAttribute("content", me.color);  // the phone's own bar above the page
    if (location.pathname.endsWith("/grove")) { document.title = me.name; return; }

    const bar = document.querySelector("body > header");
    if (!bar || !list().length || bar.querySelector(".grove-name")) return;

    const name = document.createElement("span");
    name.className = "grove-name";
    name.textContent = me.name;
    const home = bar.querySelector("a.home");
    bar.insertBefore(name, home ? home.nextSibling : bar.firstChild);
  };
  if (document.readyState === "loading") addEventListener("DOMContentLoaded", paint); else paint();

  window.groveGroves = {here, list, add, edit, remove, open, merge, dot};
  window.grovePick = pick;
})();

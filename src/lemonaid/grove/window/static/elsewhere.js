// Lemons on the groves this one is connected to: listed under a search of this one, and looked around
// without leaving it, as a view of its own (views.js): the other grove's data is drawn, and nothing in it
// can be moved, edited or kept from here. `away` is then freshView's, with {id, name, offline, heard, page,
// channel, digit, chip}: *channel* is the lemon marked, and *chip* how the top bar's was.
const elsewherePanel = document.getElementById("elsewhere"), chip = document.getElementById("groves-chip");
const ELSEWHERE_ROWS = 8, AWAY_REFRESH_MS = 3000;

// The other groves' match a search has chosen, or undefined while it is one of this grove's.
const chosenElsewhere = s => s?.elsewhere?.[s.chosen - s.found.length];

function drawElsewhere() {
  const found = search?.elsewhere || [];
  elsewherePanel.style.display = away || found.length ? "block" : "none";
  document.body.classList.toggle("away", !!away);
  if (away) {
    markBlock();
    elsewherePanel.innerHTML = `<div class="item" data-home>${escaped(awayLine())}</div>`;
    elsewherePanel.querySelector("[data-home]").addEventListener("click", goHome);
    return;
  }
  if (!found.length) return;

  const at = search.chosen - search.found.length, first = Math.max(0, at - ELSEWHERE_ROWS + 1);
  elsewherePanel.innerHTML = `<div class="title">On other groves · ${found.length} match${found.length === 1 ? "" : "es"}</div>`
    + found.slice(first, first + ELSEWHERE_ROWS).map((m, i) => `<div class="item${first + i === at ? " on" : ""}" data-at="${first + i}">`
      + `<b>${escaped(m.groveName)}</b>${m.offline ? ' <span class="offline">offline</span>' : ""} <span class="where">${escaped(m.typed)}</span> `
      + `<span style="color:${groveStatuses.text(m.status) || "#9aa3ad"}">●</span> ${escaped(m.emoji)} <b>${escaped(m.name)}</b> ${escaped(m.about)} `
      + `<span class="where">${escaped(m.block)} · ${escaped(m.tree)}</span></div>`).join("");
  elsewherePanel.querySelectorAll(".item").forEach(row => row.addEventListener("click", () => lookAt(found[Number(row.dataset.at)])));
}

// Without Python's side of it, a search finds this grove's alone.
const searchElsewhere = async text => (await window.pywebview.api.remote_search?.(text).catch(() => [])) || [];
function followElsewhere() { if (window.pywebview.api.remote_search) setInterval(refreshElsewhere, AWAY_REFRESH_MS); }
// The search's rows for other groves as they are now, with the same lemon still chosen, or none if
// it has gone: enter must not take whichever lemon now has its place.
async function refreshElsewhere() {
  if (!search?.elsewhere.length || search.waiting || away) return;

  const was = search, asked = searchAsked, found = await searchElsewhere(was.text);
  if (search !== was || asked !== searchAsked || was.waiting) return;

  const chosen = chosenElsewhere(was), at = chosen ? found.findIndex(m => m.grove === chosen.grove && m.channel === chosen.channel) : -1;
  was.elsewhere = found;
  if (chosen) was.chosen = at >= 0 ? was.found.length + at : -1;
  draw();
}

function openElsewhere(url) { window.pywebview.api.open_link(url); }

// The top bar's chip names the grove shown. A refresh of this grove names it again (groves.js).
function nameChip() {
  if (chip.textContent === away.name) return;

  away.chip = [chip.textContent, chip.style.background, chip.style.color];
  chip.textContent = away.name; chip.style.background = chip.style.color = "";
}
function takeAway(got) {
  const d = got.data;
  d.blocks.forEach(b => [...b.trees, ...(b.stumps || [])].forEach(t => { if (typeof t.kind === "string") t.kind = d.kinds[t.kind]; }));
  groveStatuses.take(d.statuses);
  Object.assign(away, {name: got.name, offline: got.offline, heard: got.heard, page: got.page, DATA: d, layouts: {}});
  nameChip();
  bgKey = "";
}

// Shows the block of *match* on its own grove, that lemon marked; `Tab` comes back to the search as it was.
async function lookAt(match) {
  const asked = searchAsked, got = await window.pywebview.api.remote_grove(match.grove);
  if (!search || search.waiting || asked !== searchAsked || away) return;  // closed or changed while Python answered
  if (!got) return toast(`${match.groveName} is no longer connected`);

  hideCard();
  raised = drag = press = moving = null;  // what the pointer had under it here
  away = {
    ...freshView(), id: match.grove, channel: match.channel, digit: match.digit, chip: null, edits: false,
    jump: l => l.bookmark ? toast("A bookmark is a terminal on that grove's own computer") : openElsewhere(away.page + encodeURIComponent(l.channel)),
    keepView: () => {}, keptView: () => null, write: async () => "another grove can't be changed from here",
  };
  takeAway(got);
  awayBlock();
  away.timer = setInterval(refreshAway, AWAY_REFRESH_MS);
}
async function refreshAway() {
  const was = away, got = await window.pywebview.api.remote_grove(was.id);
  if (away !== was) return;

  if (got) takeAway(got); else away.offline = "no longer connected";
  if (zoomed && !DATA.blocks.some(b => b.digit === zoomed)) goTo(null);
  draw();
}
// The block of the lemon marked, or the one it was in; else the whole grove, once that has gone.
function awayBlock() {
  const digit = (DATA.blocks.find(b => b.trees.some(t => t.lemons.some(l => l.channel === away.channel))) || DATA.blocks.find(b => b.digit === away.digit))?.digit || null;
  if (digit) away.digit = digit;
  goTo(digit);
  raiseMark();
  draw();
  return digit;
}
// The lemons of the block shown, a tree at a time from the back, each {b, t, l}.
function awayLemons() {
  const b = DATA.blocks.find(b => b.digit === zoomed);
  return [...b?.trees || []].sort((a, c) => a.spot[1] - c.spot[1] || a.spot[0] - c.spot[0]).flatMap(t => t.lemons.map(l => ({b, t, l})));
}
// The lemon marked, or undefined once it has left the block: no other takes its place until a key moves the mark.
const awayAt = () => awayLemons().find(({l}) => l.channel === away.channel);
// Its label is drawn over any that overlap it.
function raiseMark() { const at = awayAt(); raised = at ? `${at.b.digit}/${at.t.key}` : null; }
// *by* lemons on, or, with *trees*, to the first lemon of a tree that many on; round again at either end.
function moveMark(by, trees) {
  const all = awayLemons(), stops = trees ? all.filter(({t, l}) => t.lemons[0] === l) : all, on = awayAt();
  if (!stops.length) return;

  const at = stops.findIndex(({t, l}) => trees ? t === on?.t : l === on?.l);
  away.channel = stops[at < 0 ? (by > 0 ? 0 : stops.length - 1) : (at + by + stops.length) % stops.length].l.channel;
  raiseMark();
}
// A block just zoomed to that doesn't hold the lemon marked has its first one marked.
function markBlock() {
  if (!zoomed || zoomed === away.digit) return;

  away.digit = zoomed;
  if (!awayAt()) moveMark(1);
}
// A lemon's own row in its tree's label, else the whole label, else the tree.
function lemonBox({b, t, l}) {
  const on = hits.filter(h => h.tree === t && h.block === b), label = on.find(h => h.label && !h.lemon), row = on.find(h => h.label && h.lemon === l) || on.find(h => h.lemon === l);
  if (l !== t.lemons[0]) return row || label || on[0];
  return label && row ? {...label, h: row.h} : label || on[0];  // the main lemon's row is the label's title
}
function drawMark() {
  const at = zoomed && awayAt();
  if (!at) return;

  const tree = hits.find(h => h.tree === at.t && !h.label), row = lemonBox(at);
  ctx.strokeStyle = "#f2d94e"; ctx.lineWidth = 2;
  if (tree) { ctx.setLineDash([5, 3]); ctx.strokeRect(tree.x - 4, tree.y - 4, tree.w + 8, tree.h + 8); ctx.setLineDash([]); }
  if (row) { ctx.fillStyle = "rgba(242,217,78,0.2)"; ctx.fillRect(row.x - 3, row.y - 1, row.w + 6, row.h + 2); ctx.strokeRect(row.x - 3, row.y - 1, row.w + 6, row.h + 2); }
}
function goHome() {
  if (!away) return;

  clearInterval(away.timer);
  const was = away.chip;
  away = null;
  groveStatuses.take(DATA.statuses);
  if (was) [chip.textContent, chip.style.background, chip.style.color] = was;
  flipped = false; layouts = {}; bgKey = "";
  draw();
  refreshElsewhere();
}

const awayLine = () => {
  const ago = Math.max(0, Date.now() / 1000 - (away.heard || 0)), age = ago < 3600 ? `${Math.round(ago / 60)}m` : ago < 86400 ? `${Math.round(ago / 3600)}h` : `${Math.round(ago / 86400)}d`;
  return `Looking at ${away.name}${away.offline ? ` · offline, as it was ${age} ago` : ""} · ${zoomed ? "enter opens the marked lemon's page · arrows choose · g its whole grove" : "a digit or a click opens a block · esc back to the block"} · tab back to your search${away.offline ? ` · ${away.offline}` : ""}`;
};

// A key while the page shows another grove: true once it's handled. A block's digit and the other page
// go on as in this grove; any other key does nothing there, letters too, as `g` may also be a tree's.
const AWAY_MOVES = {ArrowDown: [1, false], ArrowUp: [-1, false], ArrowRight: [1, true], ArrowLeft: [-1, true]};
function awayKey(e) {
  if (e.key === "Tab") goHome();
  else if (e.key === "Escape" || e.key === "Backspace") { if (openTree) { openTree = null; draw(); } else if (zoomed || !awayBlock()) goHome(); }
  else if (e.key === "g") { openTree = null; goTo(null); draw(); }
  else if (zoomed && AWAY_MOVES[e.key]) { moveMark(...AWAY_MOVES[e.key]); draw(); }
  else if (zoomed && e.key === "Enter") jumpTo(awayAt()?.l);
  else return !/^[0-9]$/.test(e.key) && !isFlipKey(e);
  return true;
}

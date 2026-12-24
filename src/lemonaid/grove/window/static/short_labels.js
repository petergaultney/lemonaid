// A block's short labels: under each tree its name, then a line for its main lemon and one for each other
// lemon but its reviewers, which are only counted until `.` opens them. Pure, so node can test it; the
// page inlines this file after layout.js.

// Statuses a lemon's line names, in a list too, and that keep a reviewer from being folded into the count.
const ASKS = ["blocked", "alert", "merge", "approve", "outside", "running"];
const STATUS_COLS = 8, NAME_COLS = 40;
const isNamed = l => ASKS.includes(l.status);
// A reviewer's brief is hidden. One with a status to show, or that counts as unread, isn't folded.
const folds = l => !!l.hidden && !isNamed(l) && !(l.unread && (l.counts_unread ?? true));

// A label's lines, {lemon, place, folded}: *folded* the reviewers the main lemon's line counts, or none when *open*.
function shortRows(t, open) {
  const [main, ...others] = t.lemons.map((lemon, place) => ({lemon, place, folded: []}));
  const folded = open ? [] : others.filter(r => folds(r.lemon));
  return [{...main, folded: folded.map(r => r.lemon)}, ...others.filter(r => !folded.includes(r))];
}
const foldedText = n => (n ? `+${n} review${n > 1 ? "s" : ""}` : "");
const shortName = l => { const name = l.name || l.session; return name.length > NAME_COLS ? name.slice(0, NAME_COLS - 1) + "…" : name; };
// The room a label keeps, whatever its box takes of it: the main lemon's line has any status, an unread mark
// and its reviewers' context use, so none of them coming or going moves another label.
function rowCols({lemon: l, place, folded}) {
  const who = (l.brief_id || "").slice(0, 10).length + 1 + 4;
  if (!place) return 2 + STATUS_COLS + 1 + who + (folded.length ? 1 + foldedText(folded.length).length + 5 : 0);

  return (place < 10 ? 4 : 5) + (l.emoji ? 2 : 0) + 2 + shortName(l).length + 1 + (isNamed(l) ? STATUS_COLS + 1 : 0) + who;
}
// A column inside the border on each side, and the lines half a column further in than the name.
const shortCols = (parts, rows) => Math.max(parts.key.length + parts.body.length, ...rows.map(r => rowCols(r) + 1)) + 2;
const shortHeight = (rows, rh) => (rows.length + 1) * rh + Math.round(rh / 3);
// What a label's lines depend on besides its lemons' count, so the page knows when to place labels again.
function shortShape(t) { return t.lemons.slice(1).map(l => (folds(l) ? "f" : isNamed(l) ? "n" : "-")).join(""); }

const covers = (a, b) => Math.max(0, Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x)) * Math.max(0, Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y));

// Where a label *w* by *h* may go by its tree, best first: under the trunk, slid across or a little lower,
// then beside the crown, `side` saying which.
function shortSpots(cx, box, w, h, lcw, lrh) {
  const spots = [], {crown} = box;
  for (let down = 0; down <= 3; down++) {
    for (let x = cx - w + 2 * lcw; x <= cx - 2 * lcw; x += lcw) spots.push({x, y: box.groundY + down * lrh / 2, side: "", cost: Math.abs(x + w / 2 - cx) + down * 40});
  }
  for (let down = -2; down <= 4; down++) {
    const y = box.groundY - h + down * lrh / 2, cost = 260 + Math.abs(down) * 10;
    spots.push({x: crown.x + crown.w + 3, y, side: "right", cost}, {x: crown.x - w - 3, y, side: "left", cost});
  }
  return spots.map(s => ({...s, w, h})).sort((a, b) => a.cost - b.cost);
}

// Each tree's spot in *trees* ({id, letter, cx, box, w, h}), by its id: the best that covers nothing in
// *taken*, no other label and nothing past the screen, else the one that covers least. The tallest labels
// choose first, then by letter, so nothing but a label's size changes who gets which spot.
function placeShort(trees, taken, screen, lcw, lrh) {
  const kept = [...taken], out = new Map();
  const off = s => s.x < 4 || s.x + s.w > screen.W - 4 || s.y + s.h > screen.H;
  [...trees].sort((a, b) => b.h - a.h || a.letter.localeCompare(b.letter)).forEach(({id, cx, box, w, h}) => {
    let best = null, least = Infinity;
    for (const s of shortSpots(cx, box, w, h, lcw, lrh)) {
      const around = {x: s.x - 3, y: s.y - 1, w: w + 6, h: h + 2};
      const covered = kept.reduce((sum, r) => sum + covers(around, r), off(s) ? 1e6 : 0);
      if (covered < least) { best = s; least = covered; }
      if (!covered) break;
    }
    kept.push(best);
    out.set(id, best);
  });
  return out;
}

// Block *zoomed*'s labels as layOut gives them, at its own fit: *open* lists every reviewer.
function layOutShort(blocks, zoomed, screen, ls, open) {
  const {CW, RH, YS} = screen, view = homeView(blocks, zoomed, screen), cw = 0.75 * view.k, rh = cw * RH / CW, lcw = CW * ls, lrh = RH * ls;
  const sx = x => (x - view.x) * view.k, sy = y => (y - view.y) * view.k * YS, taken = [], trees = [], out = new Map();
  blocks.forEach(b => {
    const p = b.plot;
    if (p.texture === "house") { taken.push({x: sx(p.x) - CW, y: sy(p.y) - RH, w: p.w * view.k + 2 * CW, h: p.h * view.k * YS + RH}); return; }
    if (b.digit === zoomed) taken.push({x: sx(p.x) + Math.min(4 * CW, p.w * view.k / 8), y: sy(p.y) - RH * 0.6, w: ((b.group || "no group").length + 4) * CW, h: RH});
    b.trees.forEach(t => {
      const cx = sx(p.x + t.spot[0]), box = treeBox(t, crownShape(t, treeScale(t, zoomed)), cx, sy(p.y + t.spot[1]), cw, rh);
      const under = box.crown.y + box.crown.h;
      taken.push(box.crown, {x: cx - cw, y: under, w: 2 * cw, h: box.groundY - 2 - under});  // its trunk, short of a label hung under it
      if (b.digit !== zoomed) return;
      const parts = tagParts(b, t, zoomed, true), rows = shortRows(t, open);
      trees.push({id: `${b.digit}/${t.key}`, letter: t.letter, cx, box, parts, w: shortCols(parts, rows) * lcw, h: shortHeight(rows, RH) * ls});
    });
  });
  const spots = placeShort(trees, taken, screen, lcw, lrh);
  trees.forEach(({id, parts}) => {
    const s = spots.get(id);
    out.set(id, {kind: "short", parts, side: s.side, wx: view.x + s.x / view.k, wy: view.y + s.y / (view.k * YS), w: s.w, h: s.h});
  });
  out.ls = ls;
  out.k0 = view.k;
  return out;
}

// How many of a view's lists, as layOut placed them, cover another or stand under another tree's crown.
function crowdedLists(blocks, zoomed, screen, placed) {
  const view = homeView(blocks, zoomed, screen), {k} = view, cw = 0.75 * k, b = blocks.find(b => b.digit === zoomed);
  const sx = x => (x - view.x) * k, sy = y => (y - view.y) * k * screen.YS;
  const lists = b.trees.map(t => { const at = placed.get(`${b.digit}/${t.key}`); return at && {t, x: sx(at.wx), y: sy(at.wy), w: at.w, h: at.h}; }).filter(Boolean);
  const crowns = b.trees.map(t => ({t, ...treeBox(t, crownShape(t, treeScale(t, zoomed)), sx(b.plot.x + t.spot[0]), sy(b.plot.y + t.spot[1]), cw, cw * screen.RH / screen.CW).crown}));
  return lists.filter(l => [...lists, ...crowns].some(r => r.t !== l.t && covers(l, r))).length;
}

if (typeof module !== "undefined") module.exports = {folds, placeShort, shortCols, shortRows, shortShape};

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
// What a label's size depends on, so the page knows when to place labels again. *ageCols* gives the columns a lemon's age takes.
function shortShape(t, ageCols) { return t.lemons.map(l => [folds(l), l.status, l.party, !!l.unread, l.name || l.session, l.brief_id, l.emoji, ageCols(l)]); }

const PASSES = 3;
const covers = (a, b) => Math.max(0, Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x)) * Math.max(0, Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y));

// Each tree's spot in *trees* ({id, cx, y, w, h}), by its id: hung at *y* from the trunk at *cx*, which stays
// over the label, *hold* or more inside its ends. The nearest to centered that covers nothing in *taken*, no
// other label and nothing past the screen, else the one that covers least. The widest choose first, then each
// looks again once the rest are placed.
function placeShort(trees, taken, screen, step, hold) {
  const out = new Map(), order = [...trees].sort((a, b) => b.w * b.h - a.w * a.h);
  const choose = ({id, cx, y, w, h}) => {
    const middle = Math.max(4, Math.min(screen.W - 4 - w, cx - w / 2)), most = Math.max(0, w / 2 - hold), xs = [middle];
    for (let by = step; by <= most; by += step) xs.push(cx - w / 2 - by, cx - w / 2 + by);
    const others = [...taken, ...[...out].filter(([other]) => other !== id).map(([, spot]) => spot)].filter(r => r.y < y + h + 1 && r.y + r.h > y - 1);
    let best = null, least = Infinity;
    for (const x of xs.sort((a, b) => Math.abs(a - middle) - Math.abs(b - middle))) {
      const around = {x: x - 3, y: y - 1, w: w + 6, h: h + 2};
      const covered = others.reduce((sum, r) => sum + covers(around, r), x < 4 || x + w > screen.W - 4 ? 1e6 : 0);
      if (covered < least) { best = {x, y, w, h}; least = covered; }
      if (!covered) break;
    }
    return best;
  };
  for (let pass = 0; pass < PASSES; pass++) order.forEach(t => out.set(t.id, choose(t)));
  return out;
}

// Block *zoomed*'s labels as layOut gives them, at its own fit. *size* gives a tree's label, with its tag's
// *parts*, as {cols, h}.
function layOutShort(blocks, zoomed, screen, ls, size) {
  const {CW, RH, YS} = screen, view = homeView(blocks, zoomed, screen), cw = 0.75 * view.k, rh = cw * RH / CW, lcw = CW * ls;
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
      const parts = tagParts(b, t, zoomed, true), {cols, h} = size(t, parts);
      trees.push({id: `${b.digit}/${t.key}`, cx, y: box.groundY, parts, w: cols * lcw, h: h * ls});
    });
  });
  const spots = placeShort(trees, taken, screen, lcw / 2, 3 * lcw);
  trees.forEach(({id, parts}) => {
    const s = spots.get(id);
    out.set(id, {kind: "short", parts, wx: view.x + s.x / view.k, wy: view.y + s.y / (view.k * YS), w: s.w, h: s.h});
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

if (typeof module !== "undefined") module.exports = {folds, placeShort, shortRows, shortShape};

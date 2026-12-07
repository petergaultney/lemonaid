// The grove window's footpaths, drawn by the page's `draw` and `drawDrag` with the page's own view,
// terrain cells and tree boxes; the page inlines this file after its own script.

// Footpaths from the tree a lemon's parent stands on to the tree the lemon stands on, drawn under
// labels and crowns; between blocks, stepping stones. `grove_window_paths` in the config is the
// default until "\" turns them on or off in a window or browser, which then keeps its own choice.
let pathsDefault = false, pathsKept = null, lastTrees = [];
const showPaths = () => pathsKept ?? pathsDefault;
function pathEdges(trees) {
  const at = new Map(), edges = new Map();
  trees.forEach(T => T.t.lemons.forEach(l => at.set(l.channel, T)));
  trees.forEach(T => T.t.lemons.forEach(l => {
    const P = l.parent && at.get(l.parent);
    if (!P || P === T) return;
    const id = `${P.b.digit}/${P.t.key}>${T.b.digit}/${T.t.key}`;
    edges.set(id, {from: P, to: T, n: (edges.get(id)?.n || 0) + 1});
  }));
  return [...edges.values()];
}
// Just in front of the trunk's base, so a path reaches the tree rather than running under it.
function footOf(T) {
  const cw = CW * view.treeZ, rh = RH * view.treeZ;
  return [T.cx, treeBox(T.t, crownShape(T.t, treeScale(T.t, zoomed)), T.cx, T.cy, cw, rh).groundY + 0.35 * rh];
}
// A footpath in the terrain's own cells (LAND_CELLS a column, as roads are): trodden dirt, wider for
// each child it leads to, with ragged edges, grass creeping in and a few pebbles; between blocks, a line
// of stepping stones. Each path's bitmap is kept by its course in grove units, so only a
// path whose trees moved is painted again.
const FOOT_STONES = [[".gg.", "gGGs", ".ss."], ["gg.", "GGg", "ss."], [".g.", "gGs"]];
let pathBitmaps = new Map();
function paintFootpath(g, pts, color, n) {
  const half = (0.45 + 0.1 * Math.min(4, n - 1)) * g.per, {near} = nearLine(g, pts, half + 1), {cols, rows, paint} = g;
  const tuft = mix(color, BG, 0.74), edge = mix(mix(color, BG, 0.85), "#20180f", 0.6);
  for (let j = 0; j < rows; j++) for (let i = 0; i < cols; i++) {
    const k = j * cols + i;
    if (near[k] >= half + 1) continue;

    const [wx, wy] = g.map(i, j), e = near[k] / half + 0.45 * (patchy(wx * 1.5, wy * 1.5, 71) - 0.5);
    if (e >= 1) continue;

    const grain = patchy(wx * 4, wy * 4, 73), r = noise(i + 31 * g.i0, j + 17 * g.j0);
    paint(i, j, r > 0.985 ? "#5b4a37" : e > 0.72 ? (r < 0.12 ? tuft : edge) : grain > 0.7 ? "#43342a" : grain < 0.3 ? "#2f2419" : "#3a2d20");
  }
}
function paintStones(g, pts) {
  const line = smooth(pts), lens = line.slice(1).map((q, i) => Math.hypot(q[0] - line[i][0], (q[1] - line[i][1]) * YS));
  const total = lens.reduce((a, d) => a + d, 0), cell = {g: "#6b7078", G: "#4b4f55", s: "#2a2d31"};
  for (let d = 0.8, i = 0, run = 0, m = 0; d < total - 0.5; d += 1.7, m++) {
    while (i < lens.length - 1 && run + lens[i] < d) run += lens[i++];
    const f = (d - run) / (lens[i] || 1), x = line[i][0] + f * (line[i + 1][0] - line[i][0]), y = line[i][1] + f * (line[i + 1][1] - line[i][1]);
    const shape = FOOT_STONES[Math.floor(noise(m, 41) * FOOT_STONES.length)], ci = Math.round(x * g.per - g.i0) - (shape[0].length >> 1), cj = Math.round(y * g.per * YS - g.j0) - shape.length + 1;
    shape.forEach((row, b) => [...row].forEach((c, a) => { if (cell[c]) g.paint(ci + a, cj + b, cell[c]); }));
  }
}
// One straight stretch of path between screen points *a* and *b*, carrying *n* children's paths.
function drawStretch(a, b, n, across, color) {
  if (Math.hypot(b[0] - a[0], b[1] - a[1]) < 0.5 * CW * view.treeZ) return;
  const grove = ([x, y]) => [view.x + x / view.k, view.y + y / (view.k * YS)];
  const pts = [...Array(9).keys()].map(i => i / 8).map(u => grove([a[0] + u * (b[0] - a[0]), a[1] + u * (b[1] - a[1])]));
  const key = JSON.stringify([across, color, n, pts[0].map(v => Math.round(4 * v)), pts[8].map(v => Math.round(4 * v))]);
  let layer = pathBitmaps.get(key);
  if (!layer) {
    const xs = pts.map(q => q[0]), ys = pts.map(q => q[1]), g = cellGrid(LAND_CELLS, Math.min(...xs) - 2, Math.min(...ys) - 2, Math.max(...xs) + 2, Math.max(...ys) + 2);
    across ? paintStones(g, pts) : paintFootpath(g, pts, color, n);
    const c = document.createElement("canvas"); c.width = g.cols; c.height = g.rows; c.getContext("2d").putImageData(g.img, 0, 0);
    if (pathBitmaps.size > 400) pathBitmaps = new Map();
    pathBitmaps.set(key, layer = {g, c});
  }
  drawLayer(layer);
}
// A parent's paths as straight stretches that share ground while they head the same way: its children
// are grouped by direction (no group spans more than SPLIT, so at most about 11 paths leave a point), each group
// of several gets one stretch toward its middle that stops short of the nearest of them, and the group
// is routed again from there. Each stretch is [a, b, n], *n* the children it leads to.
const SPLIT = 2 * Math.PI / 11;  // radians
function* stretches(from, kids, depth = 0) {
  const dir = k => Math.atan2(k.at[1] - from[1], k.at[0] - from[0]);
  const sorted = [...kids].sort((p, q) => dir(p) - dir(q));
  const gaps = sorted.map((k, i) => (dir(sorted[(i + 1) % sorted.length]) - dir(k) + 2 * Math.PI) % (2 * Math.PI) || 2 * Math.PI);
  const widest = gaps.indexOf(Math.max(...gaps)), ring = [...sorted.slice(widest + 1), ...sorted.slice(0, widest + 1)];
  const groups = [];
  ring.forEach((k, i) => { if (!i || (dir(k) - dir(groups[groups.length - 1][0]) + 2 * Math.PI) % (2 * Math.PI) > SPLIT) groups.push([]); groups[groups.length - 1].push(k); });
  for (const group of groups) {
    const n = group.reduce((a, k) => a + k.n, 0);
    if (group.length === 1 || depth > 4) { for (const k of group) yield [from, k.at, k.n]; continue; }

    const mx = group.reduce((a, k) => a + Math.cos(dir(k)), 0), my = group.reduce((a, k) => a + Math.sin(dir(k)), 0), m = Math.hypot(mx, my) || 1;
    const reach = Math.min(...group.map(k => ((k.at[0] - from[0]) * mx + (k.at[1] - from[1]) * my) / m));
    const fork = [from[0] + 0.6 * reach * mx / m, from[1] + 0.6 * reach * my / m];
    yield [from, fork, n];
    yield* stretches(fork, group, depth + 1);
  }
}
function drawPaths(trees, keep) {
  if (!showPaths()) return;
  const edges = pathEdges(trees), parents = new Map();
  edges.filter(e => e.from.b === e.to.b).forEach(e => parents.set(e.from, [...(parents.get(e.from) || []), e]));
  parents.forEach((out, from) => {
    if (!keep(out)) return;
    for (const [a, b, n] of stretches(footOf(from), out.map(e => ({at: footOf(e.to), n: e.n})))) drawStretch(a, b, n, false, from.b.color || TAG);
  });
  edges.filter(e => e.from.b !== e.to.b && keep([e])).forEach(e => drawStretch(footOf(e.from), footOf(e.to), e.n, true, TAG));
}

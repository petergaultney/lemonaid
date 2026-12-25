// The page's side of a block's short labels (short_labels.js): which blocks show them, `S` to switch one, and
// `.`, which already starts another lemon's key, opening their reviewers while that key is under way.
let shortKept = {};  // {viewKey: true}, the blocks switched to short labels, kept with the views
let unfolded = null;  // whose reviewers the last frame listed: a tree's letter, "all", or null
let unfolding = 0;
const UNFOLD_MS = 150;  // `.s1` typed straight through opens nothing on the way
const canShorten = b => !!b && !isHouse(b);
const isShort = d => !!d && canShorten(DATA.blocks.find(b => b.digit === d)) && !!shortKept[viewKey(d)];

function wantsUnfolded() {
  const under = selecting || pending;
  if (!under || !isShort(zoomed) || (under === pending && under.block !== zoomed)) return null;

  return under.letter || (under.sigil === "." ? "all" : null);
}
function refold() {  // after each key
  clearTimeout(unfolding);
  if (!DATA || wantsUnfolded() === unfolded) return;

  if (wantsUnfolded()) unfolding = setTimeout(draw, UNFOLD_MS);
  else draw();
}
document.addEventListener("keydown", refold);

function toggleShort(d) {
  const key = viewKey(d);
  if (shortKept[key]) delete shortKept[key]; else shortKept[key] = true;
  keepSettings(); draw();
}

// The prompt line's word on the zoomed block's labels: the way back from short ones, or the way to them
// from lists that a quarter or more of its trees can't show whole.
function shortHint(b) {
  if (!canShorten(b)) return "";
  if (isShort(b.digit)) return " · . lists the reviewers · S full lists";

  const placed = layout();
  placed.crowded ??= crowdedLists(DATA.blocks, b.digit, screen(), placed);
  return placed.crowded * 4 >= b.trees.length ? " · lists overlap: S shortens them" : "";
}

// What a line shows, [text, color, weight, background] each, a column between them.
const statusText = l => isNamed(l) && [shownStatus(l, STATUS_COLS), groveStatuses.text(l.status), 700];
const idText = l => [(l.brief_id || "").slice(0, 10), "#7c8696", 500];
const agePart = l => { const [age, color, bubble] = ageText(l); return [age, color, 600, bubble]; };
// An age is up to three columns for most of a day, so a box keeps its width as one goes from `9m` to `10m`.
const ageCols = l => { const n = ageText(l)[0].length; return n && Math.max(3, n); };
const present = parts => parts.filter(part => part && part[0]);
const mainTexts = (l, folded, alone) => present([statusText(l), alone && idText(l), [foldedText(folded.length), "#aab3c2", 600]]);
const otherTexts = l => present([l.emoji && [l.emoji, TEXT, 500], [shortName(l), l.hidden ? "#9aa3ad" : TEXT, 700], l.unread && ["◉", unreadColor(l), 800], statusText(l)]);
const keyText = (t, {lemon: l, place}) => place && [lemonKey(t.letter, place), groveStatuses.text(l.status) || "#c9d1d9", 800];
const textCols = texts => texts.reduce((sum, [text]) => sum + text.length + 1, 0);
// A label's box: `title` and then `rows`, a line each, {lemon, texts, id, age}, with its *id* and *age* in columns
// at the right that every line shares, the ids starting `idFrom` columns before the ages end. The main lemon has a
// row only for a status or a count: its Brief-ID alone goes in the title, as in a list. With no row under it to line up
// with, its Brief-ID follows its status.
function shortBox(t, parts, open, other = false) {
  const [main, ...others] = shortRows(t, open), told = other || isNamed(main.lemon) || main.folded.length;
  const line = (l, texts, id, age) => ({lemon: l, texts: present(texts), id: !other && id && l.brief_id ? idText(l) : null, age: !other && age && ageText(l)[0] ? agePart(l) : null});
  const title = line(main.lemon, [], !told, true);
  const rows = [
    ...(told ? [line(main.lemon, other ? [] : mainTexts(main.lemon, main.folded, !others.length), others.length, false)] : []),
    ...others.map(row => line(row.lemon, [keyText(t, row), ...(other ? [] : otherTexts(row.lemon))], true, true)),
  ];
  const lines = [title, ...rows], most = of => Math.max(0, ...lines.map(of)), ids = most(({id}) => id ? id[0].length : 0), ages = most(({age}) => age ? age[0].length : 0);
  const kept = most(({lemon: l, age}) => age ? ageCols(l) : 0), ends = ({id, age}) => (id ? ids + 1 : 0) + (age || id && kept ? kept + 1 : 0);
  const cols = BOX_IN + 1.5 + Math.max(parts.key.length + parts.body.length + ends(title), ...rows.map(row => textCols(row.texts) + ends(row)));
  return {title, rows, idFrom: ids + (ages && ages + 1), cols: other ? Math.max(cols, LIST_COLS) : cols, h: boxHeight(rows.length + 1, RH)};
}
let shortSizes = "";  // what the labels' sizes were last placed by
const shortLayout = (blocks, open) => layOutShort(blocks, zoomed, screen(), labelScale(), (t, parts) => shortBox(t, parts, open));
function drawShort(b, t, {title, rows, idFrom, cols, h}, parts) {
  drawBox(0, 0, cols * CW, h, boxEdge(b, t));
  drawTag(b, t, CW * BOX_IN, 0, parts);  // over the border
  const right = cols - 1.5, after = BOX_IN + parts.key.length + parts.body.length, ageAt = ({age}) => right - (age ? age[0].length : 0);
  const put = (draw, [text, color, weight, bubble], at, y) => draw(text, CW * at, y, color, bubble, weight);
  if (title.id || title.age) {
    const at = title.id ? right - idFrom : ageAt(title);
    listMarks.push({x: CW * after, y: 0, w: CW * (cols - after), h: RH, lemon: title.lemon});  // the name itself is the tree's
    if (at - after === 2) titleTxt(" ", CW * (at - 1), 0, TEXT);  // no speck of the line between the name and what follows it
    if (title.id) { const [text, ...look] = title.id; put(titleTxt, [text.padEnd(ageAt(title) - at - 1), ...look], at, 0); }  // nor between it and the age
    if (title.age) put(titleTxt, title.age, ageAt(title), 0);
  }
  rows.forEach((row, i) => {
    const y = RH * (i + 1);
    let at = BOX_IN + 1;  // under the key's letter
    listMarks.push({x: 0, y, w: cols * CW, h: RH, lemon: row.lemon});
    row.texts.forEach(part => { put(txt, part, at, y); at += part[0].length + 1; });
    if (row.id) put(txt, row.id, right - idFrom, y);
    if (row.age) put(txt, row.age, ageAt(row), y);
    if (flipped) otherPage(row.lemon, CW * at, CW * right, y);
  });
}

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

const contextColor = l => { const used = parseInt(l.context || "", 10); return used >= 80 ? "#e5534b" : used >= 60 ? "#f2c14e" : "#9aa3ad"; };
// What a line shows, [text, color, weight] each, a column between them.
function rowTexts(t, {lemon: l, place, folded}) {
  const fullest = folded.reduce((most, r) => (parseInt(r.context, 10) > (parseInt(most?.context, 10) || 0) ? r : most), null);
  return [
    place && [lemonKey(t.letter, place), STATUS[l.status] || "#c9d1d9", 800],
    ...(flipped ? [] : [
      place && l.emoji && [l.emoji, TEXT, 500],
      place && [shortName(l), l.hidden ? "#9aa3ad" : TEXT, 700],
      place && l.unread && ["◉", unreadColor(l), 800],  // the main lemon's is by its name, in the title
      isNamed(l) && [shownStatus(l, STATUS_COLS), STATUS[l.status], 700],
      [(l.brief_id || "").slice(0, 10), "#7c8696", 500],
      [(l.context || "").slice(-4), contextColor(l), 600],
      [foldedText(folded.length), "#aab3c2", 600],
      fullest && parseInt(fullest.context, 10) >= 80 && [fullest.context, contextColor(fullest), 600],
    ]),
  ].filter(part => part && part[0]);
}
// A label's lines and its box's columns: only what the text takes, within the room the layout kept for it
// (*room*). The other page fills that room, or a list's if it is larger.
function shortBox(t, room, parts) {
  const rows = shortRows(t, unfolded === "all" || unfolded === t.letter).map(row => ({row, texts: rowTexts(t, row)}));
  const title = parts.key.length + parts.body.length + (t.lemons[0].unread && !flipped ? 3.5 : 1);
  const text = BOX_IN + Math.max(title, ...rows.map(({texts}) => texts.reduce((sum, [text]) => sum + text.length + 1, 1.5)));
  return {rows, cols: flipped ? Math.max(Math.round(room), text, LIST_COLS) : text};
}
function drawShort(b, t, {rows, cols}, parts) {
  const h = shortHeight(rows, RH), main = t.lemons[0];
  drawBox(0, 0, cols * CW, h, boxEdge(b, t));
  drawTag(b, t, CW * BOX_IN, 0, parts);  // over the border
  const after = CW * (BOX_IN + parts.key.length + parts.body.length);
  if (main.unread && !flipped) titleTxt("◉", after + CW, 0, unreadColor(main), null, 800);
  rows.forEach(({row: {lemon: l}, texts}, i) => {
    const y = RH * (i + 1);
    let at = BOX_IN + 1;  // under the key's letter
    listMarks.push({x: 0, y, w: cols * CW, h: RH, lemon: l});
    texts.forEach(([text, color, weight]) => { txt(text, CW * at, y, color, null, weight); at += text.length + 1; });
    if (flipped) otherPage(l, CW * at, (cols - 1.5) * CW, y);
  });
}

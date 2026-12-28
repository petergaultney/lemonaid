// The page draws one grove at a time: `here`, this one, or `away`, another being looked around
// (elsewhere.js). Each has its own data, zoom, search and selection, and answers for what can be done
// in it: jumping to a lemon, keeping a view, and changing anything.
const freshView = () => ({
  DATA: null, view: {x: 0, y: 0, k: 8}, zoomed: null, typed: "", raised: null,
  search: null,  // a `/` search under way, {text, found, elsewhere, chosen}
  pending: null,  // a tree's key under way, as `treeKey` holds it, with the block's digit where it began
  selecting: null, selectFrom: null,  // `Tab`'s select mode: `treeKey`'s state, or {partial} for a block number only begun, and the view it began in
  openTree: null,  // on a touch screen, the tree tapped open: {digit, key}
  layouts: {},  // by view ("grove", or a block's digit and how its labels are drawn), from layOut or layOutShort
});
const here = {
  ...freshView(), edits: true,
  jump: l => jumpHere(l), keepView: () => keepOwnView(), keptView: d => keptOwnView(d),
  write: (name, ...args) => window.pywebview.api[name](...args),
};
let away = null;
const active = () => away || here;
// Each of those names, on its own, is the shown grove's.
for (const name of Object.keys(freshView())) Object.defineProperty(globalThis, name, {
  configurable: true, get: () => active()[name], set: value => { active()[name] = value; },
});
// Does *act* to this grove, whichever is shown. It must not wait: the page is this grove's until it returns.
function inThisGrove(act) {
  const shown = away;
  away = null;
  try { return act(); } finally { away = shown; }
}

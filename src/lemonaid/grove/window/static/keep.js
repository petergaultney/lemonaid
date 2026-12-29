// What the menu does to another grove's lemon, tree or block while the page looks around there
// (elsewhere.js): open the lemon's page, or show it here, in a group chosen next.
const NO_GROUP = "\0no group";  // which no group can be called
const groupLabel = name => (name === NO_GROUP ? "no group (the packhouse, or block 0)" : name);
const AWAY_EDITS = {
  lemon: [["open", "o", "Open its page"], ["lemon", "p", "Pull into one of your groups…"]],
  tree: [["tree", "f", "Follow this tree in one of your groups…"]],
  block: [["block", "f", "Follow this block in one of your groups…"]],
};
const awayEditsFor = target => AWAY_EDITS[target.block ? "block" : target.channel ? "lemon" : "tree"];

// The lemon *target* is, or the first of its tree or block, with the IDs Python knows it by; null when it has none.
function seenThere({digit, key, channel}) {
  const b = DATA.blocks.find(b => b.digit === digit), t = b?.trees.find(t => (key ? t.key === key : t.lemons.length));
  const l = t?.lemons.find(l => !channel || l.channel === channel);
  return l ? {l, seen: {chosen: [l.channel, l.lemon_id || ""], tree: t.uid || "", block: b.uid || ""}} : null;
}
const awayEdit = (action, {there}) => (action === "open" ? jumpTo(there.l) : keepHere(action, there.seen));

async function keepHere(kind, seen) {
  const was = away, api = window.pywebview.api, got = await api.remote_offers(was.id, seen, kind);
  if (away !== was) return;
  if (got.problem) return toast(got.problem);

  askGroup([NO_GROUP, ...got.groups], async name => {
    const {said, done} = await api.remote_keep(was.id, seen, kind, name === NO_GROUP ? "" : name);
    toast(said, done ? "done" : "");
  });
}

// Asks for one of *names*, which typing narrows, or a new one when nothing is called that.
function askGroup(names, done) {
  dialog.innerHTML = '<div class="title">Which of your groups should it go in?</div><input id="answer" placeholder="type to narrow, or to name a new group" spellcheck="false"><div id="offers" style="max-height:50vh; overflow-y:auto"></div>'
    + '<div class="hint">↑ ↓ to choose · enter to pick · esc to cancel</div>';
  dialog.style.display = "block";
  const input = dialog.querySelector("#answer"), list = dialog.querySelector("#offers");
  let at = 0, shown = [];
  const choose = i => { if (shown[i]) { closeMenus(); done(shown[i][0]); } };
  const show = () => {
    shown = groupChoices(names, input.value.trim());
    at = Math.min(at, Math.max(0, shown.length - 1));
    list.innerHTML = shown.map(([, label], i) => `<div class="item${i === at ? " on" : ""}" data-at="${i}">${escaped(label)}</div>`).join("");
    list.querySelectorAll(".item").forEach(row => row.addEventListener("click", () => choose(Number(row.dataset.at))));
    list.querySelector(".on")?.scrollIntoView({block: "nearest"});
  };
  input.oninput = () => { at = 0; show(); };
  dialog.onkeydown = e => {
    if (!dialogOpen()) return;
    if (e.key === "Escape") closeMenus();
    else if (e.key === "Enter") choose(at);
    else if ((e.key === "ArrowDown" || e.key === "ArrowUp") && shown.length) { at = (at + (e.key === "ArrowDown" ? 1 : shown.length - 1)) % shown.length; show(); }
    else return;
    e.preventDefault(); e.stopPropagation();
  };
  show();
  input.focus();
}
function groupChoices(names, text) {
  const narrowed = names.filter(name => name.toLowerCase().includes(text.toLowerCase())).map(name => [name, groupLabel(name)]);
  return text && !names.includes(text) ? [...narrowed, [text, `New group: ${text}`]] : narrowed;
}

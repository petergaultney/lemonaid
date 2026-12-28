// Showing another grove's lemons here, from its block (elsewhere.js): `space` selects some, and `k` asks
// whether to keep them, or follow the tree or block of the one chosen, and then in which group here.
const NO_GROUP = "no group";

function toggleSelected() {
  const at = awayAt();
  if (!at) return;

  const {channel, lemon_id} = at.l;
  if (!away.selected.delete(channel)) away.selected.set(channel, lemon_id || "");
  draw();
}

// Asks for one of *items*, [value, label, why it can't be chosen], then calls *done* with its value; with
// *typed*, typing narrows them, or names a new one when nothing is called that.
function askFor(title, items, typed, done) {
  dialog.innerHTML = `<div class="title">${escaped(title)}</div>${typed ? '<input id="answer" placeholder="type to narrow, or to name a new group" spellcheck="false">' : ""}<div id="offers" style="max-height:50vh; overflow-y:auto"></div>`
    + '<div class="hint">↑ ↓ to choose · enter to pick · esc to cancel</div>';
  dialog.style.display = "block";
  dialog.tabIndex = -1;
  const input = dialog.querySelector("#answer"), list = dialog.querySelector("#offers");
  let at = 0, shown = [];
  const pick = value => { closeMenus(); done(value); };
  const show = () => {
    const text = (input?.value || "").trim();
    shown = keepChoices(items, text);
    at = Math.min(at, Math.max(0, shown.length - 1));
    list.innerHTML = shown.map(([, label, problem], i) => `<div class="item${i === at ? " on" : ""}" data-at="${i}">${escaped(label)}${problem ? `<div class="hint">${escaped(problem)}</div>` : ""}</div>`).join("");
    list.querySelectorAll(".item").forEach(row => row.addEventListener("click", () => choose(Number(row.dataset.at))));
    list.querySelector(".on")?.scrollIntoView({block: "nearest"});
  };
  const choose = i => { if (shown[i] && !shown[i][2]) pick(shown[i][0]); };
  if (input) input.oninput = () => { at = 0; show(); };
  dialog.onkeydown = e => {
    if (!dialogOpen()) return;
    if (e.key === "Escape") closeMenus();
    else if (e.key === "Enter") choose(at);
    else if ((e.key === "ArrowDown" || e.key === "ArrowUp") && shown.length) { at = (at + (e.key === "ArrowDown" ? 1 : shown.length - 1)) % shown.length; show(); }
    else return;
    e.preventDefault(); e.stopPropagation();
  };
  show();
  (input || dialog).focus();
}
function keepChoices(items, text) {
  const narrowed = items.filter(([, label]) => label.toLowerCase().includes(text.toLowerCase()));
  return text && !items.some(([, label]) => label === text) ? [...narrowed, [text, `New group: ${text}`, ""]] : narrowed;
}

async function keepHere() {
  const was = away, api = window.pywebview.api, at = awayAt();
  if (!at) return;

  const chosen = [was.id, {chosen: [was.channel, at.l.lemon_id || ""], selected: [...was.selected], tree: at.t.uid || "", block: at.b.uid || ""}];
  const got = await api.remote_offers(...chosen);
  if (away !== was) return;
  if (got.problem) { was.selected.clear(); draw(); return toast(got.problem); }

  askFor(got.title, got.offers, false, kind => askFor("Show it in which group here?", [NO_GROUP, ...got.groups].map(name => [name, name, ""]), true,
    async name => toast(await api.remote_keep(...chosen, kind, name === NO_GROUP ? "" : name))));
}

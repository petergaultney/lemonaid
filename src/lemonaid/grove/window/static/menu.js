// A right-click on a lemon, a tree or a block offers the terminal grove's select-mode edits, and so does
// choosing one from the keyboard after `Tab`; those that need an answer ask for it in a small dialog, and
// Python makes the change (window/edits.py). Each edit has the terminal's letter.
const menu = document.getElementById("menu"), dialog = document.getElementById("dialog");
const EDITS = [["rename", "r", "Rename…"], ["snooze", "s", "Snooze…"], ["archive", "a", "Archive"], ["pin", "p", "Pin or unpin"], ["group", "g", "Move to group…"], ["graft", "t", "To another lemon's tree…"], ["color", "c", "Recolor block…"], ["end", "n", "End lemon…"], ["end_tree", "w", "End with its whole tree…"]];
// A block's own edits: its number (the inbox's group order) or block 0, which a home group shares with
// the lemons in no group.
const BLOCK_EDITS = [["color", "c", "Recolor block…"], ["earlier", "e", "Earlier number"], ["later", "l", "Later number"], ["home", "h", "Make it the home block"]];
// A lemon shown from another grove is changed there.
const FAR_EDITS = [["look", "l", "Look around…"], ["remove", "x", "Remove from this view (x)"]];
const HOME_EDITS = [["home", "h", "Give its group back its own number"]];
const escaped = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
const menuOpen = () => menu.style.display === "block", dialogOpen = () => dialog.style.display === "block";
let menuItems = [], menuAt = 0, menuTarget = null;  // the open menu's edits, the highlighted one, and what they change

function closeMenus() {
  menu.style.display = "none"; dialog.style.display = "none";
  if (dialog.contains(document.activeElement)) document.activeElement.blur();  // a hidden field would still take keys
}
function said(text) { document.getElementById("msg").textContent = text || ""; }

// What a right-click is on: one lemon (a row of a list), a whole tree, or a block's ground.
// Whether *lemons* run on another grove, and which choices show them here, as they are drawn now.
const farPart = lemons => lemons.some(l => l.far) ? {far: true, shownBy: [...new Set(lemons.map(l => l.shown_by).filter(Boolean))].join("\n")} : {far: false};
function editTarget(h) {
  if (!h || !h.block) return null;
  if (h.lemon) return {digit: h.block.digit, key: h.tree.key, channel: h.lemon.channel, title: h.lemon.name || h.lemon.session, ...farPart([h.lemon])};
  if (h.tree) return {digit: h.block.digit, key: h.tree.key, channel: "", title: `${h.block.digit}${h.tree.letter} ${h.tree.label}`, ...farPart(h.tree.lemons || [])};
  if (h.ground && h.block.group) return {digit: h.block.digit, key: "", channel: "", title: h.block.group, block: true};
  if (h.ground && h.block.home) return {digit: h.block.digit, key: "", channel: "", title: h.block.home, block: true, home: true};
  return null;
}
// A block's menu has its own edits; a lemon's or a tree's has the rest.
const shortEdit = target => target.block && target.digit === zoomed ? [["short", "s", isShort(zoomed) ? "Full lists" : "Short labels"]] : [];
const editsFor = target => target.there ? awayEditsFor(target) : target.far ? FAR_EDITS : target.home ? [...shortEdit(target), ...HOME_EDITS] : target.block ? [...BLOCK_EDITS, ...shortEdit(target)] : EDITS.filter(([action]) => action !== "color");

function drawMenu() {
  menu.innerHTML = `<div class="title">${escaped(menuTarget.title)}</div>` + menuItems.map(([action, key, label], i) => {
    const at = label.toLowerCase().indexOf(key), shown = `${escaped(label.slice(0, at))}<span class="key">${escaped(label[at])}</span>${escaped(label.slice(at + 1))}`;
    return `<div class="item${i === menuAt ? " on" : ""}" data-action="${action}">${shown}</div>`;
  }).join("");
  menu.querySelectorAll(".item").forEach(item => item.addEventListener("click", () => choose(item.dataset.action)));
}
function showMenu(x, y, target) {
  if (!active().edits && !(target.there = seenThere(target))) return toast("Nothing stands there");

  menuTarget = target; menuItems = editsFor(target); menuAt = 0;
  drawMenu();
  menu.style.left = Math.min(x, innerWidth - 200) + "px"; menu.style.top = Math.min(y, innerHeight - 30 * menuItems.length - 40) + "px";
  menu.style.display = "block";
}
function choose(action) { menu.style.display = "none"; begin(action, menuTarget); }
// While the menu is open: an edit's letter, or ↑ ↓ and enter, chooses it; esc closes it.
function menuKey(e) {
  const by = menuItems.find(([, key]) => key === e.key.toLowerCase());  // shown capitalized, so Shift may be held
  if (by) return choose(by[0]);
  if (e.key === "ArrowDown" || e.key === "ArrowUp") { menuAt = (menuAt + (e.key === "ArrowDown" ? 1 : menuItems.length - 1)) % menuItems.length; return drawMenu(); }
  if (e.key === "Enter") return choose(menuItems[menuAt][0]);
  if (e.key === "Escape" || e.key === "Tab") menu.style.display = "none";
}

// `Tab` chooses from the keyboard, as the terminal grove's select mode does: a block's digit, then a
// tree's letter for its first lemon, `.s1` for another, `$` and a letter for the whole tree, or `#` for
// the block; a `,` before the letter of a tree that has one. The choice opens its menu beside it. A key
// that chooses nothing leaves select mode, so that the next one can't pick a tree.
function menuBeside(target, on) {
  const h = hits.find(on) || hits.find(h => h.block && h.block.digit === target.digit && h.ground), r = cv.getBoundingClientRect();
  showMenu(r.left + (h ? h.x + Math.min(h.w, 60) : 40), r.top + (h ? h.y + h.h : 40), target);
}
function selectKey(e) {
  if (MODIFIERS.includes(e.key)) return;
  const cancel = why => { selecting = away ? {} : null; draw(); said(away ? why : `${why}: selection cancelled`); };
  const was = selecting, b = zoomed && DATA.blocks.find(b => b.digit === zoomed), digit = /^[0-9]$/.test(e.key);
  if (!digit || was.letter) typed = "";  // only digits build a block's number
  if (e.key === "Tab" || e.key === "Escape") { selecting = null; return draw(); }
  // Alt may be how a layout types `#` or `$`, but with anything else it is a shortcut.
  if (e.metaKey || e.ctrlKey || (e.altKey && !/^[^a-z0-9]$/i.test(e.key))) return cancel("select mode takes no shortcuts");
  if (e.key === "Backspace") {  // a choice under way, then back to the view select mode began in, then out of it
    if (was.sigil || was.comma || was.letter || was.partial) selecting = {};
    else if (zoomed !== selectFrom) goTo(selectFrom);
    else selecting = null;
    return draw();
  }
  if (was.partial && !digit) return cancel(`no block ${was.partial}`);  // else it would pick from the block still shown
  if (digit && !was.letter && !was.comma) {
    const next = blockNumber(typed, e.key, DATA.blocks.map(b => b.digit));
    if (!next.begins || (next.fresh && was.partial)) return cancel(`no block ${next.fresh ? was.partial + e.key : next.typed}`);
    typed = next.typed;
    if (next.block) { selecting = {}; return zoomTo(next.block); }
    selecting = {partial: typed};
    return status();
  }
  if (!b) return cancel("type a block's digit first");

  selecting = {};
  if (e.key === "#" && !was.comma && (b.group || b.home)) return menuBeside({digit: b.digit, key: "", channel: "", title: b.group || b.home, block: true, home: !b.group}, () => false);
  if (was.letter && !was.number && !digit && ![".", "$"].includes(e.key)) return cancel("a tree's letter after a dot takes the lemon's place");
  const read = treeKey(was, e.key, lemonCounts(b), ".$");
  if (!read) return cancel("that key does nothing in select mode");
  if (read.refused) return cancel(read.refused);
  if (read.pending) { selecting = read.pending; return status(); }
  const t = b.trees.find(t => t.letter === read.choice.letter), l = read.choice.place === null ? null : t.lemons[read.choice.place];
  status();
  if (!l) return menuBeside({digit: b.digit, key: t.key, channel: "", title: `${b.digit}${t.letter} ${t.label}`, ...farPart(t.lemons)}, h => h.tree === t && !h.lemon);
  menuForLemon(b, t, l);
}
function menuForLemon(b, t, l) {
  if (away) { away.channel = l.channel; raiseMark(); draw(); }
  menuBeside({digit: b.digit, key: t.key, channel: l.channel, title: l.name || l.session, ...farPart([l])}, h => h.lemon === l);
}

function edit(action, target, answer) {
  closeMenus();
  active().write("edit", action, target.digit, target.key, target.channel, answer).then(said);
}

// Tossing can lose unsaved work, so it lists what it ends and tosses, and asks; No is highlighted when it
// opens, so `enter` alone cancels.
function confirmEnd(action, target, info) {
  dialog.innerHTML = `<div class="title">${escaped(info.what)}</div>`
    + `<div style="max-height:50vh; overflow-y:auto; white-space:pre-wrap">${info.lines.map(escaped).join("\n")}</div>`
    + '<div class="item on" data-no>No</div><div class="item" data-yes>Yes, end them</div><div class="hint">↑ ↓ to choose · enter to pick · y to end · n or esc to cancel</div>';
  dialog.style.display = "block";
  dialog.tabIndex = -1;
  dialog.focus();
  const yes = () => edit(action, target, info.confirm);
  const no = dialog.querySelector("[data-no]"), end = dialog.querySelector("[data-yes]");
  no.addEventListener("click", closeMenus);
  end.addEventListener("click", yes);
  let onYes = false;
  dialog.onkeydown = ev => {
    if (!dialogOpen()) return;
    ev.preventDefault(); ev.stopPropagation();
    if (ev.key === "ArrowUp" || ev.key === "ArrowDown") {
      onYes = !onYes;
      no.classList.toggle("on", !onYes);
      end.classList.toggle("on", onYes);
    }
    else if (ev.key === "y" || ev.key === "Y" || (ev.key === "Enter" && onYes)) yes();
    else if (["n", "N", "Enter", "Escape"].includes(ev.key)) closeMenus();
  };
}

async function begin(action, target) {
  if (target.there) return awayEdit(action, target);
  if (action === "short") return toggleShort(target.digit);
  if (action === "look") return lookFrom(target);
  if (action === "remove") return edit(action, target, target.shownBy);
  if (["archive", "pin", "earlier", "later", "home"].includes(action)) return edit(action, target, "");

  const info = await window.pywebview.api.edit_info(action, target.digit, target.key, target.channel);
  if (info.problem) return said(info.problem);
  if (action === "end" || action === "end_tree") return confirmEnd(action, target, info);

  const field = (value, hint) => `<input id="answer" value="${escaped(value)}" placeholder="${escaped(hint)}" spellcheck="false">`;
  const choices = list => list.map(([value, label]) => `<div class="item" data-value="${escaped(value)}">${escaped(label)}</div>`).join("");
  const body = {
    rename: field(info.name, "a name; empty clears a lemon's"),
    color: field(info.color, "#rrggbb or a name like teal; empty clears"),
    snooze: field("", info.syntax) + choices(info.presets),
    group: info.groups.length ? choices(info.groups.map(g => [g, g])) : "<div>No other group to move to.</div>",
    graft: info.trees.length ? field("", "type to narrow") + `<div style="max-height:50vh; overflow-y:auto">${choices(info.trees)}</div>` : "<div>No other tree to move to.</div>",
  }[action];
  const hint = action === "graft" ? "↑ ↓ to choose · enter to put it there · esc to cancel" : "enter to change · esc to cancel";
  dialog.innerHTML = `<div class="title">${escaped(info.what)}</div>${body}<div class="hint">${hint}</div>`;
  dialog.style.display = "block";
  dialog.querySelectorAll(".item").forEach(item => item.addEventListener("click", () => edit(action, target, item.dataset.value)));
  const input = dialog.querySelector("#answer"), items = [...dialog.querySelectorAll(".item")];
  if (input) { input.focus(); input.select(); }
  const shown = () => items.filter(item => item.style.display !== "none");
  let at = 0;  // among the trees the typing leaves, the one Enter picks
  const mark = () => {
    items.forEach(item => item.classList.toggle("on", item === shown()[at]));
    shown()[at]?.scrollIntoView({block: "nearest"});
  };
  if (action === "graft" && input) {
    input.oninput = () => {
      items.forEach(item => { item.style.display = item.textContent.toLowerCase().includes(input.value.trim().toLowerCase()) ? "" : "none"; });
      at = 0;
      mark();
    };
    mark();
  }
  dialog.onkeydown = ev => {  // kept from the page's own keys, which would act on them again
    if (!dialogOpen()) return;
    if (ev.key === "Escape") { ev.preventDefault(); ev.stopPropagation(); closeMenus(); }
    else if (action === "graft" && (ev.key === "ArrowDown" || ev.key === "ArrowUp") && shown().length) {
      ev.preventDefault(); ev.stopPropagation();
      at = (at + (ev.key === "ArrowDown" ? 1 : shown().length - 1)) % shown().length;
      mark();
    }
    else if (ev.key === "Enter" && input) {
      ev.preventDefault(); ev.stopPropagation();
      if (action !== "graft") edit(action, target, input.value.trim());
      else if (shown()[at]) edit(action, target, shown()[at].dataset.value);
    }
  };
}

cv.addEventListener("contextmenu", e => {
  e.preventDefault();
  closeMenus();
  const r = cv.getBoundingClientRect(), target = editTarget(hitAt(e.clientX - r.left, e.clientY - r.top));
  if (target) { hideCard(); showMenu(e.clientX, e.clientY, target); }
});
document.addEventListener("pointerdown", e => { if (menuOpen() && !menu.contains(e.target)) menu.style.display = "none"; }, true);

// `?` lists the keys of the view you're in; any key closes the list.
const help = document.getElementById("help"), helpOpen = () => help.style.display === "block";
function showHelp() {
  const rows = [
    ...(zoomed ? [["a letter", "jump to that tree's first lemon"], [".s1", "another lemon on tree s: 1 is the second, 0a the eleventh"], [". .", "back to this block's fit"], ["S", "short labels for this block, or its full lists again; . lists the reviewers short ones only count"], ["drag a tree", "move it within its block"], ["drag a bare tree", "move it, or off its block's ground to clear it"]]
      : [["a digit", "zoom into that block"], ["click a tree", "jump to its first lemon"], [".", "back to the grove's fit"], ["drag a block", "move it, or by its edge resize it; open ground too"]]),
    ["click a lemon's row", "jump to that lemon; on its other page, a PR number opens the PR"],
    ["right-click", "a lemon's, tree's or block's edits: rename, snooze, archive, pin, move to a group or another lemon's tree, end it or its whole tree; recolor a block"],
    ["tab", zoomed ? "choose from the keyboard: a letter, .s1, $ and a letter for the whole tree, or # for the block, with a , before a comma letter; then its edit's letter" : "choose from the keyboard: a block's digit first"],
    ...(window.groveKeys ? [[`${window.groveKeys.prefix} then g`, "switch groves, or the logo opens the picker: a letter or number picks one"]] : []),
    ["/", "search Brief-IDs, sessions and names, on connected groves too; ↑ ↓ choose, enter jumps, or opens a page there, and tab shows its block there"],
    [`hold ${flipKey}`, zoomed ? "each lemon's PRs, branch, model and context" : "each tree's mid-turn lemons, fullest context and latest report"],
    ["- +", "smaller or larger labels in this view"],
    ["\\", "show or hide the paths from parent lemons' trees to their children's"],
    [usageKey, "usage"],
    ["esc, backspace", zoomed ? "back to the grove" : "back to the terminal, as space does"],
    ["space", "back to the terminal; a floating window stays up"],
    ["T", "put the window back over the terminal that summoned it"],
    ["q", "close the window"],
  ];
  help.innerHTML = `<h1>Keys</h1><table>${rows.map(([k, what]) => `<tr><th>${escaped(k)}</th><td>${escaped(what)}</td></tr>`).join("")}</table>`;
  help.style.display = "block";
}

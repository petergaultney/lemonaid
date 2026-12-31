// A phone's edits of one lemon, the grove's own (window/edits.py), in a sheet from the bottom: opened
// by a lemon's page's edit button, or by holding a lemon in a list. What an edit did, or why it
// didn't, stays in the sheet until it is closed, since the grove's edits answer both in plain words;
// a call that failed outright goes to the server's log too.
(() => {
  const EDITS = [["rename", "Rename"], ["snooze", "Snooze"], ["pin", ""], ["group", "Move to group"], ["archive", "Archive"], ["end", "End lemon"], ["end_tree", "End with its whole tree"]];
  const HOLD_MS = 500, SLOP = 10;  // how long a hold is, and how far a finger may move while holding
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"})[c]);

  // The browser's TypeError is a request nothing answered, which may still have reached the grove.
  const failure = e => e instanceof TypeError ? `Couldn't reach the grove (${e.message}); check before trying again` : String(e);
  const ask = async (name, args) => {
    const r = await fetch(`api/${name}`, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(args)});
    if (!r.ok) throw new Error(`${name}: HTTP ${r.status} ${await r.text()}`);
    return r.json();
  };

  let sheet = null, closed = () => {};  // closed: what closing the sheet showing now runs
  const close = () => { if (sheet) sheet.hidden = true; const then = closed; closed = () => {}; then(); };
  const open = html => {
    if (!sheet) {
      sheet = document.createElement("div");
      sheet.id = "edits";
      sheet.addEventListener("click", e => { if (e.target === sheet || e.target.closest("[data-close]")) close(); });
      document.body.appendChild(sheet);
    }
    closed = () => {};
    sheet.innerHTML = `<div class="sheet">${html}</div>`;
    sheet.hidden = false;
    return sheet;
  };

  const say = (text, problem, then = () => {}) => {
    open(`<div class="said${problem ? " problem" : ""}">${esc(text)}</div><button class="quiet" data-close>OK</button>`);
    closed = then;
    if (problem && window.groveNote) window.groveNote("problem", {message: text});
  };

  async function make(action, lemon, answer, after) {
    let done;
    try { done = await ask("lemon_edit", [action, lemon.channel, answer]); } catch (e) { return say(failure(e), true); }
    say(done.said, false, () => after(done));
  }

  async function begin(action, lemon, after) {
    if (action === "pin" || action === "archive") return make(action, lemon, "", after);

    let info;
    try { info = await ask("lemon_edit_info", [action, lemon.channel]); } catch (e) { return say(failure(e), true); }
    if (info.problem) return say(info.problem, true);
    if (action === "end" || action === "end_tree") return sureToEnd(action, lemon, info, after);

    const field = (value, hint) => `<input value="${esc(value)}" placeholder="${esc(hint)}" spellcheck="false" autocapitalize="off" enterkeyhint="done">`;
    const choices = list => list.map(([value, label]) => `<button data-value="${esc(value)}">${esc(label)}</button>`).join("");
    const body = {
      rename: field(info.name, "a name; empty clears it"),
      snooze: choices(info.presets) + field("", info.syntax),
      group: info.groups.length ? choices(info.groups.map(g => [g, g])) : '<div class="said">No other group to move to.</div>',
    }[action];
    const label = EDITS.find(([a]) => a === action)[1];
    const s = open(`<div class="title">${esc(info.what)}</div>${body}`
      + (action === "group" ? "" : `<button class="go" data-go>${esc(label)}</button>`) + '<button class="quiet" data-close>Cancel</button>');
    const input = s.querySelector("input"), go = () => make(action, lemon, input.value.trim(), after);
    s.querySelectorAll("[data-value]").forEach(b => { b.onclick = () => make(action, lemon, b.dataset.value, after); });
    s.querySelector("[data-go]")?.addEventListener("click", go);
    if (input) input.onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); go(); } };
    if (action === "rename") { input.focus(); input.select(); }
  }

  // Tossing can lose unsaved work, so the sheet lists what it ends and tosses, and No comes first.
  function sureToEnd(action, lemon, info, after) {
    const s = open(`<div class="title">${esc(info.what)}</div>`
      + `<div class="said" style="white-space:pre-wrap">${info.lines.map(esc).join("\n")}</div>`
      + '<button class="go" data-close>No</button><button class="quiet" data-yes>Yes, end them</button>');
    s.querySelector("[data-yes]").onclick = () => make(action, lemon, info.confirm, after);
  }

  // *lemon* is {channel, name, pinned, unread}; *after({said, gone})* runs once what an edit did is read
  // and closed.
  window.groveEdit = (lemon, after = () => {}) => {
    const s = open(`<div class="title">${esc(lemon.name)}</div>`
      + `<button data-read>${lemon.unread ? "Mark read" : "Mark unread"}</button>`
      + EDITS.map(([action, label]) => `<button data-action="${action}">${action === "pin" ? (lemon.pinned ? "Unpin" : "Pin") : label}</button>`).join("")
      + '<button class="quiet" data-close>Cancel</button>');
    s.querySelector("[data-read]").onclick = async () => {
      let problem;
      try { problem = await ask("lemon_read", [lemon.channel, Boolean(lemon.unread)]); } catch (e) { return say(failure(e), true); }
      if (problem) return say(problem, true);
      close();
      after({said: "", gone: false});
    };
    s.querySelectorAll("[data-action]").forEach(b => { b.onclick = () => begin(b.dataset.action, lemon, after); });
  };

  // Holding another grove's lemon that a search found: pull it into a group here, one of this grove's, a
  // new one, or none. *grove* and *seen* name it for the grove (remote_groves/page.py).
  window.grovePull = async ({lemon, grove, seen}) => {
    let offered;
    try { offered = await ask("remote_offers", [grove, seen, "lemon"]); } catch (e) { return say(failure(e), true); }
    if (offered.problem) return say(offered.problem, true);

    const pull = async group => {
      let done;
      try { done = await ask("remote_keep", [grove, seen, "lemon", group]); } catch (e) { return say(failure(e), true); }
      say(done.said, !done.done);
    };
    const s = open(`<div class="title">Pull ${esc(lemon.name)} from ${esc(lemon.grove)} into</div>`
      + offered.groups.map(g => `<button data-group="${esc(g)}">${esc(g)}</button>`).join("") + '<button data-group="">No group</button>'
      + '<input placeholder="or a new group\'s name" spellcheck="false" autocapitalize="off" enterkeyhint="done"><button class="go" data-go>Pull into a new group</button><button class="quiet" data-close>Cancel</button>');
    const input = s.querySelector("input"), go = () => { if (input.value.trim()) pull(input.value.trim()); else input.focus(); };
    s.querySelectorAll("[data-group]").forEach(b => { b.onclick = () => pull(b.dataset.group); });
    s.querySelector("[data-go]").onclick = go;
    input.onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); go(); } };
  };
  // Holding one that is shown here: its own grove makes its other edits. Its `shown_by` names the choice
  // that shows it (remote_groves/selections.py's `Selection.id`), which removing it ends whole.
  const REMOVES = {tree: "Stop following its tree", block: "Stop following its block"};
  window.groveRemove = lemon => {
    const s = open(`<div class="title">${esc(lemon.name)}${lemon.grove ? ` on ${esc(lemon.grove)}` : ""}</div><button data-remove>${REMOVES[lemon.shown_by.split(":")[1]] || "Remove from this view"}</button><button class="quiet" data-close>Cancel</button>`);
    s.querySelector("[data-remove]").onclick = () => make("remove", lemon, lemon.shown_by, () => {});
  };

  // Holding a group in the list: rename it, recolor it, or delete it (its lemons stay), which asks
  // once more first. *after()* runs once what an edit did is read and closed.
  window.groveGroupEdit = (name, after = () => {}) => {
    const make = async (action, answer) => {
      let said;
      try { said = await ask("group_edit", [action, name, answer]); } catch (e) { return say(failure(e), true); }
      say(said, false, after);
    };
    const field = (kind, value, hint) => {
      const s = open(`<div class="title">${esc(name)}</div><input value="${esc(value)}" placeholder="${esc(hint)}" spellcheck="false" autocapitalize="off" enterkeyhint="done">`
        + `<button class="go" data-go>${kind}</button><button class="quiet" data-close>Cancel</button>`);
      const input = s.querySelector("input"), go = () => make(kind.toLowerCase(), input.value.trim());
      s.querySelector("[data-go]").onclick = go;
      input.onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); go(); } };
      input.focus();
      input.select();
    };
    const sure = info => {
      const s = open(`<div class="title">${esc(name)}</div><div class="said">Delete this group? ${info.members} lemon${info.members === 1 ? "" : "s"} in it will be left as they are.</div>`
        + '<button class="go" data-go>Delete</button><button class="quiet" data-close>Cancel</button>');
      s.querySelector("[data-go]").onclick = () => make("delete", "");
    };
    ask("group_edit_info", [name]).then(info => {
      if (info.problem) return say(info.problem, true);
      const s = open(`<div class="title">${esc(info.name)}</div><button data-action="rename">Rename</button><button data-action="color">Color</button><button data-action="delete">Delete</button><button class="quiet" data-close>Cancel</button>`);
      s.querySelector('[data-action="rename"]').onclick = () => field("Rename", info.name, "a new name");
      s.querySelector('[data-action="color"]').onclick = () => field("Color", info.color, "#rrggbb or a name like teal; empty clears");
      s.querySelector('[data-action="delete"]').onclick = () => sure(info);
    }).catch(e => say(failure(e), true));
  };

  // Holding anything that matches *marked* calls *held(element)* in place of the browser's own menu
  // for it, and the tap that ends the hold doesn't follow its link. Moving the finger, as to scroll,
  // isn't a hold.
  const hold = (marked, held) => {
    let timer = null, at = null, fired = false;
    const fire = el => { clearTimeout(timer); timer = null; fired = true; held(el); };
    document.addEventListener("pointerdown", e => {
      const el = e.target.closest(marked);
      fired = false;
      if (!el) return;
      at = [e.clientX, e.clientY];
      timer = setTimeout(() => fire(el), HOLD_MS);
    });
    document.addEventListener("pointermove", e => {
      if (timer && Math.hypot(e.clientX - at[0], e.clientY - at[1]) > SLOP) { clearTimeout(timer); timer = null; }
    });
    for (const end of ["pointerup", "pointercancel"]) document.addEventListener(end, () => { clearTimeout(timer); timer = null; });
    document.addEventListener("contextmenu", e => {  // Android's long press, and a right-click
      const el = e.target.closest(marked);
      if (!el) return;
      e.preventDefault();
      if (!fired) fire(el);
    });
    document.addEventListener("click", e => {
      if (!fired) return;
      fired = false;
      e.preventDefault();
      e.stopPropagation();
    }, true);
  };
  window.groveHold = held => hold("[data-hold]", held);
  // Holding the lemonaid icon opens the picker of groves to switch to (groves.js).
  hold("[data-groves]", () => window.grovePick());
})();

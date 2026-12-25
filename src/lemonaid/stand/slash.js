// The lemon's harness's commands, offered in a menu above its message box while the box starts with
// "/" (or "$", Codex's skills) and nothing else yet: Tab or Enter fills in the one marked, as does a
// tap, and the arrow keys move the mark. The harness runs a command only at the start of a message,
// so a "/" anywhere else is just text. After "/model ", the menu offers the models it takes.
(() => {
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"})[c]);
  document.head.insertAdjacentHTML("beforeend", `<style>
#slash { position:absolute; left:10px; right:10px; bottom:100%; z-index:5; max-height:40vh; overflow-y:auto; background:#161b24; border:1px solid #2d3442; border-radius:10px; box-shadow:0 -4px 16px #0008; }
#slash .cmd { display:flex; gap:8px; align-items:baseline; padding:6px 10px; cursor:pointer; white-space:nowrap; overflow:hidden; }
#slash .cmd.on { background:#2d3442; }
#slash .cmd b { font-family:var(--mono, monospace); color:#f2d94e; font-weight:600; }
#slash .hint { font-family:var(--mono, monospace); color:#7c8696; }
#slash .about { color:#aab3c2; overflow:hidden; text-overflow:ellipsis; flex:1; min-width:0; }
#slash .note { color:#c9a23a; font-size:11px; }
#slash .said { padding:6px 10px; color:#7c8696; }
@media (max-width: 760px) { #slash .cmd { padding:10px; } }
</style>`);

  // *box* is the message box; *load()* resolves to {commands, problem}, asked once, by the first
  // `warm()` or "/". Returns {warm}.
  window.groveSlash = (box, load) => {
    const menu = document.createElement("div");
    menu.id = "slash";
    menu.hidden = true;
    box.form.style.position = "relative";
    box.form.prepend(menu);
    let asked = null, shown = [], shownFor = null, at = 0, dismissed = "";  // shownFor: the word the menu matches
    const warm = () => asked ||= load().catch(e => ({commands: [], problem: String(e)}));

    // What is typed before the caret, while it is one word starting with "/" or "$" at the start, or
    // such a command and the start of its argument.
    const word = () => {
      const typed = box.value.slice(0, box.selectionStart);
      return box.selectionStart === box.selectionEnd && /^(?:[/$]\S*|\/\S+ +\S*)$/.test(typed) ? typed : null;
    };
    const close = () => { menu.hidden = true; shown = []; shownFor = null; };
    // Whether the menu still matches the box: a send empties the box, and the caret moves, with no
    // input event. A stale menu is closed or redrawn, and takes no key or tap.
    const current = () => {
      if (!menu.hidden && word() === shownFor) return true;

      show();
      return false;
    };
    const mark = i => {
      at = (i + shown.length) % shown.length;
      menu.querySelectorAll(".cmd").forEach((row, n) => row.classList.toggle("on", n === at));
      menu.querySelector(".cmd.on")?.scrollIntoView({block: "nearest"});
    };
    const fill = command => {
      const rest = box.value.slice(box.selectionStart).replace(/^\S*/, "");
      box.value = `${command.text} ${rest.trimStart()}`;
      const caret = command.text.length + 1;
      box.setSelectionRange(caret, caret);
      close();
      box.dispatchEvent(new Event("input"));  // the page keeps its draft and fits the box
      box.focus();
    };

    // The choices of the command *typed* names that match what follows it, as commands to fill in:
    // first the one typed in full, and last `default`, which stands for one with a line of its own.
    const choices = (commands, typed) => {
      const [name, start] = typed.split(/ +/), wanted = start.toLowerCase();
      const of = commands.find(c => c.text === name)?.choices || [];
      const names = c => [c.name, c.label, c.resolved].map(each => (each || "").toLowerCase());
      const rank = c => c.name === "default" ? 2 : names(c).some(each => each === wanted || each.endsWith(`/${wanted}`)) ? 0 : 1;
      const found = of.filter(c => names(c).some(each => each.includes(wanted)));
      return (wanted ? found.sort((x, y) => rank(x) - rank(y)) : found)
        .map(c => ({text: `${name} ${c.name}`, hint: "", about: [c.label, c.about].filter(Boolean).join(": "), note: ""}));
    };

    const show = async () => {
      const typed = word();
      if (typed === null || typed === dismissed) return close();

      dismissed = "";
      const {commands, problem} = await warm();
      if (word() !== typed) return;  // typed on while the list came

      const lower = typed.toLowerCase();
      const starts = commands.filter(c => c.text.toLowerCase().startsWith(lower))
        .sort((x, y) => x.text.length - y.text.length);  // the fewest keys left first
      const within = commands.filter(c => !c.text.toLowerCase().startsWith(lower) && c.text.toLowerCase().includes(lower.slice(1)));
      shown = typed.includes(" ") ? choices(commands, typed) : [...starts, ...within];
      shownFor = typed;
      if (!shown.length) {
        if (!problem) return close();

        menu.innerHTML = `<div class="said">${esc(problem)}</div>`;
        menu.hidden = false;
        return;
      }
      menu.innerHTML = shown.map((c, i) => `<div class="cmd" data-i="${i}"><b>${esc(c.text)}</b>`
        + (c.hint ? `<span class="hint">${esc(c.hint)}</span>` : "")
        + `<span class="about">${esc(c.about)}</span>`
        + (c.note ? `<span class="note">${esc(c.note)}</span>` : "") + "</div>").join("");
      menu.hidden = false;
      mark(0);
    };

    box.addEventListener("input", show);
    box.addEventListener("click", show);
    box.addEventListener("keyup", event => { if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) show(); });
    box.addEventListener("blur", () => setTimeout(() => { if (document.activeElement !== box) close(); }, 150));
    box.addEventListener("keydown", event => {
      if (menu.hidden || !shown.length || event.metaKey || event.ctrlKey || event.altKey) return;

      if (!["ArrowDown", "ArrowUp", "Tab", "Enter", "Escape"].includes(event.key) || !current()) return;

      const move = {ArrowDown: 1, ArrowUp: -1}[event.key];
      if (move) { event.preventDefault(); mark(at + move); return; }

      if ((event.key === "Tab" && !event.shiftKey) || event.key === "Enter") {
        event.preventDefault();
        event.stopImmediatePropagation();
        fill(shown[at]);
        return;
      }
      if (event.key === "Escape") { event.preventDefault(); dismissed = word(); close(); }
    });
    // A press on the menu keeps the box's focus, so a phone's keyboard stays up.
    menu.addEventListener("pointerdown", event => event.preventDefault());
    menu.addEventListener("click", event => {
      const row = event.target.closest(".cmd");
      if (row && current()) fill(shown[Number(row.dataset.i)]);
    });
    return {warm};
  };
})();

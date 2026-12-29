// The lemonaid logo and the chip naming the grove at the top left of the canvas, which open the grove picker (stand/groves.js), and
// the panel the picker opens for adding and editing groves, the canvas's own settings for them. The
// page's keys stay out of the panel while it is open (`grovesOpen`); Escape closes it.
(() => {
  const panel = document.getElementById("groves-panel");
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"})[c]);
  let editing = null;  // the address of the grove whose row shows its edit form ("" for the local window's own)
  let said = "";

  const draw = async () => {
    const {here, every, dot} = window.groveGroves;
    const me = here(), others = (await every()).filter(g => /^https?:/.test(g.url));
    const row = (g, mine) => editing === g.url
      ? `<form class="grove edit" data-url="${esc(g.url)}"><input name="name" value="${esc(g.name)}" spellcheck="false" aria-label="name"><input name="color" type="color" value="${esc(g.color)}" aria-label="color"><span class="url">${esc(g.url)}</span><span class="item" data-save>save</span>${mine || !g.saved ? "" : '<span class="item" data-remove>remove</span>'}<span class="item" data-cancel>cancel</span></form>`
      : `<div class="grove">${dot(g)}<span class="name">${mine ? "this grove: " : ""}<b>${esc(g.name)}</b> <span class="url">${esc(g.url)}</span></span>${mine ? "" : `<span class="item" data-go="${esc(g.url)}">switch</span>`}${g.url || mine ? `<span class="item" data-edit="${esc(g.url)}">edit</span>` : ""}</div>`;
    panel.innerHTML = `<h1>groves</h1>${[row(me, true), ...others.map(g => row(g, false))].join("")}`
      + '<form class="add"><input name="name" placeholder="name, such as home-server" spellcheck="false"><input name="url" placeholder="address, such as http://home-server:8770/" spellcheck="false"><span class="item" data-add>add</span></form>'
      + `<div class="said">${esc(said)}</div><div class="hint">The logo or the prefix and then g switches; esc closes.</div>`;
    panel.others = others;
  };

  const close = () => { panel.style.display = "none"; editing = null; said = ""; };
  const open = () => { panel.style.display = "block"; draw(); };
  window.grovesOpen = () => panel.style.display === "block";
  window.groveSettings = open;

  const saveEdit = async form => {
    said = await window.groveGroves.edit(form.dataset.url, form.elements.name.value, form.elements.color.value);
    if (!said) editing = null;
    draw();
  };
  const add = form => {
    said = window.groveGroves.add(form.elements.name.value, form.elements.url.value);
    draw();
  };
  panel.addEventListener("click", e => {
    const form = e.target.closest("form"), on = name => e.target.closest(`[data-${name}]`);
    if (on("go")) { const g = panel.others.find(o => o.url === on("go").dataset.go); close(); return window.groveGroves.go(g); }
    if (on("edit")) { editing = on("edit").dataset.edit; said = ""; return draw(); }
    if (on("save")) return saveEdit(form);
    if (on("remove")) { window.groveGroves.remove(form.dataset.url); editing = null; return draw(); }
    if (on("cancel")) { editing = null; return draw(); }
    if (on("add")) return add(form);
  });
  document.addEventListener("keydown", e => {
    if (!window.grovesOpen() || !["Escape", "Enter"].includes(e.key)) return;

    const form = e.key === "Enter" && e.target.closest && e.target.closest("#groves-panel form");
    if (e.key === "Enter" && !form) return;

    e.preventDefault();
    e.stopImmediatePropagation();
    if (!form) close();
    else if (form.classList.contains("add")) add(form);
    else saveEdit(form);
  }, true);

  for (const opener of [document.getElementById("logo"), document.getElementById("groves-chip")]) {
    opener.addEventListener("mousedown", e => e.stopPropagation());  // not a drag of the window by its top bar
    opener.addEventListener("click", e => {
      e.stopPropagation();  // not a tap on the top bar, which goes back to the whole grove on a touch screen
      if (window.grovePick) window.grovePick();
    });
  }
})();

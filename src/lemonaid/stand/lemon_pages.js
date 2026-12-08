// The chips at the top of a lemon's brief pane that swap the brief for one of its pages
// (docs/pages.md). A page runs in a sandboxed frame with an opaque origin, which the server's
// CSP header gives it too, so it can't reach this page, its storage or the grove's calls.
// The page chosen is kept per lemon in this browser; `?page=<name>` in the address picks one.
// A page whose current version no device has opened (the stand's `new`) is marked on its chip and
// on *tab* (the phone's brief button), which also counts the pages; *opened*(token, changed) tells
// the stand when this browser opens one.
window.grovePages = (channel, pane, chips, firstFrame, tab, opened) => {
  let frame = firstFrame;
  const key = `lemonaid-page:${channel}`;
  const asked = new URLSearchParams(location.search).get("page");
  let chosen = asked ?? (() => { try { return localStorage.getItem(key) || ""; } catch { return ""; } })();
  let pages = [], drawnList = "", waiting = "";
  const shown = new Set();  // versions opened here, until the stand's next view says so too
  const fresh = page => page.new && !shown.has(`${page.name}:${page.changed}`);
  const mark = () => {
    if (!tab) return;

    if (pages.length) tab.setAttribute("data-pages", String(pages.length));
    else tab.removeAttribute("data-pages");
    tab.classList.toggle("fresh", pages.some(fresh));
  };
  // A page loaded into a hidden pane (a phone's chat tab) lays itself out at no size; it loads once
  // the pane is shown.
  const load = (src, page) => {
    waiting = pane.clientWidth ? "" : src;
    if (waiting) return;

    if (frame.getAttribute("src") !== src) {
      if (frame.getAttribute("src") === null) frame.setAttribute("src", src);
      else {  // changing a loaded frame's src adds a back-history entry; a new frame's first load doesn't
        const next = frame.cloneNode(false);
        next.setAttribute("src", src);
        frame.replaceWith(next);
        frame = next;
      }
    }
    if (!fresh(page)) return;

    shown.add(`${page.name}:${page.changed}`);
    opened?.(page.token, page.changed);
    for (const each of chips.children) if (each.dataset?.page === page.name) each.classList.toggle("new", false);
    mark();
  };
  new ResizeObserver(() => { if (waiting) draw(); }).observe(pane);
  const choose = name => {
    chosen = name;
    try { localStorage.setItem(key, name); } catch {}
    draw();
  };
  const chip = (label, name, title, page) => {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = label;
    button.title = title;
    button.classList.toggle("on", name === chosen);
    if (page) {
      button.dataset.page = name;
      button.classList.toggle("page", true);
      button.classList.toggle("new", fresh(page));
    }
    button.addEventListener("click", () => choose(name));
    return button;
  };
  const draw = () => {
    const page = pages.find(p => p.name === chosen);
    chips.hidden = !pages.length;
    const alone = document.createElement("a");
    alone.className = "alone";
    alone.textContent = "open alone";
    alone.target = "_blank";
    alone.rel = "noopener";
    if (page) alone.href = `p/${page.token}/`;
    chips.replaceChildren(
      chip("brief", "", "the brief"),
      ...pages.map(p => chip(p.name, p.name, p.title, p)),
      ...(page ? [alone] : []),
    );
    pane.classList.toggle("paged", Boolean(page));
    frame.hidden = !page;
    mark();
    if (!page) return;

    load(`p/${page.token}/?v=${page.changed}`, page);  // a new `changed` is a replaced page: load it again
  };
  return {
    // Whether a plain click in the chat is on a link to the root of one of this lemon's pages, which it
    // then shows in place of the brief. Any other destination, or a modified click, goes on as a link.
    follow: event => {
      const link = event.target.closest && event.target.closest("#log a[href]");
      if (!link || event.defaultPrevented || event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return false;

      const url = new URL(link.href, location.href);
      const found = url.pathname.match(/^\/p\/([0-9a-f]{32})\/$/);
      const page = found && !url.search && !url.hash && pages.find(p => p.token === found[1]);
      if (!page) return false;

      choose(page.name);
      return true;
    },
    show: list => {
      const next = JSON.stringify(list || []);
      if (next === drawnList) return;

      drawnList = next;
      pages = list || [];
      draw();
    },
  };
};

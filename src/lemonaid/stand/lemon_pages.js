// The chips at the top of a lemon's brief pane that swap the brief for one of its pages
// (docs/pages.md): one row that scrolls sideways, and the page menu (page_menu.js) at its end. A page runs in a sandboxed frame with an opaque origin, which the server's
// CSP header gives it too, so it can't reach this page, its storage or the grove's calls.
// The page chosen is kept per lemon in this browser; `?page=<name>` in the address picks one.
// A page with a version or a lemon's answer no device has opened (the stand's `new`) is marked on its
// chip and on *tab* (the phone's brief button), which also counts the pages; *opened*(token, latest)
// tells the stand when this browser shows it. The page's own script (pages/comments/comments.js)
// reports whether someone is writing a comment, which keeps the version they have until they send or
// discard it, and which answer it has drawn, which is what makes an answer opened.
window.grovePages = (channel, pane, chips, firstFrame, tab, opened) => {
  let frame = firstFrame;
  const key = `lemonaid-page:${channel}`, SHEET = "lemonaid-comments-sheet";  // the comments sheet's height, which a page can't keep
  const asked = new URLSearchParams(location.search).get("page");
  let chosen = asked ?? (() => { try { return localStorage.getItem(key) || ""; } catch { return ""; } })();
  let pages = [], drawnList = "", waiting = "";
  const SILENT_MS = 1000;  // how long a loaded document has to say it has comments
  let said = {}, heard = false, plain = false, silence = 0;  // of the frame: its last report, whether it made any, whether its page loaded without one
  const shown = new Set();  // what was opened here, until the stand's next view says so too
  const row = document.createElement("div"), menu = window.grovePageMenu(pane);
  row.className = "row";
  chips.replaceChildren(row, menu.button, menu.dialog);
  let marked = [];  // the page chips as last drawn, in the row and in the menu
  const fresh = page => page.new && !shown.has(`${page.name}:${page.latest}`);
  const mark = () => {
    if (!tab) return;

    if (pages.length) tab.setAttribute("data-pages", String(pages.length));
    else tab.removeAttribute("data-pages");
    tab.classList.toggle("fresh", pages.some(fresh));
  };
  const address = page => `p/${page.token}/?v=${page.changed}`;  // a new `changed` is a replaced page: load it again
  const look = () => {
    const page = pages.find(p => p.name === chosen);
    if (!page || document.hidden || !pane.clientWidth || !fresh(page) || frame.getAttribute("src") !== address(page)) return;

    const drawn = said.answer ? `${page.changed}:${said.answer}` : page.changed;
    if (!said.off && (drawn !== page.latest || (said.answer === undefined && !plain))) return;

    shown.add(`${page.name}:${page.latest}`);
    opened?.(page.token, page.latest);
    for (const each of marked) if (each.dataset.page === page.name) each.classList.toggle("new", false);
    menu.button.classList.toggle("new", pages.some(fresh));
    mark();
  };
  const hear = report => {
    const held = said.writing;
    said = report;
    if (held && !said.writing) draw();
    look();
  };
  // A link can take the frame to a document without comments, which never says that a draft is gone.
  const listen = made => made.addEventListener("load", () => {
    if (made !== frame || made.getAttribute("src") === null) return;

    clearTimeout(silence);
    silence = setTimeout(() => { plain = !heard; hear({}); }, SILENT_MS);
    made.contentWindow.postMessage({lemonaidAsks: true}, "*");
    const sheet = (() => { try { return Number(localStorage.getItem(SHEET)); } catch { return 0; } })();
    if (sheet) made.contentWindow.postMessage({lemonaidSheet: sheet}, "*");
  });
  // A page loaded into a hidden pane (a phone's chat tab) lays itself out at no size; it loads once
  // the pane is shown.
  const load = src => {
    waiting = pane.clientWidth ? "" : src;
    if (waiting) return;

    if (frame.getAttribute("src") !== src) {
      if (said.writing && frame.getAttribute("src").split("?")[0] === src.split("?")[0]) return;

      clearTimeout(silence);
      said = {};
      heard = plain = false;
      if (frame.getAttribute("src") === null) frame.setAttribute("src", src);
      else {  // changing a loaded frame's src adds a back-history entry; a new frame's first load doesn't
        const next = frame.cloneNode(false);
        next.setAttribute("src", src);
        frame.replaceWith(next);
        frame = next;
        listen(frame);
      }
    }
    look();
  };
  listen(frame);
  new ResizeObserver(() => { if (waiting) draw(); else look(); reveal(); }).observe(pane);
  document.addEventListener("visibilitychange", look);
  window.addEventListener("message", event => {
    const sheet = Number(event.data?.lemonaidSheet);
    if (event.source === frame.contentWindow && sheet) { try { localStorage.setItem(SHEET, sheet); } catch {} }
    const report = event.data?.lemonaidComments;
    if (event.source !== frame.contentWindow || !report) return;

    clearTimeout(silence);
    heard = true;
    plain = false;
    const own = frame.getAttribute("src").startsWith(`p/${report.page}/`);  // not another page a link led to
    hear({writing: report.writing === true, ...(own ? {answer: report.answer, off: report.off === true} : {})});
  });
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
    button.dataset.choice = "";
    if (page) {
      button.dataset.page = name;
      button.classList.toggle("page", true);
      button.classList.toggle("new", fresh(page));
    }
    button.addEventListener("click", () => choose(name));
    return button;
  };
  const choices = () => [chip("brief", "", "the brief"), ...pages.map(p => chip(p.name, p.name, p.title, p))];
  // Scrolls the row, and only the row, until the chosen chip is in it.
  const reveal = () => {
    const on = [...row.children].find(each => each.classList.contains("on"));
    if (!on) return;

    const left = on.offsetLeft - row.offsetLeft;
    row.scrollLeft = Math.max(left + on.offsetWidth - row.clientWidth, Math.min(row.scrollLeft, left));
  };
  const draw = () => {
    const page = pages.find(p => p.name === chosen);
    chips.hidden = !pages.length;
    if (chips.hidden) menu.dialog.close();  // hidden while still modal, it would leave nothing to click
    const inRow = choices(), inMenu = choices();
    marked = [...inRow.slice(1), ...inMenu.slice(1)];
    row.replaceChildren(...inRow);
    menu.draw(page, inMenu);
    menu.button.classList.toggle("new", pages.some(fresh));
    reveal();
    pane.classList.toggle("paged", Boolean(page));
    frame.hidden = !page;
    mark();
    if (!page) return;

    load(address(page));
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

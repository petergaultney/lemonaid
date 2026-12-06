(() => {
  // Search as a history entry while it is open, so back closes it and stays on the list. No entry
  // is left behind: closing pops it, opening a result pops it before navigating, and a page
  // reached again on a search entry (back from another page) pops that stale entry at once.
  // *show* and *hide* change only what the page draws, never the history.
  //
  // The browser skips, on back, an entry pushed by a page that has had no tap or key press yet, and a
  // swipe does not count as one. Until then search is open without an entry (back leaves the page,
  // but Android's first back only hides the keyboard, which closes search; a back that does move the
  // page is undone with a forward, so the list stays where it was); the entry is added at the first
  // tap or key press.
  const create = (win, {isOpen, show, hide, note}) => {
    const marked = () => Boolean(win.history.state && win.history.state.find);
    const log = (what, detail = {}) => note(`find-${what}`, {open: isOpen(), marked: marked(), depth: win.history.length, hash: win.location.hash, ...detail});
    let waiting = false;
    win.addEventListener("popstate", () => {
      log("popstate");
      if (waiting && isOpen() && marked()) waiting = false;  // forward into an old search entry: it serves
      else if (waiting && isOpen()) { waiting = false; hide(); win.history.forward(); }  // back with no entry of ours: undo it
      else if (marked() && !isOpen()) show();
      else if (!marked() && isOpen()) hide();
    });
    win.addEventListener("pagehide", () => { log("pagehide"); if (isOpen()) hide(); });
    win.addEventListener("pageshow", e => {
      log("pageshow", {persisted: e.persisted});
      if (e.persisted && isOpen()) hide();
      if (!isOpen() && marked()) win.history.back();
    });
    // Activation counts toward an unskippable entry only if it came after the last back or forward.
    let fresh = win.navigator && win.navigator.userActivation ? win.navigator.userActivation.hasBeenActive : true;
    const push = () => { if (!marked()) win.history.pushState({find: true}, ""); };
    win.addEventListener("popstate", () => { fresh = false; });
    ["click", "keydown"].forEach(n => win.addEventListener(n, e => {
      if (e.isTrusted === false || e.key === "Escape") return;
      fresh = true;
      if (waiting) { waiting = false; if (isOpen()) push(); log("late-push"); }
    }, true));
    return {
      open: () => {
        log("open", {fresh});
        waiting = !fresh && !marked();
        if (fresh) push();
        show();
      },
      close: () => { log("close"); if (marked()) win.history.back(); else hide(); },
      // Navigate to *href* from the entry beneath the search's.
      leave: href => {
        log("leave");
        if (!marked()) { win.location.href = href; return; }

        const go = () => { win.removeEventListener("popstate", go); win.location.href = href; };
        win.addEventListener("popstate", go);
        win.history.back();
      },
    };
  };
  window.groveFindHistory = {create};
})();

// Landmarks in a lemon's chat: the message of yours that the top of the view follows, pinned over
// the log's top so you can see what the lemon there is answering, and a rail beside the log with a
// mark for each entry, evenly spaced in their order and drawn by kind (yours in the page's color),
// that widen around the part in view. Tapping the pin or a mark goes to its message; the rail's arrows
// go to your previous or next message, or the log's top or end.
(() => {
  // *spots* are the log's entries, oldest first, as {top, height, mine, kind} in its pixels; *view* is
  // the part shown, {top, height}. Each mark's *at* is its share of the rail, by its place in the
  // order rather than in the log, so long messages and folded tool calls leave no gaps; its *near*
  // is 2 for a message in view, 1 for one within a screen of it, else 0.
  const layout = (spots, view) => {
    const bottom = view.top + view.height;
    const near = s => s.top < bottom && s.top + s.height > view.top ? 2
      : s.top < bottom + view.height && s.top + s.height > view.top - view.height ? 1 : 0;
    return spots.map((s, i) => ({at: (i + 0.5) / spots.length, mine: s.mine, kind: s.kind, near: near(s)}));
  };
  // Your message before the view's top, or after it, as an index into *spots*; -1 if none.
  const SLACK = 8;  // a message the last jump left at the top isn't "after" it
  const mineBefore = (spots, view) => spots.findLastIndex(s => s.mine && s.top < view.top - SLACK);
  const mineAfter = (spots, view) => spots.findIndex(s => s.mine && s.top > view.top + SLACK);
  // Yours that the message at the view's top follows, or that message itself once scrolled partly
  // past; -1 when there's none, or when it starts in view, where it can be read.
  const pinnedAt = (spots, view) => {
    const top = spots.findLastIndex(s => s.top <= view.top + SLACK);
    const at = spots.findLastIndex((s, i) => s.mine && i <= top);
    return at < 0 || (at === top && spots[at].top >= view.top - SLACK) ? -1 : at;
  };
  const nearest = (marks, at) => marks.reduce((best, m, i) =>
    best < 0 || Math.abs(m.at - at) < Math.abs(marks[best].at - at) ? i : best, -1);

  const chevron = d => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${d}"/></svg>`;
  const ARROWS = {
    top: ["the top", "M6 12l6-6 6 6M6 18l6-6 6 6"],
    up: ["your previous message", "M6 15l6-6 6 6"],
    down: ["your next message", "M6 9l6 6 6-6"],
    end: ["the end", "M6 6l6 6 6-6M6 12l6 6 6-6"],
  };

  // *log* scrolls the entries, each a child `.entry` whose second class is its kind (`user`,
  // `lemon`, `tool`, `other`, ...); *pinned* and *rail*
  // are empty elements the page lays over it. *toEnd* goes to the end and follows it again.
  window.groveLandmarks = ({log, pinned, rail, toEnd}) => {
    const button = name => {
      const made = document.createElement("button");
      made.type = "button";
      made.className = name;
      made.title = made.ariaLabel = `to ${ARROWS[name][0]}`;
      made.innerHTML = chevron(ARROWS[name][1]);
      return made;
    };
    const area = document.createElement("div");
    area.className = "marks";
    const arrows = Object.fromEntries(Object.keys(ARROWS).map(name => [name, button(name)]));
    rail.replaceChildren(arrows.top, arrows.up, area, arrows.down, arrows.end);

    let entries = [], spots = [], marks = [];
    const view = () => ({top: log.scrollTop, height: log.clientHeight});
    const go = entry => {
      if (!entry) return;

      log.scrollTop = Math.max(0, entry.offsetTop - SLACK);
      entry.classList.add("landed");
      setTimeout(() => entry.classList.remove("landed"), 1200);
    };
    let pinnedEntry = null;
    const showPin = shown => {
      const at = pinnedAt(spots, shown), entry = entries[at];
      pinnedEntry = entry || null;
      pinned.hidden = at < 0 || !shown.height;
      if (pinned.hidden) return;

      const said = entry.querySelector(".body"), when = entry.querySelector(".who");
      pinned.querySelector(".who").textContent = when ? when.textContent : "you";
      pinned.querySelector(".text").textContent = said ? said.textContent.trim() : "";
    };
    // The marks' widths and the pin, as the log scrolls.
    const place = () => {
      const shown = view();
      rail.hidden = !shown.height || log.scrollHeight <= shown.height + 1;
      layout(spots, shown).forEach((m, i) => { if (marks[i]) marks[i].dataset.near = m.near; });
      arrows.up.disabled = mineBefore(spots, shown) < 0;
      arrows.down.disabled = mineAfter(spots, shown) < 0;
      showPin(shown);
    };
    // Every message's spot and mark, after the log is drawn again or changes height.
    const draw = () => {
      entries = [...log.querySelectorAll(":scope > .entry:not(.working)")];
      spots = entries.map(e => ({top: e.offsetTop, height: e.offsetHeight, mine: e.classList.contains("user"), kind: e.classList[1] || ""}));
      marks = layout(spots, view()).map(m => {
        const mark = document.createElement("i");
        mark.className = m.mine ? "mine" : m.kind;
        mark.style.top = `${m.at * 100}%`;
        return mark;
      });
      area.replaceChildren(...marks);
      place();
    };
    let queued = false;
    log.addEventListener("scroll", () => {
      if (queued) return;

      queued = true;
      requestAnimationFrame(() => { queued = false; place(); });
    });
    pinned.innerHTML = '<div class="who"></div><div class="text"></div>';
    pinned.addEventListener("click", () => go(pinnedEntry));
    area.addEventListener("click", event => {
      const box = area.getBoundingClientRect();
      if (!box.height) return;

      go(entries[nearest(layout(spots, view()), (event.clientY - box.top) / box.height)]);
    });
    arrows.up.addEventListener("click", () => go(entries[mineBefore(spots, view())]));
    arrows.down.addEventListener("click", () => go(entries[mineAfter(spots, view())]));
    arrows.top.addEventListener("click", () => { log.scrollTop = 0; });
    arrows.end.addEventListener("click", toEnd);
    return {draw};
  };
  window.groveLandmarks.layout = layout;
  window.groveLandmarks.mineBefore = mineBefore;
  window.groveLandmarks.mineAfter = mineAfter;
  window.groveLandmarks.nearest = nearest;
  window.groveLandmarks.pinnedAt = pinnedAt;
})();

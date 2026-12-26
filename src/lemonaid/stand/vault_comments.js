// The pages' comment panel (pages/comments/comments.js) on a vault note the reader shows
// (vault_reader.js), asking the stand's browser calls in place of a page's own requests. Spans go
// between the panel and the stand as spans of the note's text as the stand sends it, comments
// taken out (stand/note_threads.py): a thread's passage comes as one, and a new comment's goes
// back as one.
window.groveNoteComments = ({rendered, withoutFrontmatter}) => {
  const points = s => [...s].length;  // the stand counts code points, not UTF-16 units
  const units = (s, count) => [...s].slice(0, count).join("").length;
  const textNodes = within => {
    const found = [], walk = document.createTreeWalker(within, NodeFilter.SHOW_TEXT);
    for (let node = walk.nextNode(); node; node = walk.nextNode()) found.push(node);
    return found;
  };
  const placesIn = window.groveNotePlaces(markdown => {
    const shown = document.createElement("div");
    shown.innerHTML = rendered(markdown);
    return textNodes(shown).map(node => ({text: node.data, holder: node.parentNode}));
  });
  const MOVES = 3;  // times a comment is sent again to a note that changed as it was sent
  let latest = null;  // the places of the note text last asked about
  const placesOf = text => {
    if (latest?.text !== text) {
      const body = withoutFrontmatter(text);
      latest = {text, base: text.length - body.length, places: placesIn(body)};
    }
    return latest;
  };

  // The span of *text* that the characters *from* to *to* of the rendered note show.
  const sourceSpan = (text, from, to) => {
    const {base, places} = placesOf(text), found = places.source(from, to);
    if (!found) return null;

    const start = points(text.slice(0, base + found[0]));
    return {start, end: start + points(text.slice(base + found[0], base + found[1]))};
  };

  // The range of *within*, the rendered note, that shows the span *span* of *text*; null when the
  // markup hides it.
  const shownRange = (within, text, span) => {
    const {base, places} = placesOf(text), [from, to] = span.map(at => units(text, at) - base);
    const found = from >= 0 && to > from ? places.shown(from, to) : null;
    if (!found) return null;

    const [start, end] = found, range = document.createRange();
    let passed = 0, placed = 0;
    for (const node of textNodes(within)) {
      const after = passed + node.data.length;
      if (!placed && start < after) { range.setStart(node, start - passed); placed = 1; }
      if (placed && end <= after) { range.setEnd(node, end - passed); return range; }
      passed = after;
    }
    return null;
  };

  // Whether the span *start* to *end* of *text*, a note as it is now, shows the words *quote*.
  const showsAt = ({read: text, start, end}, quote) => {
    const {base, places} = placesOf(text), found = places.shown(units(text, start) - base, units(text, end) - base);
    const words = each => each.trim().split(/\s+/).join(" ");
    return start >= points(text.slice(0, base)) && found !== null && words(places.text.slice(...found)) === words(quote);
  };

  // Whether anyone has typed into a comment box of the panel.
  const writing = () => [...document.querySelectorAll("lemonaid-comments")]
    .some(host => [...host.shadowRoot.querySelectorAll("textarea")].some(each => each.value.trim()));
  // Whether anyone is about to: a new comment's box is open, or words of *within* are selected.
  const starting = within => {
    if ([...document.querySelectorAll("lemonaid-comments")].some(host => host.shadowRoot.querySelector("#draft textarea"))) return true;

    const selection = getSelection();
    return Boolean(selection && !selection.isCollapsed && within.contains(selection.anchorNode));
  };

  // Starts the panel on *within*, the rendered *note* found at *found*. *said* shows a line above
  // the note, and *changed* takes a note whose text is no longer what the page shows. Answers with a
  // function that takes the panel off.
  const start = async ({within, found, note, call, channel, said, changed}) => {
    const {start} = await import(new URL("comments.js", location.href));
    let current = note, held = false;  // whether the page still shows a text the note no longer has
    // The panel's id for each thread, kept across readings by window.groveThreadIds, and the
    // thread it stands for now, whose id is the key a reply goes to.
    let keys = new Map(), made = 0;
    const threads = () => {
      keys = window.groveThreadIds(keys, current.threads, () => `thread-${++made}`);
      return [...keys].map(([id, t]) => ({
        ...t, id, file: found.file, waiting: false, range: t.span && shownRange(within, current.text, t.span),
      }));
    };
    const read = async seen => {
      const now = await call("vault_note", [channel, found.vault, found.file]);
      if (now.problem) throw new Error(now.problem);
      if (now.text !== current.text) {
        if (writing() || starting(within)) {
          said("the note changed: it will show once you finish or clear your comment");
          held = true;
        } else changed(now);
        return {stamp: seen};
      }

      if (held) said("");  // it changed back
      held = false;
      current = now;
      return now.digest === seen ? {stamp: seen} : {stamp: now.digest, threads: threads()};
    };
    const place = range => {
      const lead = document.createRange();
      lead.setStart(within, 0);
      lead.setEnd(range.startContainer, range.startOffset);
      const quote = range.toString(), from = lead.toString().length;
      const span = sourceSpan(current.text, from, from + quote.length);
      return span ? {...span, quote, read: current.text} : {unplaced: true};
    };
    const ask = async (sent, seen) => {
      if (!sent) return seen ? read(seen) : {stamp: current.digest, threads: threads()};
      if (sent.unplaced) throw new Error("that passage can't be found in the note: select a little more or less of it");

      if (sent.thread && !keys.has(sent.thread)) throw new Error("that thread is gone from the note");

      const since = sent.since || {digest: current.digest, key: keys.get(sent.thread)?.id};
      const send = where => call("vault_comment", [channel, {
        vault: found.vault, file: found.file, ...where, ...(sent.do === "resolve" ? {resolve: true} : {body: sent.body}), confirmed: sent.name,
      }]);
      let answer = await send(sent.thread ? {thread: since.key} : {read: sent.read, start: sent.start, end: sent.end});
      // The note is another now, and the stand says where the passage seems to be in it.
      for (let tries = 0; answer.moved && tries < MOVES; tries++) {
        if (!showsAt(answer.moved, sent.quote)) throw new Error("that passage has changed in the note since you selected it: read the note again");

        const {read, start, end} = answer.moved;
        answer = await send({read, start, end});
      }
      if (answer.moved) throw new Error("the note keeps changing: send it again");
      if (answer.problem) throw new Error(answer.problem);

      said(answer.watched || sent.do === "resolve" ? "" : "nothing watches this note, so no lemon will see your comment");
      try {
        return await read("");
      } catch {
        return {stamp: current.digest};  // it was sent: the next poll shows it
      }
    };
    return start({
      file: found.file, pass: "owner", name: note.author, within, ask, place,
      begin: thread => ({digest: current.digest, key: keys.get(thread)?.id}),
      whole: "The whole note", settle: thread => thread.resolvable, named: true,
      lift: () => { const bar = document.querySelector("nav.tabs").getBoundingClientRect(); return bar.height ? innerHeight - bar.top : 0; },  // a phone's bottom bar stays usable
      holder: within.closest("#notepane"),  // hidden with the note, as on a phone's chat tab
      openers: [...within.closest("#notepane").querySelectorAll(".notebar .comments")],
    });
  };
  start.writing = writing;
  return start;
};

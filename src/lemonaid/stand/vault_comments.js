// The pages' comment panel (pages/comments/comments.js) on a vault note the reader shows
// (vault_reader.js), asking the stand's browser calls in place of a page's own requests. Spans go
// between the panel and the stand as spans of the note's text as the stand sends it, comments
// taken out (stand/note_threads.py): a thread's passage comes as one, and a new comment's goes
// back as one.
window.groveNoteComments = ({rendered, withoutFrontmatter}) => {
  const MARKS = ["\uE000", "\uE001"];
  const loose = text => text.trim().split(/\s+/).map(w => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("\\s+");
  const points = s => [...s].length;  // the stand counts code points, not UTF-16 units
  const units = (s, count) => [...s].slice(0, count).join("").length;
  // The rendered note's text with *body*, the note without its frontmatter, marked from *from* to *to*.
  const shownMarked = (body, from, to) => {
    const shown = document.createElement("div");
    shown.innerHTML = rendered(body.slice(0, from) + MARKS[0] + body.slice(from, to) + MARKS[1] + body.slice(to));
    return shown.textContent;
  };

  // Where in *text* the copy of *quote* shown at offset *at* of the rendered note is: the copy that,
  // marked in the source and rendered as the page renders it, shows whole and marked at *at*. A copy
  // the markup splits or hides (a link's address, a comment) never does, so it is never chosen.
  const sourceSpan = (text, quote, at) => {
    const body = withoutFrontmatter(text), base = text.length - body.length;
    const whole = new RegExp(`^${loose(quote)}$`);
    for (const m of body.matchAll(new RegExp(loose(quote), "g"))) {
      const seen = shownMarked(body, m.index, m.index + m[0].length);
      const from = seen.indexOf(MARKS[0]), to = seen.indexOf(MARKS[1]);
      if (from === at && to > from && whole.test(seen.slice(from + 1, to))) {
        const start = points(text.slice(0, base + m.index));
        return {start, end: start + points(m[0])};
      }
    }
    return null;
  };

  // The range of *within*, the rendered note, that shows the span *span* of *text*; null when the
  // markup hides or splits it.
  const shownRange = (within, text, span) => {
    const body = withoutFrontmatter(text), base = text.length - body.length;
    const [from, to] = span.map(at => units(text, at) - base);
    if (from < 0 || to <= from) return null;

    const seen = shownMarked(body, from, to);
    const start = seen.indexOf(MARKS[0]), end = seen.indexOf(MARKS[1]) - 1;
    if (start < 0 || end <= start) return null;

    const range = document.createRange(), walk = document.createTreeWalker(within, NodeFilter.SHOW_TEXT);
    let passed = 0, placed = 0;
    for (let node = walk.nextNode(); node && placed < 2; node = walk.nextNode()) {
      const after = passed + node.data.length;
      if (!placed && start < after) { range.setStart(node, start - passed); placed = 1; }
      if (placed && end <= after) { range.setEnd(node, end - passed); placed = 2; }
      passed = after;
    }
    return placed === 2 ? range : null;
  };

  // Starts the panel on *within*, the rendered *note* found at *found*. *said* shows a line above
  // the note, and *changed* takes a note whose text is no longer what the page shows. Answers with a
  // function that takes the panel off.
  return async ({within, found, note, call, channel, said, changed}) => {
    const {start} = await import(new URL("comments.js", location.href));
    let current = note;
    // The panel's id for each thread, kept across readings by window.groveThreadIds, and the
    // thread it stands for now, whose id is the key a reply goes to.
    let keys = new Map(), made = 0;
    const threads = () => {
      keys = window.groveThreadIds(keys, current.threads, () => `thread-${++made}`);
      return [...keys].map(([id, t]) => ({
        ...t, id, file: found.file, waiting: false, range: t.span && shownRange(within, current.text, t.span),
      }));
    };
    const writing = () => [...document.querySelectorAll("lemonaid-comments")]
      .some(host => [...host.shadowRoot.querySelectorAll("textarea")].some(each => each.value.trim()));
    const read = async seen => {
      const now = await call("vault_note", [channel, found.vault, found.file]);
      if (now.problem) throw new Error(now.problem);
      if (now.text !== current.text) {
        if (!writing()) changed(now);
        return {stamp: seen};
      }

      current = now;
      return now.digest === seen ? {stamp: seen} : {stamp: now.digest, threads: threads()};
    };
    const place = range => {
      const lead = document.createRange();
      lead.setStart(within, 0);
      lead.setEnd(range.startContainer, range.startOffset);
      const quote = range.toString();
      const span = sourceSpan(current.text, quote, lead.toString().length + quote.length - quote.trimStart().length);
      return span ? {quote, ...span} : {unplaced: true};
    };
    const ask = async (sent, seen) => {
      if (!sent) return seen ? read(seen) : {stamp: current.digest, threads: threads()};
      if (sent.unplaced) throw new Error("that passage can't be found as written in the note: select plain words, without bold or a link in them");

      if (sent.thread && !keys.has(sent.thread)) throw new Error("that thread is gone from the note");

      const since = sent.since || {digest: current.digest, key: keys.get(sent.thread)?.id};
      if (since.digest !== current.digest) {
        throw new Error("the note changed while you wrote: copy your comment, clear the box, read the note again and write it anew");
      }

      const where = sent.thread ? {thread: since.key} : {quote: sent.quote, start: sent.start, end: sent.end};
      const answer = await call("vault_comment", [channel, {
        vault: found.vault, file: found.file, digest: since.digest, ...where, body: sent.body, confirmed: sent.name,
      }]);
      if (answer.problem) throw new Error(answer.problem);

      said(answer.watched ? "" : "nothing watches this note, so no lemon will see your comment");
      try {
        return await read("");
      } catch {
        return {stamp: current.digest};  // it was sent: the next poll shows it
      }
    };
    return start({
      file: found.file, pass: "owner", name: note.author, within, ask, place,
      begin: thread => ({digest: current.digest, key: keys.get(thread)?.id}),
      whole: "The whole note", onWhole: false, settle: false, named: true,
      lift: () => { const bar = document.querySelector("nav.tabs").getBoundingClientRect(); return bar.height ? innerHeight - bar.top : 0; },  // a phone's bottom bar stays usable
      holder: within.closest("#notepane"),  // hidden with the note, as on a phone's chat tab
      openers: [...within.closest("#notepane").querySelectorAll(".notebar .comments")],
    });
  };
};

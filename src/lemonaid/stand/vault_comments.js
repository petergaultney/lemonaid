// The pages' comment panel (pages/comments/comments.js) on a vault note the reader shows
// (vault_reader.js), asking the stand's browser calls in place of a page's own requests. Spans go
// between the panel and the stand as spans of the note's text as the stand sends it, comments
// taken out (stand/note_threads.py): a thread's passage comes as one, and a new comment's goes
// back as one.
window.groveNoteComments = ({rendered, withoutFrontmatter}) => {
  const escaped = text => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const loose = text => text.trim().split(/\s+/).map(escaped).join("\\s+");
  // Inline markup the rendered note doesn't show: emphasis, code and strikethrough marks, a link's
  // opening bracket, and its closing bracket and address. As stand/note_spans.py.
  const EDGES = 3, EDGE_CHARS = "*_~`", LINK_CLOSE = "\\]\\([^()\\s]*\\)";
  // Markup that may come before the character *following*, leaving that character to it: no
  // character of the gap can also be *following*, so a match has one way through.
  const gap = following => {
    const chars = [..."*_~`["].filter(c => c !== following).map(escaped).join("");
    return `(?:[${chars}]${following === "]" ? "" : `|${LINK_CLOSE}`})*`;
  };
  // *text* as Markdown may write it: loose, with inline markup allowed between any two characters.
  const written = text => text.trim().split(/\s+/)
    .map((word, w) => [...word].map((char, at) => (w || at ? gap(char) : "") + escaped(char)).join(""))
    .join(`${gap(" ")}\\s+`);
  // *start* to *end* of *body*, then that span taking in markup characters around it, fewest first.
  const edged = (body, start, end) => {
    let before = 0, after = 0;
    while (before < EDGES && EDGE_CHARS.includes(body[start - before - 1] ?? " ")) before++;
    while (after < EDGES && EDGE_CHARS.includes(body[end + after] ?? " ")) after++;
    const spans = [];
    for (let back = 0; back <= before; back++) for (let on = 0; on <= after; on++) spans.push([start - back, end + on, back + on]);
    return spans.sort((x, y) => x[2] - y[2]);
  };
  const points = s => [...s].length;  // the stand counts code points, not UTF-16 units
  const units = (s, count) => [...s].slice(0, count).join("").length;
  const shownOf = html => { const shown = document.createElement("div"); shown.innerHTML = html; return shown; };
  // Two private-use characters in none of *texts*, to mark a span with.
  const freshMarks = (...texts) => {
    const used = new Set(texts.join("")), free = [];
    for (let point = 0xE000; free.length < 2; point++) if (!used.has(String.fromCharCode(point))) free.push(String.fromCharCode(point));
    return free;
  };
  // The rendered note's text with *body*, the note without its frontmatter, marked from *from* to
  // *to* with *marks*, and whether both marks show within the same element, so a comment there
  // splits no code, emphasis or link.
  const shownMarked = (body, from, to, marks) => {
    const shown = shownOf(rendered(body.slice(0, from) + marks[0] + body.slice(from, to) + marks[1] + body.slice(to)));
    const holder = mark => {
      const walk = document.createTreeWalker(shown, NodeFilter.SHOW_TEXT);
      for (let node = walk.nextNode(); node; node = walk.nextNode()) if (node.data.includes(mark)) return node.parentNode;
      return null;
    };
    const text = shown.textContent, start = holder(marks[0]);
    const once = mark => text.indexOf(mark) === text.lastIndexOf(mark);
    return {text, balanced: start !== null && start === holder(marks[1]) && once(marks[0]) && once(marks[1])};
  };

  // Where in *text* the copy of *quote* shown at offset *at* of the rendered note is: the copy that,
  // marked in the source and rendered as the page renders it, shows whole and marked at *at*, its
  // marks within the same element. A copy the markup splits or hides (a link's address, a comment)
  // never does, so it is never chosen. A copy with code or emphasis inside it may be; one that ends
  // inside them takes in the markup around it if that keeps the marks together.
  const sourceSpan = (text, quote, at) => {
    const body = withoutFrontmatter(text), base = text.length - body.length;
    const whole = new RegExp(`^${loose(quote)}$`);
    const plain = shownOf(rendered(body)).textContent, marks = freshMarks(body, plain);
    // marking must leave the rest of the note's text as it was: marks that change how the note
    // parses, as in a reference link's label, aren't in text a reader sees
    const unmarked = seen => seen.split(marks[0]).join("").split(marks[1]).join("") === plain;
    for (const m of body.matchAll(new RegExp(written(quote), "g"))) {
      for (const [from, to] of edged(body, m.index, m.index + m[0].length)) {
        const seen = shownMarked(body, from, to, marks);
        const shownFrom = seen.text.indexOf(marks[0]), shownTo = seen.text.indexOf(marks[1]);
        if (seen.balanced && unmarked(seen.text) && shownFrom === at && shownTo > shownFrom && whole.test(seen.text.slice(shownFrom + 1, shownTo))) {
          const start = points(text.slice(0, base + from));
          return {start, end: start + points(body.slice(from, to))};
        }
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

    const marks = freshMarks(body, shownOf(rendered(body)).textContent);
    const seen = shownMarked(body, from, to, marks).text;
    const start = seen.indexOf(marks[0]), end = seen.indexOf(marks[1]) - 1;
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

  // Whether anyone has typed into a comment box of the panel.
  const writing = () => [...document.querySelectorAll("lemonaid-comments")]
    .some(host => [...host.shadowRoot.querySelectorAll("textarea")].some(each => each.value.trim()));

  // Starts the panel on *within*, the rendered *note* found at *found*. *said* shows a line above
  // the note, and *changed* takes a note whose text is no longer what the page shows. Answers with a
  // function that takes the panel off.
  const start = async ({within, found, note, call, channel, said, changed}) => {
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
      if (sent.unplaced) throw new Error("that passage can't be found in the note: select words within one paragraph or bullet");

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
  start.writing = writing;
  return start;
};

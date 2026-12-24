// Where a place in a rendered note is in its Markdown, and back. *shownOf* renders Markdown to the
// pieces of text the reader shows, in order, each {text, holder} with the element it is in.
//
// A renderer doesn't say what it made of each character, so a place in the source is found by
// putting a mark there, rendering, and seeing where the mark shows. A mark counts only if the rest
// of the text shows as it did without it: in a link's address it shows nowhere, and against a code
// fence it changes how the note parses.
(() => {
  const WORD = 24;  // characters of a word looked for whole, before its one character is
  const EDGES = 3, EDGE_CHARS = "*_~`";  // markup a span may take in at each end, to split none
  const ENTITIES = {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;", "\u00a0": "&nbsp;"};

  const places = shownOf => {
    const read = markdown => {
      const pieces = shownOf(markdown);
      return {pieces, text: pieces.map(each => each.text).join("")};
    };
    // Private-use characters in none of *texts*.
    const freshMarks = (count, ...texts) => {
      const used = new Set(texts.join("")), free = [];
      for (let point = 0xE000; free.length < count; point++) if (!used.has(String.fromCharCode(point))) free.push(String.fromCharCode(point));
      return free;
    };

    // The places of one note's *body*.
    return body => {
      const plain = read(body).text, [mark, closing] = freshMarks(2, body, plain), known = new Map();
      // Where in the text shown the place *at* of the source shows, or null.
      const land = at => {
        if (!known.has(at)) {
          const seen = read(body.slice(0, at) + mark + body.slice(at)).text, found = seen.indexOf(mark);
          known.set(at, found >= 0 && seen.slice(0, found) + seen.slice(found + 1) === plain ? found : null);
        }
        return known.get(at);
      };
      // The one of *found*, in order, whose `from` lands on *target*. They land in the order they
      // are in, so half are ruled out by each that lands.
      const landingOn = (found, target) => {
        let low = 0, high = found.length;
        while (low < high) {
          const middle = (low + high) >> 1;
          let tried = null;
          for (let off = 0; off < high - low && tried === null; off++) {
            for (const i of off ? [middle + off, middle - off] : [middle]) {
              if (i >= low && i < high && land(found[i].from) !== null) { tried = i; break; }
            }
          }
          if (tried === null) return null;

          const at = land(found[tried].from);
          if (at === target) return found[tried];
          if (at < target) low = tried + 1; else high = tried;
        }
        return null;
      };
      // Where *text* may be written in the source, as spans of it: one character also as an entity
      // or after a backslash.
      const written = text => {
        const found = [];
        for (const way of text.length > 1 ? [text] : [text, ENTITIES[text]].filter(Boolean)) {
          for (let at = body.indexOf(way); at >= 0; at = body.indexOf(way, at + 1)) {
            if (text.length === 1 && body[at - 1] === "\\") found.push({from: at - 1, to: at + way.length});
            found.push({from: at, to: at + way.length});
          }
        }
        return found.sort((a, b) => a.from - b.from);
      };
      const word = at => {
        const [found] = plain.slice(at, at + WORD).match(/^[\p{L}\p{N}]*/u);
        return found || plain[at];
      };
      // The span of the source that shows the character `plain[at]`.
      const character = at => {
        const whole = word(at), found = whole.length > 1 ? landingOn(written(whole), at) : null;
        return found ? {from: found.from, to: found.from + 1} : landingOn(written(plain[at]), at);
      };
      // Whether marks at both ends of a span show within the same element, so a comment there
      // splits no code, emphasis or link.
      const balanced = (from, to) => {
        const {pieces, text} = read(body.slice(0, from) + mark + body.slice(from, to) + closing + body.slice(to));
        const holder = each => pieces.find(piece => piece.text.includes(each))?.holder;
        return text.replace(mark, "").replace(closing, "") === plain
          && holder(mark) !== undefined && holder(mark) === holder(closing);
      };
      // *from* to *to*, taking in the least markup around it that keeps its ends in one element. A
      // span no such markup does that for, such as one across two paragraphs, stays as it is.
      const whole = (from, to) => {
        let before = 0, after = 0;
        while (before < EDGES && EDGE_CHARS.includes(body[from - before - 1] ?? " ")) before++;
        while (after < EDGES && EDGE_CHARS.includes(body[to + after] ?? " ")) after++;
        const spans = [];
        for (let back = 0; back <= before; back++) for (let on = 0; on <= after; on++) spans.push([from - back, to + on, back + on]);
        const found = spans.length > 1 && spans.sort((x, y) => x[2] - y[2]).find(([start, end]) => balanced(start, end));
        return found ? found.slice(0, 2) : [from, to];
      };
      return {
        text: plain,
        // The span of the source that shows as `plain.slice(from, to)`, or null.
        source: (from, to) => {
          while (from < to && !plain[from].trim()) from++;
          while (to > from && !plain[to - 1].trim()) to--;
          if (from >= to) return null;

          const first = character(from), last = character(to - 1);
          return first && last ? whole(first.from, last.to) : null;
        },
        // Where the span *from* to *to* of the source shows, each end moved in to the first place a
        // mark can be put, or null.
        shown: (from, to) => {
          let start = null, end = null;
          for (let at = from; at <= to && start === null; at++) start = land(at);
          for (let at = to; at >= from && start !== null && end === null; at--) end = land(at);
          return end !== null && start < end ? [start, end] : null;
        },
      };
    };
  };
  if (typeof module !== "undefined") module.exports = {places};
  else window.groveNotePlaces = places;
})();

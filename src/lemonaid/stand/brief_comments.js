// The pages' comment panel (pages/comments/comments.js) on a lemon's brief, its comments kept in
// the brief file (stand/brief_comments.py). A passage goes to the stand, and comes back on a
// thread, as the block of the drawn brief it is in (a paragraph, bullet, heading, cell or code
// block) by that block's text, and where in that text it starts and ends, each run of whitespace
// counted as one space (stand/brief_passages.py). A new comment also carries what its words were
// selected in, from *shown()*: the brief, and the note's section when a Needs bullet draws them
// from one (stand/brief_asks.py), so the stand refuses it if they are in another by then. A comment
// on a note's words goes into that note, and *say* tells the reader when no lemon watches it. The
// cards lemonaid draws itself (pre.drawn) and the page's own buttons are no part of the file, so
// they hold no passage.
window.groveBriefComments = async ({within, call, channel, drawn, shown, say}) => {
  const first = await call("brief_threads", [channel]);
  if (first.problem || !first.comments) return () => {};

  const {start} = await import(new URL("comments.js", location.href));
  const BLOCKS = "p, li, h1, h2, h3, h4, h5, h6, td, th, pre, div";
  const element = node => node.nodeType === 1 ? node : node.parentElement;
  const added = node => Boolean(element(node)?.closest("pre.drawn, button, summary"));
  const blockOf = node => {
    const found = element(node)?.closest(BLOCKS);
    return found && within.contains(found) && found !== within ? found : null;
  };
  // A block's own text nodes, without those of a block inside it, such as a nested list's.
  const own = block => {
    const walk = document.createTreeWalker(block, NodeFilter.SHOW_TEXT, {acceptNode: node =>
      added(node) || blockOf(node) !== block ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT});
    const nodes = [];
    for (let node = walk.nextNode(); node; node = walk.nextNode()) nodes.push(node);
    return nodes;
  };
  // The block's text with whitespace collapsed, counted in code points as the stand counts it, and
  // for each of its characters the text node, offset and length it comes from (a space, the first
  // character of the run it stands for).
  const read = block => {
    const chars = [], where = [];
    let space = null;
    for (const node of own(block)) for (let i = 0; i < node.data.length;) {
      const char = String.fromCodePoint(node.data.codePointAt(i));
      if (/\s/.test(char)) space ??= chars.length ? [node, i, char.length] : null;
      else {
        if (space) { chars.push(" "); where.push(space); }
        space = null;
        chars.push(char); where.push([node, i, char.length]);
      }
      i += char.length;
    }
    return {text: chars.join(""), chars, where};
  };
  const blocks = () => [...within.querySelectorAll(BLOCKS)].filter(b => !added(b) && blockOf(b) === b);
  const once = text => blocks().map(read).filter(b => b.text === text);
  // The range a thread's passage is in, or null unless its block is drawn exactly once.
  const shownRange = where => {
    if (!where?.block) return null;

    const found = once(where.block);
    if (found.length !== 1 || where.end > found[0].where.length) return null;

    const [startNode, startAt] = found[0].where[where.start], [endNode, endAt, endLength] = found[0].where[where.end - 1];
    const range = document.createRange();
    range.setStart(startNode, startAt);
    range.setEnd(endNode, endAt + endLength);
    return range;
  };
  // Where the page shows the selection *range*, from its first to its last word character, or null
  // when that isn't within the text of one block the page draws only once.
  const selected = range => {
    const block = blockOf(range.startContainer);
    if (!block || added(range.startContainer)) return null;
    if (block !== blockOf(range.endContainer)) {  // as when a triple click ends at the start of the next block
      const past = range.cloneRange();
      past.setStartAfter(block);
      if (block.contains(range.endContainer) || past.toString().trim()) return null;
    }

    const {text, chars, where} = read(block);
    const inside = chars.map((char, n) => char !== " " && range.comparePoint(where[n][0], where[n][1]) >= 0
      && range.comparePoint(where[n][0], where[n][1] + where[n][2]) <= 0);
    const start = inside.indexOf(true), end = inside.lastIndexOf(true) + 1;
    return start < 0 || once(text).length !== 1 ? null : {block: text, start, end};
  };

  let current = first, keys = new Map(), made = 0;
  const stamp = () => `${current.digest}:${drawn()}`;  // a redrawn brief moves the passages
  const threads = () => {
    keys = window.groveThreadIds(keys, current.threads, () => `thread-${++made}`);
    return [...keys].map(([id, t]) => ({...t, id, file: "brief", waiting: false, range: shownRange(t.where)}));
  };
  const poll = async seen => {
    const now = await call("brief_threads", [channel]);
    if (now.problem) throw new Error(now.problem);

    current = now;
    return stamp() === seen ? {stamp: seen} : {stamp: stamp(), threads: threads()};
  };
  const answered = id => ({brief: current.brief, thread: keys.get(id)?.id});
  const ask = async (sent, seen) => {
    if (!sent) return seen ? poll(seen) : {stamp: stamp(), threads: threads()};
    if (sent.unplaced) throw new Error("select words within one paragraph, bullet, cell or code block that the brief has only once, not in the cards lemonaid draws: if they come from a linked note, open that note with 'read here' and comment there");
    if (sent.thread && !keys.has(sent.thread)) throw new Error("that thread is gone from the brief");

    const to = sent.thread ? sent.since || answered(sent.thread) : {brief: sent.brief, source: sent.source, where: sent.where};
    const answer = await call("brief_comment", [channel, {...to, ...(sent.do === "resolve" ? {resolve: true} : {body: sent.body}), confirmed: sent.name}]);
    if (answer.problem) throw new Error(answer.problem);

    say(answer.watched === false && sent.do !== "resolve" ? "nothing watches the note that part of the brief comes from, so no lemon will see your comment" : "");
    try {
      return await poll("");
    } catch {
      return {stamp: stamp()};  // it was sent: the next poll shows it
    }
  };
  return start({
    file: "brief", pass: "owner", name: first.author, within, ask,
    place: range => {
      const where = selected(range);
      const {brief, notes} = shown(), quote = range.toString();  // no *notes*: the brief changed as it was drawn
      const from = where && notes?.find(note => note.blocks.includes(where.block));
      return where && notes ? {where, brief, source: from ? from.id : "", quote} : {quote, unplaced: true};
    },
    begin: thread => thread && answered(thread),  // the thread as it was at the first keystroke
    whole: "The whole brief", settle: thread => thread.resolvable, named: true,
    lift: () => { const bar = document.querySelector("nav.tabs").getBoundingClientRect(); return bar.height ? innerHeight - bar.top : 0; },  // a phone's bottom bar stays usable
    holder: within.closest("#brief"),  // hidden with the brief, as on a phone's chat tab
    openers: [...document.querySelectorAll("button.briefcomments")],  // lemon.html: atop the brief, and a phone's bottom bar
  });
};

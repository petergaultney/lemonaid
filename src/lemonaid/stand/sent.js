(() => {
  // OpenClaw records a long message as its first several thousand characters and this marker; a
  // shorter prefix is a message that happens to end with the marker.
  const cutMarker = "\n...(truncated)...", shortestCut = 1000;
  // A lemon that reads files from disk gets a message's attachments as a list of their paths after
  // its text (attachments.py), which a terminal may record with its line breaks gone. Each path is
  // the attachment's folder, named for its id, and its name; only the last list, and only one made
  // wholly of such paths, comes off, so a list someone typed stays their text.
  const attachedPath = /^\/.*\/(\d{8}-\d{6}-[0-9a-f]{8})\/([^/\n]+)$/;
  // An OpenClaw lemon's list gives the folder once, then each file's place in it.
  const lent = /(?:^|\n)Attached files, in \/[^\n]*:\n((?:- \d{8}-\d{6}-[0-9a-f]{8}\/[^/\n]+(?:\n|$))+)\s*$/;
  const withoutAttached = text => {
    const borrowed = text.match(lent);
    if (borrowed) {
      const files = borrowed[1].trim().split("\n").map(line => line.slice(2).split("/"));
      return {text: text.slice(0, borrowed.index).trimEnd(), files: files.map(([id, name]) => ({name, id}))};
    }

    const at = text.search(/Attached files?:(?![\s\S]*Attached files?:)/);
    const listed = at < 0 ? [] : text.slice(at).replace(/^Attached files?:\s*/, "").split(/-\s+(?=\/)/);
    const paths = listed.map(each => each.trim()).filter(Boolean).map(path => path.match(attachedPath));
    if (!paths.length || listed[0].trim() || paths.some(found => !found)) return {text, files: []};

    return {text: text.slice(0, at).trimEnd(), files: paths.map(([, id, name]) => ({name, id}))};
  };
  // Compared without whitespace, since a terminal may record line breaks as spaces or not at all.
  const squeezed = text => text.replace(/\s+/g, "");
  // The sent text within a record, as whole words: a wrapper may come before or after it, but
  // "ok" isn't recorded by "look".
  const word = /[\p{L}\p{N}]/u;
  const within = (said, sent) => {
    const chars = [...squeezed(sent)];
    if (!chars.length) return true;

    const body = chars.map(c => c.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("\\s*");
    const before = word.test(chars[0]) ? "(?<![\\p{L}\\p{N}])" : "", after = word.test(chars.at(-1)) ? "(?![\\p{L}\\p{N}])" : "";
    return new RegExp(before + body + after, "u").test(said);
  };
  // A message the stand mailed comes with a header (store.py) before its text.
  const mailHeader = /^From: [^\n]*\n(?:[^\n]*\n)*?Sent: [^\n]*\n\n/;
  // *exact*: the record is the message and nothing else, as the stand must know before it drops
  // the only copy of a send it never heard back about; otherwise its whole words anywhere in it.
  const holds = (recorded, sent, exact = false) => {
    const said = withoutAttached(recorded).text;
    const head = said.endsWith(cutMarker) ? said.slice(0, -cutMarker.length).trimStart() : "";
    if (head.trim().length < shortestCut) {
      return exact ? squeezed(said.replace(mailHeader, "")) === squeezed(sent) : within(said, sent);
    }

    const whole = squeezed(sent), start = squeezed(head);
    return whole.length > start.length && whole.startsWith(start);
  };
  const said = entries => entries.filter(e => e.role === "user" || e.role === "other");
  // A send of files alone has no text to find in the record, so it is the record that names the
  // same files, in order: by upload id where both sides have one, since a name can be reused, else
  // by name. An exact record has no caption either.
  const fileNames = e => [...(e.files || []).map(([name, , id]) => ({name, id})), ...withoutAttached(e.text).files];
  const sameFiles = (e, files, exact) => {
    const had = fileNames(e);
    const same = had.length === files.length
      && had.every((f, i) => f.name === files[i].name && (!f.id || !files[i].id || f.id === files[i].id));
    return same && (!exact || !squeezed(withoutAttached(e.text).text.replace(mailHeader, "")));
  };
  const recordsSend = (e, p, exact = false) =>
    p.text.trim() ? holds(e.text, p.text, exact) : Boolean(p.files && p.files.length) && sameFiles(e, p.files, exact);
  const matching = (text, entries, exact = false, files = []) =>
    said(entries).filter(e => recordsSend(e, {text, files}, exact)).length;
  // Each pending send ({text, seen}, oldest first) takes the first record holding its text after
  // the *seen* that already did when it was sent, and each record is taken once: a record taken by
  // one send counts toward the *seen* of each later send it also holds, so the later one waits
  // for a record of its own. The sends still pending come back with their *seen* brought up to date.
  // A send still *sending*, or with a *check*, counts only an exact record, after its *exactly*
  // (its *seen* for those): if it fails, its text may be the only copy.
  const unrecorded = (pending, entries) => {
    const records = said(entries);
    const exact = p => Boolean(p.sending || p.check);
    const counted = p => exact(p) ? "exactly" : "seen";
    const holding = p => records.flatMap((e, i) => recordsSend(e, p, exact(p)) ? [i] : []);
    const left = pending.map(p => ({...p, seen: p.seen ?? 0, exactly: p.exactly ?? p.seen ?? 0}));
    return left.filter((p, at) => {
      const taken = holding(p)[p[counted(p)]];
      if (taken === undefined) return true;

      for (const later of left.slice(at + 1)) {
        if (holding(later).indexOf(taken) >= later[counted(later)]) later[counted(later)] += 1;
      }
      return false;
    });
  };
  // The [at, html] *items*, in the conversation's order, with each of *extra* before the first
  // item later than it; an item without a time stays where it is.
  const inTime = (items, extra) => {
    const left = [...extra].sort((a, b) => Date.parse(a[0]) - Date.parse(b[0]));
    return [...items.flatMap(item => {
      const t = Date.parse(item[0]), before = [];
      while (left.length && !Number.isNaN(t) && Date.parse(left[0][0]) < t) before.push(left.shift());
      return [...before, item];
    }), ...left];
  };
  // A send the page never heard back about (*check*: when it gave up) may have reached the lemon,
  // so its text waits for a read of the conversation *asked* after that: recorded there, it's gone
  // from *before* and never comes back to the *box*; not, it comes back once. Sends that came back
  // together share a *restored* note of the box they made and what was there before (*rest*);
  // each one recorded later leaves the box again only while the box is just as that note says,
  // since anything typed since is the user's.
  const checked = (before, left, box, asked) => {
    const kept = new Set(left.map(p => p.key));
    const made = (members, rest) => [...members.map(p => p.text), rest].filter(Boolean).join("\n");
    let text = box;
    const notes = new Map();  // a group's asked -> its note now, or null once the box isn't its own
    for (const p of before.filter(p => p.restored && !kept.has(p.key))) {
      const note = notes.has(p.restored.at) ? notes.get(p.restored.at) : p.restored;
      if (note === null || text !== note.box) { notes.set(p.restored.at, null); continue; }

      text = made(left.filter(q => q.restored && q.restored.at === note.at), note.rest);
      notes.set(note.at, {...note, box: text});
    }
    const back = left.filter(p => p.check && !p.restored && asked > p.check);
    const returned = back.length ? made(back, text) : text;
    const restored = {at: asked, box: returned, rest: text};
    return {
      pending: left.map(p => back.includes(p) ? {...p, restored}
        : p.restored && notes.get(p.restored.at) ? {...p, restored: notes.get(p.restored.at)} : p),
      box: returned,
      back: back.length > 0,
    };
  };
  // Whether an input that took the box from *was* to *box* (*how*: its inputType, or "load" for a
  // stored draft) is a keyboard putting back the message last sent (*last*: {text, at}, kept only
  // until the box's next edit): the whole message at once into an empty box, as the keyboard's
  // unfinished words, within *within* ms of the send. Typing, even a one-key reply, is insertText.
  const echoes = (was, box, how, last, at, within = 10 * 60 * 1000) =>
    Boolean(last && !was && (how === "insertCompositionText" || how === "load")
      && box.trim() && box.trim() === last.text.trim() && at - last.at < within);
  window.groveSent = {matching, unrecorded, checked, echoes, inTime, withoutAttached};
})();

// A plugin's key for a thread changes with every reply, but the comment panel keeps a reply being
// typed under the thread's id. So a thread keeps its id from one reading of the note to the next:
// by its key while that and its passage are unchanged, and after a reply by the one earlier thread
// with its first comment and passage. A thread that can't be told apart from another, or whose
// passage moved, gets a new id, so a draft is never sent to a different thread or passage.
(() => {
  const sameStart = t => {
    const first = t.comments[0] || {};
    return JSON.stringify([t.plugin, first.author, first.at, first.body]);
  };
  // a plugin's key may not cover its passage
  const samePassage = (a, b) => JSON.stringify(a.span || null) === JSON.stringify(b.span || null);

  // *before* maps each id to the thread it stood for; the answer maps each id to a thread of *now*.
  const threadIds = (before, now, fresh) => {
    const left = new Map(before), ids = new Map(), unmatched = [];
    for (const t of now) {
      const kept = [...left].find(([, was]) => was.id === t.id);
      if (!kept) unmatched.push(t);
      else if (samePassage(kept[1], t)) ids.set(kept[0], t);
      else ids.set(fresh(), t);  // the same thread, moved: neither it nor its old id is matched again
      if (kept) left.delete(kept[0]);
    }
    const like = t => [...left].filter(([, was]) => sameStart(was) === sameStart(t) && samePassage(was, t));
    const claims = new Map(unmatched.map(t => [t, like(t).map(([id]) => id)]));
    for (const t of unmatched) {
      const [only, ...more] = claims.get(t);
      const rivals = unmatched.filter(o => o !== t && claims.get(o).includes(only));
      if (only && !more.length && !rivals.length) {
        ids.set(only, t);
        left.delete(only);
      } else ids.set(fresh(), t);
    }
    return new Map([...ids].sort(([, a], [, b]) => now.indexOf(a) - now.indexOf(b)));
  };
  if (typeof module !== "undefined") module.exports = {threadIds};
  else window.groveThreadIds = threadIds;
})();

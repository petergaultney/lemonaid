(() => {
  // The phone's lemon search. *ask* resolves to the matching channels, best first. Only the latest
  // text's answer is kept, and `best` waits for it, so Go never opens a lemon for an earlier text.
  const create = (ask, changed) => {
    let latest = 0, found = [], waiting = false, settled = Promise.resolve();
    const type = text => {
      const mine = ++latest;
      waiting = true;
      changed();
      settled = ask(text).catch(() => []).then(channels => {
        if (mine !== latest) return;

        found = channels;
        waiting = false;
        changed();
      });
    };
    const best = async () => {
      let seen;
      do { seen = latest; await settled; } while (seen !== latest);
      return found[0] || "";
    };
    const close = () => { latest++; found = []; waiting = false; changed(); };
    return {type, best, close, found: () => found, waiting: () => waiting};
  };
  window.groveFind = {create};
})();

// What was typed and not sent, kept in *storage* under *key*. The text of the message just sent is
// never kept: an Android keyboard can put a sent message's text back into the emptied box, and a
// draft saved from that comes back as the box's contents on every later visit.
(() => {
  window.groveDraft = (storage, key) => {
    let sent = "";
    return {
      keep: value => {
        const resurrected = value && value.trim() === sent.trim();
        if (value && !resurrected) sent = "";  // typing something else ends the guard
        try {
          if (value && !resurrected) storage.setItem(key, value);
          else storage.removeItem(key);
        } catch {}
      },
      read: () => { try { return storage.getItem(key) || ""; } catch { return ""; } },
      sent: text => { sent = text; },
      edited: () => { sent = ""; },  // a paste or drop is deliberate, never the keyboard's doing
    };
  };
})();

// A lemon page's way to save for its lemon (docs/pages.md). Load it as
// <script src="_lemonaid/page.js"></script> from the page's top folder.
//   await page.save(key, value)    keep value, as JSON, under key
//   await page.submit(key, value)  the same, and tell the lemon its page saved something
//   await page.load(key)           what was saved under key, or null
(() => {
  const base = new URL(".", document.currentScript.src);
  const at = key => new URL(`state/${encodeURIComponent(key)}`, base);
  const post = async (key, value, notify) => {
    const r = await fetch(at(key) + (notify ? "?notify=1" : ""), {
      method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(value),
    });
    if (!r.ok) throw new Error(`page.save ${key}: ${r.status} ${await r.text()}`);
  };
  window.page = {
    save: (key, value) => post(key, value, false),
    submit: (key, value) => post(key, value, true),
    load: async key => {
      const r = await fetch(at(key));
      if (r.status === 404) return null;
      if (!r.ok) throw new Error(`page.load ${key}: ${r.status} ${await r.text()}`);
      return r.json();
    },
  };
})();

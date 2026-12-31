// The grove's counts by status in a wide screen's title bar, as the grove's own bar has them
// (attention.js). A page asks every few seconds rather than hold a second stream open: a browser
// holds only six connections to one server.
(() => {
  const EVERY_MS = 5000;
  const wide = matchMedia("(min-width: 761px)");
  addEventListener("DOMContentLoaded", () => {
    const bar = document.querySelector("body > header");
    if (!bar) return;

    const counts = document.createElement("span");
    counts.className = "attention";
    bar.insertBefore(counts, bar.querySelector("#edit, .icon"));
    const ask = async () => {
      if (!wide.matches || document.hidden) return;

      try {
        const r = await fetch("api/attention", {method: "POST", headers: {"Content-Type": "application/json"}, body: "[]"});
        if (!r.ok) throw new Error(`attention: HTTP ${r.status}`);
        counts.innerHTML = window.attentionChips(await r.json());
      } catch (e) {
        if (window.groveNote) window.groveNote("problem", {message: String(e)});
      }
    };
    ask();
    setInterval(ask, EVERY_MS);
    addEventListener("visibilitychange", ask);
    wide.addEventListener("change", ask);
  });
})();

// Another grove's lemon, opened in this window, and the way back from it. The page it opens is marked as
// visited (groves.js), so going up from it returns to the grove it was opened from, rather than to
// the lemon's own; the browser's Back returns to the block or group.
(() => {
  const SECONDS = 5;  // for another grove to answer before its page opens
  // Whether this device can open a page: its grove is asked for its icon first, which needs no pairing, as a page
  // that can't load would leave a desktop window as it was without a word.
  const answers = async page => {
    try { await fetch(new URL("icon.svg", page), {mode: "no-cors", cache: "no-store", signal: AbortSignal.timeout(SECONDS * 1000)}); return true; }
    catch { return false; }
  };
  // A page over HTTPS may not ask one over HTTP, only go to it.
  const askable = page => location.protocol !== "https:" || page.startsWith("https:");
  // Opens *asked*, a lemon's page on another grove or its channel here, at the first of its grove's addresses
  // (remote_groves/opening.py) that answers, else one that can't be asked: "" once it is on its way, else why not.
  window.groveVisit = async (asked, go = to => { location.href = to; }) => {
    const {call, base, visiting} = window.groveGroves;
    let known;
    try { known = await call("remote_visit", [asked]); } catch (error) { return `Can't open that lemon: ${error.message || error}`; }
    if (known.problem) return known.problem;

    const pages = known.pages.filter(base);
    let found = "";
    for (const at of pages.filter(askable)) if (await answers(at)) { found = at; break; }
    found = found || pages.find(at => !askable(at)) || "";
    if (!found) return `This device can't open ${pages.map(at => new URL(at).host).join(" or ")}: it can't reach it, or doesn't trust its certificate. Trust that grove's ca.crt here, or connect to it with --also and an address this device can open`;

    // The lemon the prefix key pressed twice goes back to from this grove (prefix.js).
    try { if (known.channel) localStorage.setItem("lemonaid-last-lemon", `?${new URLSearchParams({channel: known.channel})}`); } catch {}
    window.groveLeaving = true;  // the canvas keeps its place in history (shim.js)
    go(visiting(found, pages));
    return "";
  };

  window.groveVisited = Boolean(history.state && history.state.visited);
  // Up from a visited lemon: to the whole grove it was visited from, whose address the mark carries, in this page's
  // place. Back would show the block or group it was opened from, and a window opened only for the visit has none.
  window.groveVisitReturn = toGrove => {
    const from = history.state && history.state.visited;
    if (typeof from === "string") location.replace(from);
    else window.groveReturn(toGrove);
  };
  // Back to the page this one was opened from, past any entry of this page's own, such as an open note's; or
  // *otherwise*, when the browser has none or it hasn't answered in *seconds*, while this page stays.
  window.groveReturn = (otherwise, seconds = SECONDS) => {
    if (history.length < 2) return otherwise();

    // On a phone, its group's entry shares this document until up.js loads it.
    const again = () => { if (location.pathname.endsWith("/lemon")) history.back(); else stop(); };
    const stop = () => { clearTimeout(fallback); removeEventListener("popstate", again); };
    const fallback = setTimeout(() => { stop(); otherwise(); }, seconds * 1000);
    addEventListener("popstate", again);
    addEventListener("pagehide", stop, {once: true});
    history.back();
  };
})();

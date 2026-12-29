// On a phone, the browser's back from a lemon's page goes to its group's list, so another lemon of
// the group is one back-press away however the page was opened. A page opened from the groups
// (which flag it, `VIA`) already has them beneath it; one opened any other way (a notification, a
// link) gets the groups put beneath it, but for one visited from another grove, whose page is beneath it. The desktop browser's lemon page goes back to the grove, as before.
(() => {
  const KEPT = "lemonaid-groups", OPEN = "lemonaid-group";  // groups.html's
  const named = b => b.group || b.home || "packhouse";
  const phone = matchMedia("(max-width: 760px)").matches;
  // Back to the group's entry, which shares this document: load that URL's page. Needed on every
  // load, since a reload keeps the entries but not this listener.
  addEventListener("popstate", () => { if (!location.pathname.endsWith("/lemon")) location.reload(); });
  const VIA = "lemonaid-via-groups";  // groups.html sets it when a lemon is opened from the list or bar
  const from = document.referrer ? new URL(document.referrer) : null;
  const fromGrove = from && from.origin === location.origin && from.pathname.endsWith("/grove");
  let viaList = false;
  try { viaList = sessionStorage.getItem(VIA) !== null; sessionStorage.removeItem(VIA); } catch {}
  if (viaList) history.replaceState({lemonGroup: "on"}, "");

  if (!phone || window.groveVisited || fromGrove || viaList || (history.state && history.state.lemonGroup)) return;

  // The group of this lemon: the one last open in this tab if it holds the lemon, else the first
  // that does, else the one last open; with none known, the list of groups.
  const groupOf = channel => {
    try {
      const open = sessionStorage.getItem(OPEN);
      const holding = JSON.parse(localStorage.getItem(KEPT)).data.blocks
        .filter(b => b.trees.some(t => t.lemons.some(l => l.channel === channel))).map(named);
      return holding.includes(open) ? open : holding[0] || open;
    } catch { return null; }
  };
  const group = groupOf(new URLSearchParams(location.search).get("channel") || "");
  const here = location.href;
  history.replaceState({lemonGroup: "under"}, "", new URL(group ? `groups#group=${encodeURIComponent(group)}` : "groups", here));
  history.pushState({lemonGroup: "on"}, "", here);
})();

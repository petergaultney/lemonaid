// A phone page's bottom bar: the lemonaid button, then as many lemons as the screen is wide enough
// for, the pinned ones in the inbox's order and then the ones that last had a message. The page puts
// a <nav id="nav"> last in its body and draws into it.
(() => {
  const RECENT = "lemonaid-recent";  // the bar's unpinned places, by channel, on this device
  const SLOT = 88;  // a bar button's narrowest, with its gap
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"})[c]);

  const placed = () => { try { return JSON.parse(localStorage.getItem(RECENT)) || []; } catch { return []; } };
  const place = channels => { try { localStorage.setItem(RECENT, JSON.stringify(channels)); } catch {} };

  // Each unpinned lemon keeps its place while it is among them, so a lemon that newly has a message
  // takes the place of the one that has gone longest without. A pinned lemon the grove doesn't show
  // takes no place.
  const lemons = (blocks, pins, count) => {
    const all = blocks.flatMap(b => b.trees.flatMap(t => t.lemons));
    const pinned = pins.flatMap(channel => all.filter(l => l.channel === channel)).slice(0, count);
    const room = count - pinned.length;
    const recent = all.filter(l => !pins.includes(l.channel)).sort((x, y) => y.updated - x.updated).slice(0, room);
    const before = placed();
    const kept = Array.from({length: room}, (_, i) => recent.find(l => l.channel === before[i]) || null);
    const newcomers = recent.filter(l => !kept.includes(l));
    const places = kept.map(l => l || newcomers.shift() || null);
    place(places.map(l => l ? l.channel : ""));
    return [...pinned, ...places];
  };

  // The grove another grove's lemon runs on, in its color; "" for one of this grove's own.
  const chip = l => {
    if (!l.grove) return "";

    const {color, ink} = window.groveGroves.chipOf(l);
    return `<span class="of" style="background:${esc(color)};color:${esc(ink)}">${esc(l.grove)}</span>`;
  };

  // *home* says where the lemonaid button goes (prefix.js's `groveKey`), or "" when nowhere, which dims it.
  const draw = (blocks, pins, home) => {
    const shown = lemons(blocks, pins, Math.max(2, Math.min(7, Math.floor((innerWidth - 80) / SLOT))));
    const buttons = shown.map(l => !l ? "<span></span>"
      : l.bookmark ? `<span class="lemon bookmark" title="a bookmarked terminal"><span class="label">${esc(l.name)}</span></span>`
      : `<a class="lemon${l.unread ? " new" : ""}${l.far ? " far" : ""}" href="lemon?channel=${encodeURIComponent(l.channel)}" data-channel="${esc(l.channel)}" data-hold style="--status:${window.groveStatuses.fill(l.status) || "transparent"}">${l.working ? '<i class="busy" title="mid-turn"></i>' : ""}${l.unread ? `<i class="badge" title="unread" style="background:${esc(l.fresh)}"></i>` : ""}<span class="label">${esc(l.emoji)}${esc(l.name)}</span>${chip(l)}</a>`);
    const button = `<a class="home${home ? "" : " none"}" href="#" title="${esc(home)}" data-groves onclick="event.preventDefault(); window.groveKey()"><img src="icon.svg" alt="lemonaid"></a>`;
    return {html: [button, ...buttons].join(""), lemons: shown};
  };

  window.groveBar = {chip, draw};
})();

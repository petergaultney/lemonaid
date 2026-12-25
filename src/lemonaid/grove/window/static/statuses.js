// Brief statuses as the config gives them (`[[brief.statuses]]`), most urgent first, which the
// server sends with the grove's data and a lemon's view: a page hands each list it gets to `take`.
// `fill` is a status's badge and stripe, with `onFill` written on it; `text` is its word or dot on
// the dark page. An unknown word has no color, which each page draws as idle.
window.groveStatuses = (() => {
  let byName = {}, order = [];
  return {
    take: list => {
      if (!Array.isArray(list)) return;  // a page kept by a version that sent none
      byName = Object.fromEntries(list.map(s => [s.name, s]));
      order = list.map(s => s.name);
    },
    fill: s => byName[s]?.fill || "",
    text: s => byName[s]?.text || "",
    onFill: s => byName[s]?.on_fill || "#0b0e13",
    known: s => Object.hasOwn(byName, s),
    asks: s => s !== "done" && Object.hasOwn(byName, s),  // what the grove names beside a lemon
    order: () => order,
  };
})();

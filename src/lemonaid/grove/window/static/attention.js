// The terminal grove's attention chips, as Python renders them (draw/bars.py), for a bar to show: the
// grove's top bar, and on a wide screen each stand page's.
window.attentionChips = chips => {
  const esc = s => s.replace(/[&<>]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;"}[c]));
  return (chips || []).map(([text, color, fill, bold]) =>
    `<span style="color:${color};background:${fill};font-weight:${bold ? 800 : 500}">${esc(text)}</span>`).join("");
};

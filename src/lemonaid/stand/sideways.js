// Redraws an element's HTML with each wide code block and table still scrolled sideways to where its
// reader left it. A block is known by its text, and by its order among blocks with the same text.
(() => {
  const each = (root, visit) => {
    const seen = new Map();
    for (const block of root.querySelectorAll("pre, table")) {
      const text = block.textContent, nth = seen.get(text) || 0;
      seen.set(text, nth + 1);
      visit(block, `${nth}\n${text}`);
    }
  };
  const redraw = (root, draw) => {
    const kept = new Map();
    each(root, (block, key) => { if (block.scrollLeft) kept.set(key, block.scrollLeft); });
    draw();
    if (kept.size) each(root, (block, key) => { if (kept.has(key)) block.scrollLeft = kept.get(key); });
  };
  if (typeof module !== "undefined") module.exports = {redraw};
  else window.groveSideways = redraw;
})();

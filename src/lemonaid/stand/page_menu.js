// The menu at the end of a lemon's row of page chips (lemon_pages.js): every page by name, the shown
// page's text size, and opening it alone. A size is kept per page in this browser. It scales the
// whole frame from outside, as a browser's zoom does, so text a page sized in px shrinks too.
window.grovePageMenu = pane => {
  const SIZES = [50, 60, 70, 80, 90, 100, 115, 130, 150, 175, 200];  // percent
  const make = (tag, className, props = {}, children) => {
    const made = Object.assign(document.createElement(tag), {className, ...props});
    if (children) made.replaceChildren(...children);  // an empty list would take the text with it
    return made;
  };
  let key = "", size = 100;
  const apply = next => {
    size = next;
    pane.style.setProperty("--pagesize", size / 100);
    shown.textContent = `${size}%`;
    smaller.disabled = size === SIZES[0];
    larger.disabled = size === SIZES[SIZES.length - 1];
  };
  const step = by => {
    apply(SIZES[SIZES.indexOf(size) + by] ?? size);
    try { localStorage.setItem(key, size); } catch {}
  };
  const smaller = make("button", "", {type: "button", textContent: "A\u2212", title: "Smaller text"});
  const larger = make("button", "", {type: "button", textContent: "A+", title: "Larger text"});
  const shown = make("output");
  smaller.addEventListener("click", () => step(-1));
  larger.addEventListener("click", () => step(1));
  const sizes = make("div", "size", {}, [make("span", "", {textContent: "Text size"}), smaller, shown, larger]);
  const alone = make("a", "alone", {textContent: "Open alone", target: "_blank", rel: "noopener"});
  const list = make("div", "choices");
  const dialog = make("dialog", "", {id: "pagemenu"}, [sizes, list, alone]);
  const button = make("button", "more", {type: "button", textContent: "\u22ef", title: "All pages, text size"});
  button.setAttribute("aria-label", "All pages, text size");
  button.addEventListener("click", () => {
    const at = button.getBoundingClientRect();  // a wide screen drops the menu from the button; a phone's is a bottom sheet
    dialog.style.setProperty("--top", `${at.bottom + 4}px`);
    dialog.style.setProperty("--right", "8px");  // room to take its full width while it is measured
    dialog.showModal();
    // In a narrow pane the button is too near the left edge for the menu to end under it.
    dialog.style.setProperty("--right", `${Math.max(8, Math.min(innerWidth - at.right, innerWidth - dialog.offsetWidth - 8))}px`);
  });
  // A click on the backdrop arrives at the dialog itself; one on a choice has done its work.
  dialog.addEventListener("click", event => {
    if (event.target === dialog || event.target.dataset?.choice !== undefined) dialog.close();
  });
  return {
    button, dialog,
    draw: (page, choices) => {
      list.replaceChildren(...choices);
      alone.dataset.choice = "";
      sizes.hidden = alone.hidden = !page;
      if (!page) return;

      alone.href = `p/${page.token}/`;
      key = `lemonaid-size:${page.token}`;
      const kept = (() => { try { return Number(localStorage.getItem(key)); } catch { return 0; } })();
      apply(SIZES.includes(kept) ? kept : 100);
    },
  };
};

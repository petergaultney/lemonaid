// In a desktop window without a title bar (`grove window remote`), a page's header moves the window,
// as the canvas's top bar does: the window's Python follows the pointer until the button is let go.
// A browser has no such call, so its header stays as it was.
(() => {
  const native = () => ("groveNative" in window ? window.groveNative : window.pywebview && window.pywebview.api);
  document.addEventListener("mousedown", event => {
    const api = native();
    if (event.button !== 0 || !api || !api.drag || !event.target.closest("body > header")) return;
    if (event.target.closest("a, button, input, select, textarea, label, [contenteditable]")) return;

    event.preventDefault();  // a drag, not a selection of the header's text
    api.drag();
  });
})();

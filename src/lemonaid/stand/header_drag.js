// In a desktop window without a title bar (`grove window remote`), a page's header moves the window,
// as the canvas's top bar does: the window's Python follows the pointer until the button is let go.
// A double-click on it fills the screen, as a title bar's does. A browser has neither call, so its
// header stays as it was.
(() => {
  const native = () => ("groveNative" in window ? window.groveNative : window.pywebview && window.pywebview.api);
  // The window's call named *name*, when a left press lands on the header's own ground, not a control.
  const call = (event, name) => {
    const api = native();
    if (event.button !== 0 || !api || !api[name] || !event.target.closest("body > header")) return null;
    if (event.target.closest("a, button, input, select, textarea, label, [contenteditable]")) return null;

    return api[name].bind(api);
  };
  document.addEventListener("mousedown", event => {
    const drag = call(event, "drag");
    if (!drag) return;

    event.preventDefault();  // a drag, not a selection of the header's text
    drag();
  });
  document.addEventListener("dblclick", event => {
    const fill = call(event, "double_clicked_bar");
    if (fill) fill();
  });
})();

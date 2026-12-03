// A link that leaves the stand never replaces the page. In a browser it opens in a new tab; in a
// pywebview window (`grove window remote`), which has no tabs, the window's Python opens it in the
// system browser. Decided when the link is clicked, so links a script adds later are covered too.
(() => {
  const nativeOpen = () => {
    const native = "groveNative" in window ? window.groveNative : window.pywebview && window.pywebview.api;
    return native && native.open_link;
  };
  const leaves = link => {
    const url = new URL(link.href, location.href);
    return !(/^https?:$/.test(url.protocol) && url.origin === location.origin);
  };
  document.addEventListener("click", event => {
    const link = event.target.closest && event.target.closest("a[href]");
    if (!link || event.defaultPrevented || !leaves(link)) return;

    const open = nativeOpen();
    if (open) {
      event.preventDefault();
      open.call(window.groveNative || window.pywebview.api, link.href);
      return;
    }

    link.target = "_blank";
    link.rel = "noopener noreferrer";
  }, true);
})();

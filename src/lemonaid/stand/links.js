// A link that leaves the stand never replaces the page. In a browser it opens in a new tab; in a
// pywebview window (`grove window remote`), which has no tabs, the window's Python opens it in the
// system browser. Decided when the link is clicked, so links a script adds later are covered too.
(() => {
  const nativeOpen = () => {
    const native = "groveNative" in window ? window.groveNative : window.pywebview && window.pywebview.api;
    return native && native.open_link;
  };
  // `lemonaid page open --print` names the machine's loopback stand, which is the reader's own device
  // when the chat is read through another origin. A chat link to a page is moved to the serving stand
  // only once that stand answers for the page's token, so a link to some other stand stays as written.
  const loopback = /^(127\.0\.0\.1|localhost|\[::1\])$/;
  const rewritten = new WeakSet();  // still opens apart from the chat, though its origin is now the stand's own
  const owns = new Map();  // page route -> whether the serving stand has the page
  const served = link => {
    const url = new URL(link.href, location.href);
    if (!/^https?:$/.test(url.protocol) || !loopback.test(url.hostname)) return;
    if (url.origin === location.origin || !/^\/p\/[0-9a-f]{32}\//.test(url.pathname)) return;

    if (!owns.has(url.pathname)) {
      owns.set(url.pathname, fetch(location.origin + url.pathname).then(r => r.ok, () => false));
    }
    owns.get(url.pathname).then(found => {
      if (!found) return;

      link.href = location.origin + url.pathname + url.search + url.hash;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      rewritten.add(link);
    });
  };
  const chatLinks = "#log a[href], #brief a[href]";
  const scan = () => document.querySelectorAll(chatLinks).forEach(served);
  new MutationObserver(scan).observe(document.documentElement, {childList: true, subtree: true});
  scan();
  const leaves = link => {
    if (rewritten.has(link)) return true;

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

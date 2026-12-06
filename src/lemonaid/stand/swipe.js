(() => {
  // An upward swipe on a list that is at its bottom edge, where the phone's lists rest (they are
  // drawn column-reverse, so their bottom is scrollTop 0). A list that fills the screen needs a
  // fresh swipe once it has scrolled all the way down; scrolling toward it never counts.
  // While the finger is down the list stretches up with it, and springs back on release. *show*
  // is told how far along the swipe is (0 to 1) and *hide* when the finger lifts, so the page can
  // preview what the swipe will open.
  const FAR = 140;  // px of upward travel
  const PULL = 0.4, MOST = 70;  // how far the list follows the finger, and its limit, in px
  const create = (list, {swiped, show, hide}) => {
    let from = null;
    const bottom = () => list.scrollTop > -1;
    const stretch = up => {
      list.style.transition = "none";
      list.style.transform = up > 0 ? `translateY(${-Math.min(up * PULL, MOST)}px)` : "";
    };
    const release = () => {
      list.style.transition = "transform 0.25s cubic-bezier(0.2, 0.9, 0.3, 1.2)";
      list.style.transform = "";
      hide();
    };
    list.addEventListener("touchstart", e => {
      from = e.touches.length === 1 && bottom() ? {x: e.touches[0].clientX, y: e.touches[0].clientY} : null;
    }, {passive: true});
    list.addEventListener("touchmove", e => {
      if (!from) return;

      const t = e.touches[0], up = from.y - t.clientY;
      const going = Math.abs(t.clientX - from.x) < up / 2 ? up : 0;
      stretch(going);
      show(Math.min(going / FAR, 1));
    }, {passive: true});
    list.addEventListener("touchcancel", () => { from = null; release(); }, {passive: true});
    list.addEventListener("touchend", e => {
      const start = from;
      from = null;
      release();
      if (!start || !bottom()) return;

      const t = e.changedTouches[0], up = start.y - t.clientY;
      if (up >= FAR && Math.abs(t.clientX - start.x) < up / 2) swiped();
    }, {passive: true});
  };
  window.groveSwipe = {create};
})();

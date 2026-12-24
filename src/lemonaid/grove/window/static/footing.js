// Where the grove window lets a dragged tree stand, judged by the trees as the window draws them. The
// terminal grove has a rule of its own (layout/footing.py), for trees and tags drawn in whole cells.
// Pure, so node can test it; the page inlines this file after layout.js.

const STEP = 0.25;  // grove units a dragged tree moves by: fine enough to place freely, coarse enough to line trees up
function stepped(v) { return Math.round(v / STEP) * STEP; }

const HIDDEN = 2 / 3;  // of the smaller crown, covered: closer than this, one tree reads as part of the other

// A tree standing at (*x*, *y*), with a grove unit one pixel wide. A block's view draws both to its zoom, so
// what holds here holds at any.
const standingBox = (t, x, y, YS) => treeBox(t, crownShape(t, treeScale(t, true)), x, y * YS, 0.75, 0.75 * YS);

// Why tree *t* can't stand at (*x*, *y*) among *others*, or "": its trunk must be on the block's ground
// (*onGround*), from the crown's middle to its foot, and no crown may hide another. A crown may reach past
// the block, and lists and tags never count.
function standProblem(t, others, x, y, onGround, YS) {
  const box = standingBox(t, x, y, YS), c = box.crown;
  if (!onGround(x, y) || !onGround(x, box.groundY / YS)) return "its trunk would be off the block";
  const hides = o => {
    const d = standingBox(o, ...o.spot, YS).crown;
    const across = Math.min(c.x + c.w, d.x + d.w) - Math.max(c.x, d.x), down = Math.min(c.y + c.h, d.y + d.h) - Math.max(c.y, d.y);
    return across > 0 && down > 0 && across * down >= HIDDEN * Math.min(c.w * c.h, d.w * d.h);
  };
  const other = others.find(hides);
  return other ? `tree ${other.letter} stands there` : "";
}

if (typeof module !== "undefined") module.exports = {standProblem, stepped};

// The leader line: like the note lines on an engineering drawing, it runs from the answer to the marked
// row on the book page, and follows both while they scroll.

import { byId } from "./common.js";

let from = null, mark = null;

export function pointLeader(answer, target) {
  const isNew = answer && (answer !== from || !mark?.isConnected);
  from = answer;
  mark = target;
  if (isNew) {  // drawn once, when it first appears
    const line = byId("leader");
    line.classList.remove("draw");
    line.getBoundingClientRect();
    line.classList.add("draw");
  }
  drawLeader();
}

export function drawLeader() {
  const leader = byId("leader");
  const chat = byId("chat").getBoundingClientRect(), scan = byId("viewerScan").getBoundingClientRect();
  const start = from?.isConnected && mark?.isConnected ? from.getBoundingClientRect() : null;
  // Level with the first line of the answer, whatever its length
  const y = start && start.top + Math.min(start.height, parseFloat(getComputedStyle(from).lineHeight)) / 2;
  const isVisible = start?.width && scan.width && scan.left >= chat.right - 1 && y > chat.top && y < chat.bottom;
  leader.style.display = isVisible ? "" : "none";
  if (!isVisible) return;

  const row = mark.getBoundingClientRect();
  const rowY = row.top + row.height / 2;
  const isOnScreen = rowY > scan.top && rowY < scan.bottom;
  const endY = Math.min(Math.max(rowY, scan.top + 8), scan.bottom - 8);
  const endX = isOnScreen ? Math.max(row.left - 3, scan.left + 13) : scan.left;  // the row is scrolled away: stop at the page's edge
  const bend = (byId("turns").getBoundingClientRect().right + scan.left) / 2;
  const startX = Math.min(start.right + 16, bend - 24);
  byId("leaderLine").setAttribute("d", `M${startX} ${y}H${bend - 10}L${bend + 10} ${endY}H${endX - (isOnScreen ? 10 : 0)}`);
  byId("leaderTip").setAttribute("d", isOnScreen ? `M${endX} ${endY}l-13 -6v12z` : "");
}

const redraw = () => requestAnimationFrame(drawLeader);
byId("chat").addEventListener("scroll", redraw, { passive: true });
byId("viewerScan").addEventListener("scroll", redraw, { passive: true });
byId("viewer").addEventListener("animationend", redraw);
const sizes = new ResizeObserver(redraw);
for (const id of ["chat", "turns", "viewerScan"]) sizes.observe(byId(id));

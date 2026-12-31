// Everything drawn on a scan of a book page: the marks, the cut-out strip in an answer, and the viewer.
// All positions are fractions of the page (0 to 1), so they fit the image at any size.

import { byId, isWide, make, plural } from "./common.js";
import { pointLeader } from "./leader.js";

const pageUrl = (book, page) => `/page/${book}/${page}`;

// ---------- Marks ----------

// A table's rows and columns as marks. The scans are slightly turned: `tilt` is how far a row drops per
// page width, measured from the table's centre, so each mark is moved and slanted by that much.
function tiltedMark(position, box, [left, right], [top, bottom], strong) {
  const centre = (box.x0 + box.x1) / 2;
  const drop = position.tilt * ((left + right) / 2 - centre);
  return { x0: left, x1: right, y0: top + drop, y1: bottom + drop, tilt: position.tilt, strong };
}

// The marks for one table row, with the answer's cell stronger. null when the row's place is not known.
export function rowMarks(passage, position, row, valueColumn) {
  const band = position?.rows[row];
  if (!band) return null;
  const box = passage.boxes.find(box => box.page === position.page);
  const marks = [tiltedMark(position, box, [box.x0, box.x1], band)];
  const column = valueColumn != null && position.columns[valueColumn];
  if (column) marks.push(tiltedMark(position, box, column, band, true));
  return { page: position.page, marks };
}

export const marksOn = (page, passages) => passages.flatMap(passage => passage.boxes.filter(box => box.page === page));

// The whole passage as marks, on the first page it covers.
export function passageMarks(passage) {
  const page = passage.boxes[0].page;
  return { page, marks: marksOn(page, [passage]) };
}

export function drawPage(book, page, marks) {
  const image = make("img");
  const holder = make("div", "page", image);
  image.onload = () => {
    for (const mark of marks) {
      const element = make("div", mark.strong ? "mark strong" : "mark");
      Object.assign(element.style, {
        left: mark.x0 * 100 + "%", top: mark.y0 * 100 + "%",
        width: (mark.x1 - mark.x0) * 100 + "%", height: (mark.y1 - mark.y0) * 100 + "%",
      });
      if (mark.tilt) element.style.transform = `skewY(${Math.atan(mark.tilt * image.naturalHeight / image.naturalWidth)}rad)`;
      holder.append(element);
    }
    holder.dispatchEvent(new Event("drawn"));
  };
  image.src = pageUrl(book, page);
  return { holder, image };
}

// ---------- The strip in an answer: the column headings, then the answer's row with its neighbours ----------

function cutOut(book, page, marks, x0, x1, y0, y1, description) {
  const { holder, image } = drawPage(book, page, marks);
  image.alt = description;
  const cut = make("div", "cut", holder);
  holder.addEventListener("drawn", () => {
    cut.style.aspectRatio = ((x1 - x0) * image.naturalWidth) / ((y1 - y0) * image.naturalHeight);
  });
  Object.assign(holder.style, {
    width: 100 / (x1 - x0) + "%",
    left: -x0 / (x1 - x0) * 100 + "%",
    top: -y0 / (y1 - y0) * 100 + "%",
  });
  return cut;
}

export function makeRowStrip(passage, position, row, valueColumn) {
  const placed = rowMarks(passage, position, row, valueColumn);
  if (!placed) return null;
  const box = passage.boxes.find(box => box.page === position.page);
  const slant = Math.abs(position.tilt) * (box.x1 - box.x0) / 2;  // room for the slope at both ends
  const margin = slant + 0.001;
  const { rows } = position;
  // One printed row above and below, so the engineer sees the answer in its place
  const start = (rows[row - 1] || rows[row])[0] - margin;
  const end = (rows[row + 1] || rows[row])[1] + margin;
  const firstRow = rows.findIndex(Boolean);
  const headingsEnd = rows[firstRow][0] + slant;
  const cut = (y0, y1, marks, description) => cutOut(passage.book, position.page, marks, box.x0, box.x1, y0, y1, description);

  const hidden = Math.max(0, row - 1) - firstRow;
  if (hidden <= 0) {  // the row is right under the headings: one piece
    return make("div", "strip", cut(box.y0, end, placed.marks, "Scan of the headings and the answer's row, marked in yellow"));
  }
  return make("div", "strip",
    cut(box.y0, headingsEnd, [], "Scan of the table's column headings"),
    make("div", "gap", `${plural(hidden, "row")} not shown`),
    cut(start, end, placed.marks, "Scan of the answer's row in the book, marked in yellow"));
}

// ---------- The viewer ----------

// Each view (questions, tables, audit) keeps the page it had open, so coming back shows it again.
const pages = {};  // view -> { book, page, passage, placed, alsoCited, note, answer }
let activeView = null;

function setOpen(isOpen) {
  byId("viewer").hidden = !isOpen;
  document.body.classList.toggle("book-open", isOpen);
  if (!isOpen) pointLeader(null, null);
  document.dispatchEvent(new Event("bookchange"));
}

function show(view, state) {
  pages[view] = state;
  if (view !== activeView) return;  // an answer that finishes while another view is open waits its turn
  const { book, page, passage, placed, alsoCited, note, answer } = state;
  const ownMarks = page === placed.page ? placed.marks : marksOn(page, [passage]);
  const marks = [...ownMarks, ...marksOn(page, alsoCited)];
  const onThisPage = [passage, ...alsoCited].find(shown => shown.pdf_pages.includes(page));
  const printed = onThisPage?.printed_pages[onThisPage.pdf_pages.indexOf(page)];
  byId("viewerTitle").textContent = `Part ${book.slice(-1)}, ${printed ? `page ${printed}` : `PDF page ${page}`}`;
  byId("viewerNote").textContent = marks.length
    ? `${note} (PDF page ${page})`
    : `${page < placed.page ? "Before" : "After"} the source. Nothing is marked here.`;
  setOpen(true);
  byId("fullSize").href = pageUrl(book, page);
  byId("previousPage").disabled = page === 1;

  const scroller = byId("viewerScan");
  const pointAt = holder => pointLeader(page === placed.page ? answer : null, holder.querySelector(".mark"));
  if (scroller.dataset.shows === JSON.stringify([book, page, marks]) && scroller.querySelector(".mark")) {
    pointAt(scroller);  // the same page and marks: nothing to turn
    return;
  }
  pointLeader(null, null);
  scroller.dataset.shows = JSON.stringify([book, page, marks]);
  const { holder, image } = drawPage(book, page, marks);
  image.alt = `${byId("viewerTitle").textContent}${marks.length ? ", source marked in yellow" : ""}`;
  image.onerror = () => { scroller.replaceChildren(make("p", "", "The book has no page here.")); };
  scroller.replaceChildren(holder);
  applyZoom();
  holder.addEventListener("drawn", () => {
    if (!holder.isConnected) return;
    const first = holder.querySelector(".mark");
    if (first) {
      scroller.scrollTop = first.offsetTop - scroller.clientHeight / 3;
      scroller.scrollLeft = first.offsetLeft - 20;
    }
    pointAt(holder);
  });
}

// Opens a passage's page. `placed` marks one row; without it the whole passage is marked. `alsoCited` are
// other passages of the same book to mark too. `answer` is the element the leader line starts from.
// `byItself`: nobody clicked, so it must not cover the text.
export const viewerFor = view => (passage, options = {}) => {
  const { alsoCited = [], note = "Source marked in yellow", answer = null, byItself = false } = options;
  if (byItself && !isWide()) return;
  const placed = options.placed || passageMarks(passage);
  show(view, { book: passage.book, page: placed.page, passage, placed, alsoCited, note, answer });
};

export const isPageOpen = view => view in pages;

export function closePage(view) {
  delete pages[view];
  if (view === activeView) setOpen(false);
}

export function showViewerOf(view) {
  activeView = view;
  if (pages[view] && isWide()) show(view, pages[view]);
  else closePage(view);
}

// The size stays as chosen when the page is turned
const SIZES = [1, 1.35, 1.8, 2.4];
let size = 0;

function applyZoom() {
  const scroller = byId("viewerScan");
  scroller.firstChild.style.width = `${SIZES[size] * 100}%`;
  byId("zoomOut").disabled = size === 0;
  byId("zoomIn").disabled = size === SIZES.length - 1;
}

function zoom(step) {
  const scroller = byId("viewerScan");
  let middle = (scroller.scrollTop + scroller.clientHeight / 2) / scroller.scrollHeight;
  let centre = (scroller.scrollLeft + scroller.clientWidth / 2) / scroller.scrollWidth;
  const answer = scroller.querySelector(".mark.strong");
  if (answer && step > 0) {
    middle = (answer.offsetTop + answer.offsetHeight / 2) / scroller.scrollHeight;
    centre = (answer.offsetLeft + answer.offsetWidth / 2) / scroller.scrollWidth;
  }
  size += step;
  applyZoom();
  scroller.scrollTop = middle * scroller.scrollHeight - scroller.clientHeight / 2;
  scroller.scrollLeft = centre * scroller.scrollWidth - scroller.clientWidth / 2;
}

byId("zoomOut").onclick = () => zoom(-1);
byId("zoomIn").onclick = () => zoom(1);
byId("closeViewer").onclick = () => closePage(activeView);
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && isPageOpen(activeView) && !byId("chatMenu").matches(":popover-open")) closePage(activeView);
});
byId("previousPage").onclick = () => show(activeView, { ...pages[activeView], page: pages[activeView].page - 1 });
byId("nextPage").onclick = () => show(activeView, { ...pages[activeView], page: pages[activeView].page + 1 });

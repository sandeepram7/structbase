// Everything drawn on a scan of a book page: the marks, the cut-out strip in an answer, and the viewer.
// All positions are fractions of the page (0 to 1), so they fit the image at any size.

import { byId, make, plural } from "./common.js";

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

// The whole passage as marks, on the first page it covers.
export function passageMarks(passage) {
  const page = passage.boxes[0].page;
  return { page, marks: passage.boxes.filter(box => box.page === page) };
}

function drawPage(book, page, marks) {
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
const pages = {};  // view -> { book, page, passage, placed, note }
let activeView = null;

function show(view, state) {
  pages[view] = state;
  if (view !== activeView) return;  // an answer that finishes while another view is open waits its turn
  const { book, page, passage, placed, note } = state;
  const marks = page === placed.page ? placed.marks : passage.boxes.filter(box => box.page === page);
  const printed = passage.printed_pages[passage.pdf_pages.indexOf(page)];
  byId("viewerTitle").textContent = `Part ${book.slice(-1)}, ${printed ? `page ${printed}` : `PDF page ${page}`}`;
  byId("viewerNote").textContent = marks.length
    ? `${note} (PDF page ${page})`
    : `${page < placed.page ? "Before" : "After"} the source. Nothing is marked here.`;
  byId("viewer").hidden = false;
  byId("fullSize").href = pageUrl(book, page);

  const { holder, image } = drawPage(book, page, marks);
  image.alt = `${byId("viewerTitle").textContent}${marks.length ? ", source marked in yellow" : ""}`;
  image.onerror = () => { byId("viewerScan").replaceChildren(make("p", "part", "The book has no page here.")); };
  const scroller = byId("viewerScan");
  scroller.replaceChildren(holder);
  holder.addEventListener("drawn", () => {
    const first = holder.querySelector(".mark");
    if (first) scroller.scrollTop = Math.max(0, first.offsetTop - scroller.clientHeight / 4);
  });
}

// Opens a passage's page. `placed` marks one row; without it the whole passage is marked.
export const viewerFor = view => (passage, { placed, note = "Source marked in yellow", scrollTo = false } = {}) => {
  placed = placed || passageMarks(passage);
  show(view, { book: passage.book, page: placed.page, passage, placed, note });
  if (scrollTo && window.innerWidth <= 1000) byId("viewer").scrollIntoView({ block: "start" });
};

export function closePage(view) {
  delete pages[view];
  if (view === activeView) byId("viewer").hidden = true;
}

export function showViewerOf(view) {
  activeView = view;
  if (pages[view]) show(view, pages[view]);
  else byId("viewer").hidden = true;
}

byId("previousPage").onclick = () => show(activeView, { ...pages[activeView], page: pages[activeView].page - 1 });
byId("nextPage").onclick = () => show(activeView, { ...pages[activeView], page: pages[activeView].page + 1 });

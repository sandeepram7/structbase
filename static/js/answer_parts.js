// The pieces of an answer: its sentence, what the check found, its proof from the book, and its sources.

import { make, makeButton, makeLink, makePart, passageTitle, plural } from "./common.js";
import { appendWithFormulas, hasFormula } from "./formula.js";
import { makeRowStrip, rowMarks, viewerFor } from "./scan.js";

export const openPassage = viewerFor("askView");

const RELATED_SHOWN = 4;
const CITATION = /\s*\[(\d+(?:\s*,\s*\d+)*)\]/g;
const OPENING_SOURCE = /^(from|according to) source \[\d+\],\s*(\w)/i;
const CROOKED = "The scan of this table is crooked, and the text read from this row may mix two printed rows. Read the value off the page before using it.";

// ---------- The sentence ----------

// Every [n] becomes a button that opens that passage. With one source, the source is named right below,
// so the [1] is left out.
export function makeSentence(result, isLarge) {
  const sentence = make("p", isLarge ? "sentence large" : "sentence");
  const text = result.answer
    .replace(OPENING_SOURCE, (whole, from, letter) => letter.toUpperCase())
    .replaceAll("**", "");

  let last = 0;
  for (const match of text.matchAll(CITATION)) {
    appendWithFormulas(sentence, text.slice(last, match.index));
    if (result.cited.length > 1) {
      const numbers = match[1].split(",").map(Number);
      sentence.append(...makeCitationButtons(numbers, result.sources));
    }
    last = match.index + match[0].length;
  }
  appendWithFormulas(sentence, text.slice(last));
  return sentence;
}

function makeCitationButtons(numbers, sources) {
  const parts = [];
  for (const number of numbers) {
    const passage = sources[number - 1];
    if (!passage) continue;
    const button = makeButton(String(number), () => openPassage(passage), "cite");
    button.title = `Open ${passage.label}`;
    parts.push(" ", button);
  }
  return parts;
}

// ---------- What the check found ----------

// [class, words]. The most important thing to look at comes first. The check compares numbers only, so
// the page never calls an answer correct.
export function describeOutcome(result) {
  const { evidence } = result;
  const added = result.numbers.filter(number => !number.in_question);

  if (evidence?.other_row) return ["check", "May be from the wrong row"];
  if (evidence?.mixed) return ["check", "Read the value off the scan"];
  if (hasFormula(result.answer)) return ["check", "Compare the formula with the book"];
  if (result.status === "corrected") return ["check", "Source corrected by the number check"];
  if (added.some(number => number.calculated)) return ["check", "Calculated from the source, arithmetic checked"];
  if (added.length === 0) return ["check", "No number to check here, so read the source"];
  if (added.length === 1) return ["good", "Number found in the source"];
  return ["good", "All numbers found in the source"];
}

// What the engineer must confirm on the page before using the answer
export function makeWarning(evidence) {
  const other = evidence?.other_row;
  if (other) {
    return make("p", "warning", `You asked about "${other.name}", but "${other.value}" is in a different row of this table. Check the row for "${other.name}" before using this answer.`);
  }
  if (evidence?.mixed) return make("p", "warning", CROOKED);
  if (evidence?.unprinted_unit) {
    return make("p", "warning", `This table does not print a unit. "${evidence.unprinted_unit}" was added by the model, so confirm it.`);
  }
  return null;
}

// ---------- The proof ----------

// The passage that proves the answer, and the exact place in it when that is certain
function findProof(result) {
  const passage = result.sources[result.proof - 1];
  const { evidence } = result;
  return { passage, evidence, placed: findPlace(passage, evidence) };
}

function findPlace(passage, evidence) {
  if (evidence?.kind === "row" && !evidence.mixed) {
    return rowMarks(passage, evidence.position, evidence.row, evidence.value_column);
  }
  const paragraph = evidence?.kind === "text" && passage.boxes[evidence.paragraph];
  return paragraph ? { page: paragraph.page, marks: [paragraph] } : null;
}

// The other passages the answer cites from the book of its proof
export function findAlsoCited(result) {
  const proof = result.sources[result.proof - 1];
  const cited = result.cited.map(number => result.sources[number - 1]);
  return cited.filter(passage => passage !== proof && passage.book === proof.book);
}

// byItself: the page opens it, nobody clicked
export function openProof(turn, byItself = false) {
  const { passage, evidence, placed } = findProof(turn.result);

  // An exact row stays the only mark. Otherwise every passage the answer was written from is marked
  const hasExactRow = placed && evidence.kind === "row";
  const alsoCited = hasExactRow ? [] : findAlsoCited(turn.result);

  let marked = alsoCited.length ? "Cited text on this page" : "Source";
  if (hasExactRow) marked = evidence.other_row ? "The row you asked about is" : "Answer's row";

  // The leader line starts at the answer. A whole table is no exact place to point at
  const hasExactPlace = placed || passage.type !== "table";
  const answer = hasExactPlace ? turn.body.querySelector(".headline, .sentence") : null;
  openPassage(passage, { placed, alsoCited, byItself, answer, note: `${marked} marked in yellow` });
}

// The book's own words or row, inside the answer
export function makeBookSays(turn) {
  const { passage, evidence, placed } = findProof(turn.result);
  const proof = make("div", "proof", ...makeBookWords(passage, evidence, placed));

  // A click opens the page. The source under the answer does the same from the keyboard
  if (placed || evidence?.kind === "text") {
    proof.classList.add("opens");
    proof.onclick = () => openProof(turn);
  }
  return proof;
}

function makeBookWords(passage, evidence, placed) {
  if (evidence?.kind === "text") return [make("blockquote", "", evidence.quote)];
  if (placed) return [makeRowStrip(passage, evidence.position, evidence.row, evidence.value_column)];
  if (evidence && !evidence.mixed) {
    const row = evidence.cells.filter(Boolean).join(", ");
    return [make("p", "", row), makeWholePassage(passage)];
  }
  return [makeWholePassage(passage)];
}

function makeWholePassage(passage) {
  if (passage.type !== "table") return make("div", "book-text", passage.text);
  return make("p", "", makeLink("Open this table with all its rows", `#/table/${passage.id}`));
}

// ---------- Sources and other passages ----------

export function makeSources(turn) {
  const { result } = turn;
  const lines = result.cited.map(number => {
    const passage = result.sources[number - 1];
    const open = () => number === result.proof ? openProof(turn) : openPassage(passage);
    const place = result.cited.length > 1 ? `${number}. ` : null;
    return make("p", "", place, makeButton(passage.label, open, "source"), " ", makeSmallTitle(passage));
  });
  return make("div", "sources", ...lines);
}

export function makeStandards(standards) {
  const name = standards.length > 1 ? "Standards" : "Standard";
  const codes = standards.map(code => code.replace(":", "")).join(", ");
  return make("p", "muted small", `${name}: ${codes}`);
}

export function makeRelated(related) {
  const items = related.map(passage => makePassageItem(passage, "Mentions the same standard"));
  const list = makeShortList(items, RELATED_SHOWN, rest => `${rest} more`);
  return make("details", "", make("summary", "", `Also mentioned in ${plural(related.length, "place")}`), list);
}

export function makePassageList(title, passages) {
  const items = passages.map(passage => makePassageItem(passage, "Passage marked in yellow"));
  return makePart(title, make("ol", "links", ...items));
}

function makePassageItem(passage, note) {
  const open = makeButton(passage.label, () => openPassage(passage, { note }), "link");
  return make("li", "", open, " ", makeSmallTitle(passage));
}

const makeSmallTitle = passage => make("span", "muted small", passageTitle(passage));

// The first few items, and a button that shows the rest
export function makeShortList(items, count, nameRest) {
  const list = make("ul", "links", ...items.slice(0, count));
  const rest = items.slice(count);
  if (rest.length) {
    const more = make("li", "", makeButton(nameRest(rest.length), () => more.replaceWith(...rest), "link"));
    list.append(more);
  }
  return list;
}

// Asking a question, and the answer sheet.

import { byId, callServer, copyText, make, makeButton, makeLink, makePart, passageTitle, plural } from "./common.js";
import { makeRowStrip, openPassage, rowMarks } from "./scan.js";

const EXAMPLES = [
  "What is the weight per metre of a 72 x 72 x 4.8 mm square hollow steel section?",
  "How long must concrete be in place before backfill is put against an abutment?",
  "How many pounds are there in one kilogram?",
];
const RELATED_SHOWN = 4;
const sheet = byId("answer");

// ---------- Recent questions, kept in this browser only ----------

const RECENT_KEY = "recentQuestions";

function readRecent() {
  try { return JSON.parse(localStorage.getItem(RECENT_KEY)) || []; } catch { return []; }
}

function remember(result) {
  const others = readRecent().filter(entry => entry.question !== result.question);
  const recent = [{ question: result.question, id: result.record_id }, ...others].slice(0, 6);
  try { localStorage.setItem(RECENT_KEY, JSON.stringify(recent)); } catch { /* private browsing: no history */ }
}

export function showStarters() {
  const recent = readRecent().map(entry => makeLink(entry.question, `#/answer/${entry.id}`));
  const examples = EXAMPLES.map(question => makeButton(question, () => { setQuestion(question); ask(question); }, "link"));
  const makeList = (title, items) => [make("h2", "", title), make("ul", "", ...items.map(item => make("li", "", item)))];
  byId("starters").replaceChildren(
    make("p", "", "Answers come only from the three books. Each one opens the scanned page it was read from, so you can check it."),
    ...(recent.length ? makeList("Your recent questions", recent) : []),
    ...makeList("Example questions", examples));
}

// ---------- Parts of the sheet ----------

// The answer text with every [n] as a button that opens that passage. With one source, the source is
// named right below, so the [1] is left out.
function makeSentence(result, large) {
  const sentence = make("p", large ? "sentence large" : "sentence");
  let last = 0;
  for (const match of result.answer.matchAll(/\s*\[(\d+(?:\s*,\s*\d+)*)\]/g)) {
    sentence.append(result.answer.slice(last, match.index));
    for (const number of match[1].split(",").map(Number)) {
      const passage = result.sources[number - 1];
      if (!passage || result.cited.length === 1) continue;
      const button = makeButton(String(number), () => openPassage(passage, { scrollTo: true }), "cite");
      button.title = `Open ${passage.label}`;
      sentence.append(" ", button);
    }
    last = match.index + match[0].length;
  }
  sentence.append(result.answer.slice(last));
  return sentence;
}

// What the checker found, in words an engineer can act on. "Verified" is left to the engineer.
function describeOutcome(result) {
  const added = result.numbers.filter(number => !number.in_question);
  if (result.evidence?.mixed) return ["check", "Read the value off the scan"];
  if (result.status === "corrected") return ["check", "Source corrected by the number check"];
  if (!added.length) return ["good", "Source given, no numbers to check"];
  return ["good", added.length === 1 ? "Number found in the source" : "All numbers found in the source"];
}

function proofFor(result) {
  const passage = result.sources[result.proof - 1];
  const evidence = result.evidence;
  const isRow = evidence?.kind === "row" && !evidence.mixed;
  const placed = isRow ? rowMarks(passage, evidence.position, evidence.row, evidence.value_column) : null;
  return { passage, evidence, placed };
}

function openProof(result, scrollTo) {
  const { passage, placed } = proofFor(result);
  openPassage(passage, { placed, scrollTo, note: placed ? "Answer's row marked in yellow" : "Source marked in yellow" });
}

function makeSources(result) {
  return makePart(result.cited.length > 1 ? "Sources" : "Source", ...result.cited.map(number => {
    const passage = result.sources[number - 1];
    const open = makeButton(passage.label, () => number === result.proof ? openProof(result, true) : openPassage(passage, { scrollTo: true }), "link");
    return make("div", "source",
      result.cited.length > 1 ? `${number}. ` : null, make("strong", "", open),
      make("div", "", passageTitle(passage)));
  }));
}

function passageAsText(passage) {
  if (passage.type === "table") return make("p", "", makeLink("Open this table with all its rows", `#/table/${passage.id}`));
  return make("div", "book-text", passage.text);
}

function makeBookSays(result) {
  const { passage, evidence, placed } = proofFor(result);
  if (evidence?.mixed) {
    return makePart("The book says", make("p", "warning",
      "The scan of this table is crooked, and the text read from this row may mix two printed rows. Read the value off the page before using it."),
      passageAsText(passage));
  }
  if (placed) {
    return makePart("The book says",
      makeRowStrip(passage, evidence.position, evidence.row, evidence.value_column));
  }
  if (evidence?.kind === "row") {
    return makePart("The book says", make("p", "", `${evidence.cells.filter(Boolean).join(", ")}. This row could not be placed on the scan, so the whole table is marked.`), passageAsText(passage));
  }
  if (evidence?.kind === "text") {
    const whole = make("details", "", make("summary", "small", "Read the whole passage"), passageAsText(passage));
    return makePart("The book says", make("blockquote", "", evidence.quote), evidence.quote.length < passage.text.length - 40 ? whole : null);
  }
  return makePart("The book says",
    passage.type === "table" ? make("p", "", "The answer comes from more than one row, so the whole table is marked on the page.") : null,
    passageAsText(passage));
}

function makeRelated(result) {
  const items = result.related.map(passage => make("li", "",
    makeButton(passage.label, () => openPassage(passage, { note: "Mentions the same standard", scrollTo: true }), "link"),
    " ", make("span", "muted small", passageTitle(passage))));
  const list = make("ul", "links", ...items.slice(0, RELATED_SHOWN));
  const rest = items.slice(RELATED_SHOWN);
  if (rest.length) {
    const more = make("li", "", makeButton(`${rest.length} more`, () => more.replaceWith(...rest), "link"));
    list.append(more);
  }
  return makePart("Also mentioned in", list);
}

function makeActions(result) {
  const sources = result.cited.map(number => {
    const passage = result.sources[number - 1];
    return `[${number}] ${[`Railway civil engineering books, ${passage.label}`, passage.title].filter(Boolean).join(", ")}`;
  });
  const actions = make("div", "part actions");
  if (sources.length) {
    const copy = makeButton("Copy with source", () => copyText(`${result.answer}\n\n${sources.join("\n")}`, copy));
    actions.append(copy);
  }
  const copyLink = makeButton("Copy link", () => copyText(`${location.origin}/#/answer/${result.record_id}`, copyLink));
  actions.append(copyLink, makeLink("Full audit of this answer", `#/audit/${result.record_id}`, "last"));
  return actions;
}

function makePassageList(title, result) {
  return makePart(title, make("ol", "links", ...result.sources.map(passage => make("li", "",
    makeButton(passage.label, () => openPassage(passage, { note: "Passage marked in yellow", scrollTo: true }), "link"),
    " ", make("span", "muted small", passageTitle(passage))))));
}

// ---------- The sheet ----------

function makeNotFound(result) {
  const read = plural(result.sources.length, "passage");
  const parts = [make("div", "answer-top",
    make("p", "sentence large", result.looked_further ? "Still no answer found" : "No answer found"),
    make("p", "muted", result.looked_further
      ? `The next ${read} do not answer this either. The books may not cover it, or may use other words for it.`
      : `The ${read} that fit this question best do not answer it. They are listed below. You can also have the passages ranked after them read, which takes longer.`))];
  if (!result.looked_further) {
    parts.push(make("div", "part", makeButton("Look further", () => ask(result.question, true))));
  }
  return [...parts, makePassageList("Closest passages", result)];
}

function makeUnverified(result) {
  const numbers = result.flags.map(flag => flag.number).filter(Boolean);
  const sentence = makeSentence(result, false);
  sentence.hidden = true;
  const reveal = makeButton("Show the answer anyway", () => { sentence.hidden = false; reveal.remove(); });
  return [
    make("div", "answer-top",
      make("p", "outcome plain bad", "Do not use this answer"),
      make("p", "", numbers.length
        ? `It contains ${numbers.join(", ")}, which is in none of the passages it was written from, so it is hidden.`
        : "It does not say which passage it comes from, so it is hidden."),
      make("p", "", reveal), sentence),
    makePassageList("Read these passages instead", result),
  ];
}

function makeFound(result) {
  const [kind, words] = describeOutcome(result);
  const headline = result.evidence?.mixed ? null : result.headline;
  const top = make("div", "answer-top");
  if (headline) {
    top.append(make("span", `outcome ${kind}`, words), make("p", "headline", headline));
    const sentence = makeSentence(result, false);
    if (sentence.textContent.trim() !== headline) top.append(sentence);
  } else {
    top.append(make("p", `outcome plain ${kind}`, words), makeSentence(result, result.answer.length < 220));
  }
  for (const move of result.moves) {
    top.append(make("p", "muted small", `${move.number} was found in source ${move.found_in}, not in the one first cited, so that source was added.`));
  }
  const parts = [top, makeSources(result), makeBookSays(result)];
  if (result.standards.length) {
    parts.push(makePart(result.standards.length > 1 ? "Standards" : "Standard", make("p", "", result.standards.map(code => code.replace(":", "")).join(", "))));
  }
  if (result.related.length) parts.push(makeRelated(result));
  return parts;
}

function showAnswer(result) {
  const makeParts = { not_found: makeNotFound, unverified: makeUnverified }[result.status] || makeFound;
  sheet.replaceChildren(make("article", "sheet", ...makeParts(result), makeActions(result)));
  if (result.status === "not_found" || result.status === "unverified") {
    openPassage(result.sources[0], { note: "Closest passage, not an answer" });
  } else {
    openProof(result);
  }
}

// ---------- Asking ----------

let currentRun = 0;  // a newer question makes the replies to an older one stale
let waitTimer = null;

// The estimate comes from the size of the passages and the server's measured reading speed.
function showWaiting(estimate, search) {
  const started = Date.now();
  const status = make("p", "sentence large", `Writing the answer, about ${estimate} seconds`);
  const note = make("p", "muted", "The best matching page is already open, so you can start reading.");
  const waiting = make("article", "sheet", make("div", "answer-top", status, note), makePassageList("Passages being read", search));
  waiting.setAttribute("aria-live", "off");  // a screen reader should not hear every second counted
  sheet.replaceChildren(waiting);
  waitTimer = setInterval(() => {
    const elapsed = Math.round((Date.now() - started) / 1000);
    status.textContent = `Writing the answer, ${elapsed} of about ${estimate} seconds`;
    if (elapsed === estimate + 15) note.textContent = "This is taking longer than usual. A number may have failed the check, and then the answer is written a second time.";
  }, 1000);
}

function showError(error) {
  sheet.replaceChildren(make("article", "sheet", make("div", "answer-top",
    make("p", "outcome plain bad", "No answer could be shown"), make("p", "", error.message))));
}

// Runs one job at a time: a newer question or link wins over the reply of an older one.
async function run(job) {
  const thisRun = ++currentRun;
  const isStale = () => thisRun !== currentRun;
  clearInterval(waitTimer);
  byId("starters").replaceChildren();
  try {
    await job(isStale);
  } catch (error) {
    if (!isStale()) { clearInterval(waitTimer); showError(error); }
  } finally {
    if (!isStale()) { clearInterval(waitTimer); byId("askButton").disabled = false; }
  }
}

export function ask(question, lookFurther = false) {
  return run(async isStale => {
    byId("askButton").disabled = true;
    sheet.replaceChildren(make("article", "sheet", make("p", "part", "Searching the books")));
    const body = { q: question, look_further: lookFurther };
    const search = await callServer("/api/search", body);
    if (isStale()) return;
    openPassage(search.sources[0], { note: "Best match, answer still being written" });
    showWaiting(search.estimate_s, search);

    const result = await callServer("/api/answer", body);
    remember(result);
    if (isStale()) return;
    history.replaceState(null, "", `#/answer/${result.record_id}`);
    showAnswer(result);
  });
}

export function openSavedAnswer(id) {
  return run(async isStale => {
    byId("askButton").disabled = false;
    sheet.replaceChildren();
    const result = await callServer(`/api/answer/${encodeURIComponent(id)}`);
    if (isStale()) return;
    setQuestion(result.question);
    showAnswer(result);
  });
}

// The empty start page. A question still being answered is left to finish, but no longer takes over.
export function openStart() {
  currentRun++;
  clearInterval(waitTimer);
  byId("askButton").disabled = false;
  sheet.replaceChildren();
  setQuestion("");
  showStarters();
}

// The question box grows with the question, up to about 4 lines; Enter asks, Shift+Enter adds a line.
const box = byId("question");
function fitBox() {
  box.style.height = "auto";
  if (box.scrollHeight) box.style.height = Math.min(box.scrollHeight + 2, 120) + "px";
}
function setQuestion(text) { box.value = text; fitBox(); }

box.oninput = fitBox;
box.onkeydown = event => {
  if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); byId("askForm").requestSubmit(); }
};
byId("askForm").onsubmit = event => {
  event.preventDefault();
  const question = box.value.trim();
  if (question.length >= 3 && !byId("askButton").disabled) ask(question);
};

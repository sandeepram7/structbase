// The conversation: asking, follow-ups, and the answer sheets.
//
// Every follow-up is first written out as a full question ("and for 4.0 mm?" -> "What is the weight...")
// and then answered from the books like any other. The full question is always shown.

import { byId, callServer, copyText, isWide, linkLabel, make, makeButton, makeLink, makeIcon, makePart, passageTitle, plural, saveEvent } from "./common.js";

import { appendWithFormulas, hasFormula } from "./formula.js";
import { closePage, drawPage, isPageOpen, makeRowStrip, rowMarks, viewerFor } from "./scan.js";
import { rememberChat, setOpenChat, setWaitingChat, showNotice } from "./sidebar.js";

const openPassage = viewerFor("askView");

const EXAMPLES = [
  ["What is the weight per metre of a 72 x 72 x 4.8 mm square hollow steel section?", "a value"],
  ["Which pages talk about both hollow steel and stainless steel?", "a list of pages"],
  ["How long must concrete be in place before backfill is put against an abutment?", "a rule"],
];
const RELATED_SHOWN = 4;

// ---------- Parts of an answer ----------

// The answer text with every [n] as a button that opens that passage. With one source, the source is
// named right below, so the [1] is left out.
function makeSentence(result, large) {
  const sentence = make("p", large ? "sentence large" : "sentence");
  // The source is named under the answer, so an opening "From source [1], the ..." says nothing
  const text = result.answer.replace(/^(from|according to) source \[\d+\],\s*(\w)/i, (whole, from, letter) => letter.toUpperCase()).replaceAll("**", "");
  let last = 0;
  for (const match of text.matchAll(/\s*\[(\d+(?:\s*,\s*\d+)*)\]/g)) {
    appendWithFormulas(sentence, text.slice(last, match.index));
    for (const number of match[1].split(",").map(Number)) {
      const passage = result.sources[number - 1];
      if (!passage || result.cited.length === 1) continue;
      const button = makeButton(String(number), () => openPassage(passage), "cite");
      button.title = `Open ${passage.label}`;
      sentence.append(" ", button);
    }
    last = match.index + match[0].length;
  }
  appendWithFormulas(sentence, text.slice(last));
  return sentence;
}

// What the checker found, in words an engineer can act on. "Verified" is left to the engineer.
function describeOutcome(result) {
  const added = result.numbers.filter(number => !number.in_question);
  if (result.evidence?.other_row) return ["check", "May be from the wrong row"];
  if (result.evidence?.mixed) return ["check", "Read the value off the scan"];
  // The check compares numbers. It cannot tell whether a formula is put together as in the book
  if (hasFormula(result.answer)) return ["check", "Compare the formula with the book"];
  if (result.status === "corrected") return ["check", "Source corrected by the number check"];
  if (added.some(number => number.calculated)) return ["check", "Calculated from the source, arithmetic checked"];
  if (!added.length) return ["check", "No number to check here, so read the source"];
  return ["good", added.length === 1 ? "Number found in the source" : "All numbers found in the source"];
}

function proofFor(result) {
  const passage = result.sources[result.proof - 1];
  const evidence = result.evidence;
  const isRow = evidence?.kind === "row" && !evidence.mixed;
  const paragraph = evidence?.kind === "text" && passage.boxes[evidence.paragraph];
  const placed = isRow ? rowMarks(passage, evidence.position, evidence.row, evidence.value_column)
    : paragraph ? { page: paragraph.page, marks: [paragraph] } : null;
  return { passage, evidence, placed };
}

// The leader line starts at the turn's answer
function openProof(turn, byItself = false) {
  const { passage, evidence, placed } = proofFor(turn.result);
  // A whole table is no exact place to point at
  const answer = placed || passage.type !== "table" ? turn.body.querySelector(".headline, .sentence") : null;
  openPassage(passage, { placed, byItself, answer,
    note: `${!placed || evidence.kind === "text" ? "Source" : evidence.other_row ? "The row you asked about is" : "Answer's row"} marked in yellow` });
}

function makeSources(turn) {
  const { result } = turn;
  return make("div", "sources", ...result.cited.map(number => {
    const passage = result.sources[number - 1];
    const open = makeButton(passage.label, () => number === result.proof ? openProof(turn) : openPassage(passage), "source");
    return make("p", "", result.cited.length > 1 ? `${number}. ` : null, open, " ", make("span", "muted small", passageTitle(passage)));
  }));
}

function passageAsText(passage) {
  if (passage.type === "table") return make("p", "", makeLink("Open this table with all its rows", `#/table/${passage.id}`));
  return make("div", "book-text", passage.text);
}

const CROOKED = "The scan of this table is crooked, and the text read from this row may mix two printed rows. Read the value off the page before using it.";

// What the engineer must confirm on the page, whether or not the page is open
function makeWarning(evidence) {
  const other = evidence?.other_row;
  if (other) return make("p", "warning", `You asked about "${other.name}", but "${other.value}" is in a different row of this table. Check the row for "${other.name}" before using this answer.`);
  if (evidence?.mixed) return make("p", "warning", CROOKED);
  const unit = evidence?.unprinted_unit;
  return unit ? make("p", "warning", `This table does not print a unit. "${unit}" was added by the model, so confirm it.`) : null;
}

// The book's own words or row. Shown in the answer while the book page is not open beside it.
function makeBookSays(turn) {
  const { passage, evidence, placed } = proofFor(turn.result);
  const isText = evidence?.kind === "text";
  let words;
  if (placed && !isText) words = [makeRowStrip(passage, evidence.position, evidence.row, evidence.value_column)];
  else if (isText) words = [make("blockquote", "", evidence.quote)];
  else if (evidence?.kind === "row" && !evidence.mixed) words = [make("p", "", evidence.cells.filter(Boolean).join(", ")), passageAsText(passage)];
  else words = [passageAsText(passage)];
  const proof = make("div", "proof", ...words);
  if (placed || isText) {  // a click on the row or the quote opens its page. The source above does the same from the keyboard
    proof.classList.add("opens");
    proof.onclick = () => openProof(turn);
  }
  return proof;
}

function makeRelated(result) {
  const items = result.related.map(passage => make("li", "",
    makeButton(passage.label, () => openPassage(passage, { note: "Mentions the same standard" }), "link"),
    " ", make("span", "muted small", passageTitle(passage))));
  const list = make("ul", "links", ...items.slice(0, RELATED_SHOWN));
  const rest = items.slice(RELATED_SHOWN);
  if (rest.length) {
    const more = make("li", "", makeButton(`${rest.length} more`, () => more.replaceWith(...rest), "link"));
    list.append(more);
  }
  return make("details", "", make("summary", "", `Also mentioned in ${plural(items.length, "place")}`), list);
}

function answerAsText(result) {
  if (result.status === "pages") {
    return [result.question, result.answer, ...result.page_list.pages.map(found => found.passages[0].label)].join("\n");
  }
  const sources = result.cited.map(number => {
    const passage = result.sources[number - 1];
    return `[${number}] ${[`Railway civil engineering books, ${passage.label}`, passage.title].filter(Boolean).join(", ")}`;
  });
  return [result.question, result.status === "unverified" ? "Not usable: a number failed the check." : result.answer, ...sources].join("\n");
}

// One quiet line under the answer: what the check found, then what can be done with it
function makeActions(result, outcome) {
  const actions = make("div", "actions", outcome);
  const add = (text, getText) => {
    const button = makeButton(text, () => copyText(getText(), button), "quiet");
    actions.append(button);
  };
  if (result.status !== "pages") actions.append(makeEveryPage(result));
  if (result.status === "pages" || (result.cited.length && result.status !== "unverified")) add("Copy", () => answerAsText(result));
  const before = turns.findIndex(turn => turn.result === result);
  if (before > 0) add("Copy all answers", () => turns.filter(turn => turn.result).map(turn => answerAsText(turn.result)).join("\n\n"));
  add("Copy link", () => `${location.origin}/#/answer/${result.record_id}`);
  actions.append(makeLink("Audit trail", `#/audit/${result.record_id}`, "quiet"), makeFeedback(result));
  return actions;
}

// Thumbs up or down. Down also offers a line to say what was wrong
function makeFeedback(result) {
  const box = make("div", "feedback");
  const thank = () => box.replaceChildren(make("span", "muted", "Thank you"));
  const addThumb = (icon, name, onClick) => {
    const button = makeButton("", onClick, "icon-button");
    button.append(makeIcon(icon));
    button.title = name;
    button.setAttribute("aria-label", name);
    box.append(button);
  };
  addThumb("up", "Useful", () => { saveEvent("useful", result.record_id); thank(); });
  addThumb("down", "Not useful", () => {
    saveEvent("not_useful", result.record_id);
    const input = make("input");
    input.maxLength = 500;
    input.placeholder = "What was wrong or missing? (optional)";
    input.setAttribute("aria-label", "What was wrong or missing");
    const form = make("form", "feedback-form", input, make("button", "", "Send"));
    form.onsubmit = event => {
      event.preventDefault();
      if (input.value.trim()) saveEvent("not_useful", result.record_id, input.value.trim());
      thank();
    };
    box.classList.add("is-open");
    box.replaceChildren(form);
    input.focus();
  });
  return box;
}

// An answer is written from a few passages. This lists every page on its topic, also when a request for a list
// was taken for an ordinary question
function makeEveryPage(result) {
  const button = makeButton("Find all pages", async () => {
    if (running) return;
    button.disabled = true;
    button.textContent = "Finding all pages";
    try {
      const { question } = await callServer("/api/every-page", { q: result.question });
      if (!running && button.isConnected) ask(question, { isComplete: true });
      button.textContent = "Find all pages";
    } catch {
      button.textContent = "Could not find them, try again";
    }
    button.disabled = false;
  }, "quiet");
  button.title = "List every page in the books on this topic";
  return button;
}

function makePassageList(title, result) {
  return makePart(title, make("ol", "links", ...result.sources.map(passage => make("li", "",
    makeButton(passage.label, () => openPassage(passage, { note: "Passage marked in yellow" }), "link"),
    " ", make("span", "muted small", passageTitle(passage))))));
}

// ---------- "Which pages mention ...": counted by code over the whole books ----------

const PAGES_SHOWN = 8;
const PICTURES_SHOWN = 5;

function marksOf(found) {
  const page = found.passages[0].pdf_pages[0];
  return { page, marks: found.passages.flatMap(passage => passage.boxes.filter(box => box.page === page)) };
}

function openFoundPage(found, byItself = false) {
  openPassage(found.passages[0], { placed: marksOf(found), note: "Passages about it marked in yellow", byItself });
}

// The first pages as small pictures of the real page, with the same marks
function makePictures(list) {
  return make("div", "pictures", ...list.slice(0, PICTURES_SHOWN).map(found => {
    const first = found.passages[0], { page, marks } = marksOf(found);
    const { holder, image } = drawPage(first.book, page, marks);
    image.alt = "";
    const picture = makeButton("", () => openFoundPage(found), "picture");
    const printed = first.printed_pages[0];
    picture.append(holder, make("span", "small", `Part ${first.book.slice(-1)}, ${printed ? `page ${printed}` : `PDF page ${page}`}`));
    picture.title = passageTitle(first);
    return picture;
  }));
}

function makePageLinks(title, list) {
  if (!list.length) return null;
  const items = list.map(found => make("li", "",
    makeButton(found.passages[0].label, () => openFoundPage(found), "link"), " ",
    make("span", "muted small", [...new Set(found.passages.map(passageTitle))].filter(Boolean).map(firstWords).join("; "))));
  const shown = make("ul", "links", ...items.slice(0, PAGES_SHOWN));
  const rest = items.slice(PAGES_SHOWN);
  if (rest.length) {
    const more = make("li", "", makeButton(`Show ${rest.length} more`, () => more.replaceWith(...rest), "link"));
    shown.append(more);
  }
  return makePart(title, shown);
}

// The names searched for decide the list, so the engineer can see and change them.
function makeNamesForm(list, result, showList) {
  const inputs = list.topics.map((topic, index) => {
    const input = make("input");
    input.value = topic.names.join(", ");
    input.maxLength = 300;
    return { topic, input, label: make("label", "names", make("span", "muted small", `${topic.name}: ${plural(list.counts[index], "page")}`), input) };
  });
  const form = make("form", "names-form", ...inputs.map(({ label }) => label), make("button", "", "Search again"));
  form.onsubmit = async event => {
    event.preventDefault();
    const topics = inputs.map(({ topic, input }) => ({ name: topic.name, names: input.value.split(",").map(name => name.trim()).filter(Boolean).slice(0, 10) }));
    if (topics.some(topic => !topic.names.length)) return;
    try {
      result.page_list = await callServer("/api/pages", { topics, together: list.together });
      showList();
    } catch (error) {
      form.append(make("p", "bad", error.message));
    }
  };
  return make("details", "", make("summary", "", "Words searched for"), form);
}

function makePages({ result }) {
  const body = make("div", "stack");
  const showList = () => {
    const list = result.page_list;
    const names = list.topics.map(topic => topic.name).join(list.together ? " and " : " or ");
    const inHeading = list.pages.filter(found => found.in_title), others = list.pages.filter(found => !found.in_title);
    body.replaceChildren(...[
      make("p", "headline", list.pages.length ? plural(list.pages.length, "page") : "No page"),
      make("p", "sentence", `${list.pages.length > 1 ? "mention" : "mentions"} ${list.together ? "both " : ""}${names}.`),
      list.pages.length ? makePictures([...inHeading, ...others]) : null,
      makeNamesForm(list, result, showList),
      makePageLinks("In a heading or title", inHeading),
      makePageLinks(inHeading.length ? "Also mentioned on" : "Mentioned on", others),
      makePageLinks("Not on the same page, but close together", list.near),
      makePageLinks("May be about it in other words", list.other_words),
    ].filter(Boolean));
  };
  showList();
  return [body];
}

// ---------- The four kinds of answer ----------

function makeNotFound({ result }) {
  const read = plural(result.sources.length, "passage"), suggested = result.did_you_mean;
  const missing = result.missing_clauses;
  return [
    make("p", "sentence large", result.off_topic ? "The books do not seem to cover this" : result.looked_further ? "Still no answer found" : "No answer found"),
    missing.length ? make("p", "warning", `No clause ${missing.join(" or ")} was found in the books. Check the number.`) : null,
    make("p", "muted", result.off_topic
      ? "No passage is close to this question, so none was read. You can have the closest ones read anyway, which takes longer."
      : result.looked_further
      ? `These ${read} do not answer it either. The books may not cover it, or may use other words for it.`
      : `The ${read} that fit this question best do not answer it. You can have the passages ranked after them read too, which takes longer.`),
    suggested.length ? make("div", "", "Did you mean:", make("ul", "links", ...suggested.map(question =>
      make("li", "", makeButton(question, () => { if (!running) ask(question, { isComplete: true }); }, "link"))))) : null,
    result.looked_further ? null : make("p", "", makeButton(result.off_topic ? "Read them anyway" : "Look further", () => lookFurther(result))),
    makePassageList("Closest passages", result),
  ];
}

function makeUnverified({ result }) {
  const numbers = result.flags.map(flag => flag.number).filter(Boolean);
  const sentence = makeSentence(result, false);
  sentence.hidden = true;
  const reveal = makeButton("Show the answer anyway", () => { sentence.hidden = false; reveal.remove(); });
  return [
    make("p", "sentence large bad", "Do not use this answer"),
    make("p", "", numbers.length
      ? `It contains ${numbers.join(", ")}, which is in none of the passages it was written from, so it is hidden.`
      : "It does not say which passage it comes from, so it is hidden."),
    make("p", "", reveal), sentence,
    makePassageList("Read these passages instead", result),
  ];
}

function makeFound(turn) {
  const { result } = turn;
  const headline = result.evidence?.mixed ? null : result.headline;
  const sentence = makeSentence(result, !headline && result.answer.length < 220);
  return [
    headline ? make("p", "headline", headline) : null,
    sentence.textContent.trim() === headline ? null : sentence,
    ...result.moves.map(move =>
      make("p", "muted small", `${move.number} was found in source ${move.found_in}, not in the one first cited, so that source was added.`)),
    makeWarning(result.evidence),
    makeBookSays(turn),
    makeSources(turn),
    result.standards.length ? make("p", "muted small", `${result.standards.length > 1 ? "Standards" : "Standard"}: ${result.standards.map(code => code.replace(":", "")).join(", ")}`) : null,
    result.related.length ? makeRelated(result) : null,
  ];
}

// ---------- Turns: one question and its answer each, one below the other ----------

let turns = [];  // { element, body, result }

const firstWords = text => text.length > 110 ? `${text.slice(0, 110).replace(/\s+\S*$/, "")} ...` : text;

function addTurn(typed) {
  const turn = { typed, result: null, understood: make("div", "understood"), body: make("div", "answer") };
  turn.question = make("div", "question");
  turn.element = make("article", "turn", turn.question, turn.understood, turn.body);
  showQuestionOf(turn);
  turns.push(turn);
  byId("turns").append(turn.element);
  updateForm();
  return turn;
}

function showQuestionOf(turn) {
  const copy = makeButton("Copy", () => copyText(turn.typed, copy), "quiet");
  const edit = makeButton("Edit", () => editQuestion(turn, turn.typed), "quiet edit");
  turn.question.replaceChildren(make("div", "question-tools", copy, edit), make("p", "asked", turn.typed));
}

// A question is changed where it stands and asked again. The turns after it built on the old one, so they go too.
function editQuestion(turn, text) {
  if (running) return;
  const field = make("textarea");
  field.value = text;
  field.maxLength = box.maxLength;
  field.setAttribute("aria-label", "Change the question");
  const cancel = () => showQuestionOf(turn);
  const send = () => {
    const typed = field.value.trim();
    if (typed.length < 3 || running) return;
    if (turns.slice(turns.indexOf(turn) + 1).some(later => later.result)) keepAsOwnChat();
    for (const removed of turns.splice(turns.indexOf(turn))) removed.element.remove();
    ask(typed);
  };
  field.onkeydown = event => {
    event.stopPropagation();
    if (event.key === "Escape") cancel();
    if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); send(); }
  };
  turn.question.replaceChildren(make("div", "editing", field, make("div", "actions", makeButton("Cancel", cancel, "quiet"), makeButton("Ask", send, "primary"))));
  field.style.height = `${field.scrollHeight}px`;
  field.focus();
}

// The chat as it is now stays in the sidebar, and what is asked next becomes a new one
function keepAsOwnChat() {
  rememberAnswers();
  setOpenChat(null);
  history.replaceState(null, "", "#/");  // so that the kept chat can be opened from the sidebar
  showNotice("The chat before this edit is kept in the sidebar");
}

function rememberAnswers() {
  const answered = turns.filter(turn => turn.result).map(turn => turn.result);
  rememberChat(answered[0].typed, answered.map(result => result.record_id));
}

// How a follow-up was understood. The engineer can correct it before trusting the answer.
function showUnderstood(turn, typed, question) {
  turn.understood.replaceChildren(...typed === question ? [] : ["Understood as: ", question, " ",
    makeButton("Change", () => editQuestion(turn, question), "link edit")]);
}

// Turns the book to a turn's page
function openResult(turn) {
  const { result } = turn;
  if (result.status === "pages") {
    const { pages, near, other_words: otherWords } = result.page_list;
    const first = [...pages, ...near, ...otherWords][0];
    if (first) openFoundPage(first, true); else closePage("askView");
  } else if (result.status === "not_found" || result.status === "unverified") {
    openPassage(result.sources[0], { note: "Closest passage, not an answer", byItself: true });
  } else {
    openProof(turn, true);
  }
}

function fillTurn(turn, result) {
  turn.result = result;
  showUnderstood(turn, result.typed, result.question);
  const isFound = !["not_found", "unverified", "pages"].includes(result.status);
  const makeParts = { not_found: makeNotFound, unverified: makeUnverified, pages: makePages }[result.status] || makeFound;
  const outcome = isFound ? make("span", ...describeOutcome(result)) : null;
  turn.body.replaceChildren(...[...makeParts(turn), makeActions(result, outcome)].filter(Boolean));
  updateForm();
}

function updateForm() {
  byId("askView").classList.toggle("empty", !turns.length);
  box.placeholder = turns.length ? "Ask a follow-up" : "Ask the railway engineering books";
  document.title = turns.length ? `${turns[0].typed} | StructBase` : "StructBase";
}

// Scrolling back to an older answer turns the book back to its page
let turnInView = null;
let scrollPause = null;

function setInView(turn) {
  turnInView = turn;
  byId("toLatest").hidden = !turn || turn === turns.at(-1);
}

const showTurn = turn => { setInView(turn); turn.element.scrollIntoView({ block: "start" }); };

byId("toLatest").onclick = () => {
  const latest = turns.at(-1);
  showTurn(latest);
  if (latest.result) openResult(latest);
};

byId("chat").addEventListener("scroll", () => {
  clearTimeout(scrollPause);
  scrollPause = setTimeout(() => {
    const chat = byId("chat").getBoundingClientRect();
    const reading = turns.findLast(turn => turn.element.getBoundingClientRect().top < chat.top + chat.height * 0.2);
    if (!reading || reading === turnInView) return;
    setInView(reading);
    if (reading.result && isWide() && isPageOpen("askView")) openResult(reading);
  }, 150);
}, { passive: true });

// ---------- Asking ----------

let currentRun = 0;  // starting a new chat makes the replies to an older question stale
let running = null;  // stops the question being answered
let nextWords = null;

const WORDS_SHOWN_MS = 3500;

// One line that shows what is being done. With several things to say, it says them in turn.
function showWorking(turn, ...words) {
  clearInterval(nextWords);
  const line = make("p", "working", words[0]);
  line.setAttribute("aria-live", "off");
  turn.body.replaceChildren(line);
  let shown = 0;
  if (words.length > 1) nextWords = setInterval(() => { line.textContent = words[++shown % words.length]; }, WORDS_SHOWN_MS);
}

function setRunning(controller) {
  running = controller;
  if (!running) clearInterval(nextWords);
  updateButton();
}

// The same button asks and stops
function updateButton() {
  const button = byId("askButton");
  const name = running ? "Stop" : "Ask";
  button.classList.toggle("stops", Boolean(running));
  byId("askView").classList.toggle("answering", Boolean(running));
  button.title = name;
  button.setAttribute("aria-label", name);
  button.disabled = !running && box.value.trim().length < 3;
}

function stopAnswering() {
  currentRun++;
  running?.abort();
  setRunning(null);
}

async function answerInto(turn, typed, { after, fullQuestion, lookFurther = false }) {
  const thisRun = ++currentRun;
  const isStale = () => thisRun !== currentRun;
  const controller = new AbortController();
  setRunning(controller);
  const askServer = (url, body) => callServer(url, body, controller.signal);
  try {
    let question = fullQuestion || typed;
    if (after && !fullQuestion) {
      showWorking(turn, "Reading your question");
      ({ question } = await askServer("/api/understand", { message: typed, after }));
      if (isStale()) return;
    }
    showUnderstood(turn, typed, question);
    showWorking(turn, "Searching the books");
    const search = await askServer("/api/search", { q: question, look_further: lookFurther });
    if (isStale()) return;
    if (turnInView === turn) openPassage(search.sources[0], { note: "Best match, answer still being written", byItself: true });
    showWorking(turn, ...search.sources.map(passage => `Reading ${passage.label}`));

    const result = await askServer("/api/answer", { q: question, look_further: lookFurther, typed, after, link_label: linkLabel });
    if (isStale()) return;
    fillTurn(turn, result);
    rememberAnswers();
    if (!byId("askView").hidden) history.replaceState(null, "", `#/answer/${result.record_id}`);
    if (turnInView === turn) openResult(turn);
    if (document.hidden) document.title = `Answer ready | ${turns[0].typed}`;  // for whoever waits in another tab
  } catch (error) {
    if (isStale()) return;
    showAskAgain(turn, "No answer could be shown", error.message);
  } finally {
    if (!isStale()) setRunning(null);
  }
}

function showAskAgain(turn, title, reason) {
  const again = makeButton("Ask again", () => { if (!running) ask(turn.typed, { sameTurn: turn }); });
  turn.body.replaceChildren(...[make("p", "sentence large", title), reason && make("p", "muted", reason), make("p", "", again)].filter(Boolean));
}

// isComplete: the question needs nothing from the conversation
function ask(typed, { sameTurn, isComplete } = {}) {
  const after = turns.findLast(turn => turn.result)?.result.record_id || null;
  const turn = sameTurn || addTurn(typed);
  if (!after) setWaitingChat(typed);
  if (!sameTurn) setQuestion("");
  if (isWide()) box.focus();
  showTurn(turn);
  return answerInto(turn, typed, { after, fullQuestion: isComplete ? typed : undefined });
}

function lookFurther(result) {
  const turn = turns.find(turn => turn.result === result);
  if (running) return;
  answerInto(turn, result.typed, { after: result.after, fullQuestion: result.question, lookFurther: true });
}

function startNewChat() {
  stopAnswering();
  setWaitingChat(null);
  setOpenChat(null);
  turns = [];
  setInView(null);
  byId("turns").replaceChildren();
  closePage("askView");
  setQuestion("");
  updateForm();
}

// ---------- Opening the view: as it was left, or at the answer a link names ----------

export async function openConversation(id) {
  updateForm();
  if (!id) return;
  const known = turns.find(turn => turn.result?.record_id === id);
  if (known) {
    if (running) return;
    showTurn(known);
    openResult(known);
    return;
  }
  startNewChat();
  const thisRun = ++currentRun;
  byId("askView").classList.remove("empty");
  byId("turns").replaceChildren(make("p", "turn working", "Opening the chat"));
  try {
    const results = await callServer(`/api/conversation/${encodeURIComponent(id)}`);
    if (thisRun !== currentRun) return;
    byId("turns").replaceChildren();
    for (const result of results) fillTurn(addTurn(result.typed), result);
    setOpenChat(id);
    showTurn(turns.at(-1));
    openResult(turns.at(-1));
  } catch (error) {
    if (thisRun !== currentRun) return;
    byId("turns").replaceChildren(make("p", "turn", error.message));
  }
}

// ---------- The question box: grows with the question, Enter asks, Shift+Enter adds a line ----------

const box = byId("question");
function fitBox() {
  box.style.height = "auto";
  if (box.scrollHeight) box.style.height = Math.min(box.scrollHeight + 2, 120) + "px";
}
function setQuestion(text) { box.value = text; showQuestion(); }
function showQuestion() {
  fitBox();
  updateButton();
  byId("tooLong").hidden = box.value.length < box.maxLength;
}

box.oninput = showQuestion;
box.onkeydown = event => {
  if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); byId("askForm").requestSubmit(); }  // without a button: never stops
};
byId("askForm").onsubmit = event => {
  event.preventDefault();
  if (event.submitter === byId("askButton") && running) {
    const turn = turns.at(-1).result ? turns.find(turn => turn.body.querySelector(".working")) : turns.at(-1);
    stopAnswering();
    saveEvent("stopped", turn.typed);
    setWaitingChat(null);
    if (turn.result) fillTurn(turn, turn.result);  // it was looking further: back to what it had
    else showAskAgain(turn, "Stopped");
    return;
  }
  const question = box.value.trim();
  if (question.length >= 3 && !running) ask(question);
};
for (const link of document.querySelectorAll(".new-chat")) {
  link.onclick = () => { startNewChat(); if (isWide()) box.focus(); };
}

byId("examples").replaceChildren(...EXAMPLES.map(([question, kind]) => {
  const example = makeButton("", () => ask(question));
  example.append(make("span", "", question), make("span", "muted small", kind));
  return make("li", "", example);
}));
document.addEventListener("visibilitychange", () => { if (!document.hidden && !byId("askView").hidden) updateForm(); });
updateForm();
updateButton();
if (isWide()) box.focus();

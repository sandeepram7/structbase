// The conversation: asking, follow-ups, and the answer sheets.
//
// Every follow-up is first written out as a full question ("and for 4.0 mm?" -> "What is the weight...")
// and then answered from the books like any other. The full question is always shown.

import { byId, callServer, copyText, make, makeButton, makeLink, makePart, passageTitle, plural, setAddress } from "./common.js";
import { closePage, makeRowStrip, rowMarks, viewerFor } from "./scan.js";

const openPassage = viewerFor("askView");

const EXAMPLES = [
  "What is the weight per metre of a 72 x 72 x 4.8 mm square hollow steel section?",
  "How long must concrete be in place before backfill is put against an abutment?",
  "How many pounds are there in one kilogram?",
];
const RELATED_SHOWN = 4;

// ---------- Recent questions, kept in this browser only ----------

const RECENT_KEY = "recentQuestions";

function readRecent() {
  try { return JSON.parse(localStorage.getItem(RECENT_KEY)) || []; } catch { return []; }
}

// One entry per conversation, named after its first question and opening at its latest answer
function remember() {
  const answered = turns.filter(turn => turn.result);
  const ids = answered.map(turn => turn.result.record_id);
  const entry = { question: answered[0].result.typed, id: ids.at(-1), count: answered.length };
  const others = readRecent().filter(other => !ids.includes(other.id) && other.question !== entry.question);
  try { localStorage.setItem(RECENT_KEY, JSON.stringify([entry, ...others].slice(0, 6))); } catch { /* private browsing: no history */ }
}

function showStarters() {
  const recent = readRecent().map(entry => {
    const follow = entry.count > 1 ? make("span", "muted small", ` and ${plural(entry.count - 1, "follow-up")}`) : null;
    return make("span", "", makeLink(entry.question, `#/answer/${entry.id}`), follow);
  });
  const examples = EXAMPLES.map(question => makeButton(question, () => ask(question), "link"));
  const makeList = (title, items) => [make("h2", "", title), make("ul", "", ...items.map(item => make("li", "", item)))];
  byId("starters").replaceChildren(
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
  if (added.some(number => number.calculated)) return ["check", "Calculated from the source, arithmetic checked"];
  if (!added.length) return ["check", "No number to check here, so read the source"];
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
    const unit = evidence.unprinted_unit;
    return makePart("The book says",
      makeRowStrip(passage, evidence.position, evidence.row, evidence.value_column),
      unit ? make("p", "warning unit-note", `This table does not print a unit. "${unit}" was added by the model, so confirm it before using the value.`) : null);
  }
  if (evidence?.kind === "row") {
    return makePart("The book says", make("p", "", `${evidence.cells.filter(Boolean).join(", ")}. This row could not be placed on the scan, so the whole table is marked.`), passageAsText(passage));
  }
  if (evidence?.kind === "text") {
    const whole = make("details", "", make("summary", "small", "Read the whole passage"), passageAsText(passage));
    return makePart("The book says", make("blockquote", "", evidence.quote), evidence.quote.length < passage.text.length - 40 ? whole : null);
  }
  return makePart("The book says",
    passage.type === "table" ? make("p", "", "No single row proves this answer, so the whole table is marked on the page.") : null,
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

function makeActions(result) {
  const actions = make("div", "part actions");
  if (result.status === "pages" || (result.cited.length && result.status !== "unverified")) {
    const copy = makeButton(result.status === "pages" ? "Copy the list" : "Copy with source", () => copyText(answerAsText(result), copy));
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

// ---------- "Which pages mention ...": counted by code over the whole books ----------

const PAGES_SHOWN = 10;

function openFoundPage(found, scrollTo) {
  const first = found.passages[0], page = first.pdf_pages[0];
  const marks = found.passages.flatMap(passage => passage.boxes.filter(box => box.page === page));
  openPassage(first, { placed: { page, marks }, note: "Passages about it marked in yellow", scrollTo });
}

function makePageLinks(title, list) {
  if (!list.length) return null;
  const items = list.map(found => make("li", "",
    makeButton(found.passages[0].label, () => openFoundPage(found, true), "link"), " ",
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
      form.append(make("p", "outcome plain bad", error.message));
    }
  };
  return makePart("Words searched for, in all three books", form);
}

function makePages(result) {
  const body = make("div");
  const showList = () => {
    const list = result.page_list;
    const names = list.topics.map(topic => topic.name).join(list.together ? " and " : " or ");
    const inHeading = list.pages.filter(found => found.in_title), others = list.pages.filter(found => !found.in_title);
    body.replaceChildren(...[
      make("div", "answer-top", make("p", "headline", list.pages.length ? plural(list.pages.length, "page") : "No page"),
        make("p", "sentence", `${list.pages.length === 1 ? "mentions" : "mention"} ${list.together ? "both " : ""}${names}.`)),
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

// ---------- The sheet ----------

function makeNotFound(result) {
  const read = plural(result.sources.length, "passage");
  const parts = [make("div", "answer-top",
    make("p", "sentence large", result.looked_further ? "Still no answer found" : "No answer found"),
    make("p", "muted", result.looked_further
      ? `The next ${read} do not answer this either. The books may not cover it, or may use other words for it.`
      : `The ${read} that fit this question best do not answer it. They are listed below. You can also have the passages ranked after them read, which takes longer.`))];
  if (!result.looked_further) {
    parts.push(make("div", "part", makeButton("Look further", () => lookFurther(result))));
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

// ---------- Turns: one question and its answer each. Only the latest is open ----------

let turns = [];  // { element, body, result }

const firstWords = text => text.length > 110 ? `${text.slice(0, 110).replace(/\s+\S*$/, "")} ...` : text;

function shortAnswer(result) {
  if (result.status === "not_found") return "No answer found";
  if (result.status === "unverified") return "Failed the number check";
  if (result.status === "pages") return result.answer;
  const value = result.headline || firstWords(result.answer.replace(/\s*\[[\d,\s]+\]/g, ""));
  return `${value} (${result.sources[result.proof - 1].label})`;
}

function addTurn(typed) {
  const turn = { result: null, short: make("span", "turn-short"), body: make("div") };
  turn.element = make("details", "sheet turn", make("summary", "", make("strong", "", typed), turn.short), turn.body);
  turn.element.open = true;
  turn.element.querySelector("summary").onclick = () => {
    if (!turn.element.open && turn.result) openResult(turn.result);  // about to open: show its page too
  };
  turns.push(turn);
  byId("turns").append(turn.element);
  byId("starters").replaceChildren();
  return turn;
}

// How a follow-up was understood. The engineer can correct it before trusting the answer.
function makeUnderstood(typed, question) {
  if (typed === question) return null;
  return make("p", "understood", make("span", "muted", "Understood as: "), question, " ",
    makeButton("Change", () => { setQuestion(question); box.focus(); }, "link"));
}

const showTurn = turn => turn.element.scrollIntoView({ block: "start" });

function openResult(result) {
  if (result.status === "pages") {
    const { pages, near, other_words: otherWords } = result.page_list;
    const first = [...pages, ...near, ...otherWords][0];
    if (first) openFoundPage(first); else closePage("askView");
    return;
  }
  if (result.status === "not_found" || result.status === "unverified") {
    openPassage(result.sources[0], { note: "Closest passage, not an answer" });
  } else {
    openProof(result);
  }
}

function fillTurn(turn, result) {
  turn.result = result;
  turn.short.textContent = shortAnswer(result);
  const makeParts = { not_found: makeNotFound, unverified: makeUnverified, pages: makePages }[result.status] || makeFound;
  turn.body.replaceChildren(...[makeUnderstood(result.typed, result.question), ...makeParts(result), makeActions(result)].filter(Boolean));
  updateForm();
}

function updateForm() {
  const answered = turns.filter(turn => turn.result).length;
  byId("conversationActions").hidden = !turns.length;
  byId("copyAll").hidden = answered < 2;
  box.placeholder = answered ? "Ask a follow-up" : "Ask about Parts 1, 2 and 3";
}

// ---------- Asking ----------

let currentRun = 0;  // starting a new topic makes the replies to an older question stale
let waitTimer = null;

const LONG_WAIT_S = 45;

// A time is named only when the wait is long enough to plan around. It comes from the size of the
// passages and the server's measured reading speed.
function showWaiting(turn, understood, search) {
  const seconds = search.estimate_s;
  const length = seconds < 90 ? "about a minute" : `about ${Math.round(seconds / 60)} minutes`;
  const note = make("p", "muted", seconds >= LONG_WAIT_S ? `There is a lot to read for this question, so it can take ${length}.` : "");
  const bar = make("progress");
  bar.setAttribute("aria-label", "Writing the answer");
  turn.body.replaceChildren(...[understood, make("div", "answer-top", make("p", "sentence large", "Writing the answer"), bar, note),
    makePassageList("Passages being read", search)].filter(Boolean));
  waitTimer = setTimeout(() => { note.textContent = "This is taking longer than usual."; }, (seconds + 15) * 1000);
}

function setBusy(isBusy) {
  if (!isBusy) clearTimeout(waitTimer);
  byId("askButton").disabled = isBusy;
}

async function answerInto(turn, typed, { after, fullQuestion, lookFurther = false }) {
  const thisRun = ++currentRun;
  const isStale = () => thisRun !== currentRun;
  setBusy(true);
  updateForm();
  try {
    let question = fullQuestion || typed;
    if (after && !fullQuestion) {
      turn.body.replaceChildren(make("p", "part", "Reading your question together with the ones before it"));
      ({ question } = await callServer("/api/understand", { message: typed, after }));
      if (isStale()) return;
    }
    const understood = makeUnderstood(typed, question);
    turn.body.replaceChildren(...[understood, make("p", "part", "Searching the books")].filter(Boolean));
    const search = await callServer("/api/search", { q: question, look_further: lookFurther });
    if (isStale()) return;
    openPassage(search.sources[0], { note: "Best match, answer still being written" });
    showWaiting(turn, understood, search);

    const result = await callServer("/api/answer", { q: question, look_further: lookFurther, typed, after });
    if (isStale()) return;
    const { top } = turn.element.getBoundingClientRect();
    const isWatched = top >= 0 && top < window.innerHeight;  // not scrolled away to read something else
    fillTurn(turn, result);
    if (isWatched) showTurn(turn);
    remember();
    setAddress("askTab", "askView", `#/answer/${result.record_id}`);
    if (turn.element.open) openResult(result);
  } catch (error) {
    if (isStale()) return;
    turn.short.textContent = "No answer could be shown";
    turn.body.replaceChildren(make("div", "part", make("p", "outcome plain bad", "No answer could be shown"), make("p", "", error.message)));
  } finally {
    if (!isStale()) setBusy(false);
  }
}

function ask(typed) {
  const after = turns.findLast(turn => turn.result)?.result.record_id || null;
  const turn = addTurn(typed);
  setQuestion("");
  showTurn(turn);
  return answerInto(turn, typed, { after });
}

function lookFurther(result) {
  const turn = turns.find(turn => turn.result === result);
  if (byId("askButton").disabled) return;
  answerInto(turn, result.typed, { after: result.after, fullQuestion: result.question, lookFurther: true });
}

function startNewTopic() {
  currentRun++;
  setBusy(false);
  turns = [];
  byId("turns").replaceChildren();
  closePage("askView");
  setQuestion("");
  updateForm();
  showStarters();
}

// ---------- Opening the view: as it was left, or at the answer a link names ----------

export async function openConversation(id) {
  if (!id) {
    if (!turns.length) startNewTopic();
    return;
  }
  const known = turns.find(turn => turn.result?.record_id === id);
  if (known) {
    if (byId("askButton").disabled) return;
    if (!known.element.open) known.element.querySelector("summary").click();
    showTurn(known);
    return;
  }
  startNewTopic();
  const thisRun = ++currentRun;
  try {
    const results = await callServer(`/api/conversation/${encodeURIComponent(id)}`);
    if (thisRun !== currentRun) return;
    for (const result of results) fillTurn(addTurn(result.typed), result);
    openResult(results.at(-1));
    showTurn(turns.at(-1));
    byId("askTab").href = `#/answer/${id}`;
  } catch (error) {
    if (thisRun === currentRun) byId("turns").replaceChildren(make("p", "sheet part", error.message));
  }
}

// ---------- The question box: grows with the question, Enter asks, Shift+Enter adds a line ----------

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
byId("newTopic").onclick = () => {
  startNewTopic();
  setAddress("askTab", "askView", "#/");
  box.focus();
};
byId("copyAll").onclick = event =>
  copyText(turns.filter(turn => turn.result).map(turn => answerAsText(turn.result)).join("\n\n"), event.currentTarget);

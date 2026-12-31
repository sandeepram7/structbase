// The conversation: asking questions and follow-ups, one turn below the other.
//
// The server writes every follow-up out as a full question first ("and for 4.0 mm?" -> "What is the
// weight ...") and answers that from the books. The full question is always shown.

import { makeAnswerSheet } from "./answer_sheet.js";
import { openPassage, openProof } from "./answer_parts.js";
import { byId, callServer, isWide, linkLabel, make, saveEvent } from "./common.js";
import { openFirstPage } from "./page_list.js";
import { clearQuestion, connectQuestionBox, focusQuestion, setBusy, setPlaceholder } from "./question_box.js";
import { closePage, isPageOpen } from "./scan.js";
import { rememberChat, setOpenChat, setWaitingChat, showNotice } from "./sidebar.js";
import { Turn } from "./turn.js";

let turns = [];
let turnInView = null;
let running = null;  // { turn, controller } while an answer is being written
let currentRun = 0;  // a reply that belongs to an older run is ignored

const getResults = () => turns.filter(turn => turn.result).map(turn => turn.result);
const isBusy = () => running !== null;

// What the parts of an answer may ask of the conversation
const chat = {
  isBusy,
  getResults,
  lookFurther,
  askComplete: question => { if (!isBusy()) ask(question, { isComplete: true }); },
};

// ---------- Asking ----------

// isComplete: the question needs nothing from the conversation
function ask(typed, { sameTurn, isComplete } = {}) {
  const after = getResults().at(-1)?.record_id || null;
  if (!after) setWaitingChat(typed);

  let turn = sameTurn;
  if (!turn) {
    turn = addTurn(typed);
    clearQuestion();
  }
  focusQuestion();
  showTurn(turn);
  answerInto(turn, { after, fullQuestion: isComplete ? typed : null });
}

function lookFurther(result) {
  if (isBusy()) return;
  const turn = turns.find(turn => turn.result === result);
  answerInto(turn, { after: result.after, fullQuestion: result.question, lookFurther: true });
}

async function answerInto(turn, { after, fullQuestion, lookFurther = false }) {
  const thisRun = ++currentRun;
  const isStale = () => thisRun !== currentRun;
  const controller = new AbortController();
  const askServer = (url, body) => callServer(url, body, controller.signal);
  setRunning({ turn, controller });

  try {
    const question = fullQuestion || await understand(turn, after, askServer);
    if (isStale()) return;
    turn.showUnderstood(question);

    turn.showWorking("Searching the books");
    const search = await askServer("/api/search", { q: question, look_further: lookFurther });
    if (isStale()) return;
    showBestMatch(turn, search.sources);

    turn.showWorking(...search.sources.map(passage => `Reading ${passage.label}`));
    const request = { q: question, look_further: lookFurther, typed: turn.typed, after, link_label: linkLabel };
    const result = await askServer("/api/answer", request);
    if (isStale()) return;
    showNewAnswer(turn, result);
  } catch (error) {
    if (isStale()) return;
    showAskAgain(turn, "No answer could be shown", error.message);
  } finally {
    if (!isStale()) setRunning(null);
  }
}

async function understand(turn, after, askServer) {
  if (!after) return turn.typed;
  turn.showWorking("Reading your question");
  const { question } = await askServer("/api/understand", { message: turn.typed, after });
  return question;
}

function showBestMatch(turn, sources) {
  if (turnInView !== turn) return;
  openPassage(sources[0], { note: "Best match, answer still being written", byItself: true });
}

function showNewAnswer(turn, result) {
  fillTurn(turn, result);
  rememberAnswers();
  if (!byId("askView").hidden) history.replaceState(null, "", `#/answer/${result.record_id}`);
  if (turnInView === turn) openResult(turn);
  if (document.hidden) document.title = `Answer ready | ${turns[0].typed}`;  // for whoever waits in another tab
}

function showAskAgain(turn, title, reason) {
  turn.showAskAgain(title, reason, () => {
    if (!isBusy()) ask(turn.typed, { sameTurn: turn });
  });
}

function setRunning(run) {
  running = run;
  setBusy(isBusy());
}

function cancelRun() {
  currentRun += 1;
  if (!running) return;
  running.controller.abort();
  running.turn.stopWorking();
  setRunning(null);
}

function stopAnswering() {
  const { turn } = running;
  cancelRun();
  saveEvent("stopped", turn.typed);
  setWaitingChat(null);

  // Looking further was stopped: the turn goes back to the answer it had
  if (turn.result) fillTurn(turn, turn.result);
  else showAskAgain(turn, "Stopped");
}

// ---------- Turns ----------

function addTurn(typed) {
  const turn = new Turn(typed, { onEdit: askChanged, canEdit: () => !isBusy() });
  turns.push(turn);
  byId("turns").append(turn.element);
  updateView();
  return turn;
}

function fillTurn(turn, result) {
  turn.result = result;
  turn.showUnderstood(result.question);
  turn.showAnswer(makeAnswerSheet(turn, chat));
  updateView();
}

// A changed question is asked again in its place. The turns after it built on the old one, so they go too.
function askChanged(turn, typed) {
  const place = turns.indexOf(turn);
  const losesAnswers = turns.slice(place + 1).some(later => later.result);
  if (losesAnswers) keepAsOwnChat();

  for (const removed of turns.splice(place)) removed.element.remove();
  ask(typed);
}

// The chat as it is stays in the sidebar, and what is asked next becomes a new one
function keepAsOwnChat() {
  rememberAnswers();
  setOpenChat(null);
  history.replaceState(null, "", "#/");  // so that the kept chat can be opened from the sidebar
  showNotice("The chat before this edit is kept in the sidebar");
}

function rememberAnswers() {
  const results = getResults();
  rememberChat(results[0].typed, results.map(result => result.record_id));
}

function updateView() {
  const isEmpty = turns.length === 0;
  byId("askView").classList.toggle("empty", isEmpty);
  setPlaceholder(isEmpty ? "Ask the railway engineering books" : "Ask a follow-up");
  document.title = isEmpty ? "StructBase" : `${turns[0].typed} | StructBase`;
}

// ---------- The turn in view, with its book page beside it ----------

function showTurn(turn) {
  setInView(turn);
  turn.element.scrollIntoView({ block: "start" });
}

function setInView(turn) {
  turnInView = turn;
  byId("toLatest").hidden = !turn || turn === turns.at(-1);
}

function openResult(turn) {
  const { result } = turn;
  if (result.status === "pages") {
    if (!openFirstPage(result.page_list)) closePage("askView");
  } else if (result.status === "not_found" || result.status === "unverified") {
    openPassage(result.sources[0], { note: "Closest passage, not an answer", byItself: true });
  } else {
    openProof(turn, true);
  }
}

// Scrolling back to an older answer turns the book back to its page
function followScroll() {
  const view = byId("chat").getBoundingClientRect();
  const readingLine = view.top + view.height * 0.2;
  const reading = turns.findLast(turn => turn.element.getBoundingClientRect().top < readingLine);
  if (!reading || reading === turnInView) return;

  setInView(reading);
  if (reading.result && isWide() && isPageOpen("askView")) openResult(reading);
}

let scrollPause = null;
byId("chat").addEventListener("scroll", () => {
  clearTimeout(scrollPause);
  scrollPause = setTimeout(followScroll, 150);
}, { passive: true });

byId("toLatest").onclick = () => {
  const latest = turns.at(-1);
  showTurn(latest);
  if (latest.result) openResult(latest);
};

// ---------- Starting a chat, and opening one by its link ----------

function startNewChat() {
  cancelRun();
  setWaitingChat(null);
  setOpenChat(null);
  turns = [];
  setInView(null);
  byId("turns").replaceChildren();
  closePage("askView");
  clearQuestion();
  updateView();
}

// id: the record of an answer. Without one, the view stays as it was left.
export async function openConversation(id) {
  updateView();
  if (!id) return;

  const known = turns.find(turn => turn.result?.record_id === id);
  if (known) {
    if (isBusy()) return;
    showTurn(known);
    openResult(known);
    return;
  }
  await loadConversation(id);
}

async function loadConversation(id) {
  startNewChat();
  const thisRun = currentRun;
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

for (const link of document.querySelectorAll(".new-chat")) {
  link.onclick = () => {
    startNewChat();
    focusQuestion();
  };
}
document.addEventListener("visibilitychange", () => {
  if (!document.hidden && !byId("askView").hidden) updateView();
});
connectQuestionBox({ ask, stop: stopAnswering });
updateView();

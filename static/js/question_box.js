// The box for a question: it grows with the text. Enter asks, Shift+Enter adds a line, and while an
// answer is being written the button stops it.

import { byId, isWide, make, makeButton } from "./common.js";

const SHORTEST_QUESTION = 3;
const TALLEST_BOX = 120;
const EXAMPLES = [
  ["What is the weight per metre of a 72 x 72 x 4.8 mm square hollow steel section?", "a value"],
  ["Which pages talk about both hollow steel and stainless steel?", "a list of pages"],
  ["How long must concrete be in place before backfill is put against an abutment?", "a rule"],
];

const box = byId("question");
const button = byId("askButton");
let isBusy = false;

export const longestQuestion = box.maxLength;
export const isLongEnough = text => text.length >= SHORTEST_QUESTION;

// ask(question) and stop() are given by the conversation
export function connectQuestionBox({ ask, stop }) {
  box.oninput = update;
  box.onkeydown = event => {
    if (event.key !== "Enter" || event.shiftKey) return;
    event.preventDefault();
    byId("askForm").requestSubmit();
  };
  byId("askForm").onsubmit = event => {
    event.preventDefault();
    const isButton = event.submitter === button;
    if (isBusy) {
      if (isButton) stop();  // Enter never stops an answer by accident
      return;
    }
    const question = box.value.trim();
    if (isLongEnough(question)) ask(question);
  };
  byId("examples").replaceChildren(...EXAMPLES.map(([question, kind]) => makeExample(question, kind, ask)));
  update();
  focusQuestion();
}

function makeExample(question, kind, ask) {
  const example = makeButton("", () => ask(question));
  example.append(make("span", "", question), make("span", "muted small", kind));
  return make("li", "", example);
}

export function clearQuestion() {
  box.value = "";
  update();
}

// On a small screen this would open the keyboard over the answer
export function focusQuestion() {
  if (isWide()) box.focus();
}

export function setPlaceholder(text) {
  box.placeholder = text;
}

export function setBusy(busy) {
  isBusy = busy;
  updateButton();
}

function update() {
  box.style.height = "auto";
  if (box.scrollHeight) box.style.height = `${Math.min(box.scrollHeight + 2, TALLEST_BOX)}px`;
  byId("tooLong").hidden = box.value.length < box.maxLength;
  updateButton();
}

function updateButton() {
  const name = isBusy ? "Stop" : "Ask";
  button.classList.toggle("stops", isBusy);
  byId("askView").classList.toggle("answering", isBusy);
  button.title = name;
  button.setAttribute("aria-label", name);
  button.disabled = !isBusy && !isLongEnough(box.value.trim());
}

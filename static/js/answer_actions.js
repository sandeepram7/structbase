// The quiet line under an answer: find all pages, copy, link, audit trail, and thumbs up or down.

import { callServer, copyText, make, makeButton, makeIcon, makeLink, saveEvent } from "./common.js";

// chat: what an answer may ask of the conversation (see chat.js)
export function makeActions(result, outcome, chat) {
  const isList = result.status === "pages";
  const isUsable = isList || (result.cited.length > 0 && result.status !== "unverified");
  const answersSoFar = chat.getResults();
  const isFollowUp = answersSoFar.indexOf(result) > 0;

  const actions = make("div", "actions", outcome);
  if (!isList) actions.append(makeEveryPage(result, chat));
  if (isUsable) actions.append(makeCopyButton("Copy", () => writeAsText(result)));
  if (isFollowUp) actions.append(makeCopyButton("Copy all answers", () => chat.getResults().map(writeAsText).join("\n\n")));
  actions.append(
    makeCopyButton("Copy link", () => `${location.origin}/#/answer/${result.record_id}`),
    makeLink("Audit trail", `#/audit/${result.record_id}`, "quiet"),
    makeFeedback(result.record_id));
  return actions;
}

function makeCopyButton(name, getText) {
  const button = makeButton(name, () => copyText(getText(), button), "quiet");
  return button;
}

function writeAsText(result) {
  if (result.status === "pages") {
    const labels = result.page_list.pages.map(found => found.passages[0].label);
    return [result.question, result.answer, ...labels].join("\n");
  }

  const answer = result.status === "unverified" ? "Not usable: a number failed the check." : result.answer;
  const sources = result.cited.map(number => {
    const { label, title } = result.sources[number - 1];
    const source = `[${number}] Railway civil engineering books, ${label}`;
    return title ? `${source}, ${title}` : source;
  });
  return [result.question, answer, ...sources].join("\n");
}

// An answer is written from a few passages. This lists every page on its topic.
function makeEveryPage(result, chat) {
  const button = makeButton("Find all pages", async () => {
    if (chat.isBusy()) return;
    button.disabled = true;
    button.textContent = "Finding all pages";
    try {
      const { question } = await callServer("/api/every-page", { q: result.question });
      if (button.isConnected) chat.askComplete(question);
      button.textContent = "Find all pages";
    } catch {
      button.textContent = "Could not find them, try again";
    }
    button.disabled = false;
  }, "quiet");
  button.title = "List every page in the books on this topic";
  return button;
}

// ---------- Feedback ----------

function makeFeedback(recordId) {
  const box = make("div", "feedback");
  const thank = () => box.replaceChildren(make("span", "muted", "Thank you"));

  const useful = makeThumb("up", "Useful", () => {
    saveEvent("useful", recordId);
    thank();
  });
  const notUseful = makeThumb("down", "Not useful", () => {
    saveEvent("not_useful", recordId);
    const { form, input } = makeCommentForm(recordId, thank);
    box.classList.add("is-open");
    box.replaceChildren(form);
    input.focus();
  });
  box.append(useful, notUseful);
  return box;
}

function makeThumb(icon, name, onClick) {
  const button = makeButton("", onClick, "icon-button");
  button.append(makeIcon(icon));
  button.title = name;
  button.setAttribute("aria-label", name);
  return button;
}

function makeCommentForm(recordId, onSent) {
  const input = make("input");
  input.maxLength = 500;
  input.placeholder = "What was wrong or missing? (optional)";
  input.setAttribute("aria-label", "What was wrong or missing");

  const form = make("form", "feedback-form", input, make("button", "", "Send"));
  form.onsubmit = event => {
    event.preventDefault();
    const comment = input.value.trim();
    if (comment) saveEvent("not_useful", recordId, comment);
    onSent();
  };
  return { form, input };
}

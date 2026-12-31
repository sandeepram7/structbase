// Puts an answer together. There are four kinds: found, a list of pages, not found, and not usable.

import { makeActions } from "./answer_actions.js";
import {
  describeOutcome, makeBookSays, makePassageList, makeRelated, makeSentence, makeSources, makeStandards, makeWarning,
} from "./answer_parts.js";
import { make, makeButton, plural } from "./common.js";
import { makePageList } from "./page_list.js";

const SHORT_ANSWER = 220;  // shown in large type

// chat: what an answer may ask of the conversation (see chat.js)
export function makeAnswerSheet(turn, chat) {
  const { result } = turn;
  let parts, outcome = null;

  if (result.status === "pages") parts = [makePageList(result)];
  else if (result.status === "not_found") parts = makeNotFound(result, chat);
  else if (result.status === "unverified") parts = makeUnverified(result);
  else {
    parts = makeFound(turn);
    outcome = make("span", ...describeOutcome(result));
  }
  return [...parts, makeActions(result, outcome, chat)].filter(Boolean);
}

function makeFound(turn) {
  const { result } = turn;
  const headline = result.evidence?.mixed ? null : result.headline;
  const isLarge = !headline && result.answer.length < SHORT_ANSWER;
  const sentence = makeSentence(result, isLarge);
  const saysMore = sentence.textContent.trim() !== headline;

  const moves = result.moves.map(move =>
    make("p", "muted small", `${move.number} was found in source ${move.found_in}, not in the one first cited, so that source was added.`));
  return [
    headline ? make("p", "headline", headline) : null,
    saysMore ? sentence : null,
    ...moves,
    makeWarning(result.evidence),
    makeBookSays(turn),
    makeSources(turn),
    result.standards.length ? makeStandards(result.standards) : null,
    result.related.length ? makeRelated(result.related) : null,
  ];
}

// ---------- No answer ----------

function makeNotFound(result, chat) {
  const { title, explanation } = explainNotFound(result);
  const missing = result.missing_clauses.join(" or ");
  const readMore = makeButton(result.off_topic ? "Read them anyway" : "Look further", () => chat.lookFurther(result));
  return [
    make("p", "sentence large", title),
    missing ? make("p", "warning", `No clause ${missing} was found in the books. Check the number.`) : null,
    make("p", "muted", explanation),
    result.did_you_mean.length ? makeSuggestions(result.did_you_mean, chat) : null,
    result.looked_further ? null : make("p", "", readMore),
    makePassageList("Closest passages", result.sources),
  ];
}

function explainNotFound(result) {
  const read = plural(result.sources.length, "passage");
  if (result.off_topic) {
    return {
      title: "The books do not seem to cover this",
      explanation: "No passage is close to this question, so none was read. You can have the closest ones read anyway, which takes longer.",
    };
  }
  if (result.looked_further) {
    return {
      title: "Still no answer found",
      explanation: `These ${read} do not answer it either. The books may not cover it, or may use other words for it.`,
    };
  }
  return {
    title: "No answer found",
    explanation: `The ${read} that fit this question best do not answer it. You can have the passages ranked after them read too, which takes longer.`,
  };
}

function makeSuggestions(questions, chat) {
  const items = questions.map(question => {
    const suggestion = makeButton(question, () => chat.askComplete(question), "link");
    return make("li", "", suggestion);
  });
  return make("div", "", "Did you mean:", make("ul", "links", ...items));
}

// ---------- An answer that failed the check: hidden, but not kept from the engineer ----------

function makeUnverified(result) {
  const sentence = makeSentence(result, false);
  sentence.hidden = true;
  const reveal = makeButton("Show the answer anyway", () => {
    sentence.hidden = false;
    reveal.remove();
  });

  const numbers = result.flags.map(flag => flag.number).filter(Boolean).join(", ");
  const reason = numbers
    ? `It contains ${numbers}, which is in none of the passages it was written from, so it is hidden.`
    : "It does not say which passage it comes from, so it is hidden.";
  return [
    make("p", "sentence large bad", "Do not use this answer"),
    make("p", "", reason),
    make("p", "", reveal),
    sentence,
    makePassageList("Read these passages instead", result.sources),
  ];
}

// The full audit of one answer, written to be read: where each number came from, what was read, and the
// model's own words before any check.

import { byId, callServer, make, makeButton, makeLink, makePart, passageTitle, saveEvent } from "./common.js";
import { findAlsoCited } from "./answer_parts.js";
import { closePage, viewerFor } from "./scan.js";

const openPassage = viewerFor("auditView");

const OUTCOMES = {
  verified: "Every number in the answer is in the passage it cites, or was in the question.",
  corrected: "A number was in a different passage than the one cited, so that passage was added as a source.",
  unverified: "At least one number is in none of the passages, or no passage was cited, so the answer was hidden.",
  pages: "The model worked out which topics were meant. The pages were then found by searching every passage of the three books.",
  not_found: "The model said the passages do not answer the question.",
};
const SEARCHES = { exact: "exact number", keyword: "same words", meaning: "similar meaning" };

const makeTable = (headings, rows) => make("div", "", make("table", "",
  make("thead", "", make("tr", "", ...headings.map(heading => make("th", "", heading)))),
  make("tbody", "", ...rows.map(cells => make("tr", "", ...cells.map(cell => make("td", "", cell)))))));

function numberOrigin(number, cited) {
  if (number.in_question) return "In the question";
  if (number.calculated) return `Calculated: ${number.calculated}. The result was recomputed by code`;
  const citedIn = number.found_in.filter(passage => cited.includes(passage));
  if (citedIn.length) return `In passage ${citedIn.join(", ")}, which is cited`;
  return "In none of the passages";
}

const foundBy = passage => Object.entries(passage.found_by)
  .map(([search, rank]) => `${SEARCHES[search] || search}: place ${rank}`).join(", ") || "Next in the ranking";

export async function openAudit(id) {
  const view = byId("auditView");
  view.replaceChildren();
  closePage("auditView");
  let result, record;
  try {
    const key = encodeURIComponent(id);
    [result, record] = await Promise.all([callServer(`/api/answer/${key}`), callServer(`/api/record/${key}`)]);
  } catch (error) {
    view.replaceChildren(make("p", "sheet part", error.message));
    return;
  }
  saveEvent("audit_opened", id);

  const numbers = result.numbers.length
    ? makeTable(["Number", "Where it comes from"], result.numbers.map(number => [number.number, numberOrigin(number, result.cited)]))
    : make("p", "", "The answer contains no numbers.");
  const passages = makeTable(["", "Passage", "How it was found", ""], result.sources.map((passage, index) => [
    String(index + 1),
    make("span", "", makeButton(passage.label, () => openPassage(passage, { note: "Passage marked in yellow" }), "link"),
      make("br"), make("span", "muted small", passageTitle(passage))),
    foundBy(passage),
    result.cited.includes(index + 1) ? "Cited" : "",
  ]));
  const raw = [make("p", "sentence", record.raw_llm_answer)];
  if (record.first_attempt) {
    const { asked_again: askedAgain } = record.first_attempt;
    raw.unshift(make("p", "", askedAgain
      ? `The model first found no answer, so it was asked whether the books contradict the question: "${askedAgain}" First attempt:`
      : "The first attempt failed the number check, so the model was asked once more. First attempt:"),
      make("p", "sentence", record.first_attempt.answer),
      make("p", "", "Second attempt:"));
  }
  const when = new Date(record.time_utc).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });

  const noModel = result.page_list || result.off_topic;  // nothing was written by the model
  const topics = result.page_list && makeTable(["Topic", "Words searched for", "Pages"],
    result.page_list.topics.map((topic, index) => [topic.name, topic.names.join(", "), String(result.page_list.counts[index])]));

  view.replaceChildren(make("article", "sheet",
    make("div", "answer-top", makeLink("Back to the answer", `#/answer/${id}`, "small"),
      make("p", "sentence large", result.question),
      result.typed !== result.question ? make("p", "muted", `Typed as a follow-up: "${result.typed}". The model wrote it out as the full question above.`) : null, make("p", "muted small", `Answered ${when}, record ${id}`)),
    makePart("Result of the check", make("p", "", result.off_topic ? "No passage was close enough to the question, so the model was not asked." : OUTCOMES[result.status])),
    topics ? makePart("What was searched for", topics) : makePart("Every number in the answer", numbers),
    topics ? null : makePart(result.off_topic ? "Closest passages, not read" : result.looked_further ? "Passages read, ranked after the first 5" : "Passages read", passages),
    noModel ? null : makePart("The model's own words, before the check", ...raw),
    makePart("Models and time",
      make("p", "", `${record.answer_model} ${topics ? "understood the request" : "writes the answers"} and ${record.embedding_model} helped the search.`),
      make("p", "", `${Math.round(record.timing.total_s)} seconds in total${noModel ? "" : `, for ${record.timing.prompt_tokens.toLocaleString()} tokens read and ${record.timing.answer_tokens} written`}.`),
      make("p", "", makeLink("The same record as data (JSON)", `/api/record/${id}`)))));
  const alsoCited = result.proof ? findAlsoCited(result) : [];
  if (result.sources.length) openPassage(result.sources[(result.proof || 1) - 1], { alsoCited, byItself: true });
}

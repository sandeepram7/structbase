// The full audit of one answer, written to be read: where each number came from, what was read, and the
// model's own words before any check.

import { byId, callServer, make, makeButton, makeLink, makePart, passageTitle } from "./common.js";
import { openPassage } from "./scan.js";

const OUTCOMES = {
  verified: "Every number in the answer is in the passage it cites, or was in the question.",
  corrected: "A number was in a different passage than the one cited, so that passage was added as a source.",
  unverified: "At least one number is in none of the passages, or no passage was cited, so the answer was hidden.",
  not_found: "The model said the passages do not answer the question. Nothing was made up to fill the gap.",
};
const SEARCHES = { exact: "exact number", keyword: "same words", meaning: "similar meaning" };

const makeTable = (headings, rows) => make("div", "", make("table", "",
  make("thead", "", make("tr", "", ...headings.map(heading => make("th", "", heading)))),
  make("tbody", "", ...rows.map(cells => make("tr", "", ...cells.map(cell => make("td", "", cell)))))));

function numberOrigin(number, cited) {
  if (number.in_question) return "Typed in the question";
  const citedIn = number.found_in.filter(passage => cited.includes(passage));
  if (citedIn.length) return `In passage ${citedIn.join(", ")}, which is cited`;
  return "In none of the passages";
}

const foundBy = passage => Object.entries(passage.found_by)
  .map(([search, rank]) => `${SEARCHES[search] || search}: place ${rank}`).join(", ") || "Next in the ranking";

export async function openAudit(id) {
  const view = byId("auditView");
  view.replaceChildren();
  let result, record;
  try {
    const key = encodeURIComponent(id);
    [result, record] = await Promise.all([callServer(`/api/answer/${key}`), callServer(`/api/record/${key}`)]);
  } catch (error) {
    view.replaceChildren(make("p", "sheet part", error.message));
    return;
  }

  const numbers = result.numbers.length
    ? makeTable(["Number", "Where it comes from"], result.numbers.map(number => [number.number, numberOrigin(number, result.cited)]))
    : make("p", "", "The answer contains no numbers.");
  const passages = makeTable(["", "Passage", "How it was found", ""], result.sources.map((passage, index) => [
    String(index + 1),
    make("span", "", makeButton(passage.label, () => openPassage(passage, { note: "Passage marked in yellow", scrollTo: true }), "link"),
      make("br"), make("span", "muted small", passageTitle(passage))),
    foundBy(passage),
    result.cited.includes(index + 1) ? "Cited" : "",
  ]));
  const raw = [make("p", "sentence", record.raw_llm_answer)];
  if (record.first_attempt) {
    raw.unshift(make("p", "", "The first attempt failed the number check, so the model was asked once more. First attempt:"),
      make("p", "sentence", record.first_attempt.answer),
      make("p", "", "Second attempt:"));
  }
  const when = new Date(record.time_utc).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });

  view.replaceChildren(make("article", "sheet",
    make("div", "answer-top", makeLink("Back to the answer", `#/answer/${id}`, "small"),
      make("p", "sentence large", result.question), make("p", "muted small", `Answered ${when}, record ${id}`)),
    makePart("Result of the check", make("p", "", OUTCOMES[result.status])),
    makePart("Every number in the answer", numbers),
    makePart(result.looked_further ? "Passages read, ranked after the first 5" : "Passages read", passages),
    makePart("The model's own words, before the check", ...raw),
    makePart("Models and time",
      make("p", "", `${record.answer_model} wrote the answer and ${record.embedding_model} helped the search. Both run on this server and have no internet access.`),
      make("p", "", `${Math.round(record.timing.total_s)} seconds in total, for ${record.timing.prompt_tokens.toLocaleString()} tokens read and ${record.timing.answer_tokens} written.`),
      make("p", "", makeLink("The same record as data (JSON)", `/api/record/${id}`)))));
  if (result.sources.length) openPassage(result.sources[(result.proof || 1) - 1]);
}

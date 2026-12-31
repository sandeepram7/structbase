// One question and its answer on the page: showing it, changing the question, and showing progress.

import { copyText, make, makeButton } from "./common.js";
import { isLongEnough, longestQuestion } from "./question_box.js";

const WORDS_SHOWN_MS = 3500;

export class Turn {
  // onEdit(turn, newQuestion) and canEdit() are given by the conversation
  constructor(typed, { onEdit, canEdit }) {
    this.typed = typed;
    this.result = null;
    this.onEdit = onEdit;
    this.canEdit = canEdit;

    this.question = make("div", "question");
    this.understood = make("div", "understood");
    this.body = make("div", "answer");
    this.element = make("article", "turn", this.question, this.understood, this.body);
    this.showQuestion();
  }

  // ---------- The question ----------

  showQuestion() {
    const copy = makeButton("Copy", () => copyText(this.typed, copy), "quiet");
    const edit = makeButton("Edit", () => this.editQuestion(this.typed), "quiet edit");
    this.question.replaceChildren(make("div", "question-tools", copy, edit), make("p", "asked", this.typed));
  }

  // How a follow-up was understood, so that the engineer can correct it before trusting the answer
  showUnderstood(question) {
    if (question === this.typed) {
      this.understood.replaceChildren();
      return;
    }
    const change = makeButton("Change", () => this.editQuestion(question), "link edit");
    this.understood.replaceChildren("Understood as: ", question, " ", change);
  }

  editQuestion(text) {
    if (!this.canEdit()) return;
    const field = make("textarea");
    field.value = text;
    field.maxLength = longestQuestion;
    field.setAttribute("aria-label", "Change the question");

    const cancel = () => this.showQuestion();
    const send = () => {
      const typed = field.value.trim();
      if (isLongEnough(typed) && this.canEdit()) this.onEdit(this, typed);
    };
    field.onkeydown = event => {
      event.stopPropagation();
      if (event.key === "Escape") cancel();
      if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        send();
      }
    };

    const buttons = make("div", "actions", makeButton("Cancel", cancel, "quiet"), makeButton("Ask", send, "primary"));
    this.question.replaceChildren(make("div", "editing", field, buttons));
    field.style.height = `${field.scrollHeight}px`;
    field.focus();
  }

  // ---------- The answer's place ----------

  // One line that says what is being done. With several things to say, it says them in turn.
  showWorking(...words) {
    this.stopWorking();
    const line = make("p", "working", words[0]);
    line.setAttribute("aria-live", "off");
    this.body.replaceChildren(line);

    let shown = 0;
    if (words.length > 1) {
      this.nextWords = setInterval(() => {
        shown += 1;
        line.textContent = words[shown % words.length];
      }, WORDS_SHOWN_MS);
    }
  }

  stopWorking() {
    clearInterval(this.nextWords);
  }

  showAnswer(parts) {
    this.stopWorking();
    this.body.replaceChildren(...parts);
  }

  showAskAgain(title, reason, askAgain) {
    const parts = [make("p", "sentence large", title)];
    if (reason) parts.push(make("p", "muted", reason));
    parts.push(make("p", "", makeButton("Ask again", askAgain)));
    this.showAnswer(parts);
  }
}

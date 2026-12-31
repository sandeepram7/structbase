// The answer to "Which pages mention ...?": pictures of the first pages, and links to all of them.

import { makeShortList, openPassage } from "./answer_parts.js";
import { callServer, make, makeButton, makePart, passageTitle, plural, shorten } from "./common.js";
import { drawPage } from "./scan.js";

const PAGES_SHOWN = 8;
const PICTURES_SHOWN = 5;
const MOST_NAMES = 10;

export function makePageList(result) {
  const body = make("div", "stack");
  const show = () => body.replaceChildren(...makeParts(result, show));
  show();
  return body;
}

// showAgain: called when the engineer changed the words searched for
function makeParts(result, showAgain) {
  const list = result.page_list;
  const inHeading = list.pages.filter(found => found.in_title);
  const others = list.pages.filter(found => !found.in_title);

  const parts = [
    make("p", "headline", list.pages.length ? plural(list.pages.length, "page") : "No page"),
    make("p", "sentence", describe(list)),
    list.pages.length ? makePictures([...inHeading, ...others]) : null,
    makeNamesForm(result, showAgain),
    makePageLinks("In a heading or title", inHeading),
    makePageLinks(inHeading.length ? "Also mentioned on" : "Mentioned on", others),
    makePageLinks("Not on the same page, but close together", list.near),
    makePageLinks("May be about it in other words", list.other_words),
  ];
  return parts.filter(Boolean);
}

function describe(list) {
  const verb = list.pages.length > 1 ? "mention" : "mentions";
  const names = list.topics.map(topic => topic.name);
  return list.together ? `${verb} both ${names.join(" and ")}.` : `${verb} ${names.join(" or ")}.`;
}

// ---------- Opening a page ----------

export function openFirstPage(list) {
  const first = [...list.pages, ...list.near, ...list.other_words][0];
  if (first) openPage(first, true);
  return Boolean(first);
}

function openPage(found, byItself = false) {
  openPassage(found.passages[0], { placed: findMarks(found), note: "Passages about it marked in yellow", byItself });
}

function findMarks(found) {
  const page = found.passages[0].pdf_pages[0];
  const marks = found.passages.flatMap(passage => passage.boxes.filter(box => box.page === page));
  return { page, marks };
}

// ---------- Pictures and links ----------

function makePictures(pages) {
  return make("div", "pictures", ...pages.slice(0, PICTURES_SHOWN).map(makePicture));
}

function makePicture(found) {
  const first = found.passages[0];
  const { page, marks } = findMarks(found);
  const { holder, image } = drawPage(first.book, page, marks);
  image.alt = "";  // the words under the picture say the same

  const printed = first.printed_pages[0];
  const place = `Part ${first.book.slice(-1)}, ${printed ? `page ${printed}` : `PDF page ${page}`}`;
  const picture = makeButton("", () => openPage(found), "picture");
  picture.append(holder, make("span", "small", place));
  picture.title = passageTitle(first);
  return picture;
}

function makePageLinks(title, pages) {
  if (!pages.length) return null;
  const items = pages.map(found => {
    const titles = [...new Set(found.passages.map(passageTitle))].filter(Boolean);
    const open = makeButton(found.passages[0].label, () => openPage(found), "link");
    return make("li", "", open, " ", make("span", "muted small", titles.map(shorten).join("; ")));
  });
  return makePart(title, makeShortList(items, PAGES_SHOWN, rest => `Show ${rest} more`));
}

// ---------- The words searched for, which the engineer can change ----------

function makeNamesForm(result, showAgain) {
  const list = result.page_list;
  const inputs = list.topics.map(topic => {
    const input = make("input");
    input.value = topic.names.join(", ");
    input.maxLength = 300;
    return input;
  });
  const labels = list.topics.map((topic, index) => {
    const count = make("span", "muted small", `${topic.name}: ${plural(list.counts[index], "page")}`);
    return make("label", "names", count, inputs[index]);
  });

  const form = make("form", "names-form", ...labels, make("button", "", "Search again"));
  form.onsubmit = async event => {
    event.preventDefault();
    const topics = list.topics.map((topic, index) => ({ name: topic.name, names: readNames(inputs[index].value) }));
    if (topics.some(topic => !topic.names.length)) return;
    try {
      result.page_list = await callServer("/api/pages", { topics, together: list.together });
      showAgain();
    } catch (error) {
      form.append(make("p", "bad", error.message));
    }
  };
  return make("details", "", make("summary", "", "Words searched for"), form);
}

function readNames(text) {
  const names = text.split(",").map(name => name.trim()).filter(Boolean);
  return names.slice(0, MOST_NAMES);
}

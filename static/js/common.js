// Small helpers shared by every view.

export const byId = id => document.getElementById(id);

// A link can carry a label, as in ?from=demo. It is saved with each question in the audit log.
// It is remembered for the next visit, and links copied from the page do not carry it.
const fromLink = new URLSearchParams(location.search).get("from")?.toLowerCase();
if (/^[a-z0-9-]{1,20}$/.test(fromLink || "")) localStorage.setItem("linkLabel", fromLink);
export const linkLabel = localStorage.getItem("linkLabel");

export function make(tag, className, ...children) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  element.append(...children.filter(child => child != null));
  return element;
}

export function makeButton(text, onClick, className) {
  const button = make("button", className, text);
  button.type = "button";
  button.onclick = onClick;
  return button;
}

export function makeIcon(name) {
  const [svg, use] = ["svg", "use"].map(tag => document.createElementNS("http://www.w3.org/2000/svg", tag));
  svg.setAttribute("class", "icon");
  svg.setAttribute("aria-hidden", "true");
  use.setAttribute("href", `icons.svg#${name}`);
  svg.append(use);
  return svg;
}

export function makeLink(text, href, className) {
  const link = make("a", className, text);
  link.href = href;
  return link;
}

// Room for the book page beside the text. Without it, the page opens over the text, only when asked for.
export const isWide = () => window.innerWidth > 1000;

// One titled part of a sheet
export function makePart(title, ...children) {
  return make("div", "part", title ? make("h2", "", title) : null, ...children);
}

export async function callServer(url, body, signal) {
  const request = body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {};
  const response = await fetch(url, { ...request, signal }).catch(error => {
    if (error.name === "AbortError") throw error;
    throw new Error("The server could not be reached. Check your connection.");
  });
  if (!response.ok) {
    const detail = (await response.json().catch(() => ({}))).detail;
    throw new Error(typeof detail === "string" ? detail : "The server did not accept this request. Check the text and try again.");
  }
  return response.status === 204 ? null : response.json();
}

// Feedback, and what was used besides asking, for the events log. The page never waits for it.
export function saveEvent(kind, about, comment) {
  return callServer("/api/event", { kind, about: about.slice(0, 500), comment, link_label: linkLabel }).catch(() => {});
}

export async function copyText(text, button) {
  const label = button.textContent;
  try {
    await navigator.clipboard.writeText(text);
    button.textContent = "Copied";
  } catch {
    button.textContent = "This browser blocks copying";
  }
  setTimeout(() => { button.textContent = label; }, 2000);
}

export const untitledTable = "Table with no title in the book";
export const passageTitle = passage => passage.title || (passage.type === "table" ? untitledTable : passage.section || "");
export const plural = (count, word) => `${count} ${word}${count === 1 ? "" : "s"}`;

const SHORT_TEXT = 110;

// The first words of a long text, without cutting one in half
export function shorten(text) {
  if (text.length <= SHORT_TEXT) return text;
  return `${text.slice(0, SHORT_TEXT).replace(/\s+\S*$/, "")} ...`;
}

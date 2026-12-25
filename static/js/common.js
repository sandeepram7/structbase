// Small helpers shared by every view.

export const byId = id => document.getElementById(id);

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

export function makeLink(text, href, className) {
  const link = make("a", className, text);
  link.href = href;
  return link;
}

// Puts a view's current link in the address bar, and in its tab so that coming back returns to it.
export function setAddress(tab, view, address) {
  byId(tab).href = address;
  if (!byId(view).hidden) history.replaceState(null, "", address);
}

// One titled part of a sheet
export function makePart(title, ...children) {
  return make("div", "part", title ? make("h2", "", title) : null, ...children);
}

export async function callServer(url, body) {
  const response = await fetch(url, body && {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    const detail = (await response.json().catch(() => ({}))).detail;
    throw new Error(typeof detail === "string" ? detail : "The server did not accept this request. Check the text and try again.");
  }
  return response.json();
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

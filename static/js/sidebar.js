// The sidebar: past chats (kept in this browser only) with search, rename and delete, and light or dark.

import { byId, copyText, make, makeButton, makeIcon, makeLink } from "./common.js";

const page = document.documentElement;
const store = {  // storage can be blocked: then nothing is remembered
  read(key) { try { return localStorage.getItem(key); } catch { return null; } },
  write(key, value) { try { localStorage.setItem(key, value); } catch { /* blocked */ } },
};

// ---------- The chats: { id: its latest answer, question: its first question, title, time } ----------

const CHATS_KEY = "recentQuestions";
const CHATS_KEPT = 100;
let openChat = null;  // the id of the chat on screen
let waitingFor = null;  // the first question of a chat that has no answer yet

function readChats() {
  try { return JSON.parse(store.read(CHATS_KEY)) || []; } catch { return []; }
}

function saveChats(chats) {
  store.write(CHATS_KEY, JSON.stringify(chats.slice(0, CHATS_KEPT)));
  showChats();
}

// "What is the weight per metre of ..." -> "Weight per metre of ...": the words that tell chats apart come first
function shortTitle(question) {
  const words = question.replace(/^(what (is|are)|give me|show me)\s+(the\s+)?/i, "").replace(/\?+$/, "").trim();
  return words ? words[0].toUpperCase() + words.slice(1) : question;
}

export function rememberChat(question, answerIds) {
  waitingFor = null;
  const chats = readChats();
  const isThis = chat => chat.id === openChat || answerIds.includes(chat.id);
  const title = chats.find(isThis)?.title;
  const others = chats.filter(chat => !isThis(chat));
  openChat = answerIds.at(-1);
  saveChats([{ question, title, id: openChat, time: Date.now() }, ...others]);
}

export function setWaitingChat(question) {
  waitingFor = question;
  showChats();
}

export function setOpenChat(id) {
  openChat = id;
  showChats();
}

function daysAgo(time) {
  const midnight = new Date().setHours(0, 0, 0, 0);
  if (!time) return "Older";  // saved before times were kept
  if (time >= midnight) return "Today";
  if (time >= midnight - 864e5) return "Yesterday";
  return time >= midnight - 7 * 864e5 ? "Last 7 days" : "Older";
}

function makeRow(chat) {
  const name = chat.title || shortTitle(chat.question);
  const link = makeLink(name, `#/answer/${chat.id}`);
  link.title = chat.question;
  const more = makeButton("", () => openMenu(chat, row, more), "icon-button");
  more.append(makeIcon("more"));
  more.setAttribute("aria-label", `Options for ${name}`);
  const row = make("div", "chat-row", link, more);
  if (chat.id === openChat) link.setAttribute("aria-current", "page");
  return row;
}

export function showChats() {
  const wanted = byId("chatSearch").value.trim().toLowerCase();
  const chats = readChats().filter(chat => `${chat.title || ""} ${chat.question}`.toLowerCase().includes(wanted));
  const rows = [];
  if (waitingFor && !openChat && !wanted) rows.push(make("div", "chat-row running", makeLink(shortTitle(waitingFor), "#/")));
  let group = null;
  for (const chat of chats) {
    if (daysAgo(chat.time) !== group) rows.push(make("h2", "", group = daysAgo(chat.time)));
    rows.push(makeRow(chat));
  }
  if (!rows.length) rows.push(make("p", "muted small", wanted ? "No chat has these words" : "Your chats will appear here"));
  byId("chats").replaceChildren(...rows);
}

// ---------- One chat's menu ----------

const menu = byId("chatMenu");

function openMenu(chat, row, button) {
  const makeItem = (icon, text, act) => {
    const item = makeButton("", () => act(item), icon === "delete" ? "bad" : "");
    item.append(makeIcon(icon), make("span", "", text));
    return item;
  };
  menu.replaceChildren(
    makeItem("rename", "Rename", () => { menu.hidePopover(); rename(chat, row); }),
    makeItem("link", "Copy link", item => copyText(`${location.origin}/#/answer/${chat.id}`, item.querySelector("span"))),
    makeItem("delete", "Delete", () => { menu.hidePopover(); deleteChats([chat.id]); }));
  menu.showPopover();
  const place = button.getBoundingClientRect();
  menu.style.left = `${Math.min(place.left, innerWidth - menu.offsetWidth - 8)}px`;
  menu.style.top = `${Math.min(place.bottom + 4, innerHeight - menu.offsetHeight - 8)}px`;
  row.classList.add("has-menu");
  menu.addEventListener("toggle", () => row.classList.remove("has-menu"), { once: true });
  menu.firstChild.focus();
}

function rename(chat, row) {
  const input = make("input");
  input.value = chat.title || shortTitle(chat.question);
  input.maxLength = 100;
  input.setAttribute("aria-label", "Name of this chat");
  let isDone = false;
  const finish = isKept => {
    if (isDone) return;
    isDone = true;
    const title = input.value.trim();
    saveChats(readChats().map(other => isKept && title && other.id === chat.id ? { ...other, title } : other));
  };
  input.onkeydown = event => {
    event.stopPropagation();
    if (event.key === "Enter" || event.key === "Escape") finish(event.key === "Enter");
  };
  input.onblur = () => finish(true);
  row.replaceChildren(input);
  input.select();
}

let hideNotice = null;

export function showNotice(...parts) {
  const notice = byId("notice");
  notice.replaceChildren(...parts);
  notice.hidden = false;
  clearTimeout(hideNotice);
  hideNotice = setTimeout(() => { notice.hidden = true; }, 7000);
}

// Deleting is done at once and can be undone, which is quicker and safer than asking each time
function deleteChats(ids) {
  const before = readChats();
  saveChats(before.filter(chat => !ids.includes(chat.id)));
  if (ids.includes(openChat)) byId("newChat").click();
  const undo = makeButton("Undo", () => { saveChats(before); byId("notice").hidden = true; }, "link");
  showNotice(ids.length > 1 ? `${ids.length} chats deleted` : "Chat deleted", undo);
}

// ---------- Search ----------

const searchBox = byId("chatSearch");
function setSearching(isOn) {
  byId("searchChats").hidden = isOn;
  searchBox.hidden = !isOn;
  searchBox.value = "";
  showChats();
}
byId("searchChats").onclick = () => { setCollapsed(false); setSearching(true); searchBox.focus(); };
searchBox.oninput = showChats;
searchBox.onblur = () => { if (!searchBox.value) setSearching(false); };
searchBox.onkeydown = event => {
  event.stopPropagation();
  if (event.key === "Escape") { setSearching(false); byId("searchChats").focus(); }
};

// ---------- Full or narrow. On a small screen it makes room for the book page, unless opened by hand ----------

const isPhone = () => innerWidth <= 900;  // there it slides over the page
const isTight = () => innerWidth < 1360 && document.body.classList.contains("book-open");
let isOpenedByHand = false;

function setCollapsed(isCollapsed) {
  if (isPhone()) {
    document.body.classList.toggle("drawer-open", !isCollapsed);
    return;
  }
  isOpenedByHand = !isCollapsed && isTight();
  if (!isTight()) store.write("sidebar", isCollapsed ? "narrow" : "full");
  fitSidebar();
}

function fitSidebar() {
  const isNarrow = !isPhone() && !(isOpenedByHand && isTight()) && (isTight() || store.read("sidebar") === "narrow");
  document.body.classList.toggle("rail", isNarrow);
  const name = isNarrow ? "Show chats" : "Hide chats";
  byId("collapse").title = name;
  byId("collapse").setAttribute("aria-label", name);
}

byId("collapse").onclick = () => setCollapsed(isPhone() || !document.body.classList.contains("rail"));
byId("openDrawer").onclick = () => setCollapsed(false);
byId("shade").onclick = () => setCollapsed(true);
byId("sidebar").addEventListener("click", event => { if (event.target.closest("a")) document.body.classList.remove("drawer-open"); });
document.addEventListener("bookchange", () => { if (!isTight()) isOpenedByHand = false; fitSidebar(); });
addEventListener("resize", fitSidebar);

// ---------- Light or dark: the device's setting until the button is used, then remembered ----------

const darkDevice = matchMedia("(prefers-color-scheme: dark)");
const isDark = () => (page.style.colorScheme || (darkDevice.matches ? "dark" : "light")) === "dark";
function nameThemeButton() {
  const name = isDark() ? "Light mode" : "Dark mode";
  byId("theme").title = name;
  byId("theme").querySelector("span").textContent = name;
}
byId("theme").onclick = () => {
  page.style.colorScheme = isDark() ? "light" : "dark";
  store.write("theme", page.style.colorScheme);
  nameThemeButton();
};
darkDevice.addEventListener("change", nameThemeButton);

nameThemeButton();
fitSidebar();
showChats();

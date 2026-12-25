// Which view the address asks for. Every answer, table and audit has its own link:
//   #/   #/answer/ID   #/audit/ID   #/tables/WORDS   #/table/ID
// Each tab returns to where that view was left: nothing is cleared by looking at another one.

import { byId } from "./common.js";
import { openConversation } from "./answer.js";
import { openAudit } from "./audit.js";
import { showViewerOf } from "./scan.js";
import { findTables, openTable, showTableError } from "./tables.js";

const VIEWS = { answer: "askView", audit: "auditView", tables: "tablesView", table: "tablesView" };
let tablesAddress = null;  // what the table view already shows

function openAddress() {
  const [, name, value = ""] = location.hash.split("/");
  const argument = decodeURIComponent(value);
  const view = VIEWS[name] || "askView";
  for (const id of ["askView", "tablesView", "auditView"]) byId(id).hidden = id !== view;
  const tab = view === "tablesView" ? "tablesTab" : "askTab";
  for (const id of ["askTab", "tablesTab"]) byId(id).setAttribute("aria-current", id === tab ? "page" : "false");
  showViewerOf(view);

  if (view === "askView") openConversation(argument);
  else if (view === "auditView") openAudit(argument);
  else if (location.hash !== tablesAddress) {
    tablesAddress = location.hash;
    byId("tablesTab").href = location.hash;
    const opening = name === "table" ? findTables("").then(() => openTable(argument)) : findTables(argument);
    opening.catch(showTableError);
  }
}

// ---------- Light or dark: the device's setting until the button is used, then remembered ----------

const darkDevice = matchMedia("(prefers-color-scheme: dark)");
const page = document.documentElement;
const isDark = () => (page.style.colorScheme || (darkDevice.matches ? "dark" : "light")) === "dark";
const nameThemeButton = () => { byId("theme").textContent = isDark() ? "Light mode" : "Dark mode"; };
byId("theme").onclick = () => {
  page.style.colorScheme = isDark() ? "light" : "dark";
  try { localStorage.setItem("theme", page.style.colorScheme); } catch { /* storage is blocked: lasts until the page closes */ }
  nameThemeButton();
};
darkDevice.addEventListener("change", nameThemeButton);
nameThemeButton();

window.addEventListener("hashchange", openAddress);
openAddress();

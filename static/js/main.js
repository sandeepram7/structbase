// Which view the address asks for. Every answer, table and audit has its own link:
//   #/   #/answer/ID   #/audit/ID   #/tables/WORDS   #/table/ID

import { byId } from "./common.js";
import { openSavedAnswer, openStart } from "./answer.js";
import { openAudit } from "./audit.js";
import { clearViewer } from "./scan.js";
import { findTables, openTable, showTableError } from "./tables.js";

const VIEWS = { answer: "askView", audit: "auditView", tables: "tablesView", table: "tablesView" };

function openAddress() {
  const [, name, value = ""] = location.hash.split("/");
  const argument = decodeURIComponent(value);
  const view = VIEWS[name] || "askView";
  for (const id of ["askView", "tablesView", "auditView"]) byId(id).hidden = id !== view;
  const tab = view === "tablesView" ? "tablesTab" : "askTab";
  for (const id of ["askTab", "tablesTab"]) byId(id).setAttribute("aria-current", id === tab ? "page" : "false");
  clearViewer();
  if (name !== "answer") openStart();  // an answer still being written must not take over another view

  if (name === "answer") openSavedAnswer(argument);
  else if (name === "audit") openAudit(argument);
  else if (name === "tables") findTables(argument).catch(showTableError);
  else if (name === "table") findTables("").then(() => openTable(argument)).catch(showTableError);
}

window.addEventListener("hashchange", openAddress);
openAddress();

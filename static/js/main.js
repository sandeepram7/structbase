// Which view the address asks for. Every answer, table and audit has its own link:
//   #/   #/answer/ID   #/audit/ID   #/tables/WORDS   #/table/ID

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
  byId("tablesTab").setAttribute("aria-current", view === "tablesView" ? "page" : "false");
  showViewerOf(view);

  if (view !== "askView") document.title = view === "tablesView" ? "Tables | StructBase" : "Audit | StructBase";
  if (view === "askView") openConversation(argument);
  else if (view === "auditView") openAudit(argument);
  else if (location.hash !== tablesAddress) {
    tablesAddress = location.hash;
    byId("tablesTab").href = location.hash;
    const opening = name === "table" ? findTables("").then(() => openTable(argument)) : findTables(argument);
    opening.catch(showTableError);
  }
}

window.addEventListener("hashchange", openAddress);
openAddress();

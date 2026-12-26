// Find a table: look one up by a few words, filter its rows, see the row on the scan. No LLM involved.

import { byId, callServer, copyText, make, makeButton, makeLink, passageTitle, plural, saveEvent, untitledTable } from "./common.js";
import { closePage, rowMarks, viewerFor } from "./scan.js";

const openPassage = viewerFor("tablesView");

const results = byId("tableResults");
const tableBox = byId("table");
let latest = 0;  // the newest request wins

export async function findTables(query) {
  const request = ++latest;
  byId("tableQuery").value = query;
  tableBox.replaceChildren();
  results.replaceChildren();
  closePage("tablesView");
  byId("tableExamples").hidden = Boolean(query);
  if (!query) return;
  const tables = await callServer(`/api/tables?q=${encodeURIComponent(query)}`);
  if (request !== latest) return;
  saveEvent("tables_searched", query);
  if (!tables.length) {
    results.replaceChildren(make("p", "sheet part", `No table contains "${query}". Try fewer words, or a word printed in the table itself.`));
    return;
  }
  const buttons = tables.map(table => {
    const button = makeButton("", event => {
      if (event.isTrusted) saveEvent("table_opened", table.id);  // the first one opens by itself
      buttons.forEach(other => other.setAttribute("aria-pressed", other === button));
      openTable(table.id);
    });
    button.append(
      make("span", "", make("strong", "", table.title || untitledTable), make("br"), make("span", "muted small", table.label)),
      make("span", "muted small", plural(table.row_count, "row")));
    button.setAttribute("aria-pressed", "false");
    return button;
  });
  results.replaceChildren(make("ul", "sheet results", ...buttons.map(button => make("li", "", button))));
  buttons[0].click();
}

export async function openTable(id) {
  const request = ++latest;
  const table = await callServer(`/api/tables/${encodeURIComponent(id)}`);
  if (request !== latest) return;
  const { source, columns, rows, mixed_rows: mixedRows, position } = table;
  let selected = null;

  const copy = makeButton("Copy row with source", () => {
    const cells = rows[selected].map((cell, i) => columns[i] ? `${columns[i]}: ${cell}` : cell).filter(Boolean);
    const warning = mixedRows.includes(selected) ? "\nCheck this row against the scan." : "";
    copyText(`${cells.join("\n")}\n\nRailway civil engineering books, ${source.label}, ${passageTitle(source)}${warning}`, copy);
  });
  copy.disabled = true;

  const select = (row, line) => {
    selected = row;
    copy.disabled = false;
    lines.forEach(other => other.setAttribute("aria-selected", other === line));
    const isMixed = mixedRows.includes(row);
    const placed = isMixed ? null : rowMarks(source, position, row);
    openPassage(source, { placed, note: placed ? "Selected row marked in yellow" : "Whole table marked: this row could not be placed for certain" });
  };
  const lines = rows.map((row, number) => {
    const line = make("tr", "", ...row.map(cell => make("td", "", cell)));
    if (mixedRows.includes(number)) line.cells[0].append(make("span", "row-warning", "May mix two printed rows. Check the scan."));
    line.tabIndex = 0;
    line.setAttribute("aria-selected", "false");
    line.onclick = () => select(number, line);
    line.onkeydown = event => { if (event.key === "Enter") select(number, line); };
    return line;
  });

  const count = make("span", "muted small last", plural(rows.length, "row"));
  const filter = make("input");
  filter.id = "rowFilter";
  filter.type = "search";
  filter.placeholder = "for example 72.0";
  filter.oninput = () => {
    const words = filter.value.toLowerCase().split(/\s+/).filter(Boolean);
    lines.forEach((line, number) => {
      const text = rows[number].join(" ").toLowerCase();
      line.hidden = !words.every(word => text.includes(word));
    });
    const shown = lines.filter(line => !line.hidden).length;
    count.textContent = shown === rows.length ? plural(rows.length, "row") : `${shown} of ${plural(rows.length, "row")}`;
  };
  const filterLabel = make("label", "", "Show rows with");
  filterLabel.htmlFor = filter.id;

  const body = make("tbody", "", ...lines);
  const head = make("thead", "", make("tr", "", ...columns.map(column => make("th", "", column))));
  const download = makeLink("Download table (CSV)", `/api/tables/${id}/csv`, "button");
  tableBox.replaceChildren(make("article", "sheet",
    make("div", "part",
      make("strong", "", passageTitle(source)), make("div", "muted small", source.label),
      make("div", "filter", filterLabel, filter)),
    make("div", "table-scroll", make("table", "", head, body)),
    make("div", "part actions", copy, download, count)));
  openPassage(source, { note: "Table marked in yellow", byItself: true });
}

export function showTableError(error) {
  tableBox.replaceChildren();
  results.replaceChildren(make("p", "sheet part", error.message));
}

byId("tablesForm").onsubmit = event => {
  event.preventDefault();
  const query = byId("tableQuery").value.trim();
  if (query.length >= 2) location.hash = `#/tables/${encodeURIComponent(query)}`;
};

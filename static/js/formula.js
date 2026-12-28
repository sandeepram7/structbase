// Shows the formulas in an answer. The model writes them as LaTeX: $K_a$ in a sentence, $$...$$ on their own line.
// KaTeX is served from this server, so the page still needs nothing from the internet.

// A single $ counts only when it hugs its text, as in $K_a$, so that prices in dollars stay as they are
const FORMULA = /\n*\$\$([\s\S]+?)\$\$\n*|\n*\\\[([\s\S]+?)\\\]\n*|\\\((.+?)\\\)|\$(?!\s)([^$\n]*[^$\s])\$(?!\d)/g;
const MACROS = { "\\varnothing": "\\phi", "\\emptyset": "\\phi" };  // OCR reads the friction angle as an empty set

export const hasFormula = text => text.search(FORMULA) >= 0;

export function appendWithFormulas(element, text) {
  let last = 0;
  for (const match of text.matchAll(FORMULA)) {
    const block = match[1] ?? match[2], latex = block ?? match[3] ?? match[4];
    element.append(text.slice(last, match.index));
    const formula = document.createElement("span");
    // A formula KaTeX cannot read is shown as it was written
    window.katex.render(latex, formula, { displayMode: block !== undefined, throwOnError: false, macros: { ...MACROS } });
    element.append(formula);
    last = match.index + match[0].length;
  }
  element.append(text.slice(last));
}

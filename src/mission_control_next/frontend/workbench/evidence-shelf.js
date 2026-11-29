/* Builds Workbench's lists and links for saved run evidence. */
import { el } from "../shared/ui.js";
import { icon } from "../shared/icons.js";

export const shelfViews = {
  Output: ["Terminal", "Execution terminal", "terminal", "Command output"],
  Files: ["Files", "Project files", "projects", "Source files"],
  Changes: ["Changes", "Proposed changes", "diff", "Unified diff"],
  Checks: ["Checks", "Check results", "check", "Check observations"],
  History: ["Run history", "Run history", "history", "Recorded run"],
};

export function shelfList(label) {
  const nav = el("nav", null, "shelf-list");
  nav.setAttribute("aria-label", label);
  const items = el("div", null, "shelf-items");
  nav.append(el("small", label), items);
  return {
    element: nav,
    set(entries, selected, pick) {
      const focused = items.contains(document.activeElement) ? document.activeElement.dataset.key : null;
      const nodes = entries.map(({key, name, detail, glyph}) => {
        const item = el("button");
        item.type = "button";
        item.dataset.key = String(key);
        item.title = detail || name;
        item.setAttribute("aria-pressed", String(key === selected));
        item.append(icon(glyph), el("span", name));
        if (detail && detail !== name) item.setAttribute("aria-label", detail);
        item.onclick = () => pick(key);
        return item;
      });
      items.replaceChildren(...nodes);
      if (focused != null) nodes.find(n => n.dataset.key === focused)?.focus({preventScroll:true});
    },
  };
}

export function shelfFooter() {
  const element = el("footer", null, "shelf-footer");
  const meter = el("span", null, "shelf-ticks"), label = el("span"), kind = el("span");
  meter.setAttribute("aria-hidden", "true");
  element.append(meter, label, kind);
  let previous;
  function update(rows, view, skipped, path) {
    const extension = path?.split(".").pop()?.toLowerCase();
    const fileType = {c:"C source", cpp:"C++ source", cxx:"C++ source", cc:"C++ source", h:"Header file",
      hpp:"C++ header", md:"Markdown", txt:"Text file"}[extension];
    kind.textContent = view === "Files" && fileType ? fileType : shelfViews[view]?.[3] || "";
    const states = rows.map(r => r.status);
    const signature = [skipped, ...states].join("/");
    if (signature === previous) return;
    previous = signature;
    const matched = states.filter(s => s === "matched").length;
    label.textContent = skipped || (states.some(s => s !== "open") ? matched + "/" + rows.length + " matched" : "Awaiting comparison");
    // In large suites the written count takes the place of individual lamps.
    meter.replaceChildren(...(states.length <= 40 ? states : []).map(state => {
      const tick = el("i"); tick.dataset.state = state; return tick;
    }));
  }
  return {element, update};
}

/* Scopes DOM queries and preserves reading position in Workspace and Workbench. */
// Small DOM scopes let the same plain-JavaScript workflow render in either pane.
export function prepareView(root, namespace) {
  root.dataset.namespace = namespace;
  for (const node of root.querySelectorAll("[id]")) {
    node.dataset.key = node.id;
    node.id = namespace + "-" + node.id;
  }
  for (const node of root.querySelectorAll(
    "[for], [aria-controls], [aria-labelledby], [aria-describedby]",
  )) {
    for (const name of ["for", "aria-controls", "aria-labelledby", "aria-describedby"]) {
      if (node.hasAttribute(name))
        node.setAttribute(
          name,
          node
            .getAttribute(name)
            .split(" ")
            .map((id) => namespace + "-" + id)
            .join(" "),
        );
    }
  }
  return (selector) =>
    root.querySelector(selector.replace(/#([a-zA-Z0-9_-]+)/g, '[data-key="$1"]'));
}

// Skip unchanged record-bound details even when another part of a poll changes.
const sectionVersions = new WeakMap();
export function changedSection(node, value) {
  const signature = JSON.stringify(value);
  if (sectionVersions.get(node) === signature) return false;
  sectionVersions.set(node, signature);
  return true;
}

function address(root, node) {
  const owner = node.closest("[data-key]") || root;
  const path = [];
  for (let part = node; part !== owner; part = part.parentElement) {
    if (!part?.parentElement) return null;
    path.unshift([...part.parentElement.children].indexOf(part));
  }
  return { key: owner === root ? null : owner.dataset.key, path };
}
function resolve(root, saved) {
  if (!saved) return null;
  let node = saved.key
    ? [...root.querySelectorAll("[data-key]")].find((n) => n.dataset.key === saved.key)
    : root;
  for (const index of saved.path) node = node?.children[index];
  return node || null;
}
function textPoint(base, offset) {
  const walker = document.createTreeWalker(base, NodeFilter.SHOW_TEXT);
  let node;
  while ((node = walker.nextNode())) {
    if (offset <= node.textContent.length) return [node, offset];
    offset -= node.textContent.length;
  }
  return null;
}
function selectedRange(root) {
  const selection = document.getSelection();
  if (!selection?.rangeCount || selection.isCollapsed) return null;
  const range = selection.getRangeAt(0);
  if (!root.contains(range.commonAncestorContainer)) return null;
  const element =
    range.commonAncestorContainer.nodeType === Node.TEXT_NODE
      ? range.commonAncestorContainer.parentElement
      : range.commonAncestorContainer;
  const base = element.closest("pre, p, li, dd, td, [data-key]") || root;
  const prefix = document.createRange();
  prefix.selectNodeContents(base);
  prefix.setEnd(range.startContainer, range.startOffset);
  const start = prefix.toString().length;
  prefix.setEnd(range.endContainer, range.endOffset);
  return {
    node: base,
    address: address(root, base),
    text: base.textContent,
    start,
    end: prefix.toString().length,
    range: range.cloneRange(),
  };
}
export function saveReadingPosition(root) {
  const active = root.contains(document.activeElement) ? document.activeElement : null;
  return {
    activeKey: active?.dataset.key,
    selection:
      typeof active?.selectionStart === "number"
        ? [active.selectionStart, active.selectionEnd]
        : null,
    range: selectedRange(root),
    details: [...root.querySelectorAll("details")].map((node) => ({
      node,
      open: node.open,
      address: address(root, node),
      summary: node.querySelector(":scope > summary")?.textContent,
    })),
    scroll: [...root.querySelectorAll("pre, textarea, .code-view")].map((node) => ({
      node,
      address: address(root, node),
      text: node.textContent,
      top: node.scrollTop,
      left: node.scrollLeft,
    })),
    page: window.scrollY,
  };
}
export function restoreReadingPosition(root, saved) {
  for (const item of saved.details) {
    const node = item.node.isConnected ? item.node : resolve(root, item.address);
    if (node?.querySelector(":scope > summary")?.textContent === item.summary)
      node.open = item.open;
  }
  if (saved.activeKey) {
    const node = [...root.querySelectorAll("[data-key]")].find(
      (n) => n.dataset.key === saved.activeKey,
    );
    if (node && !node.disabled && !document.querySelector("dialog[open]")) {
      node.focus({ preventScroll: true });
      if (saved.selection && typeof node.setSelectionRange === "function")
        node.setSelectionRange(...saved.selection);
    }
  }
  const selected = saved.range;
  if (selected && !document.querySelector("dialog[open]")) {
    const base = selected.node.isConnected
      ? selected.node
      : resolve(root, selected.address);
    // Never move a highlight onto changed source or different evidence.
    if (base?.textContent === selected.text) {
      const start = textPoint(base, selected.start),
        end = textPoint(base, selected.end);
      if (start && end) {
        const range = document.createRange();
        range.setStart(...start);
        range.setEnd(...end);
        const selection = document.getSelection();
        selection.removeAllRanges();
        selection.addRange(range);
      }
    }
  }
  for (const item of saved.scroll) {
    const node = item.node.isConnected ? item.node : resolve(root, item.address);
    if (node?.textContent === item.text) {
      node.scrollTop = item.top;
      node.scrollLeft = item.left;
    }
  }
  window.scrollTo({ top: saved.page, behavior: "instant" });
}

export function workflowStatus(model, provider = "codex") {
  if (model.running_plan)
    return model.remote_task?.recovery_required
      ? "Progress unavailable"
      : model.remote_task?.run_status === "queued"
        ? "Queued on GitHub"
        : model.remote_task?.run_status === "in_progress"
          ? "Running on GitHub"
          : "Checking the saved GitHub attempt";
  if (model.primary?.kind === "repair-status") return "Result pending or uncertain";
  const status = model.presentation.status_label;
  return provider === "claude" ? status.replaceAll("Codex", "Claude") : status;
}

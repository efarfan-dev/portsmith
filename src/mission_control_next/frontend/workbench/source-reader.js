/* Shows the saved file tree and source contents in Workbench. */
import { sourceURL, text } from "../shared/api-client.js";
import { el } from "../shared/ui.js";
import { icon } from "../shared/icons.js";

import { chooseEnglish, englishChoice, prepareEnglish } from "../shared/english-source.js";

function control(label, className, glyph) {
  const node = el("button", label, className);
  node.type = "button";
  if (glyph) node.prepend(icon(glyph));
  return node;
}

// Folder labels are relative to the shared project directory. Searches and
// accessible names always use the complete, revision-bound path.
function groupFiles(paths) {
  const folders = new Map();
  for (const path of paths) {
    const end = path.lastIndexOf("/");
    const parent = end < 0 ? "" : path.slice(0, end);
    if (!folders.has(parent)) folders.set(parent, []);
    folders.get(parent).push(path);
  }
  const shared = (paths[0] || "").split("/").slice(0, -1);
  for (const parent of folders.keys()) {
    const parts = parent.split("/");
    const diff = shared.findIndex((name, i) => parts[i] !== name);
    if (diff >= 0) shared.length = diff;
  }
  return [...folders].map(([parent, files]) => ({
    label: parent.split("/").slice(shared.length).join("/") || shared.at(-1) || "Project root",
    parent, files,
  }));
}

export function createSourceReader({paths, project, revision, paneId, journey, onPath}) {
  const reader = el("div", null, "source-browser");
  const explorer = el("nav", null, "source-explorer");
  explorer.id = paneId + "-explorer";
  explorer.setAttribute("aria-label", "Project files");
  const header = el("div", null, "explorer-header");
  const count = el("span", null, "file-count");
  count.setAttribute("role", "status");
  const back = control("Back to file", "explorer-back", "chevron");
  header.append(el("h3", "Source tree"), count, back);
  const searchBox = el("label", null, "file-search");
  const search = el("input");
  search.type = "search";
  search.placeholder = "Find a file…";
  search.setAttribute("aria-label", "Filter files by name or path");
  searchBox.append(icon("search"), search);
  const list = el("div", null, "file-tree");
  explorer.append(header, searchBox, list);

  const viewer = el("section", null, "source-viewer");
  viewer.setAttribute("aria-label", "File contents");
  const tools = el("header", null, "source-tools");
  const browse = control("Browse files", "explorer-toggle", "projects");
  browse.setAttribute("aria-controls", explorer.id);
  browse.setAttribute("aria-expanded", "false");
  const identity = el("div", null, "source-identity");
  const filename = el("strong"), directory = el("span");
  identity.id = paneId + "-file-path";
  identity.append(filename, directory);
  browse.setAttribute("aria-describedby", identity.id);
  const copy = control("Copy path", "reader-copy");
  copy.title = "Copy the full file path";
  tools.append(browse, identity, copy);
  const lines = el("ol", null, "source-lines");
  lines.setAttribute("aria-label", "Source with line numbers");
  lines.tabIndex = 0;
  const feedback = el("div", null, "source-load-state");
  const message = el("p");
  message.setAttribute("role", "status");
  const retry = control("Try again", "reader-retry");
  feedback.append(message, retry);
  const footer = el("footer", null, "source-footer");
  const lineCount = el("span", null, "source-count");
  const wrap = control("Wrap lines", "reader-wrap");
  wrap.title = "Wrap long lines in the code pane";
  wrap.onclick = () => setWrap(wrap.getAttribute("aria-pressed") !== "true");
  function setWrap(on) {
    reader.dataset.wrap = String(on);
    wrap.setAttribute("aria-pressed", String(on));
  }
  setWrap(matchMedia("(max-width: 640px)").matches);
  footer.append(lineCount, wrap);
  const translate = control("Read in English", "reader-language");
  const languageStatus = el("span", null, "reader-language-status");
  languageStatus.setAttribute("role", "status");
  footer.append(translate, languageStatus);
  let translation = null;
  function labelLanguage() {
    const on = !!englishChoice(journey);
    translate.textContent = on ? "Show original" : "Read in English";
    translate.title = on ? "Show the project's own text again" : "Read the code's names, comments and documentation in English, using Codex. This only changes what you see here: the project and its checks are not changed";
  }
  labelLanguage();
  translate.onclick = async () => {
    if (englishChoice(journey)) {
      chooseEnglish(journey, null);
      translation = null;
    } else {
      chooseEnglish(journey, {project, revision:null});
      translate.disabled = true;
      translate.textContent = "Translating…";
      languageStatus.textContent = "";
      try {
        translation = await prepareEnglish(journey, project, revision);
        if (!englishChoice(journey)) return;
        chooseEnglish(journey, translation);
      } catch (error) {
        chooseEnglish(journey, null);
        languageStatus.textContent = error.message;
        return;
      } finally {
        translate.disabled = false;
        labelLanguage();
      }
    }
    labelLanguage();
    languageStatus.textContent = translation ? "English view · project unchanged" : "";
    loaded = false;
    await open(path);
  };
  viewer.append(tools, feedback, lines, footer);
  reader.append(explorer, viewer);

  let path, loaded = false, request = 0, copyTimer;
  const scroll = new Map();
  const groups = groupFiles(paths);
  const defaultPath = paths.find(name => /\.(c|cc|cpp|cxx)$/i.test(name)) || paths[0];
  function drawList() {
    const term = search.value.trim().toLowerCase();
    const nodes = document.createDocumentFragment();
    let matches = 0;
    for (const group of groups) {
      const visible = group.files.filter(item => item.toLowerCase().includes(term));
      if (!visible.length) continue;
      matches += visible.length;
      const label = el("p", group.label, "file-tree-folder");
      label.title = group.parent || group.label;
      nodes.append(label);
      for (const item of visible) {
        const entry = control(null, "reader-file");
        entry.append(icon("file"), el("span", item.split("/").pop()));
        entry.title = item;
        entry.dataset.path = item;
        entry.setAttribute("aria-label", item);
        entry.setAttribute("aria-current", String(item === path));
        entry.onclick = () => {
          if (reader.hasAttribute("data-browsing")) closeExplorer();
          open(item);
        };
        nodes.append(entry);
      }
    }
    if (!matches && term) {
      const empty = el("div", null, "file-no-matches");
      const reset = control("Clear filter", "reader-retry");
      reset.onclick = clearSearch;
      empty.append(el("p", "No matching files"), reset);
      nodes.append(empty);
    }
    count.textContent = term ? matches + " of " + paths.length : paths.length + (paths.length === 1 ? " file" : " files");
    list.replaceChildren(nodes);
  }
  function revealSelectedFile() {
    const entry = list.querySelector('[aria-current="true"]');
    if (!entry || !list.clientHeight) return;
    const bounds = list.getBoundingClientRect(), item = entry.getBoundingClientRect();
    if (item.bottom > bounds.bottom || item.top < bounds.top)
      list.scrollTop += item.top - bounds.top - Math.max(0,(list.clientHeight - item.height) / 2);
  }
  function clearSearch() {
    search.value = "";
    drawList();
    search.focus();
  }
  function closeExplorer() {
    reader.removeAttribute("data-browsing");
    browse.setAttribute("aria-expanded", "false");
    (browse.clientWidth ? browse : search).focus({preventScroll: true});
  }
  browse.onclick = () => {
    reader.setAttribute("data-browsing", "");
    browse.setAttribute("aria-expanded", "true");
    revealSelectedFile();
    search.focus({preventScroll: true});
  };
  back.onclick = closeExplorer;
  search.oninput = drawList;
  explorer.onkeydown = event => {
    if (event.key === "Escape" && (search.value || reader.hasAttribute("data-browsing"))) {
      event.preventDefault();
      if (search.value) clearSearch();
      else closeExplorer();
    } else if (event.key === "Enter" && event.target === search) {
      event.preventDefault();
      const first = list.querySelector("button[data-path]");
      if (first) {
        first.click();
        if (!browse.clientWidth) first.focus({preventScroll: true});
      }
    }
  };
  copy.onclick = async () => {
    const copiedPath = path;
    let label = "Copied";
    try { await navigator.clipboard.writeText(copiedPath); }
    catch { label = "Copy failed"; }
    if (copiedPath !== path) return;
    copy.textContent = label;
    clearTimeout(copyTimer);
    copyTimer = setTimeout(() => { copy.textContent = "Copy path"; }, 1700);
  };
  copy.setAttribute("aria-live", "polite");
  retry.onclick = () => open(path);
  drawList();

  async function open(preferred) {
    const next = paths.includes(preferred) ? preferred : path || defaultPath;
    if (next === path && loaded) return;
    if (loaded) scroll.set(path, [lines.scrollLeft, lines.scrollTop]);
    const current = ++request;
    path = next;
    onPath?.(path);
    loaded = false;
    clearTimeout(copyTimer);
    copy.textContent = "Copy path";
    const cut = path?.lastIndexOf("/") ?? -1;
    filename.textContent = path?.slice(cut + 1) || "No source files";
    directory.textContent = cut < 0 ? "" : path.slice(0, cut);
    identity.title = path || "";
    for (const entry of list.querySelectorAll("button[data-path]"))
      entry.setAttribute("aria-current", String(entry.dataset.path === path));
    revealSelectedFile();
    retry.hidden = true;
    feedback.hidden = false;
    lines.hidden = true;
    lineCount.textContent = "";
    copy.disabled = !path;
    wrap.disabled = true;
    if (!path) {
      message.textContent = "This revision contains no files to preview.";
      return;
    }
    message.textContent = "Opening " + filename.textContent + "…";
    try {
      let url = sourceURL(project, path, revision);
      if (englishChoice(journey)) {
        translation = await prepareEnglish(journey, project, revision);
        if (current !== request) return;
        if (englishChoice(journey)) {
          chooseEnglish(journey, translation);
          url += "&translation=" + encodeURIComponent(translation.translation);
          languageStatus.textContent = "English view · project unchanged";
        }
      }
      const raw = await text(url);
      if (current !== request) return;
      const rows = raw ? raw.split(/\r\n|\n/) : [];
      if (rows.at(-1) === "") rows.pop();
      const content = document.createDocumentFragment();
      for (const row of rows) {
        const li = el("li");
        li.append(el("code", row || " "));
        content.append(li);
      }
      lines.style.setProperty("--source-gutter", (String(rows.length).length + 4) + "ch");
      lines.replaceChildren(content);
      lines.setAttribute("aria-label", path + ", source with line numbers");
      lineCount.textContent = rows.length + (rows.length === 1 ? " line" : " lines");
      feedback.hidden = rows.length > 0;
      lines.hidden = !rows.length;
      if (!rows.length) message.textContent = "This file is empty.";
      wrap.disabled = !rows.length;
      loaded = true;
      lines.scrollTo(...(scroll.get(path) || [0, 0]));
    } catch (error) {
      if (current !== request) return;
      message.textContent = "Couldn’t open " + filename.textContent + ". " + error.message;
      retry.hidden = false;
    }
  }
  return {element: reader, open, get path() { return path; }};
}

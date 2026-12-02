/* Displays commands, output, and error details in Workbench's terminal. */
import { el, button, link } from "../shared/ui.js";
import { icon } from "../shared/icons.js";
import { saveReadingPosition, restoreReadingPosition } from "../shared/view-tools.js";
// A match may cross a time, source and message boundary. Keep those columns in place.
function highlightMatches(block, text, term) {
  const literal = term.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const ranges = Array.from(text.matchAll(new RegExp(literal, "giu")),
    match => [match.index, match.index + match[0].length]);
  if (!ranges.length) return 0;
  const walker = document.createTreeWalker(block, NodeFilter.SHOW_TEXT);
  const leaves = [];
  while (walker.nextNode()) leaves.push(walker.currentNode);
  let offset = 0, index = 0;
  for (const leaf of leaves) {
    const value = leaf.data, end = offset + value.length;
    const pieces = document.createDocumentFragment();
    let cursor = 0;
    while (index < ranges.length && ranges[index][0] < end) {
      const [from, to] = ranges[index];
      const start = Math.max(0, from - offset), stop = Math.min(value.length, to - offset);
      pieces.append(value.slice(cursor, start), el("mark", value.slice(start, stop)));
      cursor = stop;
      if (to > end) break;
      index++;
    }
    if (cursor) { pieces.append(value.slice(cursor)); leaf.replaceWith(pieces); }
    offset = end;
  }
  return ranges.length;
}

function diagnosticClass(line) {
  if (/\b(?:fatal )?error: |^\s*CMake Error(?: at |:)/i.test(line)) return "terminal-diagnostic terminal-error";
  if (/\bwarning: /i.test(line)) return "terminal-diagnostic terminal-warning";
  return "";
}

// Interpret actual diagnostics and result lines. Successful summaries, warnings
// and a stderr stream by itself can all be part of ordinary output.
export function outputHasError(text) {
  if (!text) return false;
  return text.split("\n").some(line =>
    diagnosticClass(line).endsWith("terminal-error") ||
    /^\s*(?:##\[error\]|::error(?: |::)|FAILED:|(?:fatal )?error\s*:|Errors while running CTest\b)/i.test(line) ||
    /\b(?:request failed\b|process (?:completed with exit|exited with) code -?[1-9]\d*\b)/i.test(line) ||
    /(?:\*{3}Failed\b|\b[1-9]\d* tests? failed out of\b| · (?:Failed|Exit -?[1-9]\d*)\s*$|^\[exit -?[1-9]\d*\]$)/i.test(line)
  );
}

export function commandHasError(stage) {
  return Boolean(stage.reason || (stage.exit_code != null && Number(stage.exit_code) !== 0) ||
    outputHasError(stage.stdout || "") || outputHasError(stage.stderr || ""));
}

function activityRow(clock, source, message) {
  const row = el("span", null, "console-event");
  const content = el("span", null, "log-message");
  const status = message.match(/ · (started|success|failure|failed|timed_out|startup_failure|cancelled|skipped)$/i);
  const diagnostic = diagnosticClass(message);
  row.dataset.source = source === "GitHub" ? "github" : "local";
  if (diagnostic) content.className += " " + diagnostic;
  if (status) {
    const word = status[1].toLowerCase();
    const outcome = el("span", status[1], "log-outcome");
    if (word !== "started") {
      outcome.dataset.status = word === "success" ? "pass" :
        ["skipped", "cancelled"].includes(word) ? "skip" : "fail";
    }
    content.append(message.slice(0, -status[1].length), outcome);
    row.dataset.outcome = word;
  } else {
    content.textContent = message;
  }
  row.append(el("time", clock + "  ", "log-clock"), el("span", source + "  ", "log-source"), content);
  return row;
}

// Layout marks and sequence numbers are visual. The descendants' text still
// concatenates to the exact transcript used by search, copy and download.
function separator(value) {
  const node = el("span", value);
  node.hidden = true;
  return node;
}

function commandHeading(line) {
  const heading = el("span", null, "terminal-command");
  const parts = line.match(/^(\$ )("[^"]+"|'[^']+'|\S+)(.*)$/u);
  if (!parts) { heading.textContent = line; return heading; }
  const [, prompt, executable, args] = parts;
  const start = Math.max(executable.lastIndexOf("/"), executable.lastIndexOf("\\")) + 1;
  heading.append(el("span", prompt, "cmd-prompt"), el("span", executable.slice(0,start), "cmd-path"),
    el("b", executable.slice(start), "cmd-program"), el("span", args, "cmd-args"));
  return heading;
}

function outputLine(line) {
  const reading = line.match(/^(\s*[\w.-]+)(\s*=\s*)(.+)$/u);
  if (reading) {
    const field = el("span", null, "output-field");
    field.append(el("span",reading[1],"field-name"), reading[2], el("strong",reading[3],"field-value"));
    return field;
  }
  const diagnostic = diagnosticClass(line);
  if (diagnostic || line === "[stderr]") return el("span",line,diagnostic || "terminal-warning");
  if (/^\s*(?:The following tests FAILED:|Errors while running CTest|\d+\s+-\s+.+\((?:Failed|Timeout|SEGFAULT|Exception[^)]*)\))\s*$/i.test(line)) {
    return el("span", line, "terminal-error");
  }
  const summary = line.match(/^\s*\d+% tests passed, (\d+) tests? failed out of ([1-9]\d*)\s*$/i);
  if (summary) return el("strong", line, Number(summary[1]) ? "terminal-error" : "test-summary-ok");
  const test = line.match(/^(.*\.{2,}\s*)(\*{3})?(Passed|Failed|Skipped|Not Run|Timeout|Exception)(\b.*)$/i);
  if (!test) return document.createTextNode(line);
  const row = el("span");
  const result = test[3].toLowerCase();
  const status = el("b", (test[2] || "") + test[3], "test-" + result.replace(" ", "-"));
  const skipped = result === "skipped" || (result === "not run" && /\(disabled\)/i.test(test[4]));
  status.dataset.status = result === "passed" ? "pass" : skipped ? "skip" : "fail";
  row.append(test[1], status, test[4]);
  return row;
}

function renderCommand(node, chunk) {
  const newline = chunk.indexOf("\n");
  const line = newline < 0 ? chunk : chunk.slice(0, newline);
  let remainder = newline < 0 ? "" : chunk.slice(newline);
  const exit = remainder.match(/\n(\[exit ([^\]\n]+)\])(\s*)$/);
  if (exit) remainder = remainder.slice(0,exit.index);
  const head = commandHeading(line);
  const output = el("span", null, "command-output");
  const leading = remainder.match(/^\n+/)?.[0] || "";
  const body = remainder.slice(leading.length);
  const trailing = body.match(/\n+$/)?.[0] || "";
  const lines = body.slice(0,body.length - trailing.length);
  if (leading) output.append(separator(leading));
  // Keep one blank line between sections while preserving the verbatim transcript.
  const parts = lines.split(/(\n+)/);
  for (const [index, part] of parts.entries()) {
    if (part.startsWith("\n")) {
      output.append(part.slice(0, 2));
      if (part.length > 2) output.append(separator(part.slice(2)));
    } else if (part) {
      const line = outputLine(part);
      if (index === parts.length - 1) {
        const tail = el("span", null, "terminal-tail");
        tail.append(line);
        output.append(tail);
      } else output.append(line);
    }
  }
  if (trailing) output.append(separator(trailing));
  output.hidden = !lines;
  node.replaceChildren(head,output);
  if (exit) {
    const success = exit[2] === "0";
    node.append(separator("\n"), el("span",exit[1],success ? "exit-ok" : "exit-error"), separator(exit[3]));
    node.dataset.outcome = success ? "ok" : "error";
  } else delete node.dataset.outcome;
}

// Sample consecutive sections of the transcript. Height encodes mean line
// length and color marks commands or diagnostics present in that section.
function signalBars(rows, limit) {
  const bins = Math.min(limit,rows.length), pieces = document.createDocumentFragment();
  for (let i = 0; i < bins; i++) {
    const lines = rows.slice(Math.floor(i * rows.length / bins), Math.floor((i + 1) * rows.length / bins));
    const tick = el("i"), length = lines.reduce((sum,line) => sum+line.length,0)/lines.length;
    tick.style.height = Math.min(100,Math.max(10,length * .94)) + "%";
    if (lines.some(line => /(?:error:|^\s*CMake Error at |\*{3}Failed\b| · fail(?:ure|ed)$|^\[exit (?!0\]))/i.test(line))) tick.className = "fault";
    else if (lines.some(line => /^\$ | · started$/.test(line))) tick.className = "command";
    pieces.append(tick);
  }
  return pieces;
}

export function createTerminal(host) {
  const panel = el("section", null, "terminal-pane"),
    bar = el("div", null, "terminal-toolbar");
  panel.setAttribute("aria-label", "Execution terminal");
  const face = el("header",null,"console-face"), label = el("h2"), lamp = el("span",null,"console-lamp");
  const mast = el("div",null,"console-mast"), channel = el("span",null,"console-channel");
  const strip = el("div",null,"console-strip"), meter = el("div",null,"console-distribution");
  const scale = el("span",null,"console-scale"), prompt = icon("terminal");
  prompt.classList.add("console-prompt");
  lamp.setAttribute("aria-hidden","true");
  const title = el("span","Execution terminal","title-ink");
  label.append(lamp,title);
  mast.append(label,channel);
  strip.append(meter,scale);
  face.append(prompt,mast,strip);
  const newest = el("div",null,"console-latest"), timestamp = el("time"), message = el("strong");
  newest.hidden = true;
  newest.setAttribute("aria-label","Latest runner event");
  newest.append(timestamp,message);
  const mode = el("span", "Recorded output", "terminal-origin"),
    search = el("input");
  search.type = "search";
  search.name = "terminal-search";
  search.placeholder = "Search";
  search.setAttribute("aria-label", "Search terminal output");
  const copy = button("Copy log", async () => {
    await navigator.clipboard.writeText(text);
    copy.textContent = "Copied";
  });
  let following = true;
  // The line a finished list starts with, until a person scrolls or goes to another place.
  let opensAt = "";
  const latest = button("Jump to latest", () => {
    following = true;
    opensAt = "";
    latest.hidden = true;
    followTail();
    screen.focus({preventScroll:true});
  }, "quiet jump-latest");
  latest.hidden = true;
  const download = link("Download log", "#");
  download.download = "portsmith-log.txt";
  const screen = el("pre", null, "terminal-output");
  screen.dataset.key = "terminal-output";
  screen.tabIndex = 0;
  screen.setAttribute(
    "aria-label",
    "Commands, standard output, errors and exit status",
  );
  const count = el("span", "", "helper");
  const options = el("details", null, "log-options");
  const menu = el("div", null, "log-menu");
  const picker = host.querySelector(".output-picker");
  const commands = el("select", null, "command-picker");
  commands.setAttribute("aria-label", "Jump to command");
  commands.hidden = true;
  commands.onchange = () => {
    const number = Number(commands.value);
    if (!number) return;
    options.open = false;
    menu.hidden = true;
    commands.selectedIndex = 0;
    jumpToCommand(number);
  };
  menu.append(commands, copy, download);
  menu.id = host.closest(".working-area").dataset.branch + "-log-settings";
  const summary = el("summary", "Log tools");
  summary.setAttribute("aria-controls",menu.id);
  options.append(summary);
  menu.hidden = true;
  options.ontoggle = () => { menu.hidden = !options.open || options.hidden; };
  bar.append(mode, picker, search, count, latest, options);
  const empty = el("p","Output will appear when a command runs.","terminal-empty");
  bar.hidden = screen.hidden = true;
  const controls = el("div",null,"console-controls");
  controls.append(face, bar);
  panel.append(controls, newest, menu, screen, empty);
  host.append(panel);
  let text = "",
    url,
    query = "";
  const blocks = new Map();
  let lastTop = 0, lastSize = "", lastScope = "";
  const size = () => screen.scrollHeight + " " + screen.clientHeight;
  function jumpToCommand(number) {
    const record = screen.querySelector('[data-command="' + number + '"]');
    if (!record) return;
    following = false;
    opensAt = "";
    latest.hidden = false;
    screen.scrollTop += record.getBoundingClientRect().top - screen.getBoundingClientRect().top - 6;
    screen.focus({preventScroll:true});
    if (matchMedia("(prefers-reduced-motion:no-preference)").matches) {
      record.animate([{backgroundColor:"#1d3b40"},{backgroundColor:"transparent"}], {duration:280});
    }
  }
  function drawFace(next, scope) {
    const rows = next ? next.trimEnd().split("\n") : [];
    const event = scope.live && rows.at(-1)?.match(/^(\d{2}:\d{2}:\d{2} UTC)  (?:Portsmith|Mission Control|GitHub)  (.+)$/);
    newest.hidden = !event;
    if (event && (timestamp.textContent !== event[1] || message.textContent !== event[2])) {
      timestamp.textContent = event[1];
      message.textContent = event[2];
    }
    channel.textContent = [scope.stage || "Command output",scope.run ? "Run " + scope.run : ""].filter(Boolean).join(" · ");
    panel.dataset.signal = scope.live ? "live" : scope.failed ? "error" : rows.length ? "recorded" : "waiting";
    title.textContent = scope.live ? "Live terminal" : scope.local ? "Analysis terminal" : "Execution terminal";
    scale.textContent = rows.length ? rows.length + (rows.length === 1 ? " line" : " lines") +
      (scope.commands ? "  /  " + scope.commands + (scope.commands === 1 ? " command" : " commands") : "") : "Awaiting output";
    const headings = rows.filter(line => line.startsWith("$ "));
    commands.hidden = !headings.length;
    if (headings.length !== commands.options.length - 1 ||
        headings.some((line, index) => commands.options[index + 1]?.title !== line)) {
      commands.replaceChildren(new Option("Jump to command…", ""));
      headings.forEach((line, index) => {
        const number = index + 1;
        const option = new Option(number + " · " + line.slice(2), String(number));
        option.title = line;
        commands.add(option);
      });
    }
    meter.replaceChildren(signalBars(rows,48));
    meter.title = "Log overview · bar height reflects line length";
    meter.setAttribute("aria-hidden","true");
  }
  // How far down the list starts, or null when there is none. It is the last whole line with these
  // words: the page writes it after everything the tools said, and a problem can only quote them.
  function listStart() {
    if (!opensAt || !screen.lastElementChild) return null;
    const walker = document.createTreeWalker(screen.lastElementChild, NodeFilter.SHOW_TEXT);
    let start = null;
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const at = ("\n" + node.data + "\n").lastIndexOf("\n" + opensAt + "\n");
      if (at < 0) continue;
      start = document.createRange();
      start.setStart(node, at);
      start.setEnd(node, at + 1);
    }
    return start && screen.scrollTop + start.getBoundingClientRect().top - screen.getBoundingClientRect().top - screen.clientTop - 6;
  }
  const followTail = () => {
    if (following && screen.clientHeight) {
      screen.scrollTop = Math.min(screen.scrollHeight, listStart() ?? Infinity);
      lastTop = screen.scrollTop;
      lastSize = size();
    }
  };
  const resize = new ResizeObserver(followTail);
  resize.observe(screen);
  const hash = (s) => {
    let h = 2166136261;
    for (let i = 0; i < s.length; i++) {
      h ^= s.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    return (h >>> 0).toString(16);
  };
  function show() {
    const reading = saveReadingPosition(panel),
      top = screen.scrollTop,
      left = screen.scrollLeft,
      term = search.value,
      occurrences = new Map(),
      desired = [];
    let matches = 0;
    let ordinal = 0;
    const chunks = /^\$ /m.test(text) ? text.split(/(?=^\$ )/m) : text.split(/(?<=\n\n)/);
    for (const chunk of chunks) {
      const id = hash(chunk),
        number = occurrences.get(id) || 0;
      occurrences.set(id, number + 1);
      const key = id + "-" + number;
      let node = blocks.get(key);
      if (!node) {
        node = el("span");
        node.dataset.key = "terminal-" + key;
        blocks.set(key, node);
      }
      const command = chunk.startsWith("$ ");
      if (command) {
        node.className = "command-record";
        node.dataset.command = String(++ordinal);
      }
      if (node.textContent !== chunk || query !== term) {
        node.replaceChildren();
        if (command) renderCommand(node, chunk);
        else {
          const parts=chunk.split(/(^\$ [^\n]*|^\[exit [^\]\n]+\]|^[^\n]*(?:fatal error|error|warning): [^\n]+|^\d{2}:\d{2}:\d{2} UTC  (?:Portsmith|Mission Control|GitHub)  [^\n]*)/gm);
          for(const part of parts){
            const event = part.match(/^(\d{2}:\d{2}:\d{2} UTC)  (Portsmith|Mission Control|GitHub)  ([^\n]*)$/);
            if(part.startsWith("$ "))node.append(el("span",part,"terminal-command"));
            else if(part.startsWith("[exit "))node.append(el("span",part,part==="[exit 0]"?"exit-ok":"exit-error"));
            else if (event) {
              node.append(activityRow(event[1], event[2], event[3]));
            }
            else if (diagnosticClass(part)) node.append(el("span", part, diagnosticClass(part)));
            else if(part)node.append(document.createTextNode(part));
          }
        }
        node.dataset.matches = term ? highlightMatches(node, chunk, term) : 0;
      }
      matches += Number(node.dataset.matches || 0);
      desired.push(node);
    }
    for (let i = 0; i < desired.length; i++)
      if (screen.children[i] !== desired[i])
        screen.insertBefore(desired[i], screen.children[i] || null);
    for (const node of [...screen.children])
      if (!desired.includes(node)) {
        blocks.delete(node.dataset.key.replace("terminal-", ""));
        node.remove();
      }
    query = term;
    count.textContent = term ? matches + (matches === 1 ? " match" : " matches") : "";
    restoreReadingPosition(panel, reading);
    screen.scrollLeft = left;
    if (following) followTail();
    else screen.scrollTop = top;
  }
  search.oninput = () => {
    show();
    const match = screen.querySelector("mark");
    if (match) {
      following = false;
      opensAt = "";
      latest.hidden = false;
      screen.scrollTop += match.getBoundingClientRect().top - screen.getBoundingClientRect().top;
    }
  };
  screen.onscroll = () => {
    // The page's layout can also move the output, when the output or its box changes size.
    // Only a person scrolling up stops it following the newest line.
    if (following && size() !== lastSize) followTail();
    const top = screen.scrollTop;
    const atEnd = screen.scrollHeight - top - screen.clientHeight < 12;
    if (opensAt && Math.abs(top - lastTop) > 1) {
      opensAt = "";
      following = false;
    }
    if (atEnd) following = true;
    else if (top < lastTop) following = false;
    latest.hidden = atEnd || following;
    lastTop = top;
    lastSize = size();
  };
  let afterglow;
  const motion = matchMedia("(prefers-reduced-motion:no-preference) and (forced-colors:none)");
  const stopGlow = () => afterglow?.cancel();
  motion.addEventListener("change", stopGlow);
  return {
    receive(tone) {
      stopGlow();
      if (!motion.matches || !following || document.hidden || !panel.getClientRects().length) return;
      const record = screen.lastElementChild;
      const lastWord = newest.hidden
        ? record?.querySelector(".terminal-tail") || record?.querySelector(".terminal-command") || channel
        : message;
      const ink = tone === "error" ? "var(--log-fault)" : "var(--lane-number,var(--log-signal))";
      afterglow = lastWord.animate([
        {textShadow:"none"},
        {textShadow:`0 0 5px color-mix(in srgb,${ink} 55%,transparent)`, offset:.2},
        {textShadow:"none"},
      ], {duration:440, easing:"ease-out", id:"terminal-word-glow"});
    },
    update(value, finished = false, label, scope = {}) {
      mode.hidden = !picker.hidden;
      mode.textContent = label || (finished
        ? "Recorded"
        : "Received output");
      const next = value || "";
      empty.textContent=label==="Waiting for remote logs" ? "Waiting for output from the selected runner." : "Output will appear when a command runs.";
      empty.hidden = Boolean(next);
      bar.hidden = !next && picker.hidden;
      screen.hidden = search.hidden = options.hidden = !next;
      if (!next) latest.hidden = count.hidden = true;
      else count.hidden = false;
      menu.hidden = !next || !options.open;
      const scopeKey = JSON.stringify(scope);
      if (next !== text || scopeKey !== lastScope) {
        drawFace(next,scope);
        lastScope = scopeKey;
      }
      if (next === text) return;
      text = next;
      opensAt = scope.opensAt || "";
      copy.textContent = "Copy log";
      show();
      if (url) URL.revokeObjectURL(url);
      url = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
      download.href = url;
    },
    destroy() {
      stopGlow();
      motion.removeEventListener("change", stopGlow);
      resize.disconnect();
      if (url) URL.revokeObjectURL(url);
      panel.remove();
    },
  };
}

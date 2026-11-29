/* Mounts lighting, 3D surfaces, and other visual effects across Portsmith pages. */
/* Portsmith's look, the part that styles alone cannot do. Presentation only: edge light on
   the panels, stacked Access plates, the 3D chip and its floor, the dot-matrix titles, and the
   particle field behind the chat. The look is always on. */
/* Loaded up front (not on demand) so the board, the floors and the dot titles are already in
   place on a page's first paint, instead of appearing a moment later. */
import * as floorStatic from "/__up/cpu3d.js";
import * as matrixStatic from "/__up/matrix.js";
import * as space from "/__up/space.js";
const on = document.documentElement.dataset.upgrades === "on";
const h = (tag, cls, text) => {const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n;};

if (on) {
  /* ---------- 1 · Edge light on the app's existing panels ---------- */
  const panels = "#app-shell .app-rail, .comparison-verdict, .comparison-panel, .intake-hero, .route-controls, #recent-work, #latest-result:not([hidden]), #projects-header, .record-list, #connections-header, .connections-layout, #workbench-header, .working-area";
  let index = 0;
  function dress(root = document) {
    for (const panel of root.querySelectorAll(panels)) {
      if (panel.querySelector(":scope > .up-edge")) continue;
      if (getComputedStyle(panel).position === "static") panel.classList.add("up-rel");
      panel.classList.add("up-host");
      const edge = h("span", "up-edge"); edge.setAttribute("aria-hidden", "true");
      edge.style.setProperty("--up-delay", (-(index * 5.5) % 22) + "s");
      panel.style.setProperty("--up-order", index++);
      const corners = h("span", "up-corners"); corners.setAttribute("aria-hidden", "true");      // two lit corners, the mark the chat's panels carry
      panel.append(edge, corners);
    }
  }

  /* Long names. Anything a person names (a project, a file, a model, an account) can be far
     longer than the space it has. The styles shorten it to one line ending in "…"; this adds the
     full text as a hover label, but only where it has actually been cut short, and takes the label
     away again if it later fits. */
  const NAMED = "#journey-name, .record-identity > a, .record-ref, .record-route, .record-stage, .record-time, .lane-name strong, .lane-name small, .model-actions button, " +
    ".step-workbench strong, .step-workbench .board-input h2, #comparison-overview .overview-decision > p, #comparison-overview .pair-baseline > *, #comparison-overview .comparison-panel tbody th, #comparison-overview .comparison-panel tbody td:first-child, #comparison-overview .report-section-head > .report-context, .check-report .report-case > span, .check-report .report-value, .check-report .report-overview span, .check-report thead th small, .baseline-case > strong, .check-source .source-filename, .lane-identity .choice-strip button, .up-run-update b, .up-run-update em, .verdict-model, .board-artifact small, .working-bar .terminal-provider, .up-topic-tag strong, .up-first-choice strong, .repository-name, .account-identity, #selected-file, .file-tree a, .file-tree button, .file-tree p, .account-list strong, .account-list small, .connection-detail dd, .connection-detail h2, .mast-path a, #source-file-name, .source-viewer h3";
  function fullNames() {
    for (const el of document.querySelectorAll(NAMED)) {
      const cut = el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 2;
      if (cut) {const full = el.textContent.replace(/\s+/g, " ").trim(); if (el.title !== full) {el.title = full; el.dataset.upFull = "1";}}
      else if (el.dataset.upFull) {el.removeAttribute("title"); delete el.dataset.upFull;}
    }
  }
  addEventListener("resize", () => {clearTimeout(fullNames.timer); fullNames.timer = setTimeout(fullNames, 200);});

  /* A first-time visitor has nothing to resume, and the app then shows no panel there at all, which
     leaves half of New check empty. In that case this fills the space with somewhere to begin:
     the app's own example projects, one click away, and the three steps of a check.
     The examples are read from the app's own "Try an example" picker (opened unseen for an
     instant), so they are always exactly what the app offers; choosing one presses the app's own
     button for it. Nothing is stored or sent by this. */
  let freshState = "unknown", freshExamples = null;      // unknown | asking | empty | has
  function pickExample(index) {
    const opener = document.querySelector("#example-source");
    if (!opener || opener.disabled) return null;
    document.documentElement.classList.add("up-picking");                     // keeps the app's picker out of sight while it is used
    opener.click();
    const picker = document.querySelector("dialog.example-picker[open]"), choices = picker ? [...picker.querySelectorAll(".example-choice")] : [];
    let found = null;
    if (index == null && !choices.length) found = null;                       // the app has not finished starting: nothing to read yet
    else if (index == null) {
      found = choices.map(c => ({name: c.querySelector("strong")?.textContent.trim() || "", about: c.querySelector("small")?.textContent.trim() || "", mark: c.querySelector(".example-mark svg")?.cloneNode(true) || null}));
      picker?.close();
    } else if (choices[index]) {choices[index].click(); found = true;}
    else picker?.close();
    setTimeout(() => document.documentElement.classList.remove("up-picking"), 400);
    return found;
  }
  /* New check's lower-right panel is "Start here" for everyone: two ready-made projects to open,
     then either the three steps (first visit) or the latest unfinished check to carry on with
     (anyone with drafts). The app's own list of drafts used to fill this panel under the name
     "Resume"; the full list is still one press away through "All drafts". */
  function firstRun() {
    if (document.body.dataset.page !== "setup") return;
    const panel = document.querySelector("#recent-work");
    if (!panel) return;
    if (freshState === "unknown") {
      freshState = "asking";
      fetch("/api/library", {cache: "no-store"}).then(r => r.ok ? r.json() : null).then(lib => {freshState = lib && !lib.drafts.length ? "empty" : "has"; scan();}).catch(() => {freshState = "has"; scan();});
      return;
    }
    if (freshState === "asking") return;
    const heading = panel.querySelector(":scope > h2"), rows = panel.querySelectorAll(":scope > .project-record").length;
    const more = panel.querySelector(":scope > a");
    if (more && more.textContent.trim() === "All drafts") more.textContent = "All projects";
    if (panel.querySelector(":scope > .up-first")) {
      if (heading && heading.textContent !== "Start here") heading.textContent = "Start here";
      return;
    }
    if (freshState === "has" && !rows) return;                                // the app has not listed the drafts yet
    if (!freshExamples) freshExamples = pickExample(null);
    if (!freshExamples) {if ((firstRun.tries = (firstRun.tries || 0) + 1) < 25) setTimeout(scan, 300); return;}     // the app is still starting or busy: look again shortly
    const box = h("div", "up-first");
    if (!rows) box.append(h("p", null, "New to Portsmith? Open a ready-made project and follow one check from start to finish."));
    const list = h("div", "up-first-choices");
    freshExamples.forEach((ex, i) => {
      const choice = h("button", "up-first-choice"); choice.type = "button";
      const mark = h("span", "up-first-mark"); if (ex.mark) mark.append(ex.mark.cloneNode(true));
      const words = h("span"); words.append(h("strong", null, ex.name), h("small", null, ex.about));
      choice.append(mark, words, h("i", "up-first-go"));
      choice.addEventListener("click", () => pickExample(i));
      list.append(choice);
    });
    box.append(list);
    if (rows) {
      box.append(h("h3", "up-first-label", "Resume"));            // drawn in the same dot-matrix style as the other titles (see TITLE_AT)
      for (const extra of panel.querySelectorAll(":scope > .up-more, :scope > .up-examples")) extra.remove();
      if (heading) heading.textContent = "Start here";
      panel.insertBefore(box, panel.querySelector(":scope > .project-record"));
    } else {
      const steps = h("ol", "up-first-steps");
      for (const text of ["Load a C or C++ project, or one of these examples.", "Choose the system it should run on.", "Portsmith checks that it behaves the same there."]) steps.append(h("li", null, text));
      box.append(steps);
      panel.replaceChildren(h("h2", null, "Start here"), box);
    }
    panel.hidden = false; panel.setAttribute("aria-label", "Start here");
    panel.classList.add("up-first-run");
  }

  /* New check's Resume panel never scrolls, so its title and frame never move. It shows as many
     drafts as fit in its height and leaves the rest to the "All drafts" link at its foot. */
  function fitResume() {
    const panel = document.querySelector("body[data-page=setup] #recent-work");
    if (!panel) return;
    const rows = [...panel.querySelectorAll(":scope > .project-record")];
    /* Beside Set route, the pair of panels may grow a little taller than Set route needs on its
       own (15%), no more: extra drafts must not stretch the page. Measured with every draft put
       away and with the "Resume" title showing, whatever the last answer was. (It used to be
       measured with the title as the last answer left it: with the title hidden the row fitted,
       so the title came back, so the row no longer fitted, and the panel below jumped 40px each
       time this ran.) */
    panel.classList.remove("up-no-last");
    for (const row of rows) row.classList.add("up-over");
    const mate = document.querySelector("body[data-page=setup] .route-controls");
    const beside = mate && Math.abs(mate.getBoundingClientRect().top - panel.getBoundingClientRect().top) < 4;
    const cap = beside ? mate.getBoundingClientRect().height * 1.15 : Infinity;
    const start = Boolean(panel.querySelector(":scope > .up-first")), most = Math.min(rows.length, start ? 1 : rows.length);
    for (let i = 0; i < most; i++) {
      rows[i].classList.remove("up-over");
      if ((i || start) && (panel.scrollHeight > panel.clientHeight + 1 || panel.getBoundingClientRect().height > cap)) {rows[i].classList.add("up-over"); break;}
    }
    panel.classList.toggle("up-no-last", start && Boolean(rows.length) && rows[0].classList.contains("up-over"));
  }
  addEventListener("resize", () => {clearTimeout(fitResume.timer); fitResume.timer = setTimeout(fitResume, 120);});

  /* Resume offers more than the app's four most recent drafts: the next ones are added below them,
     built by the app's own row maker so they look and link exactly alike. fitResume then keeps as
     many as the panel's height holds. Reads the saved drafts; changes nothing. */
  /* ---------- Connections: how to connect, inside each account's own section ----------
     A new user met four account cards, each mostly empty, with no word on what to do or in what
     order. Each section now uses its own empty space for a short "How to connect": what the
     account is for, three numbered steps with the finished ones ticked, and where to go next once
     this one is done. The steps describe the app's own buttons in that section; pressing them is
     still the user's own action, and every approval the app asks for is still asked.
     (An earlier version put one strip in the page header; it was removed as cluttered.)
     Reads the saved connection state; changes nothing. */
  const CARDS = {
    codex: {link: "#codex-connection", name: "Codex", tag: "Needed for repairs", why: "Portsmith asks this account to suggest tests, propose repairs and explain results.",
      steps: ["Press Sign in to Codex, below.", "Continue with the account already on this computer, or sign in with ChatGPT in the browser.", "The account then shows here. Check connection confirms it still works, any time."]},
    claude: {link: "#claude-connection", name: "Claude", tag: "Optional", why: "Only needed if you want a second model's answer side by side. You can skip it.",
      steps: ["Press Sign in to Claude, below (or Use an API key).", "Continue with the account already on this computer, or sign in in the browser.", "The account then shows here. Switch on Compare models in the Workbench whenever you want a second answer."]},
    github: {link: "#github-connection", name: "GitHub", tag: "Needed to run checks", why: "Your checks are built and run on GitHub, in a private repository that you own.",
      steps: ["Press Sign in to GitHub, below.", "Continue as the account already on this computer, or sign in with GitHub in the browser (it gives you a short code to paste).", "Choose where your checks run, in GitHub Actions."]},
    actions: {link: "#repository-settings", name: "GitHub Actions", tag: "Needed to run checks", why: "This is the repository your checks run in, and the small set of files (the worker) that runs them.",
      steps: ["Sign in to GitHub first.", "Press Choose repository, then pick one of your private repositories, or Create private repository to have one made for you.", "Press Review worker setup, read what will be added, and publish it."]},
  };
  let connState = null, connAt = 0, connAsking = false;
  const jump = link => document.querySelector('.connections-layout a[href="' + link + '"]')?.click();
  function howTo() {
    if (document.body.dataset.page !== "settings") return;
    if (!connAsking && Date.now() - connAt > 3000 && !document.hidden) {
      connAsking = true; connAt = Date.now();
      fetch("/api/settings", {cache: "no-store"}).then(r => r.ok ? r.json() : null).then(value => {
        connAsking = false;
        const pick = value?.selections;
        if (!pick) return;
        const provider = name => pick[name]?.selected ? 3 : 0, repo = pick.repository;      // an account that is chosen is set up; "Check connection" is a health check, not a setup step
        const next = {codex: provider("codex"), claude: provider("claude"),
          github: !pick.github?.selected ? 0 : !repo ? 2 : 3,
          actions: !pick.github?.selected ? 0 : !repo ? 1 : !repo.worker_installed ? 2 : 3, repo: repo?.full_name || ""};
        if (JSON.stringify(next) !== JSON.stringify(connState)) {connState = next; scan();}
      }).catch(() => {connAsking = false;});
      if (!howTo.timer) howTo.timer = setInterval(scan, 3500);        // keeps the ticks current while someone works through the steps
    }
    if (!connState) return;
    // The card's own status wins: an account whose sign-in expired, changed or was signed out is not connected, whatever was chosen.
    const seen = id => document.querySelector('.connection-signals a[href="#' + id + '-connection"]')?.dataset.state;
    const broken = id => ["signed_out", "expired", "changed"].includes(seen(id === "actions" ? "github" : id));
    const reached = id => broken(id) ? 0 : connState[id];
    const todo = ["codex", "github", "actions"].filter(id => reached(id) < 3);          // Claude is optional, so it never holds anything up
    for (const [id, card] of Object.entries(CARDS)) {
      const row = document.querySelector(id === "actions" ? "#repository-settings" : "#" + id + "-connection");
      if (!row) continue;
      const done = reached(id), again = broken(id) && id !== "actions", after = todo.find(other => other !== id), key = JSON.stringify([done, after || "", connState.repo, again]);
      let block = row.querySelector(":scope > .up-howto");
      if (block && block.dataset.key === key) continue;
      block?.remove();
      block = h("section", "up-howto"); block.dataset.key = key; block.dataset.done = done;
      block.setAttribute("aria-label", "How to connect " + card.name);
      const head = h("header"); head.append(h("small", null, done === 3 ? "Connected" : again ? "Sign in again" : "How to connect"), h("b", null, card.tag));
      const list = h("ol");
      card.steps.forEach((text, i) => {
        const item = h("li", i < done ? "done" : i === done ? "now" : "todo");
        item.append(h("i", null, i < done ? "✓" : String(i + 1)), h("span", null, text));
        if (i === done && ((id === "github" && i === 2) || (id === "actions" && i === 0))) {
          const go = h("button", "up-howto-go", id === "github" ? "Open GitHub Actions" : "Open GitHub"); go.type = "button";
          go.addEventListener("click", () => jump(id === "github" ? CARDS.actions.link : CARDS.github.link));
          item.append(go);
        }
        list.append(item);
      });
      if (done < 3) block.append(head, h("p", "up-howto-why", card.why), list);     // the steps are for someone still connecting
      else {
        block.append(head);                                                          // once connected, one quiet line is enough
        const foot = h("footer");
        foot.append(h("span", null, id === "actions" && connState.repo ? "Ready. Checks run in " + connState.repo + "." : card.name + " is connected."));
        if (after) {
          const go = h("button", "up-howto-go", "Next: " + CARDS[after].name); go.type = "button";
          go.addEventListener("click", () => jump(CARDS[after].link));
          foot.append(go);
        } else foot.append(h("em", null, "Everything needed is connected."));
        block.append(foot);
      }
      const anchor = id === "actions" ? row.querySelector(":scope > .button-row, :scope > .repository-actions, :scope > .up-floor") : row.querySelector(":scope > .connection-copy")?.nextSibling;
      anchor ? row.insertBefore(block, anchor) : row.append(block);
    }
  }

  /* ---------- Switching tabs ----------
     Every set of tabs switches the same way: the panels on show fade out (a tenth of a second),
     the app switches, and the new panels fade in (about a fifth). Short, with nothing sliding and
     nothing shown through anything else, as the usual guidance for tab switches recommends.
     Each glass panel is faded by itself. An earlier version let the browser animate a picture of
     the whole area instead ("view transitions"); looking at it frame by frame showed the glass
     losing its blur and turning see-through for the length of the switch, then snapping back.
     Fading the panels themselves keeps the glass whole, and works in every browser.
     The tab sets: Terminal/Files/Changes/Checks, the comparison views (Overview, Primary run,
     Comparison run, Side by side), the Projects lists, and the Connections accounts. */
  const TABSETS = [
    {tab: ".working-bar .journey-details-nav > button", parts: tab => [tab.closest(".working-area")?.querySelector(".shelf-panel")]},
    {tab: ".comparison-toolbar button:not(.replay-launch)", parts: () => [...document.querySelectorAll("#comparison-overview :is(.comparison-verdict, .comparison-panel), #journey-layout > .branch-shell > :is(.step-workbench, .lane-identity, .working-area)")]},
    {tab: ".library-nav a, .library-nav button", parts: () => [...document.querySelectorAll("#library-content > *")]},
    {tab: ".connection-directory a, .inspector-switch button", parts: () => [...document.querySelectorAll(".account-detail > :not(.inspector-switch)")]},
  ];
  const calm = matchMedia("(prefers-reduced-motion: reduce)");
  const OUT = 90, IN = 190;
  let switching = false, passing = false;
  const shown = parts => parts.filter(part => part && part.isConnected && part.getClientRects().length);
  const settled = roots => new Promise(done => {
    /* The app may finish the switch a moment after the click: wait until things stop changing. */
    let quiet, limit;
    const finish = () => {watch.disconnect(); clearTimeout(quiet); clearTimeout(limit); try {scan();} catch {} done();};
    const watch = new MutationObserver(() => {clearTimeout(quiet); quiet = setTimeout(finish, 40);});
    for (const root of roots) watch.observe(root, {childList: true, subtree: true, attributes: true, attributeFilter: ["hidden", "aria-selected", "data-active-run"]});
    quiet = setTimeout(finish, 60); limit = setTimeout(finish, 260);
  });
  addEventListener("click", event => {
    if (passing || switching || calm.matches || event.button || event.metaKey || event.ctrlKey || event.shiftKey) return;
    if (document.documentElement.dataset.upgrades !== "on" || !Element.prototype.animate) return;
    const set = TABSETS.find(entry => event.target.closest?.(entry.tab));
    if (!set) return;
    const tab = event.target.closest(set.tab);
    if (tab.disabled || tab.getAttribute("aria-disabled") === "true" || tab.getAttribute("aria-selected") === "true" || tab.getAttribute("aria-pressed") === "true" || tab.getAttribute("aria-current")) return;
    const leaving = shown(set.parts(tab));
    if (!leaving.length) return;
    event.preventDefault(); event.stopImmediatePropagation();
    switching = true;
    const fades = leaving.map(part => part.animate([{opacity: 1}, {opacity: 0}], {duration: OUT, easing: "ease-in", fill: "forwards"}));
    setTimeout(async () => {
      passing = true; try {tab.click();} finally {passing = false;}
      try {await settled([document.querySelector("#main-content") || document.body]);} catch {}
      for (const fade of fades) fade.cancel();
      for (const part of shown(set.parts(tab))) part.animate([{opacity: 0}, {opacity: 1}], {duration: IN, easing: "cubic-bezier(.2,.7,.2,1)"});
      switching = false;
    }, OUT);
  }, true);
  /* Once a page has arrived, panels that appear later (by switching tabs) are not faded in a
     second time by the page's own slower entrance: the switch above is the one transition. */
  setTimeout(() => document.documentElement.classList.add("up-settled"), 1400);

  /* The lit marker under the Workbench tabs: one marker that glides to the chosen tab. */
  function tabInk() {
    if (document.body.dataset.page !== "workspace") return;
    const jobs = [];
    for (const nav of document.querySelectorAll(".working-bar .journey-details-nav")) {
      let ink = nav.querySelector(":scope > .up-tab-ink");
      if (!ink) {ink = h("span", "up-tab-ink"); ink.setAttribute("aria-hidden", "true"); nav.append(ink); nav.classList.add("up-inked");}
      const tabs = [...nav.querySelectorAll(":scope > button")], on = tabs.find(tab => tab.getAttribute("aria-selected") === "true");
      jobs.push([ink, on, on ? on.offsetWidth : 0, on ? on.offsetLeft : 0]);
    }
    /* Measure every tab bar first, then move the underlines, and write only what is different:
       measuring after a write makes the browser lay the whole page out again each time. */
    for (const [ink, on, width, left] of jobs) {
      if (!on) {setStyle(ink, "opacity", "0"); continue;}
      if (!width) continue;
      setStyle(ink, "opacity", "1"); setStyle(ink, "width", width + "px"); setStyle(ink, "transform", "translateX(" + left + "px)");
    }
  }
  const setStyle = (node, name, value) => {if (node.style.getPropertyValue(name) !== value) node.style.setProperty(name, value);};
  function placeInk(nav, tab) {
    const ink = nav.querySelector(":scope > .up-tab-ink");
    if (!ink || !tab.offsetWidth) return;
    const width = tab.offsetWidth, left = tab.offsetLeft;
    setStyle(ink, "opacity", "1"); setStyle(ink, "width", width + "px"); setStyle(ink, "transform", "translateX(" + left + "px)");
  }
  addEventListener("click", event => {
    const tab = event.target.closest?.(".working-bar .journey-details-nav > button");
    if (tab && !tab.disabled) placeInk(tab.parentElement, tab);
  }, true);

  /* ---------- Comparison Overview: an update on both runs ----------
     The Overview's headline speaks for one run (whichever needs a decision first), and the two run
     cards beside it both just said "Awaiting results". Each card now says where that run is: its
     step, what it is waiting for, and the next action. Read from each run's own panel; pressing
     the card still opens that run, as before. */
  function overviewBoth() {
    if (document.body.dataset.page !== "workspace") return;
    const shells = [...document.querySelectorAll("#journey-layout .branch-shell")];
    for (const card of document.querySelectorAll("#comparison-overview .verdict-run")) {
      const role = card.querySelector(".verdict-run-name")?.textContent.trim();
      const shell = shells.find(one => one.querySelector(".lane-name > span")?.textContent.trim() === role);
      if (!shell) continue;
      const step = (shell.querySelector(".workflow-position")?.textContent || "").replace(/\s+/g, " ").trim();
      const detail = (shell.querySelector(".workflow-detail")?.textContent || "").replace(/\s+/g, " ").trim();
      const running = Boolean(shell.querySelector(".journey-controls")) && !shell.querySelector(".journey-controls").hidden;
      const next = [...shell.querySelectorAll(".choice-strip button.primary")].map(b => b.textContent.trim()).find(Boolean) || "";
      const state = running ? (detail || "Running") + " now" : /^awaiting review/i.test(detail) ? "Needs your review" : detail || "Waiting";
      const at = +(step.match(/step (\d+) of (\d+)/i)?.[1] || 0), of = +(step.match(/step (\d+) of (\d+)/i)?.[2] || 7), stage = step.split("·").pop().trim();
      const key = [step, state, next].join("|");
      let note = card.querySelector(":scope > .up-run-update");
      if (!note || note.dataset.key !== key) {
        note?.remove();
        note = h("span", "up-run-update"); note.dataset.key = key; note.dataset.live = running ? "1" : "0";
        const bar = h("span", "up-run-steps"); bar.setAttribute("role", "img"); bar.setAttribute("aria-label", step);
        for (let n = 1; n <= of; n++) bar.append(h("i", n < at ? "done" : n === at ? "now" : ""));
        const where = h("small"); where.append(bar, h("span", null, at ? "Step " + at + " of " + of + " · " + stage : step));
        note.append(where, h("b", null, state));
        if (next && !running) note.append(h("em", null, next));
        card.querySelector(".verdict-run-name")?.after(note);
      }
      const count = card.querySelector(".verdict-count");
      card.classList.toggle("up-no-count", Boolean(count) && count.textContent.trim() === "Awaiting results");
      card.classList.add("up-run-card");
    }
    /* The block above the cards is the one thing the comparison needs from you next (or, when it
       needs nothing, where things stand). It said so nowhere, in very large type. It now carries
       that label and reads as one line with its button at the end. */
    const decision = document.querySelector("#comparison-overview .overview-decision");
    if (decision) {
      let label = decision.querySelector(":scope > .up-next-label");
      if (!label) {label = h("span", "up-next-label"); decision.prepend(label);}
      const asks = [...decision.querySelectorAll("button")].some(b => !b.hidden && b.getClientRects().length);
      const text = asks ? "Next for you" : "Where things stand";
      if (label.textContent !== text) label.textContent = text;
      decision.classList.toggle("up-asks", asks);
    }
  }

  /* ---------- Workbench: while a step is running ----------
     While a step runs, the app shows Pause and Cancel at the panel's top-right corner, where the
     processor now sits, and leaves "Stage details" alone in the action row. The action row is
     where actions belong, so Pause and Cancel are shown there instead (and "Stage details" steps
     aside until the run stops). These are stand-ins: pressing one presses the app's own button,
     and they copy its wording and whether it can be pressed. If the stand-ins are ever missing,
     the app's own buttons show as before. */
  /* Fitting the panels measures the page twice over, which costs tens of milliseconds, and this
     used to run after every change anywhere on the page. It now runs only when what it depends on
     has changed: the window size, which runs are shown, and the words and buttons in each run's
     header (digits are ignored so a ticking clock does not count). A panel that actually changes
     size is still caught by the size watcher, which fits them on its own. */
  let fitSeen = "";
  function fitIfChanged() {
    const layout = document.querySelector("#journey-layout");
    if (!layout) return;
    const sig = innerWidth + "x" + innerHeight + "|" + (layout.dataset.activeRun || "") + "|" + layout.className + "|" +
      [...layout.querySelectorAll(".branch-shell")].map(shell => (shell.hidden ? "h" : "v") + shell.className + ":" +
        (shell.querySelector(":scope > .lane-identity")?.textContent || "").replace(/\d+/g, "#") + ":" +
        shell.querySelectorAll(":scope > .lane-identity [hidden]").length).join("|");
    if (sig === fitSeen) return;
    fitSeen = sig;
    fitPanels();
  }
  function runControls() {
    if (document.body.dataset.page !== "workspace") return;
    for (const shell of document.querySelectorAll(".branch-shell")) {
      const source = shell.querySelector(".journey-controls"), strip = shell.querySelector(".lane-identity .choice-strip");
      if (!source || !strip) continue;
      for (const b of strip.querySelectorAll("button:not(.up-stage-details)")) if (b.textContent.trim() === "Stage details") b.classList.add("up-stage-details");
      const live = source.hidden ? [] : [...source.querySelectorAll("button")];
      let mine = strip.querySelector(":scope > .up-run-controls");
      if (!live.length) {mine?.remove(); shell.classList.remove("up-running"); continue;}
      const key = live.map(b => b.textContent.trim() + (b.disabled ? "!" : "")).join("|");
      if (!mine || mine.dataset.key !== key) {
        mine?.remove();
        mine = h("div", "up-run-controls"); mine.dataset.key = key;
        live.forEach((original, i) => {
          const stand = h("button", "secondary", original.textContent.trim()); stand.type = "button"; stand.disabled = original.disabled;
          stand.addEventListener("click", () => shell.querySelectorAll(".journey-controls button")[i]?.click());
          mine.append(stand);
        });
        strip.prepend(mine);
      }
      shell.classList.add("up-running");
    }
    fitIfChanged();
  }

  /* ---------- Overview: the checks table always shows its ten lines ----------
     A project has at most ten checks. The room kept for the ones a project does not have was a
     blank gap; it is now drawn as empty lines, so the table reads as ten lines with some filled.
     The empty lines are decoration only (hidden from screen readers, not clickable) and are put
     back whenever the app redraws the table. */
  function checkSlots() {
    for (const body of document.querySelectorAll("#comparison-overview .comparison-checks-table tbody")) {
      const slots = [...body.querySelectorAll(":scope > tr.up-slot")], real = body.rows.length - slots.length;
      const want = real ? Math.max(0, 10 - real) : 0;
      const last = body.rows[body.rows.length - 1];
      if (slots.length === want && (!want || (last && last.classList.contains("up-slot")))) continue;
      slots.forEach(row => row.remove());
      const span = body.closest("table").tHead?.rows[0]?.cells.length || 4;
      for (let i = 0; i < want; i++) {
        const row = h("tr", "up-slot"), cell = document.createElement("td");
        row.setAttribute("aria-hidden", "true"); cell.colSpan = span; row.append(cell); body.append(row);
      }
    }
  }

  /* ---------- Terminal tool row: short forms for what appears while searching ----------
     Where the row is tight, the match count shows as its number and "Jump to latest" as an arrow
     (see the CSS). The number is copied out here for that, and the arrow keeps its name as a
     hover label. */
  function toolRow() {
    for (const note of document.querySelectorAll("#journey-layout .terminal-toolbar > .helper")) {
      const count = (note.textContent.trim().match(/^\d[\d,.]*/) || [""])[0];
      if ((note.dataset.count || "") !== count) count ? note.dataset.count = count : delete note.dataset.count;
      if (note.title !== note.textContent.trim()) note.title = note.textContent.trim();
    }
    for (const jump of document.querySelectorAll("#journey-layout .terminal-toolbar > .jump-latest:not([title])")) jump.title = jump.textContent.trim();
  }

  /* ---------- Replay pages say that they are replays ----------
     A page opened with ?replay=<name> shows a run as it was at an earlier point (see the proxy).
     It carries a plain label saying so, and that its actions are off. */
  function replayLabel() {
    if (!new URLSearchParams(location.search).has("replay") || document.querySelector(".up-replay")) return;
    const tag = h("div", "up-replay", "Replay of an earlier state \u00b7 actions are off");
    tag.setAttribute("role", "note");
    document.body.append(tag);
  }

  /* ---------- "Cannot reach Portsmith", even when its warning is out of sight ----------
     Each run shows its own warning when the app stops answering, inside that run's panel. On
     Overview, or when the affected run is on a tab that is not showing, that warning exists but
     cannot be seen, and the page just sits on old data. In that case the same sentence is shown
     as a card at the foot of the page, with the same "Refresh status" button (it presses the
     real one). It goes away by itself when the app answers again. */
  function lostContact() {
    const hiddenOnes = [...document.querySelectorAll("#journey-layout .workbench-sync-error")].filter(box => !box.hidden && !box.getClientRects().length);
    const seen = [...document.querySelectorAll("#journey-layout .workbench-sync-error")].some(box => !box.hidden && box.getClientRects().length);
    let card = document.querySelector("body > .up-lost");
    if (!hiddenOnes.length || seen) {if (card) card.remove(); return;}
    const source = hiddenOnes[0];
    const said = (source.querySelector("span")?.textContent || "").replace(/^[^\u00b7]*\u00b7\s*/, "").trim() || "Cannot reach Portsmith. Check that the local app is running, then try again.";
    if (!card) {
      card = h("div", "up-lost"); card.setAttribute("role", "alert");
      const again = h("button", "secondary", "Refresh status"); again.type = "button";
      again.addEventListener("click", () => {for (const box of document.querySelectorAll("#journey-layout .workbench-sync-error:not([hidden]) button")) box.click();});
      card.append(h("span", "", said), again);
      document.body.append(card);
    } else if (card.firstChild.textContent !== said) card.firstChild.textContent = said;
  }

  /* ---------- A way to put the app's message away ----------
     The app's message (an error, or a confirmation) had no close button. One is added each time
     a message is shown; pressing it only hides the message. */
  function noticeClose() {
    const box = document.querySelector("body.guided-app #notice");
    if (!box || box.hidden || box.querySelector(":scope > .up-notice-close")) return;
    const close = h("button", "up-notice-close");            // no text of its own: the app compares the message's text when it clears it
    close.type = "button"; close.setAttribute("aria-label", "Dismiss this message"); close.title = "Dismiss";
    close.addEventListener("click", () => {box.hidden = true;});
    box.append(close);
  }

  /* ---------- Run panels that fit themselves at any window size ----------
     The stage panel and the run bar under it used to have heights fixed for a few window sizes,
     so at sizes in between the words ran over each other, and buttons were cut off. Now nothing
     has a fixed height: each panel's contents are measured (the stage's readout, the run bar's
     name, clock and action rows, however many rows the actions wrap to), the panel is made
     exactly that tall, and in side by side both halves take the taller measure so they stay
     level. It is measured again whenever the window, the pane or the contents change size
     (ResizeObserver), so dragging the window edge re-flows the panels as you go. What is measured
     is the contents, never the panel itself, so the sizes it sets cannot feed back into it. */
  /* The action row is one row high, always (the panel must not grow when its buttons change).
     Whatever does not fit on that row is marked to wait behind a "more" button, which opens it as
     a sheet over the panel below. Nothing is moved in the page: the buttons stay where the app
     put them and keep working as they are. */
  function moreActions() {
    for (const strip of document.querySelectorAll("#journey-layout .lane-identity .choice-strip")) {
      if (!strip.getClientRects().length) continue;
      const all = () => [...strip.querySelectorAll("button:not(.up-more), a")].filter(b => getComputedStyle(b).display !== "none");
      const spill = () => {const list = all(); const first = Math.min(...list.map(b => b.getBoundingClientRect().top)); return list.filter(b => b.getBoundingClientRect().top > first + 12);};
      for (const b of strip.querySelectorAll(".up-overflow")) b.classList.remove("up-overflow");
      strip.classList.remove("up-has-more");
      let more = strip.querySelector(":scope > .up-more");
      if (!all().length || !spill().length) {if (more) more.remove(); strip.classList.remove("up-more-open"); continue;}
      strip.classList.add("up-has-more");                    // room for the "more" button, then look again
      const waiting = spill();
      for (const b of waiting) b.classList.add("up-overflow");
      if (!more) {
        more = h("button", "up-more");
        more.type = "button"; more.title = "More actions";
        more.addEventListener("click", e => {e.stopPropagation(); const open = strip.classList.toggle("up-more-open"); more.setAttribute("aria-expanded", String(open)); if (open) waiting0(strip)?.focus();});
        strip.append(more);
      }
      more.setAttribute("aria-label", "More actions (" + waiting.length + ")");
      more.setAttribute("aria-expanded", String(strip.classList.contains("up-more-open")));
      const row = strip.getBoundingClientRect(), bottom = Math.max(...waiting.map(b => b.getBoundingClientRect().bottom));
      strip.style.setProperty("--up-more-h", Math.ceil(bottom - row.bottom - 4 + 7) + "px");
    }
  }
  const waiting0 = strip => strip.querySelector(".up-overflow");
  const closeMore = () => {for (const strip of document.querySelectorAll(".choice-strip.up-more-open")) {strip.classList.remove("up-more-open"); strip.querySelector(":scope > .up-more")?.setAttribute("aria-expanded", "false");}};
  addEventListener("click", e => {if (!e.target.closest || !e.target.closest(".choice-strip.up-more-open > .up-more")) closeMore();});
  addEventListener("keydown", e => {if (e.key === "Escape") closeMore();});

  const watched = new WeakSet();
  let fitQueued = 0, fitTimer = 0;
  const fitNow = () => {cancelAnimationFrame(fitQueued); clearTimeout(fitTimer); fitQueued = fitTimer = 0; fitPanels();};
  const fitSoon = () => {                       // on the next frame; the timer covers a tab that is not being drawn
    if (!fitQueued) fitQueued = requestAnimationFrame(fitNow);
    if (!fitTimer) fitTimer = setTimeout(fitNow, 90);
  };
  const sizes = typeof ResizeObserver === "function" ? new ResizeObserver(fitSoon) : null;
  function fitPanels() {
    const layout = document.querySelector("#journey-layout");
    if (!layout) return;
    moreActions();
    const watch = el => {if (sizes && el && !watched.has(el)) {watched.add(el); sizes.observe(el);}};
    watch(layout);
    const bars = [], panels = [];
    for (const shell of layout.querySelectorAll(".branch-shell")) {
      if (!shell.getClientRects().length) continue;
      const bar = shell.querySelector(":scope > .lane-identity"), panel = shell.querySelector(":scope > .step-workbench");
      watch(bar); watch(panel && panel.querySelector(":scope > .decision-scroll"));
      if (bar && bar.getClientRects().length) bars.push(bar);
      if (panel && panel.getClientRects().length) panels.push(panel);
    }
    /* Side by side (two runs showing) has its own arrangement; say so before measuring it. */
    const lanes = String(Math.min(bars.length, panels.length));
    if (layout.dataset.upLanes !== lanes) layout.dataset.upLanes = lanes;
    const before = [layout.style.getPropertyValue("--up-lane"), layout.style.getPropertyValue("--up-stage")];
    const tall = list => Math.ceil(Math.max(0, ...list.map(el => el.getBoundingClientRect().height)));
    /* With the minimums taken off, each part is as tall as its own contents. Read the run bars
       first, then (with the bars' height in place) the stage panels. All in one go, before the
       page is drawn again, so nothing is seen to move. */
    layout.style.setProperty("--up-lane", "0px"); layout.style.setProperty("--up-stage", "0px");
    const lane = tall(bars);
    layout.style.setProperty("--up-lane", lane + "px");
    /* In the wider arrangement the stage's readout does not push its panel taller by itself, so
       the readout's own height is taken as well and the larger of the two is used. */
    const readouts = panels.map(panel => {
      const readout = panel.querySelector(":scope > .decision-scroll");
      return readout && readout.getClientRects().length ? readout.getBoundingClientRect().height + parseFloat(getComputedStyle(panel).paddingTop) + 8 : 0;
    });
    const stage = Math.ceil(Math.max(0, tall(panels) - lane, ...readouts));
    if (lane && stage) layout.style.setProperty("--up-stage", stage + "px");
    else {layout.style.removeProperty("--up-lane"); layout.style.removeProperty("--up-stage");}
    if (layout.dataset.upRows) delete layout.dataset.upRows;
    return before;
  }
  addEventListener("resize", () => {fitSoon(); setTimeout(() => {try {tabInk();} catch {}}, 160);});      // the tab highlight follows its tab when the window changes
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(fitSoon);

  /* ---------- Terminal: a window bar over the screen ----------
     The terminal's screen was a bare dark box. It gets the strip a terminal window has: three
     lamps, where you are (project and step), and whether anything is coming in. Reads the page;
     adds one decorative strip per terminal. */
  function termBar() {
    if (document.body.dataset.page !== "workspace") return;
    for (const pane of document.querySelectorAll(".terminal-pane")) {
      let bar = pane.querySelector(":scope > .up-term-bar");
      if (!bar) {
        bar = h("div", "up-term-bar"); bar.setAttribute("aria-hidden", "true");
        const lamps = h("span", "up-term-lamps"); lamps.append(h("i"), h("i"), h("i"));
        bar.append(lamps, h("span", "up-term-path"), h("span", "up-term-state"));
        pane.append(bar);
      }
      const name = (document.querySelector("#journey-name")?.textContent || "").trim().toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "project";
      const step = ((pane.closest(".branch-shell") || document).querySelector(".workflow-position")?.textContent.split("\u00b7").pop() || "").trim().toLowerCase();
      const text = "portsmith:~/" + name + (step ? "  \u00b7  " + step : ""), path = bar.querySelector(".up-term-path");
      if (path.textContent !== text) path.textContent = text;
    }
  }

  /* The upload control on New check. Its main word is "Upload" (the app's is "Choose file"), and
     it carries a second line saying what it takes. The app's own progress wording is left alone. */
  const UPLOAD_WORDS = {"Choose file": "Upload", "Change file": "Upload another"};
  function uploadLabel() {
    if (document.body.dataset.page !== "setup") return;
    const control = document.querySelector(".source-actions > .file-picker"), caption = control?.querySelector("#choose-caption");
    if (!control || !caption) return;
    const mine = UPLOAD_WORDS[caption.textContent.trim()];
    if (mine) caption.textContent = mine;
    if (!control.querySelector(":scope > .up-upload-hint")) {const hint = h("span", "up-upload-hint", "C, C++ or ZIP · or drop it here"); hint.setAttribute("aria-hidden", "true"); control.append(hint);}
  }

  /* New check has one big button, "Upload". Examples live in the lower-right panel instead:
     the "Start here" panel offers them to a first-time visitor, and for everyone else a quiet
     "Try an example" sits at the foot of Resume. It opens the app's own example picker. */
  function exampleLink() {
    if (document.body.dataset.page !== "setup") return;
    const panel = document.querySelector("#recent-work"), opener = document.querySelector("#example-source");
    if (!panel || !opener) return;
    const mine = panel.querySelector(":scope > .up-examples"), wanted = !panel.hidden && !panel.classList.contains("up-first-run") && Boolean(panel.querySelector(":scope > .project-record"));
    if (mine && !wanted) mine.remove();
    if (mine || !wanted) return;
    const link = h("button", "up-examples", "Try an example"); link.type = "button";
    link.addEventListener("click", () => {if (!opener.disabled) opener.click();});
    panel.append(link);
  }

  /* Dates in the Resume list the way a mail list writes them: the time for today, the day for
     earlier, the year only when it is not this one. The full date stays on hover. */
  function shortTimes() {
    const now = new Date();
    for (const time of document.querySelectorAll("body[data-page=setup] #recent-work time.record-time:not([data-up-short])")) {
      time.dataset.upShort = "1";
      const date = new Date(time.dateTime);
      if (Number.isNaN(date.valueOf())) continue;
      time.textContent = date.toDateString() === now.toDateString() ? date.toLocaleTimeString(undefined, {hour: "numeric", minute: "2-digit"})
        : date.toLocaleDateString(undefined, date.getFullYear() === now.getFullYear() ? {month: "short", day: "numeric"} : {month: "short", day: "numeric", year: "numeric"});
    }
  }
  let resumeSeen = "";
  function moreResume() {
    if (document.body.dataset.page !== "setup") return;
    const panel = document.querySelector("#recent-work");
    if (!panel || panel.classList.contains("up-first-run") || panel.querySelector(":scope > .up-more")) return;
    const own = [...panel.querySelectorAll(":scope > .project-record")];
    const seen = own.map(row => row.querySelector("a")?.getAttribute("href")).join("|");
    if (own.length < 4 || seen === resumeSeen) return;
    resumeSeen = seen;
    Promise.all([fetch("/api/library", {cache: "no-store"}).then(r => r.json()), fetch("/api/state", {cache: "no-store"}).then(r => r.json()), import("/projects/library-rows.js")])
      .then(([library, state, rows]) => {
        const shown = new Set(own.map(row => row.querySelector("a")?.getAttribute("href")));
        const rest = library.drafts.filter(item => !["complete", "canceled"].includes(item.stage)).sort((a, b) => Date.parse(b.updated_at) - Date.parse(a.updated_at));
        const foot = panel.querySelector(":scope > a");
        let added = 0;
        for (const item of rest) {
          if (added >= 10) break;
          const row = rows.projectRow(item, "drafts", library.drafts, state.execution_platforms);
          if (shown.has(row.querySelector("a")?.getAttribute("href"))) continue;
          row.classList.add("up-more");
          foot ? panel.insertBefore(row, foot) : panel.append(row);
          added++;
        }
        if (added) scan();
      }).catch(() => {});
  }

  /* An empty list in Projects that points somewhere useful: if another list has things in it
     (drafts in progress, say), offer a button straight to it. It presses the app's own tab. */
  function emptyGuide() {
    const empty = document.querySelector("#library-content .library-empty");
    if (!empty || empty.querySelector(".up-empty-jump")) return;
    const target = [...document.querySelectorAll(".library-nav a")].find(a => a.getAttribute("aria-current") !== "page" && +(a.querySelector(".collection-count")?.textContent || 0) > 0);
    if (!target) return;
    const count = target.querySelector(".collection-count").textContent.trim(), name = (target.querySelector("span")?.textContent || "").trim().toLowerCase();
    const jump = h("button", "up-empty-jump"); jump.type = "button";
    const label = h("span"); label.textContent = "Open " + name;
    const tally = h("strong"); tally.textContent = count;
    jump.append(label, tally);
    jump.addEventListener("click", () => target.click());
    (empty.querySelector(":scope > div:not(.up-floor)") || empty).append(jump);     // under the text, so the panel's own three columns are left as they are
  }

  /* ---------- 4 · Connections: stacked Access plates ---------- */
  function plates() {
    const list = document.querySelector(".inspector-access dl");
    if (!list || list.dataset.up) return;
    list.dataset.up = "1";
    const rows = [...list.children];
    list.style.setProperty("--n", rows.length);
    let front = 0;
    const place = () => rows.forEach((row, i) => {
      const d = (i - front + rows.length) % rows.length;
      row.style.setProperty("--d", d);
      row.setAttribute("aria-current", String(d === 0));
    });
    rows.forEach((row, i) => {
      row.tabIndex = 0; row.setAttribute("role", "button");
      const bring = () => {front = i; place();};
      row.onclick = bring;
      row.onkeydown = e => {if (e.key === "Enter" || e.key === " ") {e.preventDefault(); bring();}};
    });
    place();
  }

  /* ---------- 3 · Chat: particle field behind the existing dialog ---------- */
  let chatLoading = false;
  /* The chat's picture is fetched and read while the page is idle, so pressing the button opens it
     at once instead of waiting for it to load. */
  (window.requestIdleCallback || (run => setTimeout(run, 1500)))(() => {import("/__up/chat3d.js").catch(() => {});}, {timeout: 4000});
  function field(dialog) {
    if (dialog.querySelector(".up-field") || chatLoading) return;
    chatLoading = true;
    import("/__up/chat3d.js").then(m => {m.mountChat(dialog); chatLoading = false;});
    speakByDefault(dialog);
    voiceToggle(dialog);
    /* While the chat is open the page behind it stops animating. It sits blurred under the chat, and
       re-blurring a moving page every frame was a large part of why the chat felt slow. */
    if (!dialog.dataset.upHold) {
      dialog.dataset.upHold = "1";
      const hold = () => document.documentElement.classList.toggle("up-chat-open", dialog.open && dialog.isConnected);
      hold();
      dialog.addEventListener("close", hold);
      new MutationObserver(hold).observe(dialog, {attributes: true, attributeFilter: ["open"]});
    }
  }
  /* ---------- Chat: it says what you asked about ----------
     Pressing "Explain" beside a check (or a change, a command's output, a step) opens the chat,
     but the chat used to greet you without saying which one, and nobody remembers the name of the
     check they pressed. Now a line above the message box names it and asks whether to explain it.
     "Yes, explain it" writes that question into the app's own message box and sends it with the
     app's own Send, exactly as if typed. Nothing is sent until that button or Send is pressed. */
  let explainFrom = null;
  addEventListener("click", event => {
    const button = event.target.closest?.("button");
    if (!button) return;
    const label = button.getAttribute("aria-label") || "";
    if (!/^Explain\b/.test(label) && !/^Explain\b/.test(button.textContent.trim())) return;
    explainFrom = {check: Boolean(button.closest(".baseline-check-list, .review-checks, .case-actions")), output: Boolean(button.closest(".terminal-pane, .terminal-toolbar")), at: Date.now()};
  }, true);
  const TOPICS = {"Baseline check": ["Check", "this check", "Explain this check: what it tests, and what it would mean if it failed."],
    "Proposed change": ["Change", "this proposed change", "Walk me through this proposed change in plain language."],
    "Proposal": ["Proposal", "this proposal", "Explain this proposal: what it changes and why."],
    "Command output": ["Output", "this command output", "Explain this command output in plain language."],
    "Workflow step": ["Step", "this step", "Explain this step: what happens in it and what I need to decide."]};
  function topic(dialog) {
    const form = dialog.querySelector(".chat-composer"), input = form?.querySelector("textarea");
    if (!form || !input || form.querySelector(":scope > .up-topic")) return;
    const scope = dialog.querySelector(".evidence-title p")?.textContent || "", cut = scope.lastIndexOf(" \u00b7 ");
    if (cut < 0) return;                                      // opened without choosing anything: nothing to name
    const label = scope.slice(cut + 3).trim();
    if (!label) return;
    let kind, name = "", phrase, question;
    if (TOPICS[label]) [kind, phrase, question] = TOPICS[label];
    else {
      /* The app names a check by its name, a change by its file, a command's output by the run it
         belongs to, and the current step by a whole sentence of status. */
      const from = explainFrom && Date.now() - explainFrom.at < 15000 ? explainFrom : {};
      const words = label.split(/\s+/).length, file = words === 1 && (/\.[A-Za-z0-9+]{1,5}$/.test(label) || label.includes("/")), short = label.split("/").pop();
      if (from.check || (!from.output && !file && words === 1)) {name = label; [kind, phrase, question] = ["Check", "the check " + label, "Explain the check " + label + ": what it tests, and what it would mean if it failed."];}
      else if (file) {name = label; [kind, phrase, question] = ["Change", "the change in " + short, "Walk me through the proposed change in " + short + " in plain language."];}
      else if (from.output || words <= 4) {name = label; [kind, phrase, question] = ["Output", "this command output", "Explain the command output of " + label + " in plain language."];}
      else {
        const step = document.querySelector(".workflow-position")?.textContent.replace(/\s+/g, " ").trim();
        name = step || "";
        [kind, phrase, question] = TOPICS["Workflow step"];
      }
    }
    const bar = h("div", "up-topic");
    const tag = h("span", "up-topic-tag"); tag.append(h("small", null, "About"), h("b", null, kind));
    if (name && name.toLowerCase() !== kind.toLowerCase()) {const what = h("strong", null, name.split("/").pop()); what.title = name; tag.append(what);}
    const ask = h("span", "up-topic-ask", name && kind !== "Step" ? "Want me to explain it?" : "Want me to explain " + phrase + "?");   // the tag already names it
    const yes = h("button", "up-topic-yes", "Yes, explain it"); yes.type = "button";
    const no = h("button", "up-topic-no", "Something else"); no.type = "button";
    const settle = () => {bar.classList.add("settled"); ask.remove(); yes.remove(); no.remove();};
    yes.addEventListener("click", () => {
      input.value = question;
      input.dispatchEvent(new Event("input", {bubbles: true}));
      const send = form.querySelector(".chat-send button");
      if (send && !send.disabled) {settle(); form.requestSubmit(send);}
      else input.focus();                                      // still loading: the question is written, Send is one press away
    });
    no.addEventListener("click", () => {settle(); input.focus();});
    input.addEventListener("input", () => {if (input.value.trim() && input.value !== question) settle();});
    form.addEventListener("submit", settle);
    bar.append(tag, ask, yes, no);
    form.prepend(bar);
    if (dialog.querySelector(".chat-turn.from-user")) settle();   // a conversation about it already exists
  }

  /* The chat talks by default. The app's own "Speak new replies" box starts ticked; the user's
     own choice (ticked or not) is remembered in this browser and always wins. */
  function speakByDefault(dialog) {
    const auto = dialog.querySelector(".voice-auto input[type=checkbox]");
    if (!auto || auto.dataset.up) return;
    auto.dataset.up = "1";
    let want = true;
    try {const saved = localStorage.getItem("portsmith-speak"); if (saved !== null) want = saved === "1";} catch {}
    if (!auto.disabled) auto.checked = want;
    auto.addEventListener("change", () => {try {localStorage.setItem("portsmith-speak", auto.checked ? "1" : "0");} catch {}});
  }
/* One control for the voice: a button at the top of the chat. It drives the app's own
     "Speak new replies" box (now hidden), so on means replies are spoken, off means silent.
     Turning it on says the latest message straight away; turning it off stops mid-sentence. */
  function voiceToggle(dialog) {
    const heading = dialog.querySelector(".dialog-heading"), auto = dialog.querySelector(".voice-auto input[type=checkbox]"), read = dialog.querySelector(".voice-read");
    if (!heading || !auto || heading.querySelector(".up-voice-toggle")) return;
    const button = h("button", "up-voice-toggle"); button.type = "button";
    const NS = "http://www.w3.org/2000/svg", icon = document.createElementNS(NS, "svg");
    icon.setAttribute("viewBox", "0 0 20 20"); icon.setAttribute("aria-hidden", "true");
    for (const [cls, d] of [["body", "M3 7.5h3l4-3.5v12l-4-3.5H3z"], ["wave", "M13 7.2a4 4 0 0 1 0 5.6M15.2 5a7 7 0 0 1 0 10"], ["mute", "M13.2 7.6l4 4.8m0-4.8l-4 4.8"]]) {
      const path = document.createElementNS(NS, "path"); path.setAttribute("class", cls); path.setAttribute("d", d); icon.append(path);
    }
    const text = h("span");
    button.append(icon, text);
    const paint = () => {
      const on = auto.checked && !auto.disabled;
      button.setAttribute("aria-pressed", String(on));
      button.disabled = auto.disabled;
      const label = auto.disabled ? "Voice unavailable" : on ? "Voice on" : "Voice off";
      if (text.textContent !== label) text.textContent = label;
      if (dialog.dataset.upVoice !== (on ? "on" : "off")) dialog.dataset.upVoice = on ? "on" : "off";
    };
    button.onclick = () => {
      const on = !auto.checked;
      auto.checked = on;
      auto.dispatchEvent(new Event("change", {bubbles: true}));     // the app stops the voice itself when this goes off
      if (on && dialog.dataset.voicePhase !== "speaking" && read && !read.disabled) read.click();
      paint();
    };
    auto.addEventListener("change", paint);
    new MutationObserver(paint).observe(dialog, {attributes: true, attributeFilter: ["data-voice-phase"]});
    const close = [...heading.querySelectorAll("button")].pop();
    close ? close.before(button) : heading.append(button);
    paint();
  }

  /* ---------- 9 · Light follows the pointer across the glass ---------- */
  let pointer = null;
  addEventListener("pointermove", e => {
    if (pointer) {pointer = e; return;}
    pointer = e;
    requestAnimationFrame(() => {
      // The lights behind the glass lean gently toward the pointer.
      document.documentElement.style.setProperty("--up-mx", (pointer.clientX / innerWidth * 2 - 1).toFixed(3));
      document.documentElement.style.setProperty("--up-my", (pointer.clientY / innerHeight * 2 - 1).toFixed(3));
      for (const host of document.querySelectorAll(".up-host")) {
        const r = host.getBoundingClientRect(), edge = host.querySelector(":scope > .up-edge");
        if (!edge) continue;
        const inside = pointer.clientX >= r.left && pointer.clientX <= r.right && pointer.clientY >= r.top && pointer.clientY <= r.bottom;
        edge.style.setProperty("--up-lit", inside ? 1 : 0);
        if (inside) {edge.style.setProperty("--up-px", (pointer.clientX - r.left) + "px"); edge.style.setProperty("--up-py", (pointer.clientY - r.top) + "px");}
      }
      pointer = null;
    });
  }, {passive: true});

  /* ---------- 9 · Titles scan in. Presentation only: the text itself is never changed. ---------- */
  const seen = new WeakSet();
  function titles() {
    for (const node of document.querySelectorAll("#main-content h1, #main-content h2, dialog[open] h2")) {
      if (seen.has(node)) continue;
      seen.add(node);
      node.classList.add("up-title-in");
      node.addEventListener("animationend", () => node.classList.remove("up-title-in"), {once: true});
    }
  }

  let cpuLoading = false;
  function cpu() {
    // The 3D processor is the one object on New check and in the Workbench's step board.
    const figures = [...document.querySelectorAll("#intake-processor figure.processor, .board-die figure.processor")]
      .filter(f => !f.querySelector(".up-cpu"));
    if (!figures.length || cpuLoading) return;
    cpuLoading = true;
    import("/__up/cpu3d.js").then(m => {figures.forEach(f => m.mountCpu(f)); cpuLoading = false;});
  }

  /* ---------- New check's lower panels: each gets its own visual ---------- */
  const STEP = {setup: 1, active: 2, baseline: 2, baseline_running: 2, analyzing: 3, provider_selection: 3, proposing: 4, changes: 5,
    tests: 6, inspecting_candidate: 6, testing: 6, packaging: 7, complete: 7};
  function lowerPanels() {
    const route = document.querySelector("body[data-page=setup] .route-controls");
    if (route && !route.querySelector(".up-route")) {
      const box = h("div", "up-route"); box.setAttribute("aria-hidden", "true");
      const end = cls => {
        const e = h("div", "end " + cls), chip = h("span", "chip"), text = h("div");
        const small = h("small", null, cls === "target" ? "Target" : "Original"), b = h("b");
        text.append(small, b);
        cls === "target" ? e.append(text, chip) : e.append(chip, text);
        return {e, b};
      };
      const a = end("original"), z = end("target");
      box.append(a.e, h("span", "line"), z.e);
      route.querySelector("h2").after(box);
      const label = id => {
        const os = route.querySelector("#" + id + "-os"), cpu = route.querySelector("#" + id + "-cpu");
        const pick = sel => sel && sel.value ? sel.options[sel.selectedIndex].textContent.trim() : "";
        return [pick(os), pick(cpu)].filter(Boolean).join(" ");
      };
      const paint = () => {
        const o = label("original"), t = label("target");
        a.b.textContent = o || "Not set"; z.b.textContent = t || "Choose a target";
        a.e.classList.toggle("set", Boolean(o)); z.e.classList.toggle("set", Boolean(t));
        box.classList.toggle("ready", Boolean(t));
      };
      route.addEventListener("change", paint);
      new MutationObserver(paint).observe(route.querySelector(".platform-pair"), {childList: true, subtree: true, attributes: true, attributeFilter: ["disabled"]});
      paint();
      setInterval(paint, 1500);   // selections can also be set by the app when a draft is opened
    }
    for (const stage of document.querySelectorAll(".project-record .record-stage:not([data-up])")) {
      stage.dataset.up = "1";
      const step = STEP[stage.dataset.stage];
      if (!step) continue;
      const pips = h("span", "up-steps"); pips.setAttribute("role", "img"); pips.setAttribute("aria-label", "Step " + step + " of 7");
      for (let i = 1; i <= 7; i++) pips.append(h("i", i < step ? "done" : i === step ? "now" : ""));
      stage.prepend(pips);
    }
  }

  /* One board behind the whole page; the panels are glass over it. */
  function pageBoard() {
    if (document.querySelector("body > .up-pageboard")) return;
    if (!floorMod) {
      if (!floorLoading) {floorLoading = true; import("/__up/cpu3d.js").then(m => {floorMod = m; scan();});}
      return;
    }
    space.mountSpace(floorMod.ensurePageBoard());       // the same deep star field as the chat, behind every page
  }
  /* A panel that scrolls keeps its board and edge light in place while its content moves. */
  addEventListener("scroll", e => {
    const host = e.target;
    if (host instanceof Element && host.matches(".up-floor-host, .up-host")) host.style.setProperty("--sy", host.scrollTop + "px");
  }, {capture: true, passive: true});

  /* The side panel: a fine scale down its inner edge and its own "Local workspace" name set
     vertically, like an instrument. No circuit lines. */
  function rail() {
    const panel = document.querySelector("#app-shell .app-rail");
    if (!panel || panel.querySelector(":scope > .up-rail-hud")) return;
    const hud = h("div", "up-rail-hud"); hud.setAttribute("aria-hidden", "true");
    const name = panel.querySelector(".rail-bottom")?.getAttribute("title") || "Local workspace";
    hud.append(h("span", "up-rail-ticks"), h("span", "up-rail-name", name));
    panel.append(hud);
  }

  /* The chat's own button, at the foot of the side panel in place of the terminal mark.
     It opens the app's chat, which exists wherever a project is open (the Workbench). On pages
     with no project there is no chat in the app to open, so the button rests and says so. */
  function coreButton() {
    const panel = document.querySelector("#app-shell .app-rail");
    if (!panel) return;
    let button = panel.querySelector(":scope > .up-core-button");
    if (!button) {
      button = h("button", "up-core-button"); button.type = "button";
      const NS = "http://www.w3.org/2000/svg", icon = document.createElementNS(NS, "svg");
      icon.setAttribute("viewBox", "0 0 24 24"); icon.setAttribute("aria-hidden", "true");
      const add = (tag, attrs) => {const n = document.createElementNS(NS, tag); for (const k in attrs) n.setAttribute(k, attrs[k]); icon.append(n);};
      add("circle", {class: "shell", cx: 12, cy: 12, r: 8.4});
      add("path", {class: "arc", d: "M12 1.6a10.4 10.4 0 0 1 9 5.2M12 22.4a10.4 10.4 0 0 1-9-5.2"});
      add("ellipse", {class: "orbit", cx: 12, cy: 12, rx: 8.4, ry: 3.2});
      add("circle", {class: "heart", cx: 12, cy: 12, r: 2.6});
      button.append(icon);
      space.mountOrb(button);                             // the chat's particle sphere, small and live, in place of the drawn icon
      /* The app has two chat entries: one about a specific change (only valid when a change is on
         screen) and one about the stage (always valid). Use one the app is showing; otherwise the
         stage one, which lives on the Terminal tab. Never press a hidden "explain change". */
      const stageWide = t => !/change/i.test(t.textContent);      // anything except the change-specific entry
      const open = () => {
        const all = [...document.querySelectorAll(".explanation-trigger")];
        const shown = all.find(t => !t.hidden && t.getClientRects().length), t = shown || all.find(stageWide);
        if (!t) return false;
        const was = t.hidden; t.hidden = false; t.click(); t.hidden = was;
        return true;
      };
      button.onclick = () => {
        if (open()) return;
        const terminal = document.querySelector('.journey-details-nav button[id$="-workbench-tab-Output"]');
        if (!terminal) return;
        terminal.click();
        let tries = 0;
        const retry = () => {if (!open() && ++tries < 12) setTimeout(retry, 120);};
        setTimeout(retry, 120);
      };
      panel.append(button);
    }
    const ready = !!document.querySelector('.journey-details-nav button[id$="-workbench-tab-Output"]');
    const label = ready ? "Open Portsmith chat" : "Portsmith chat opens once a project is open in the Workbench";
    if (button.getAttribute("aria-label") !== label) {button.setAttribute("aria-label", label); button.title = label;}
    if (button.getAttribute("aria-disabled") !== String(!ready)) button.setAttribute("aria-disabled", String(!ready));
  }

  /* ---------- One scene per panel: a still floor from each panel's focal object ---------- */
  const SCENES = [
    ["#projects-header", ".console-core"],
    ["body[data-page=projects] .library-empty", "svg"],
    ["#connections-header", ".console-core"],
    ["body[data-page=settings] .account-detail :is(.connection-row:not([hidden]), #repository-settings:not([hidden]), .inspector-access:not([hidden]))", ".connection-title .provider-mark"],
    ["body[data-page=settings] .connection-directory", "a[aria-current] .provider-mark"],
    ["#workbench-header", ".console-core"],
    ["body[data-page=workspace] .lane-identity", ".lane-provider-mark"],
  ];
  let floorMod = floorStatic, floorLoading = false;
  function scenes() {
    const todo = SCENES.map(([sel, focal, cx, cy]) => [document.querySelector(sel), focal, cx, cy]).filter(([panel]) => panel);
    if (!todo.length) return;
    if (!floorMod) {
      if (!floorLoading) {floorLoading = true; import("/__up/cpu3d.js").then(m => {floorMod = m; scan();});}
      return;
    }
    for (const [panel, focal, cx, cy] of todo) {
      const floor = floorMod.ensureFloor(panel, {inner: 30, perSide: 5, pitch: 11});
      floor.classList.add("still");
      let x = cx || "50%", y = cy || "50%";
      const at = focal && [...panel.querySelectorAll(focal)].find(e => e.getClientRects().length);
      if (at) {
        const pr = panel.getBoundingClientRect(), fr = at.getBoundingClientRect();
        x = Math.round(fr.left + fr.width / 2 - pr.left) + "px"; y = Math.round(fr.top + fr.height / 2 - pr.top) + "px";
      }
      if (floor.style.getPropertyValue("--cx") !== x) floor.style.setProperty("--cx", x);
      if (floor.style.getPropertyValue("--cy") !== y) floor.style.setProperty("--cy", y);
    }
  }
  addEventListener("resize", scenes);
  addEventListener("click", () => setTimeout(scenes, 60));

  /* ---------- New check titles: one system for the top panel and the two panels below ----------
     The app's own headings stay in the page (for screen readers and for the app's code);
     each gets a sibling that shows the chosen name in the chosen style. A heading whose text
     is not one of the three known titles is shown as the app wrote it, only restyled. */
  const SOURCE = ["Upload your project", "Platform route", "Resume check", "Latest recorded run"];
  const NAME_SETS = [
    ["commands", ["Load project", "Set route", "Resume", "Last run"]],
    ["app", ["New check", "Route", "Drafts", "Last run"]],
    ["plain", ["Start a check", "Platforms", "Continue", "Latest result"]],
    ["nouns", ["Source", "Target", "In progress", "Result"]],
    ["original", SOURCE],
  ];
  const TITLE_STYLES = [["wide", "Wide"], ["matrix", "Dot matrix"], ["console", "Console"]];
  const TITLE_AT = [
    ["body[data-page=setup] .upload-invitation #intake-title", "hero"],
    ["body[data-page=setup] .route-controls > h2", "panel"],
    ["body[data-page=setup] #recent-work > h2", "panel"],
    ["body[data-page=setup] #recent-work .up-first-label", "panel"],
    ["body[data-page=setup] #latest-result > h2", "side"],
  ];
  /* The titles and their lettering are fixed: the command names, in dot matrix. They were chosen
     with a preview control that no longer exists. */
  function titlePrefs() {
    return {names: "commands", custom: ["", "", "", ""], style: "matrix"};
  }
  function titleNames(p) {
    if (p.names === "custom") return SOURCE.map((_, i) => p.custom[i].trim() || NAME_SETS[0][1][i]);
    return NAME_SETS.find(([id]) => id === p.names)[1];
  }
  function wrapWords(text, max) {
    const lines = [];
    for (const word of text.split(" ")) {
      const last = lines[lines.length - 1];
      if (last != null && (last + " " + word).length <= max) lines[lines.length - 1] = last + " " + word; else lines.push(word);
    }
    return lines;
  }
  let matrixMod = matrixStatic, matrixLoading = false;
  function retitle() {
    if (document.body.dataset.page !== "setup") return;
    const prefs = titlePrefs(), names = titleNames(prefs);
    if (prefs.style === "matrix" && !matrixMod) {
      if (!matrixLoading) {matrixLoading = true; import("/__up/matrix.js").then(m => {matrixMod = m; retitle();});}
      return;
    }
    for (const [sel, rank] of TITLE_AT) {
      const src = document.querySelector(sel);
      if (!src) continue;
      const own = src.textContent.replace(/\s+/g, " ").trim(), i = SOURCE.indexOf(own), text = i < 0 ? own : names[i];
      const key = prefs.style + "|" + text;
      let box = src.nextElementSibling?.classList.contains("up-t") ? src.nextElementSibling : null;
      if (box && box.dataset.key === key) continue;
      box?.remove();
      if (!text) {src.classList.remove("up-t-src"); continue;}
      box = h("div", "up-t"); box.dataset.rank = rank; box.dataset.key = key; box.setAttribute("aria-hidden", "true");
      let style = prefs.style;
      if (style === "matrix") {
        const upper = text.toUpperCase(), lines = rank === "hero" ? wrapWords(upper, 12) : [upper];
        if (matrixMod.supported(lines)) {
          const svg = matrixMod.buildMatrix(lines);
          svg.style.setProperty("--cols", svg.getAttribute("viewBox").split(" ")[2]);
          box.append(svg);
        } else style = "wide";                 // a character the matrix cannot draw
      }
      if (style !== "matrix") box.append(h("span", "up-t-name", text));
      box.dataset.style = style;
      if (rank === "panel") box.append(h("span", "up-t-rule"));
      src.classList.add("up-t-src");
      src.after(box);
      if (rank === "hero") {
        const prompt = text.toLowerCase() === "new check" ? "> portsmith" : "> portsmith / new check";
        const invite = src.closest(".upload-invitation");
        if (invite && invite.dataset.upPrompt !== prompt) invite.dataset.upPrompt = prompt;
      }
    }
  }


  /* Tabs inside a page fade in with CSS alone (see "Tabs inside a page" in upgrades.css), so a
     click is never held or lost while something is fading. */

  /* Moving to another page: the panels fade out, the browser goes to the page, and that page's
     panels fade in (CSS). Nothing here ever holds input: a second link clicked while the first
     fade is running simply becomes the destination. Links the app handles itself are left alone. */
  let leavingTo = null;
  document.addEventListener("click", e => {
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const link = e.target instanceof Element && e.target.closest("a[href]");
    if (!link || (link.target && link.target !== "_self") || link.hasAttribute("download")) return;
    let url; try {url = new URL(link.href, location.href);} catch {return;}
    if (url.origin !== location.origin || url.pathname.startsWith("/__up/")) return;
    if (url.pathname === location.pathname && url.search === location.search) return;      // same page, only its # part
    if (window.__upCarry) return;                 // this browser carries one page into the next by itself (flag.js, upgrades.css)
    e.preventDefault();
    const first = !leavingTo; leavingTo = url.href;
    document.documentElement.classList.add("up-leaving");
    if (!first) return;
    setTimeout(() => {location.href = leavingTo;}, 90);
    setTimeout(() => {leavingTo = null; document.documentElement.classList.remove("up-leaving");}, 3000);   // if the page never left
  });

  /* No page scroll: measure the height left for each screen's one scrolling region. */
  function fit() {
    const region = document.querySelector("body[data-page=setup] .intake-grid, body[data-page=projects] #library-content, body[data-page=settings] .connections-layout");
    if (!region) return;
    let avail = Math.floor(innerHeight - region.getBoundingClientRect().top - 16);
    const latest = document.querySelector("body[data-page=setup] #latest-result:not([hidden])");
    if (latest) avail -= Math.ceil(latest.getBoundingClientRect().height) + (parseFloat(getComputedStyle(region).rowGap) || 18);   // Latest recorded run stays in view
    document.body.style.setProperty("--up-avail", Math.max(140, avail) + "px");
    document.body.classList.toggle("up-tight", avail < 425);   // not enough height for the route strip
  }
  addEventListener("resize", fit);

  const SCAN_STEPS = [["dress", () => dress()], ["plates", () => plates()], ["titles", () => titles()], ["cpu", () => cpu()], ["lowerPanels", () => lowerPanels()], ["scenes", () => scenes()], ["rail", () => rail()], ["coreButton", () => coreButton()], ["pageBoard", () => pageBoard()], ["retitle", () => retitle()], ["emptyGuide", () => emptyGuide()], ["firstRun", () => firstRun()], ["shortTimes", () => shortTimes()], ["exampleLink", () => exampleLink()], ["uploadLabel", () => uploadLabel()], ["fitResume", () => fitResume()], ["termBar", () => termBar()], ["runControls", () => runControls()], ["toolRow", () => toolRow()], ["checkSlots", () => checkSlots()], ["noticeClose", () => noticeClose()], ["lostContact", () => lostContact()], ["replayLabel", () => replayLabel()], ["tabInk", () => tabInk()], ["overviewBoth", () => overviewBoth()]];
  function scan() {
    {const t = performance.now(); fit(); const c = window.__upScanCost || (window.__upScanCost = {scans: 0}); c.fit = (c.fit || 0) + performance.now() - t;}
    document.querySelectorAll(".lane-identity .header-choices[popover]").forEach(keepRow);
    /* Each step is timed so the slow ones can be found: window.__upScanCost holds the total
       milliseconds per step and how many scans have run. */
    const cost = window.__upScanCost || (window.__upScanCost = {scans: 0});
    cost.scans++;
    for (const [name, step] of SCAN_STEPS) {const t = performance.now(); step(); cost[name] = (cost[name] || 0) + performance.now() - t;} howTo(); fullNames();
    const dialog = document.querySelector("dialog.explanation-chat");
    if (dialog) {field(dialog); topic(dialog);}
  }
  /* The app collapses the action row into an "Actions" menu below 1050px by marking it as a popover.
     Keep it as the normal row instead, so the wide layout holds in a narrow window. */
  const keepRow = node => {if (node.matches?.(".lane-identity .header-choices[popover]")) node.removeAttribute("popover");};
  new MutationObserver(list => list.forEach(m => keepRow(m.target))).observe(document.documentElement, {attributes: true, subtree: true, attributeFilter: ["popover"]});

  let queued = false;
  /* Changes are picked up on the next frame, or after a short wait if no frame comes (a tab that
     is not in front draws no frames), so the page is fully dressed even when opened in the background. */
  const flush = () => {if (!queued) return; queued = false; scan();};
  const later = () => {if (!queued) {queued = true; requestAnimationFrame(flush); setTimeout(flush, 250);}};
  new MutationObserver(later).observe(document.documentElement, {childList: true, subtree: true});
  /* The app shows and hides some things by switching "hidden" on and off (Pause and Cancel while a
     step runs, for one). That adds or removes nothing, so it is watched for separately. */
  /* Writing "hidden" again with the value it already has changes nothing on screen, but it still
     arrives here as a change (the app used to do it on every refresh). Only a real flip counts. */
  new MutationObserver(list => {if (list.some(m => (m.oldValue !== null) !== m.target.hasAttribute("hidden"))) later();})
    .observe(document.documentElement, {attributes: true, subtree: true, attributeFilter: ["hidden"], attributeOldValue: true});
  if (document.readyState !== "loading") scan(); else addEventListener("DOMContentLoaded", scan);

  /* ---------- Preview only: pages pick up a changed look by themselves ----------
     While the look is being worked on, an open page keeps the copy it loaded until someone
     reloads it, so changes seemed not to arrive. Every few seconds the page now compares the
     look's files with the ones it loaded. If they have changed it reloads itself, but only when
     that cannot interrupt anything: no pop-up open and nothing pressed or typed in the last eight
     seconds. Otherwise it shows a small "Reload" chip instead. Reads three local files; nothing
     else. It runs only when the page is shown through the preview relay, which marks the page;
     in the app on its own this does nothing. */
  if (document.querySelector('meta[name="portsmith-preview"]')) {
    let loaded = null, lastTouch = Date.now(), chip = null;
    for (const kind of ["pointerdown", "keydown", "wheel", "input"]) addEventListener(kind, () => {lastTouch = Date.now();}, {passive: true, capture: true});
    const stamp = async () => {
      /* One tiny request (sizes and change times) instead of downloading the files themselves.
         An older relay without this address falls through to the download below. */
      const quick = await fetch("/__up/stamp", {cache: "no-store"}).catch(() => null);
      if (quick && quick.ok) return await quick.text();
      const texts = await Promise.all(["/__up/upgrades.js", "/__up/upgrades.css", "/__up/chat3d.js"].map(url => fetch(url, {cache: "no-store"}).then(r => r.ok ? r.text() : "")));
      let sum = 0;
      for (const text of texts) {sum = (sum * 31 + text.length) >>> 0; for (let i = 0; i < text.length; i += 97) sum = (sum * 31 + text.charCodeAt(i)) >>> 0;}
      return sum;
    };
    const look = async () => {
      if (document.hidden) return;
      let now;
      try {now = await stamp();} catch {return;}
      if (loaded === null) {loaded = now; return;}
      if (now === loaded) return;
      const busy = document.querySelector("dialog[open]") || Date.now() - lastTouch < 8000;
      /* Never reload into a dead page: if the app itself is not answering, a reload would swap a
         working page (with its "cannot reach" warning) for a bare error. Look again later. */
      let alive = false;
      try {alive = (await fetch("/manifest.json", {cache: "no-store"})).ok;} catch {}
      if (!alive) return;
      if (!busy) {location.reload(); return;}
      if (!chip) {
        chip = h("button", "up-reload-chip", "Updated look ready \u00b7 Reload"); chip.type = "button";
        chip.addEventListener("click", () => location.reload());
        document.body.append(chip);
      }
    };
    setInterval(look, 4000); look();
  }
}

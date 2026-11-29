/* Adds page chrome and New Check intake details. */

export function setupIntake({ h, scan }) {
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
  return { dress, firstRun, fitResume, fullNames };
}

export function setupIntakeLabels({ h, scan }) {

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
  return { emptyGuide, exampleLink, shortTimes, uploadLabel };
}

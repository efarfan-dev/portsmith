/* page chrome and New Check intake details. */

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
      const corners = h("span", "up-corners"); corners.setAttribute("aria-hidden", "true");      // two lit corners, the chat panels' mark
      panel.append(edge, corners);
    }
  }

  /*
   * long names: anything a person names (project, file, model, account) can be way longer than its space.
   * styles cut it to one line with "…"; this adds the full text as a hover label, only where it was
   * actually cut, and removes it if it fits later.
   */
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

  /*
   * a first-time visitor has nothing to resume, so the app shows no panel there and half of New check is
   * empty. then fill it with somewhere to begin: the app's own example projects, one click away, and the
   * three steps of a check. examples are read from the app's own "Try an example" picker (opened unseen
   * for a moment), so they match what the app offers; picking one presses the app's own button. nothing
   * stored or sent.
   */
  let freshState = "unknown", freshExamples = null;      // unknown | asking | empty | has
  function pickExample(index) {
    const opener = document.querySelector("#example-source");
    if (!opener || opener.disabled) return null;
    document.documentElement.classList.add("up-picking");                     // keeps the app's picker out of sight while it's used
    opener.click();
    const picker = document.querySelector("dialog.example-picker[open]"), choices = picker ? [...picker.querySelectorAll(".example-choice")] : [];
    let found = null;
    if (index == null && !choices.length) found = null;                       // the app hasn't finished starting: nothing to read yet
    else if (index == null) {
      found = choices.map(c => ({name: c.querySelector("strong")?.textContent.trim() || "", about: c.querySelector("small")?.textContent.trim() || "", mark: c.querySelector(".example-mark svg")?.cloneNode(true) || null}));
      picker?.close();
    } else if (choices[index]) {choices[index].click(); found = true;}
    else picker?.close();
    setTimeout(() => document.documentElement.classList.remove("up-picking"), 400);
    return found;
  }
  /*
   * New check's lower-right panel is "Start here" for everyone: ready-made projects, then the three steps
   * (first visit) or the latest unfinished check (anyone with drafts). the full draft list is one press
   * away through "All drafts".
   */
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
    if (freshState === "has" && !rows) return;                                // the app hasn't listed the drafts yet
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
      box.append(h("h3", "up-first-label", "Resume"));            // drawn in the same dot-matrix style as the other titles (TITLE_AT)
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

  /*
   * the Resume panel never scrolls, so its title and frame never move. it shows as many drafts as fit and
   * leaves the rest to "All drafts" at its foot.
   */
  function fitResume() {
    const panel = document.querySelector("body[data-page=setup] #recent-work");
    if (!panel) return;
    const rows = [...panel.querySelectorAll(":scope > .project-record")];
    /*
     * beside Set route the pair of panels may grow up to 15% taller than Set route needs, no more: extra
     * drafts mustn't stretch the page. measured with every draft away and the "Resume" title showing,
     * whatever the last answer was. (measuring with the title as last left made it flip: title hidden ->
     * row fits -> title back -> row doesn't fit -> the panel below jumped 40px each run.)
     */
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

  /*
   * Resume shows more than the app's four latest drafts: the next ones go below, built by the app's own row
   * maker so they look and link alike. fitResume keeps as many as fit. reads drafts; changes nothing.
   */
  return { dress, firstRun, fitResume, fullNames };
}

export function setupIntakeLabels({ h, scan }) {

  /*
   * the upload control: its main word is "Upload" (the app says "Choose file"), with a second line saying
   * what it takes. the app's own progress wording is left alone.
   */
  const UPLOAD_WORDS = {"Choose file": "Upload", "Change file": "Upload another"};
  function uploadLabel() {
   if (document.body.dataset.page !== "setup") return;
   const control = document.querySelector(".source-actions > .file-picker"), caption = control?.querySelector("#choose-caption");
   if (!control || !caption) return;
   const mine = UPLOAD_WORDS[caption.textContent.trim()];
   if (mine) caption.textContent = mine;
   if (!control.querySelector(":scope > .up-upload-hint")) {const hint = h("span", "up-upload-hint", "C, C++ or ZIP · or drop it here"); hint.setAttribute("aria-hidden", "true"); control.append(hint);}
  }

  /*
   * New check has one big button, "Upload". examples live in the lower-right panel: "Start here" offers
   * them to first-timers; everyone else gets a quiet "Try an example" at the foot of Resume, opening the
   * app's own picker.
   */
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

  /*
   * dates in Resume like a mail list: time for today, day for earlier, year only if not this one. full date
   * on hover.
   */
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
  /*
   * an empty Projects list that points somewhere useful: if another list has things (drafts in progress),
   * offer a button straight to it. presses the app's own tab.
   */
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
   (empty.querySelector(":scope > div:not(.up-floor)") || empty).append(jump);     // under the text, so the panel's own three columns stay as they are
  }
  return { emptyGuide, exampleLink, shortTimes, uploadLabel };
}

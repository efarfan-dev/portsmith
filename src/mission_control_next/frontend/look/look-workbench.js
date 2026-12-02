/* Fits Workbench and decorates its comparison, controls, and terminal. */

export function setupWorkbenchLook({ h, tabInk }) {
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
     processor now sits. The owner's call: they stand just to the right of Work time instead, in
     room that is always kept for them, so nothing moves when a run starts or stops. They belong
     to Work time and not to the action row, because the app takes that row away while a step
     runs. (They used to be put in it, so they were missing exactly then.) In a narrow panel they
     stand where that row was; the styles choose (look-workbench-and-dialogs.css). These are
     stand-ins: pressing one presses the app's own button, and they copy its wording and whether
     it can be pressed. If the stand-ins are ever missing, the app's own buttons show as before. */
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
      const source = shell.querySelector(".journey-controls"), clock = shell.querySelector(":scope > .lane-identity > .lane-clock");
      if (!source || !clock) continue;
      for (const b of shell.querySelectorAll(".lane-identity .choice-strip button:not(.up-stage-details)")) if (b.textContent.trim() === "Stage details") b.classList.add("up-stage-details");
      const live = source.hidden ? [] : [...source.querySelectorAll("button")];
      let mine = shell.querySelector(":scope > .lane-identity > .up-run-controls");
      if (!live.length) {mine?.remove(); shell.classList.remove("up-running"); continue;}
      const key = live.map(b => b.textContent.trim() + (b.disabled ? "!" : "")).join("|");
      if (!mine || mine.dataset.key !== key) {
        const at = mine ? [...mine.children].indexOf(document.activeElement) : -1;
        mine?.remove();
        mine = h("div", "up-run-controls"); mine.dataset.key = key;
        live.forEach((original, i) => {
          const stand = h("button", "secondary", original.textContent.trim()); stand.type = "button"; stand.disabled = original.disabled;
          stand.addEventListener("click", () => shell.querySelectorAll(".journey-controls button")[i]?.click());
          mine.append(stand);
        });
        clock.after(mine);
        if (at >= 0) mine.children[at]?.focus({preventScroll: true});      // someone using the keyboard stays where they were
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
    const box = document.querySelector("body[data-page] #notice");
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
    /* The panels are measured with every heading at its full size, so they never depend on its fit. */
    const titles = panels.flatMap(panel => [...panel.querySelectorAll(".board-input > div > :is(h2, strong)")]);
    for (const title of titles) {title.style.removeProperty("font-size"); title.style.removeProperty("line-height");}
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
    /* A heading that is cut off on its one line gets smaller until it fits, down to 70%. Its line stays
       as tall as it was, so nothing around it moves. "6/6 target checks passed on Linux ARM64" ended in
       "Lin..." in every window from 1100 to 1600 wide. */
    for (const title of titles) {
      const style = getComputedStyle(title);
      if (style.whiteSpace !== "nowrap" || !title.clientWidth || title.scrollWidth <= title.clientWidth) continue;
      const fits = parseFloat(style.fontSize) * Math.max(.7, title.clientWidth / title.scrollWidth);
      title.style.setProperty("line-height", style.lineHeight, "important");
      title.style.setProperty("font-size", Math.floor(fits * 10) / 10 + "px", "important");
    }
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
  return { checkSlots, lostContact, noticeClose, overviewBoth, replayLabel, runControls, termBar, toolRow };
}

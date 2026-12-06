/* Sends reviewed Workbench decisions and shows the request controls. */
import * as api from "../shared/api-client.js";
import { button, dialog, el, link, notice } from "../shared/ui.js";

export function createJourneyActions(journeyContext) {
  function humanExplanation(text) {
    const findings = new Map(
      (journeyContext.value.analysis?.findings || []).map((f) => [
        f.id,
        f.path ? f.path + (f.line ? ":" + f.line : "") : "the recorded finding",
      ]),
    );
    return String(text).replace(
      /\b(?:task|local|runtime|platform)-[a-f0-9]{12}\b/g,
      (id) =>
        id.startsWith("task-")
          ? "for this project"
          : findings.get(id) || "recorded execution evidence",
    );
  }
  async function decide(kind, feedback = "", options, reviewedHash = journeyContext.value.decision_hash) {
    if (journeyContext.busy) return false;
    journeyContext.busy = true;
    journeyContext.decision.setAttribute("aria-busy", "true");
    const buttonStates = [...journeyContext.host.parentElement.querySelectorAll(".decision-scroll button,.header-choices button")].map((b) => [
      b,
      b.disabled,
    ]);
    for (const [b] of buttonStates) b.disabled = true;
    try {
      await api.action("journey-decide", {
        identifier:journeyContext.id, decision_hash:reviewedHash, decision:kind, feedback,
        actor:"Local user · interactive browser", ...(options ? {options} : {}),
      });
      journeyContext.surfaceChosen = false;
      if (["baseline_capture","test","baseline_without_sanitizer","baseline_without_missing_tests","baseline_with_valgrind"].includes(kind)) {
        journeyContext.userChoseView=false;
        journeyContext.showSurface("evidence");
        await journeyContext.showView("Output").catch(error => notice("Decision saved. " + error.message, true));
      }
      journeyContext.lastDecision = "";
      await journeyContext.refresh();
      // A decision here can start work in the run shown beside this one; tell it to look now.
      dispatchEvent(new Event("portsmith:run-changed"));
      const heading = journeyContext.decision.querySelector("h2");
      if (heading?.getClientRects().length && !document.querySelector("dialog[open]")) {
        heading.tabIndex = -1;
        heading.focus({ preventScroll: true });
        heading.scrollIntoView({ block: "nearest" });
      }
      return true;
    } finally {
      journeyContext.busy = false;
      journeyContext.decision.removeAttribute("aria-busy");
      for (const [b, disabled] of buttonStates)
        if (b.isConnected) b.disabled = disabled;
    }
  }
  function action(label, kind, primary = false, feedback) {
    const reviewed = journeyContext.value.decision_hash;
    const b = button(
      label,
      () => decide(kind, feedback?.value || "", undefined, reviewed),
      primary ? "primary" : "secondary",
    );
    b.dataset.decision = kind;
    if (["revise","retry_proposal","authorize_provider"].includes(kind)) attemptsLeft(b);
    return b;
  }
  // After a repair has been accepted, this is the way back: the run points at the original
  // source again. Nothing is deleted (the accepted change stays in the history), but it cannot
  // be picked up again without a new repair request, so it asks once first.
  function undoChanges(opener, reviewed) {
    const model = journeyContext.providerName(journeyContext.value.selected_provider || journeyContext.value.root.document.provider);
    const modal = dialog("Undo the repair?", {returnFocus:opener});
    modal.dialog.classList.add("confirm-step");
    modal.body.append(
      el("p", "The run goes back to the source you uploaded. The repair you accepted is set aside; it stays in the run history."),
      el("p", "To use that repair again you would have to ask " + model + " for a new one, which uses one repair attempt.", "confirm-consequence"));
    const footer = el("footer", null, "baseline-footer");
    const keep = button("Keep the repair", () => modal.dismiss(), "quiet");
    const go = button("Undo repair", async () => {
      if (await decide("undo_changes", "", undefined, reviewed)) modal.dialog.close();
    }, "primary");
    footer.append(keep, go);
    modal.dialog.append(footer);
    keep.focus();
  }
  // Asking for another proposal sends the source to the model and uses one repair attempt, so
  // it opens one small pop-up first. The box in it is where someone says what the next attempt
  // must fix; left empty, the model is asked to try again from the recorded failure alone. The
  // pop-up keeps this off the run panel, which never changes size.
  function requestProposal(opener, reviewed) {
    const model = journeyContext.providerName(journeyContext.value.selected_provider || journeyContext.value.root.document.provider);
    const left = journeyContext.value.attempts_remaining;
    const modal = dialog("Request a new proposal", {returnFocus:opener});
    modal.dialog.classList.add("confirm-step","proposal-request");
    const field = el("label",null,"proposal-request-field");
    const correction = el("textarea");
    correction.name = "correction-feedback";
    correction.placeholder = "For example: keep the public header unchanged, or fix the sensor rounding only.";
    correction.className = "decision-feedback";
    correction.maxLength = 8192;
    correction.rows = 4;
    field.append(el("span","Instructions for the next attempt"),el("small","Optional"),correction);
    modal.body.append(
      el("p", model + " reads the recorded failure and proposes a new repair. Add instructions if you want it to fix something in particular, or leave the box empty."),
      field,
      el("p", "This sends the source and project memory to " + model + " and uses one repair attempt" +
        (typeof left === "number" ? " (" + left + " left)." : "."), "confirm-consequence"));
    const footer = el("footer", null, "baseline-footer");
    const keep = button("Cancel", () => modal.dismiss(), "quiet");
    const go = button("Send to " + model, async () => {
      if (await decide("retry_proposal",
        correction.value.trim() || "Return a valid source repair for the recorded failure using the required response format.", undefined, reviewed))
        modal.dialog.close();
    }, "primary");
    footer.append(keep, go);
    modal.dialog.append(footer);
    correction.focus();
  }
  // A target run whose every difference is one harmless kind (line endings, the .exe on a test
  // program, numbers it printed) can be accepted by a person. It asks once first, in one small
  // pop-up: the choice is written into the result with who made it. Numbers need a reason, because
  // a wrong answer can be a number too; for the other two the reason is optional.
  function acceptDifference(opener, reviewed) {
    const offered = journeyContext.value.acceptable_difference;
    if (!offered) return;
    const numbers = offered.kind === "numbers";
    const modal = dialog("Accept this difference?", {returnFocus:opener});
    modal.dialog.classList.add("confirm-step","proposal-request");
    const field = el("label",null,"proposal-request-field");
    const reason = el("textarea");
    reason.name = "accepted-difference-reason";
    reason.placeholder = numbers ? "For example: each test prints how long it took." : "For example: Windows writes text files this way.";
    reason.className = "decision-feedback";
    reason.maxLength = 8192;
    reason.rows = 3;
    field.append(el("span","Why this difference is expected"),el("small",numbers ? "Needed" : "Optional"),reason);
    modal.body.append(
      el("p", "The target differs from the original only in " + offered.what + ", in " + offered.checks.join(", ") + "."),
      field,
      el("p", "The run is still recorded as not matching. The result will say that you accepted this difference" +
        (numbers ? ", and why. A wrong answer can be a number too, so compare the lines first." : "."), "confirm-consequence"));
    const footer = el("footer", null, "baseline-footer");
    const keep = button("Cancel", () => modal.dismiss(), "quiet");
    const go = button("Accept difference", async () => {
      if (await decide("accept_difference", reason.value.trim(), {kind:offered.kind, record:offered.record}, reviewed))
        modal.dialog.close();
    }, "primary");
    go.dataset.decision = "accept_difference";
    go.disabled = numbers;
    reason.oninput = () => { go.disabled = numbers && !reason.value.trim(); };
    footer.append(keep, go);
    modal.dialog.append(footer);
    (numbers ? reason : keep).focus();
  }
  // A link that sits in the row of panel buttons looks like the buttons beside it.
  function rowLink(text, url) {
    const a = link(text, url);
    a.className = "secondary";
    return a;
  }
  // Panel buttons use two or three plain words so a full row fits beside another run; the
  // longer wording is kept as the tooltip and the screen-reader description.
  function tip(b, full) {
    b.title = full;
    b.setAttribute("aria-description", full);
    return b;
  }
  // A button that spends a repair attempt says how many are left, so the count is on screen
  // where the choice is made.
  function attemptsLeft(b) {
    const left = journeyContext.value.attempts_remaining;
    if (typeof left !== "number") return b;
    if (left === 0) {
      b.disabled = true; b.title = "All repair attempts have been used.";
      return b;
    }
    const total = (journeyContext.value.attempts?.length || 0) + left;
    b.append(" ", el("small", left + " left", "attempts-left"));
    b.title = left + " of " + total + (total === 1 ? " repair attempt" : " repair attempts") + " left";
    return b;
  }
  function scope() {
    return el(
      "p",
      "Share this source and project memory with " +
        journeyContext.providerName((journeyContext.value.selected_provider || journeyContext.value.root.document.provider)) +
        " for analysis and a proposal.",
      "journey-scope",
    );
  }
  async function updateChecks(snapshot, operation, options) {
    const updated = await api.action("journey-decide", {identifier:journeyContext.id, decision_hash:snapshot.decision_hash,
      decision:operation, actor:"Local user · interactive browser", options});
    await journeyContext.refresh();
    return updated;
  }
  function choosePlatform(review) {
    const label = el("label","Original environment"), select = el("select"), wrapper = el("div");
    select.append(new Option("Select the original platform",""));
    for (const id of Object.keys(journeyContext.profiles)) select.append(new Option(journeyContext.envName(id), id));
    label.append(select);
    const use = button("Use platform",async () => {
      await updateChecks(journeyContext.value,"baseline_platform",{original:select.value});
      review.close();
    });
    use.disabled = true;
    select.onchange = () => { use.disabled = !select.value; };
    wrapper.append(label,use);
    return wrapper;
  }
  function executionScope() {
    const scope = journeyContext.value.execution_scope;
    const rows = el("dl",null,"target-scope");
    const limits = scope.limits || {};
    const entries = [
      ["GitHub repository", scope.repository || "Not connected"],
      ["Runner", scope.runner || "Not configured"],
      ["Limits", (limits.job_minutes ?? 20)+" min/job · "+(limits.check_seconds ?? 15)+" s/check · "+(limits.retries ?? 0)+" retries"],
    ];
    for (const [label,reading] of entries) {
      const row = el("div");
      row.append(el("dt",label),el("dd",reading));
      rows.append(row);
    }
    return rows;
  }
  return {
    acceptDifference,
    action,
    attemptsLeft,
    choosePlatform,
    decide,
    executionScope,
    humanExplanation,
    requestProposal,
    rowLink,
    scope,
    tip,
    undoChanges,
    updateChecks,
  };
}

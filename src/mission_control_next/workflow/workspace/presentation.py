"""Plain summaries of saved workflow records. Reading never starts work."""

from typing import Any, Mapping, Optional

STEPS = (
    ("Upload project", "Inspect the source and build files."),
    (
        "Record original results",
        "Save test results in the original environment for comparison.",
    ),
    ("Check the target", "Check the unchanged project in the target environment."),
    ("Suggest changes", "Prepare a repair if the findings need one."),
    ("Review changes", "Accept, reject or request changes to the proposed patch."),
    (
        "Build the target version",
        "Compile the selected project version for the target.",
    ),
    ("Compare results", "Run the frozen checks and download source and a report."),
)

ACTION_LABELS: dict[Optional[str], str] = {
    "configure": "Choose environments",
    "plan": "Prepare test plan",
    "plan-analysis": "Prepare target check",
    "prepare-repair": "Prepare repair request",
    "patch-review": "Review changes",
    "clarification": "Answer questions",
    "promote-repair": "Save accepted version",
    "request-repair-revision": "Request revised proposal",
    "plan-target-build": "Prepare target build",
    "plan-verification": "Prepare comparison",
    "prepare-export": "Download source ZIP",
    "resume": "Check progress",
    "findings": "View findings",
    "execution-review": "Review what will run",
    "repair-status": "Check proposal status",
}


def display_name(name: str) -> str:
    """Present a project name without its temporary execution status suffix."""
    # Old labels remain in the saved record.
    return name.replace(" (pending execution)", "")


def inspection_summary(view: Mapping[str, Any]) -> dict[str, Any]:
    """Present project contents and inspection findings in the workspace's overview."""
    report = view["inspection"]
    files = report["files"]
    tests = report["tests"]["declarations"]
    test_files = [f for f in files if "test" in f.get("roles", [])]
    return dict(
        name=display_name(view["project"]["name"]),
        build_system=", ".join({"cmake": "CMake", "make": "Make"}.get(s, s) for s in report["build"]["systems"])
        or "No build system detected",
        source_count=sum(f["kind"] in ("source", "module", "included_implementation") for f in files),
        file_count=len(files),
        tests=(
            f"{len(tests)} test declarations found"
            if tests
            else (
                f"{len(test_files)} test files found; review how to run them"
                if test_files
                else "No supplied tests found. Codex can suggest checks after you choose environments."
            )
        ),
        missing=list(
            dict.fromkeys(r["message"] for r in report["requirements"] if r["severity"] in ("missing", "unsupported"))
        ),
        notes=list(dict.fromkeys(r["message"] for r in report["requirements"] if r["severity"] == "review")),
    )


def execution_state(saved: Optional[Mapping[str, Any]], phase: str) -> str:
    """Describe the current execution state for display in the selected phase."""
    if not saved:
        return "ready"
    if saved.get("result"):
        if phase == "baseline":
            success = saved["result"]["document"].get("frozen")
        else:
            data = saved.get(phase) or saved["result"]["document"].get("summary", {})
            success = data.get(
                {
                    "analysis": "completed",
                    "build": "succeeded",
                    "verification": "verified",
                }[phase]
            )
        return "completed" if success else "failed"
    if saved.get("claim"):
        return "waiting" if saved.get("last_error") else "running"
    return "waiting"


def confirmed(saved: Optional[Mapping[str, Any]], phase: str) -> bool:
    """Check whether a phase has a completed result backed by verified evidence."""
    # Reopen validates the receipt against the saved logs and source.
    return bool(
        saved
        and saved.get("evidence_verified") is True
        and saved.get("result")
        and execution_state(saved, phase) == "completed"
    )


def required_step(model: Mapping[str, Any], baseline: Optional[Mapping[str, Any]]) -> int:
    """Identify the first workspace step that still needs the owner's attention."""
    settings = model.get("settings", {})
    if not settings.get("original") or not settings.get("target"):
        return 0
    if not confirmed(baseline, "baseline"):
        return 1
    if not confirmed(model["analysis"], "analysis"):
        return 2
    repair = model["repair"]
    if not model["project"].get("source_promotion"):
        if repair:
            proposal = repair.get("proposal")
            response = proposal["document"]["response"] if proposal else {}
            if not proposal or response.get("decision") == "needs_information":
                return 3
            if response.get("decision") == "patch":
                return 4
        if not model["analysis"].get("analysis", {}).get("compilation", {}).get("succeeded"):
            return 3
    if not confirmed(model["build"], "build"):
        return 5
    return 6


def run_links(model: Mapping[str, Any], baseline: Optional[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Show the run links available for the project's recorded phases."""
    rows = []
    for phase, label, saved in (
        ("baseline", "Original results", baseline),
        ("analysis", "Target check", model["analysis"]),
        ("build", "Target build", model["build"]),
        ("verification", "Comparison", model["verification"]),
    ):
        if not saved:
            continue
        run = (saved.get("result") or {}).get("document", {}).get("run") or saved.get("run")
        if run and run.get("html_url"):
            rows.append(dict(phase=phase, label=label, id=run["id"], url=run["html_url"]))
    return rows


def describe(model: Mapping[str, Any]) -> dict[str, Any]:
    """Describe the workspace's overview, stages, current status, and next action."""
    view = model["project"]
    summary = inspection_summary(view)
    stages = [dict(name=name, explanation=why, status="ready") for name, why in STEPS]
    stages[0]["status"] = "completed"
    baseline = model["baseline"] or (view.get("baselines") or [None])[-1]
    for index, saved, phase in (
        (1, baseline, "baseline"),
        (2, model["analysis"], "analysis"),
        (5, model["build"], "build"),
        (6, model["verification"], "verification"),
    ):
        stages[index]["status"] = execution_state(saved, phase)
    repair = model["repair"]
    if repair:
        stages[3]["status"] = (
            "completed" if repair.get("proposal") else "failed" if repair.get("failure") else "waiting"
        )
        stages[4]["status"] = "completed" if repair.get("review") else "waiting" if repair.get("proposal") else "ready"
        response = repair.get("proposal", {}).get("document", {}).get("response", {}) if repair.get("proposal") else {}
        if response.get("decision") == "needs_information":
            stages[3]["status"], stages[4]["status"] = "waiting", "ready"
        if response.get("decision") == "no_change":
            stages[4]["status"] = "not_needed"
    elif model["analysis"] and model["analysis"].get("analysis", {}).get("compilation", {}).get("succeeded"):
        stages[3]["status"] = stages[4]["status"] = "not_needed"
    if view.get("source_promotion"):
        stages[3]["status"] = stages[4]["status"] = "completed"
    primary = model["primary"]
    kind = primary.get("kind") if primary else None
    eligible = required_step(model, baseline)
    action_steps = {
        "configure": 0,
        "plan": 1,
        "plan-analysis": 2,
        "prepare-repair": 3,
        "clarification": 3,
        "patch-review": 4,
        "promote-repair": 4,
        "request-repair-revision": 4,
        "plan-target-build": 5,
        "plan-verification": 6,
        "prepare-export": 6,
        "repair-status": 3,
    }
    current = eligible
    known_action = kind in action_steps or kind in (
        "execution-review",
        "resume",
        "findings",
    )
    if kind in action_steps:
        current = action_steps[kind]
    elif kind in ("execution-review", "resume", "findings"):
        candidates = [
            (1, baseline),
            (2, model["analysis"]),
            (5, model["build"]),
            (6, model["verification"]),
        ]
        known_action = False
        for index, saved in reversed(candidates):
            if not saved:
                continue
            expected = model["running_plan"] if kind == "resume" else primary.get("plan", {}).get("id")
            if kind == "findings" or saved["plan"]["id"] == expected:
                current, known_action = index, True
                break
        if primary.get("section") == "repair":
            current, known_action = 3, bool(repair)
    rejected = bool(repair and repair.get("review") and repair["review"]["document"]["decision"] == "reject")
    verified = bool(eligible == 6 and confirmed(model["verification"], "verification"))
    recovery_required = (
        not known_action and not rejected or current > eligible or kind == "prepare-export" and not verified
    )
    if recovery_required:
        current = min(eligible, 5)
    elif rejected:
        current = 4
    status = stages[current]["status"]
    if current == 1 and model.get("test_plan", {}).get("test_questions"):
        status = stages[current]["status"] = "waiting"
    if kind == "configure":
        status = "ready"
        message = "Your files are saved. Choose where this project runs now and where you want it to run."
    elif kind == "plan":
        message = (
            "Review the discovered build and tests. The original results will become the baseline used for comparison."
        )
        if model.get("test_plan", {}).get("test_questions"):
            message = "Answer the saved questions so Codex can suggest meaningful checks. No code has run."
    elif kind == "execution-review":
        message = "Review the commands, inputs and limits before allowing this operation to run on GitHub."
    elif model["running_plan"]:
        message = "This saved GitHub task is being monitored. You can leave and reopen this project without submitting it again."
        if model.get("remote_task", {}).get("recovery_required"):
            message = "Progress could not be confirmed. Check your connections, then check this same task. No new job will be submitted."
    elif verified:
        message = (
            "The target passed the saved checks. Review the results below or download this version and its report."
        )
    elif kind == "prepare-repair":
        message = "The target check found a problem. Review what source and findings to share with Codex for a repair proposal."
    elif kind == "patch-review":
        message = (
            "A proposed patch is ready. Review its exact changes before accepting it. Your source has not been changed."
        )
    elif kind == "promote-repair":
        message = "You accepted the patch. Save it as a new version while keeping the original. It has not been built or tested."
    elif kind == "clarification":
        message = "Codex needs a behavior decision before it can propose a repair. Answer the saved questions."
    elif kind == "repair-status" and not (repair and repair.get("failure")):
        message = "This saved Codex request has no proposal yet. Check the same request; it will not be sent again."
    elif rejected:
        message = "This proposal was rejected. Your source is unchanged. Read the findings and saved decision below."
    elif status == "failed":
        message = "This operation did not pass and did not change your source. Your selected version and original results are saved. Read the findings before deciding what to do next."
    else:
        message = stages[current]["explanation"] + " Review the next operation before it runs."
    overall = (
        "Verified for saved checks"
        if verified
        else {
            "ready": "Ready",
            "running": "Running",
            "waiting": "Waiting for a decision",
            "failed": "Needs attention",
            "completed": "Ready for the next step",
            "not_needed": "Not needed",
        }[status]
    )
    if model["running_plan"] and status == "waiting":
        overall = "Waiting for connection"
    if kind == "repair-status" and not (repair and repair.get("failure")):
        overall = "Waiting for Codex result"
    if rejected:
        overall = "Changes rejected"
    if kind == "findings" and primary.get("section") == "repair" and repair and repair.get("proposal"):
        if repair["proposal"]["document"]["response"]["decision"] == "no_change":
            overall = "Assessment saved"
            message = "Codex did not propose a source change. The target has not passed verification. Read the assessment and compiler findings below."
    action_label = ACTION_LABELS.get(kind)
    if recovery_required:
        status = "unknown"
        overall = "Saved state needs review"
        message = "The saved records do not confirm the next operation. Reopen this project to check its state. Nothing new will run."
        action_label = "Reopen project"
    elif not model["running_plan"] and status == "ready":
        overall = {
            0: "Choose environments",
            1: "Original results not recorded",
            2: "Target not checked",
            3: "Repair not requested",
            5: "Target build not run",
            6: "Target built · comparison not run",
        }.get(current, "Waiting for your next action")
    runs = run_links(model, baseline)
    if verified:
        progress = "Step 7 completed · saved checks matched"
    elif recovery_required:
        progress = "Progress needs review"
    elif current == 6 and not model["verification"]:
        progress = "Step 6 completed · comparison not run"
    elif current == 0:
        progress = (
            "Project inspected · no execution recorded" if not runs else "Project inspected · choose environments"
        )
    elif not runs and not model["running_plan"]:
        progress = "No execution recorded"
    else:
        progress = "Next: step " + str(current + 1) + " · " + stages[current]["name"]
    for index, stage in enumerate(stages):
        if index != current and stage["status"] == "ready":
            stage["status"] = "not_started"
    return dict(
        summary=summary,
        stages=stages,
        current_step=current + 1,
        status=status,
        status_label=overall,
        next_message=message,
        action_label=action_label,
        progress_label=progress,
        execution_runs=runs,
        recovery_required=recovery_required,
        verified=verified,
    )

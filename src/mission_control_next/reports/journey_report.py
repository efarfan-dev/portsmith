"""Automatic outcome-first artifacts; completion and verification are independent."""

from typing import Any, Optional
from pathlib import Path
from html import escape
import io
import shlex
import re
from threading import RLock

GENERATOR_VERSION = "journey-report-v10-model-attribution"
_artifact_lock = RLock()


def generator(root: dict, value: Optional[dict] = None) -> str:
    """Identify the report format appropriate to the recorded guided check."""
    from mission_control_next.reports import answer_first

    version = (
        "journey-report-v9-translation-output"
        if root["document"].get("translation_review")
        else answer_first.generator_version(root) if answer_first.applies(root) else GENERATOR_VERSION
    )
    receipt = ((value or {}).get("original_recheck") or {}).get("result_id")
    return version + "/" + receipt if receipt else version


from mission_control_next.file_handling.archives import pack
from mission_control_next.storage import project_store
from mission_control_next.storage.identities import encoded, identity, sha256
from mission_control_next.workflow.records import journal
from mission_control_next.web_api.public_data import external


def outcome(value: dict) -> str:
    """Describe the final result supported by the guided check's saved evidence."""
    if value["state"].get("stage") == "complete" and value["state"].get("outcome"):
        return value["state"]["outcome"]
    # A person accepted the one harmless kind of difference in the target run (journey.ACCEPTABLE). The run
    # did not match and is not said to: the words name the difference and who accepted it.
    display = value.get("recorded_outcome") or {}
    if display.get("accepted_difference"):
        return display["heading"]
    tested = value["state"].get("test_result")
    if value["state"].get("proposal_unavailable"):
        return "Original unchanged · proposal unavailable · not tested"
    if value["state"].get("verification_unavailable"):
        return ("Changes applied" if value["state"].get("changed") else "Original unchanged") + " · tests unconfirmed"
    partly = ((tested or {}).get("output_comparison") or {}).get("not_kept") or []
    if tested and tested.get("matched") and partly:
        # Whether each test passed was compared. What these printed was kept only in part, so it was not.
        return (
            "Recorded baseline and target checks matched · what %s printed was kept only in part and not compared"
            % ("1 test" if len(partly) == 1 else "%d tests" % len(partly))
        )
    by_itself = ((tested or {}).get("output_comparison") or {}).get("changes_by_itself") or {}
    if tested and tested.get("matched") and by_itself:
        # Part of what these printed changes from one run to the next on the original itself (helper v24).
        return (
            "Recorded baseline and target checks matched · part of what %s printed changes by itself and was not compared"
            % ("1 check" if len(by_itself) == 1 else "%d checks" % len(by_itself))
        )
    timed = ((tested or {}).get("output_comparison") or {}).get("test_times") or []
    foldered = ((tested or {}).get("output_comparison") or {}).get("source_folder") or []
    if tested and tested.get("matched") and foldered:
        # The build helper's own folder has a different name on each machine (comparison rules v7).
        both = sorted(set(timed) | set(foldered))
        return "Recorded baseline and target checks matched · %s not compared in %s" % (
            (
                "the times Google Test prints and the name of the build folder were"
                if timed
                else "the name of the build folder was"
            ),
            "1 check" if len(both) == 1 else "%d checks" % len(both),
        )
    if tested and tested.get("matched") and timed:
        # Google Test prints how long each test took. Those times were left out (comparison rules v6).
        return "Recorded baseline and target checks matched · the times Google Test prints were not compared in %s" % (
            "1 check" if len(timed) == 1 else "%d checks" % len(timed)
        )
    return (
        "Recorded baseline and target checks matched"
        if tested and tested.get("matched")
        else (
            "Target tests passed · baseline comparison unavailable"
            if tested and tested["passed"]
            else (
                "Tests failed"
                if tested
                else (
                    "Changes applied · not tested"
                    if value["state"].get("changed")
                    else "Original unchanged · not tested"
                )
            )
        )
    )


def logs(value: dict) -> str:
    """Collect labeled analysis and execution logs for the report."""
    output = []
    stages = [
        ("Local syntax inspection · not target execution", row["analysis"].get("stages", []))
        for row in value.get("analyses", [])
    ]
    if not stages:
        stages = [("Local syntax inspection · not target execution", (value.get("analysis") or {}).get("stages", []))]
    for record in value.get("executions", []):
        doc = record["document"]
        stages.append((doc["label"] + " · recorded GitHub run " + str(doc["run"]["id"]), doc.get("stages", [])))
    for title, commands in stages:
        output.append(title)
        for step in commands:
            output.append("$ " + shlex.join(step["argv"]))
            if step.get("stdout"):
                output.append(step["stdout"])
            if step.get("stderr"):
                output.append("[stderr]\n" + step["stderr"])
            output.append("[exit " + str(step["exit_code"]) + "]\n")
    return "\n".join(output)


def generate(workspace: Path, root: dict, value: dict) -> dict:
    """Save the requested report or evidence artifact for a guided check."""
    with _artifact_lock:
        return _generate(workspace, root, value)


def _generate(workspace: Path, root: dict, value: dict, *, download_kind: Any = None) -> Any:
    from mission_control_next.reports.pdf import _embedded_fonts
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Paragraph
    from reportlab.lib.pagesizes import A4

    revision = value["candidate_revision"]
    view, files, _ = project_store._load(workspace, root["document"]["project_id"], revision)
    # A check started under the answer-first format says more, and says it first (reports/answer_first.py).
    # Every other check is written exactly as it always was.
    from mission_control_next.reports import answer_first

    answers_first = answer_first.applies(root)
    display = answer_first.display(value, root) if answers_first else value.get("recorded_outcome") or {}
    title = display.get("heading") or outcome(value)
    tested = value["state"].get("test_result")
    proposal = value.get("proposal")
    matched = display.get("matched", bool(tested and tested.get("matched")))
    metadata = external(
        dict(
            format="mission-control-journey-export-v1",
            journey_id=root["id"],
            project_id=root["document"]["project_id"],
            revision_id=revision,
            original_revision=root["revision_id"],
            generator_version=generator(root, value),
            source_tree_sha256=view["revision"]["tree_sha256"],
            original=value["plan"]["original"],
            target=root["document"]["target"],
            outcome=title,
            workflow_completed=value["state"]["stage"] in ("packaging", "complete"),
            verified=value.get("verified_repair", matched),
            original_recheck=value.get("original_recheck"),
            tests=tested,
            repair_attempts=value.get("attempts", []),
            selected_provider=value.get("selected_provider"),
            selected_model=value.get("selected_model"),
            recorded_outcome=display,
            changed=value["state"].get("changed", False),
        )
    )
    if value.get("imported_baseline"):
        metadata["imported_baseline"] = value["imported_baseline"]
    # The checks each run was sent with, for a report that says what stopped each run (the second format).
    planned = _planned_checks(workspace, value) if answers_first and answer_first.says_why(root) else None
    if answers_first:
        metadata["report"] = external(answer_first.summary(value, root, planned, display))
    members = {"source/" + name: raw for name, raw in files.items()}
    translation = None
    if root["document"].get("translation_review"):
        from mission_control_next.workflow.repairs.revisions import journey_translation

        reviewed = journey_translation(workspace, root)
        translation = {
            k: reviewed[k] for k in ("base_revision", "revision_id", "request_id", "review_id", "proposal_id")
        }
        translation.update(diff_sha256=sha256(reviewed["diff"].encode()), path="mission-control/translation.diff")
        metadata["translation"] = translation
        members[translation["path"]] = reviewed["diff"].encode()
    members["mission-control/assessment.json"] = encoded(metadata)
    members["mission-control/README.txt"] = (
        title
        + "\nExact retained source is under source/.\nStatic inspection and model advice are not runtime proof. Tests cover only the recorded inputs and environment.\n"
    ).encode()
    source = pack(members, ["source/" + n for n in view["manifest"]["directories"]])
    log = logs(value).encode()
    coverage = _embedded_fonts()
    out = io.BytesIO()
    body = ParagraphStyle("JourneyBody", fontName="MCNoto", fontSize=10, leading=15, spaceAfter=8)
    heading = ParagraphStyle(
        "JourneyHeading", parent=body, fontName="MCNotoBold", fontSize=14, leading=19, spaceBefore=15, keepWithNext=True
    )
    story = []

    def p(text: str, style: Any = body) -> None:
        text = "".join(
            c if c in "\n\r\t" or ord(c) in coverage else "[U+" + format(ord(c), "04X") + "]" for c in str(text)
        )
        story.append(Paragraph(escape(text).replace("\n", "<br/>"), style))

    p("Portsmith · " + view["project"]["name"], heading)
    if not answers_first:
        _write_attempts_and_route(value, p, title, heading, display, root)

    def explanation(text: str) -> str:
        findings = {
            f["id"]: f.get("path", "recorded finding") + (":" + str(f["line"]) if f.get("line") else "")
            for f in (value.get("analysis") or {}).get("findings", [])
        }
        return re.sub(
            r"\b(?:task|local|runtime|platform)-[a-f0-9]{12}\b",
            lambda m: (
                "for this project" if m[0].startswith("task-") else findings.get(m[0], "recorded execution evidence")
            ),
            text,
        )

    if answers_first:
        code = ParagraphStyle("JourneyCode", parent=body, fontName="MCNotoMono", fontSize=8, leading=11, spaceAfter=2)
        answers = _answers(workspace, value) if planned is not None else None
        answer_first.write(
            p, dict(heading=heading, code=code), value, root, display, title, explanation, planned, answers
        )
        only_as_accepted = bool(planned is not None and answer_first.accepted_run(value, display))
        limits = answer_first.limits(p, heading, value, only_as_accepted)
        _write_baseline_and_limits(value, limits, tested, heading, matched, proposal)
    else:
        _write_accepted_changes(p, heading, translation, proposal, value, explanation)
        _write_baseline_and_limits(value, p, tested, heading, matched, proposal)

    def footer(canvas: Any, document: Any) -> None:
        canvas.saveState()
        canvas.setFont("MCNoto", 8)
        canvas.drawString(42, 25, "Exact source and full identities: ZIP assessment. Complete commands: log download.")
        canvas.drawString(42, 14, "Source revision " + revision[:8] + " · page " + str(document.page))
        canvas.restoreState()

    SimpleDocTemplate(
        out,
        pagesize=A4,
        leftMargin=42,
        rightMargin=42,
        topMargin=38,
        bottomMargin=38,
        title="Portsmith assessment",
        author="Portsmith",
        invariant=1,
    ).build(story, onFirstPage=footer, onLaterPages=footer)
    artifacts = {}
    for kind, raw, media in [
        ("zip", source, "application/zip"),
        ("pdf", out.getvalue(), "application/pdf"),
        ("logs", log, "text/plain"),
    ]:
        doc = dict(
            journey_id=root["id"],
            kind=kind,
            generator_version=generator(root, value),
            media_type=media,
            sha256=sha256(raw),
            bytes=len(raw),
            revision_id=revision,
            source_tree_sha256=view["revision"]["tree_sha256"],
            outcome=title,
            assessment_sha256=identity(metadata),
        )
        if download_kind:
            if kind == download_kind:
                return doc, raw
            continue
        key = "journey-artifact:" + root["id"] + ":" + kind + ":" + identity(metadata)
        existing = next(
            (
                r
                for r in journal.records(workspace, root["revision_id"])
                if r["kind"] == "journey-artifact"
                and r["document"].get("journey_id") == root["id"]
                and r["document"].get("kind") == kind
                and r["document"].get("assessment_sha256") == identity(metadata)
            ),
            None,
        )
        record = (
            existing
            or journal.append(
                workspace,
                root["revision_id"],
                "journey-artifact",
                doc,
                parent=root["id"],
                key=key,
                blobs={sha256(raw): raw},
            )[0]
        )
        artifacts[kind] = record["id"]
    return artifacts


def _planned_checks(workspace: Path, value: dict) -> dict:
    """{a run's record: the checks it was sent with}, read from each run's own saved plan."""
    planned = {}
    for record in value.get("executions", []):
        plan = journal.get(workspace, record["document"].get("plan_id"), "journey-execution-plan")
        planned[record["id"]] = plan["document"]["request"]["capture_plan"]["checks"]
    return planned


def _answers(workspace: Path, value: dict) -> dict:
    """{a request to a model: what its answer was}, from the answer's own record: a change, a question, or
    that no change is needed. A request whose answer was not used, or has not come, is not in it."""
    answers = {}
    for attempt in value.get("attempts", []):
        result = journal.child(workspace, journal.get(workspace, attempt["request_id"]), "repair-result")
        if result:
            answers[attempt["request_id"]] = result["document"]["response"]["decision"]
    return answers


def _write_attempts_and_route(value: dict, p: Any, title: str, heading: Any, display: dict, root: dict) -> None:
    for attempt in value.get("attempts", []):
        p(
            "Repair attempt "
            + str(attempt["number"])
            + " · Requested "
            + str(attempt["requested_model"] or "unknown")
            + " · Provider reported "
            + str(attempt["reported_model"] or "unconfirmed")
            + " · "
            + attempt["state"]
        )

    p(title, heading)
    if display:
        p(display["detail"])
    if value.get("original_recheck"):
        check = value["original_recheck"]
        if check.get("run_id"):
            p(
                "Original-platform recheck of the repaired revision · run "
                + str(check["run_id"])
                + (" · passed" if check["passed"] else " · failed")
            )
    environments = {
        "unknown": "Unspecified",
        "windows-x64": "Windows x64",
        "macos-x64": "macOS x86_64",
        "linux-arm64": "Linux ARM64",
        "linux-x64": "Linux x86-64",
        "macos-arm64": "macOS Apple silicon ARM64",
        "windows-arm64": "Windows ARM64",
        "linux-riscv64": "Linux RISC-V 64-bit",
        "linux-x86": "Linux x86 32-bit",
    }
    p(
        "Original: "
        + environments.get(value["plan"].get("original"), "Unspecified")
        + "; target: "
        + environments[root["document"]["target"]]
    )


def _write_accepted_changes(
    p: Any, heading: Any, translation: Any, proposal: Any, value: Any, explanation: Any
) -> None:
    p("Accepted changes", heading)
    if translation:
        p(
            "Reviewed English translation applied to comments and project-local identifiers. The accepted source diff is in the ZIP."
        )
        p(
            "Original revision "
            + translation["base_revision"]
            + " · English revision "
            + translation["revision_id"]
            + " · review "
            + translation["review_id"]
        )
    if proposal and proposal["response"]["decision"] == "patch" and value["state"].get("changed"):
        p(explanation(proposal["response"]["explanation"]))
    elif not translation:
        p("Original source retained unchanged. No source edit was applied.")
    if proposal and not value["state"].get("changed"):
        p("Model assessment at proposal time · not execution evidence", heading)
        p(explanation(proposal["response"]["explanation"]))
    p("What ran and what was skipped", heading)
    for execution in value.get("executions", []):
        doc = execution["document"]
        p(doc["label"] + ": " + ("passed" if doc["passed"] else "failed") + " · GitHub run " + str(doc["run"]["id"]))
        if doc.get("test_count") is not None:
            p(str(doc["test_count"]) + " tests/checks observed in the selected scope.")


def _write_baseline_and_limits(value: Any, p: Any, tested: Any, heading: Any, matched: Any, proposal: Any) -> None:
    if value.get("imported_baseline"):
        ref = value["imported_baseline"]
        p(
            "Original comparison uses the imported baseline file "
            + ref["sha256"]
            + " with "
            + str(ref["count"])
            + " observed checks."
        )
    elif not any(r["document"]["label"] == "Original baseline" for r in value.get("executions", [])):
        p(
            "Original baseline was requested, but no usable execution receipt was collected. The attempt remains retained."
            if value.get("original_check_requested")
            else "Original baseline execution was skipped. The accepted baseline plan is not an observed reference result."
        )
    if value["state"].get("verification_unavailable"):
        p(
            "A GitHub operation was attempted, but no valid final execution receipt was collected. Target behavior remains unverified; missing evidence is not a passing test."
        )
    elif not tested:
        p("Final target build/tests were deliberately skipped. This source is not runtime verified.")
    objects = [(entry, obj) for entry in value.get("analyses", []) for obj in entry["analysis"].get("objects", [])]
    if objects:
        for _, obj in objects:
            p(
                "Freestanding "
                + obj["machine"]
                + " object · "
                + obj["path"]
                + " · "
                + str(obj["bytes"])
                + " bytes · "
                + obj["sha256"]
            )
        p("Clang emitted the listed relocatable objects. This inspection did not link or run the application.")
    else:
        p("Local Clang inspection examines source without running project build scripts or the submitted program.")
    p("Material limitations", heading)
    if value["state"].get("failure_message"):
        p(value["state"]["failure_message"])
    p("Recorded local inspection limitations, before final GitHub execution:")
    for limitation in (value.get("analysis") or {}).get("limitations", []):
        if limitation.startswith("No program was compiled, linked or executed;"):
            continue  # Redundant local-only state; actual execution is described above.
        p(limitation)
    if not matched:
        p(
            "No original-to-target behavioral equivalence is established. Passing target tests alone does not provide an original comparison."
        )
    p(
        "The assessment compares check identities and recorded program output. CTest combines process output in its JUnit record. Missing or truncated observations leave the output comparison unconfirmed."
    )
    if proposal and proposal["response"].get("limitations"):
        p(
            "These model limitations describe the evidence available at proposal time. Later recorded run results above take precedence where they establish an outcome."
        )
        for limitation in proposal["response"]["limitations"]:
            p(limitation)


def read(workspace: Path, identifier: Any, *, current_assessment: bool = False) -> Any:
    """Return the saved artifact metadata and the bytes it identifies."""
    record = journal.get(workspace, identifier, "journey-artifact")
    doc = record["document"]
    root = journal.get(workspace, doc["journey_id"], "journey")
    view = project_store.open_project(workspace, root["document"]["project_id"], doc["revision_id"])
    if view["revision"]["tree_sha256"] != doc["source_tree_sha256"]:
        raise project_store.IntegrityError("Artifact source association changed.")
    raw = journal.blob(workspace, doc["sha256"])
    if sha256(raw) != doc["sha256"] or len(raw) != doc["bytes"]:
        raise project_store.IntegrityError("Retained artifact bytes changed.")
    if current_assessment and doc["kind"] != "logs":
        from mission_control_next.workflow.guided.journey import status

        value = status(workspace, root["id"])
        if (
            doc.get("generator_version") != generator(root, value)
            and value["completed"]
            and value["state"]["downloads"].get(doc["kind"]) == identifier
        ):
            with _artifact_lock:
                return _generate(workspace, root, value, download_kind=doc["kind"])
    return doc, raw


def refresh_downloads(workspace: Path, root: dict, value: dict) -> dict:
    """Append a current local assessment version; retain every older artifact."""
    from copy import deepcopy
    from mission_control_next.workflow.guided.journey import _event, status

    with _artifact_lock:
        value = status(workspace, root["id"])
        if not value["completed"] or all(
            journal.get(workspace, ident, "journey-artifact")["document"].get("generator_version")
            == generator(root, value)
            for ident in value["state"]["downloads"].values()
        ):
            return value
        current = deepcopy(value)
        previous: Any = next(
            (e["document"] for e in reversed(value["events"]) if e["document"]["stage"] == "packaging"), {}
        )
        for key in ("proposal_unavailable", "verification_unavailable", "failure_message", "collection_only"):
            if key in previous:
                current["state"].setdefault(key, previous[key])
        artifacts = generate(workspace, root, current)
        fields = {
            k: v
            for k, v in current["state"].items()
            if k not in ("stage", "message", "journey_id", "previous_state", "downloads")
        }
        _event(workspace, root, "complete", "Your download is ready.", downloads=artifacts, **fields)
        return status(workspace, root["id"])

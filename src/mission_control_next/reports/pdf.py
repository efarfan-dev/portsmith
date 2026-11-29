"""Bounded PDF assessments from immutable actual evidence, including partial work."""

from typing import Any
from functools import partial, lru_cache
from pathlib import Path
from html import escape
import io
import json
import shlex

import mission_control_next.workflow.records.journal as store
from mission_control_next.storage import project_store
from mission_control_next.storage.identities import identity
from mission_control_next.storage.identities import sha256

VERSION = "evidence-pdf-v5"


@lru_cache(maxsize=1)
def _embedded_fonts() -> Any:
    """Pinned, licensed fonts ship in the wheel; no host-font/network dependency."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    folder = Path(__file__).with_name("fonts")
    coverage = None
    for name, file in (
        ("MCNoto", "NotoSans-Regular.ttf"),
        ("MCNotoBold", "NotoSans-Bold.ttf"),
        ("MCNotoMono", "NotoSansMono-Regular.ttf"),
    ):
        font = TTFont(name, str(folder / file))
        pdfmetrics.registerFont(font)
        glyphs = set(font.face.charToGlyph)
        coverage = glyphs if coverage is None else coverage & glyphs
    return coverage


def current_report(model: dict) -> Any:
    """Current report action is bound to the exact current assessment snapshot."""
    try:
        digest = identity(snapshot(model))
    except ValueError:
        return None
    return next(
        (
            r["id"]
            for r in reversed(model.get("exports", []))
            if r["kind"] == "pdf-report" and r["document"]["snapshot_sha256"] == digest
        ),
        None,
    )


def snapshot(model: dict) -> dict:
    """Capture the project evidence shown in the PDF for repeatable rendering."""
    from mission_control_next.web_api.public_data import external

    view = model["project"]
    data = dict(
        format=VERSION,
        project=dict(id=view["project"]["id"], name=view["project"]["name"]),
        revision=view["revision"],
        manifest=view["manifest"],
        inspection=view["inspection"],
        settings=model["settings"],
        status=(
            "Verified for the complete frozen inputs on the recorded target"
            if model["verified"]
            else "UNVERIFIED / PARTIAL ASSESSMENT"
        ),
        verified=model["verified"],
        next_action=model["next_action"],
        references=[],
        executions=[],
        repair=None,
        program_peak_memory="Not measured",
        cpu_instruction_requirements="Not measured",
    )
    if view.get("source_promotion"):
        promoted = view["source_promotion"]["promotion"]
        data["references"].append(dict(id=promoted["id"], sha256=promoted["sha256"]))
        data["accepted_revision_association"] = promoted["document"]
    if view.get("workflow_branch"):
        data["workflow_branch"] = view["workflow_branch"]
    if model.get("cached_build"):
        record = model["cached_build"]["association"]
        data["references"].append(dict(id=record["id"], sha256=record["sha256"]))
        data["build_cache_reuse"] = record["document"]
    for label, key in (
        ("Original baseline", "baseline"),
        ("Unchanged target analysis", "analysis"),
        ("Target build", "build"),
        ("Frozen target verification", "verification"),
    ):
        saved = model.get(key)
        if not saved:
            data["executions"].append(dict(label=label, state="Not run"))
            continue
        plan = saved["plan"]
        doc = plan["document"]
        for record in (plan, saved.get("decision"), saved.get("result")):
            if record:
                data["references"].append(dict(id=record["id"], sha256=record["sha256"]))
        result = saved.get("result")
        data["executions"].append(
            dict(
                label=label,
                state=saved["state"],
                plan_id=plan["id"],
                source_revision=plan["revision_id"],
                platform=doc["platform"],
                repository=doc["request"]["repository"],
                repository_owner=doc.get("connection", {}).get("repository", {}).get("owner", {}).get("login"),
                producer=doc["request"]["source_revision"],
                review_sha256=doc["review_sha256"],
                configuration=doc["configuration"],
                checks=doc["checks"],
                commands=doc["commands"],
                run=result["document"]["run"] if result else None,
                summary=saved.get("analysis")
                or saved.get("build")
                or saved.get("verification")
                or (result["document"].get("summary") if result else None),
            )
        )
    saved = model.get("repair")
    if saved:
        for record in (saved["request"], saved.get("response"), saved.get("proposal"), saved.get("review")):
            if record:
                data["references"].append(dict(id=record["id"], sha256=record["sha256"]))
        metadata = saved["response"]["document"]["metadata"] if saved.get("response") else {}
        data["repair"] = dict(
            state=saved["state"],
            request_id=saved["request"]["id"],
            source_revision=saved["request"]["revision_id"],
            response_id=saved["response"]["id"] if saved.get("response") else None,
            model=metadata.get("model"),
            client=metadata.get("client"),
            prompt=metadata.get("prompt_version"),
            answers=saved["request"]["document"]["user_answers"],
            proposal=saved["proposal"]["document"] if saved.get("proposal") else None,
            review=saved["review"]["document"] if saved.get("review") else None,
        )
    if len(json.dumps(data).encode()) > 2 * 1048576:
        raise ValueError(
            "PDF snapshot exceeds the 2 MiB report limit; all raw evidence remains saved. No subset was reported as complete."
        )
    return external(data)


def _label(value: Any) -> Any:
    """The plain name the report prints for a step or check."""
    names = {
        "existing_ctest_suite": "Existing CTest suite",
        "existing_ctest_suite-inventory": "Existing CTest inventory",
        "configure": "CMake configuration",
        "build": "Compilation and linking",
        "observations": "Recorded environment observations",
        "llvm_ir": "LLVM IR",
        "argv": "Command",
        "stdin": "Standard input",
        "stdout": "Standard output",
        "stderr": "Standard error",
        "suites": "Existing test suites",
        "comparison": "Frozen behavior comparison",
        "sanitizers": "Sanitizer configuration",
        "coverage": "Verification scope",
        "outcome": "Recorded outcome",
    }
    return names.get(
        str(value),
        str(value).replace("_", " ").capitalize().replace("sha256", "SHA-256").replace("llvm ir", "LLVM IR"),
    )


def render(data: Any) -> Any:
    """Render the saved evidence into a PDF readers can review offline."""
    from mission_control_next.web_api.public_data import external

    data = external(data)
    try:
        from reportlab.lib import colors
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen.canvas import Canvas
        from reportlab.platypus import SimpleDocTemplate, Paragraph
    except ImportError:
        raise ValueError(
            "Install reportlab==4.5.1 in the application environment; source/evidence remain available."
        ) from None
    coverage = _embedded_fonts()
    out = io.BytesIO()
    styles = getSampleStyleSheet()
    for style in styles.byName.values():
        style.fontName = "MCNoto"
    for name in ("Title", "Heading1", "Heading2", "Heading3", "Heading4"):
        styles[name].fontName = "MCNotoBold"
        styles[name].keepWithNext = True
        styles[name].spaceBefore = 14
        styles[name].spaceAfter = 9
    styles["Heading4"].fontSize = 10
    styles["Heading4"].leading = 14
    styles.add(ParagraphStyle(name="MCBody", fontName="MCNoto", fontSize=10, leading=15, spaceAfter=8, wordWrap="CJK"))
    styles.add(
        ParagraphStyle(
            name="MCCode",
            fontName="MCNotoMono",
            fontSize=9.5,
            leading=14,
            spaceBefore=8,
            spaceAfter=20,
            wordWrap="CJK",
            backColor=colors.HexColor("#f2f5f2"),
            borderPadding=8,
        )
    )
    styles["Title"].fontSize = 25
    styles["Title"].leading = 32
    story = []

    def text(value: Any) -> Any:
        # Supported Unicode is actual selectable text. Explicit fallback avoids silent tofu.
        return "".join(
            c if c in "\n\t\r" or ord(c) in coverage else "[U+" + format(ord(c), "04X") + "]" for c in str(value)
        )

    def p(value: Any, style: str = "MCBody") -> None:
        story.append(Paragraph(escape(text(value)).replace("\n", "<br/>"), styles[style]))

    def heading(value: Any) -> None:
        p(value, "Heading2")

    label = _label

    def block(value: Any, key: str = "") -> None:
        """Readable fields and exact command/stream excerpts, never object dumps."""
        if value is None or value == "" or value == [] or value == {}:
            return
        if isinstance(value, dict):
            if key:
                p(label(key), "Heading4")
            for name, item in value.items():
                block(item, name)
            return
        if isinstance(value, list):
            if key == "argv":
                p("Command", "Heading4")
                block(shlex.join(value), "command")
                return
            if all(not isinstance(v, (dict, list)) for v in value):
                p((label(key) + ": " if key else "") + ", ".join(str(v) for v in value))
                return
            if key:
                p(label(key), "Heading4")
            for number, item in enumerate(value, 1):
                if isinstance(item, dict):
                    p(item.get("path") or label(item.get("name") or "Entry " + str(number)), "Heading4")
                block(item)
            return
        if isinstance(value, bool):
            value = "Yes" if value else "No"
        raw = str(value)
        if len(raw) > 5000:
            raw = (
                raw[:5000]
                + "\n[Report excerpt: 5000 of "
                + str(len(raw))
                + " characters. Complete original bytes remain in the saved evidence/source views.]"
            )
        code = key in ("command", "stdin", "stdout", "stderr", "diff") or "\n" in raw
        if code:
            if key and key != "command":
                p(label(key), "Heading4")
            p(raw, "MCCode")
        else:
            p((label(key) + ": " if key else "") + raw)

    def footer(canvas: Any, doc: Any) -> None:
        if doc.page > 100:
            raise ValueError("PDF exceeds the 100-page report limit; no partial report was saved.")
        canvas.saveState()
        canvas.setFillColor(colors.HexColor("#42614d"))
        canvas.setFont("MCNoto", 8)
        canvas.drawString(
            38, 26, "Portsmith | " + ("Frozen inputs verified" if data["verified"] else "Unverified / partial")
        )
        canvas.drawRightString(A4[0] - 38, 26, str(doc.page))
        canvas.restoreState()

    p("Portsmith", "Title")
    p("Evidence assessment", "Heading1")
    p(data["status"], "Heading2")
    p(data["project"]["name"])
    block(
        dict(
            project=data["project"]["id"],
            revision=data["revision"]["id"],
            parent=data["revision"].get("parent_id"),
            source_tree_sha256=data["revision"]["tree_sha256"],
        )
    )
    if data.get("workflow_branch"):
        p("Provider branch")
        block(data["workflow_branch"])
    p(
        "Compilation, patch acceptance, build success and verified behavior are separate states. LLVM IR does not prove portability. This assessment covers only the recorded source, selected graph and exercised inputs."
    )
    heading("Assessment at a glance")
    _write_execution_summaries(data, p)
    if data.get("accepted_revision_association"):
        p("Repair decision: Accepted candidate saved in this revision; original source preserved.")
    else:
        p("Repair decision: " + (data["repair"]["state"] if data["repair"] else "No proposal on this revision"))
    if data.get("build_cache_reuse"):
        p(
            "Target build reused from cache; not a fresh build or behavior test. Origin GitHub run "
            + str(data["build_cache_reuse"]["origin_run_id"])
        )
    p("Next action: " + data["next_action"])
    p(
        "Embedded fonts render supported Unicode as selectable text. Glyphs outside their coverage use explicit [U+code point] notation; original source and evidence bytes remain unchanged in saved views and downloads."
    )
    heading("Source and selected environments")
    block(data["settings"])
    p(f"Source files: {len(data['manifest']['files'])}. Project classification: {data['inspection']['project_type']}.")
    heading("Build and declared dependencies")
    p(
        "Build systems: "
        + ", ".join(data["inspection"]["build"].get("systems", []))
        + ". Existing targets: "
        + ", ".join(t.get("name", "") for t in data["inspection"]["build"].get("targets", []))
    )
    block(data["inspection"]["dependencies"])
    _write_execution_details(data, heading, p, block, label)
    _write_repair_and_identities(data, heading, p, block)
    doc = SimpleDocTemplate(
        out,
        pagesize=A4,
        rightMargin=38,
        leftMargin=38,
        topMargin=38,
        bottomMargin=43,
        title="Portsmith - " + text(data["project"]["name"]),
        author="Portsmith",
        pageCompression=1,
    )
    doc.build(story, onFirstPage=footer, onLaterPages=footer, canvasmaker=partial(Canvas, invariant=1))
    return out.getvalue()


def _write_execution_summaries(data: Any, p: Any) -> None:
    """One paragraph for each remote run: what it was, how it ended, and what it observed."""
    for item in data["executions"]:
        summary = item.get("summary") or {}
        run = item.get("run")
        detail = item["state"]
        if summary.get("compilation"):
            comp = summary["compilation"]
            detail += (
                "; compilation "
                + ("succeeded" if comp["succeeded"] else "failed/not completed")
                + "; build exit "
                + str(comp["exit_code"])
            )
        if summary.get("suites"):
            detail += "; " + ", ".join(
                str(v["count"]) + " tests " + ("passed" if v["passed"] else "failed/incomplete")
                for v in summary["suites"].values()
            )
        if summary.get("llvm_ir"):
            detail += "; " + str(summary["llvm_ir"]["available_count"]) + " IR files"
        p(item["label"] + ": " + detail + (". GitHub run " + str(run["id"]) if run else ". No confirmed run"))
        for finding in summary.get("findings", []):
            loc = finding.get("location") or {}
            p(
                str(loc.get("original_path") or loc.get("raw_path") or "Compiler log")
                + ":"
                + str(loc.get("line") or "")
                + " - "
                + finding["severity"]
                + ": "
                + finding["message"]
            )


def _write_execution_details(data: Any, heading: Any, p: Any, block: Any, label: Any) -> None:
    """For each remote run: the reviewed scope, every command with its output, and the recorded environment."""
    for execution in data["executions"]:
        heading(execution["label"])
        p(execution["state"])
        if not execution.get("plan_id"):
            continue
        block(
            {
                k: execution[k]
                for k in (
                    "plan_id",
                    "source_revision",
                    "platform",
                    "repository",
                    "repository_owner",
                    "producer",
                    "review_sha256",
                )
            }
        )
        run = execution.get("run")
        p(
            "GitHub run: " + str(run["id"]) + " | " + run["html_url"]
            if run
            else "GitHub run: Not submitted / not confirmed"
        )
        summary = execution.get("summary")
        if not summary:
            p(
                "No compiler/runtime/test observation exists for this operation. Proposed commands are not execution evidence."
            )
        else:
            for key in (
                "outcome",
                "compilation",
                "environment",
                "dependencies",
                "sanitizers",
                "suites",
                "comparison",
                "observations",
                "llvm_ir",
                "coverage",
            ):
                if key in summary:
                    p(label(key), "Heading3")
                    block(summary[key])
            findings = summary.get("findings", [])
            if findings:
                p("Actual compiler/configuration findings", "Heading3")
                for finding in findings:
                    location = finding.get("location") or {}
                    p(
                        f"{finding['severity']} | {location.get('original_path') or location.get('raw_path') or 'see log'}:{location.get('line','')}:{location.get('column','')} | {finding['message']}"
                    )
                    block(finding["evidence"])
            for stage in summary.get("stages", []):
                p(
                    label(stage["name"])
                    + " · exit "
                    + str(stage["exit_code"])
                    + (" · " + str(stage["reason"]) if stage.get("reason") else ""),
                    "Heading3",
                )
                block(dict(argv=stage["argv"], stdin=stage["stdin"], stdout=stage["stdout"], stderr=stage["stderr"]))
        p("Reviewed configuration and complete frozen checks", "Heading3")
        block(dict(configuration=execution["configuration"], checks=execution["checks"]))


def _write_repair_and_identities(data: Any, heading: Any, p: Any, block: Any) -> None:
    if data.get("accepted_revision_association"):
        heading("Accepted revision and original source")
        p(
            "This promotion receipt describes the saved acceptance. Actual build and verification states are reported separately above."
        )
        block(data["accepted_revision_association"])
    heading("Repair Engineer and exact decision")
    repair = data["repair"]
    if not repair:
        p(
            "No repair proposal on this revision. An accepted child may retain its source-bound proposal on the original parent; no new repair is inferred."
        )
    else:
        p(
            "The proposal below is bound to original source revision "
            + repair["source_revision"]
            + ". That original source remains preserved."
        )
        block({k: v for k, v in repair.items() if k not in ("proposal",)})
        proposal = repair["proposal"]
        if proposal:
            p(proposal["response"]["explanation"])
            block(proposal["response"]["behavior_effects"])
            block(proposal["response"]["limitations"])
            p("Exact proposed diff (not proof of acceptance or execution)", "Heading3")
            block(proposal["diff"])
            p("Comparison policy", "Heading3")
            block(proposal["response"]["comparison"])
    heading("Hardware and coverage limitations")
    p(
        "Installed application-host RAM is an optional local inventory, not a target constraint. GitHub runner RAM is not recorded by the current receipt. Program peak memory: Not measured. CPU instruction requirements: Not measured."
    )
    p(
        "Existing tests and frozen observations are preserved. A passing smoke test does not establish every unit, error path, suspend condition or input domain. No unlimited GitHub usage, independent-account acceptance or universal portability is asserted."
    )
    heading("Next action")
    p(data["next_action"])
    heading("Source manifest and evidence identities")
    block(data["manifest"])
    block(data["references"])


def generate(workspace: Path, model: Any) -> Any:
    """Save a PDF report tied to the evidence it presents."""
    data = snapshot(model)
    key = "pdf-report:" + identity(data)
    for old in store.records(workspace, data["revision"]["id"]):
        if old["kind"] == "pdf-report" and old["document"]["snapshot_sha256"] == identity(data):
            read(workspace, old["id"])
            return dict(export_id=old["id"], media_type="application/pdf", **old["document"])
    raw = render(data)
    document = dict(
        format=VERSION,
        snapshot=data,
        snapshot_sha256=identity(data),
        sha256=sha256(raw),
        bytes=len(raw),
        metadata=dict(
            project_id=data["project"]["id"],
            revision_id=data["revision"]["id"],
            verified=data["verified"],
            status=data["status"],
        ),
    )
    record = store.append(workspace, data["revision"]["id"], "pdf-report", document, key=key, blobs={sha256(raw): raw})[
        0
    ]
    return dict(export_id=record["id"], media_type="application/pdf", **document)


def read(workspace: Path, identifier: Any) -> Any:
    """Retrieve the PDF bytes identified by a saved report record."""
    record = store.get(workspace, identifier, "pdf-report")
    doc = record["document"]
    data = doc["snapshot"]
    view = project_store.open_project(workspace, data["project"]["id"], record["revision_id"])
    if identity(data) != doc["snapshot_sha256"] or data["revision"] != view["revision"]:
        raise project_store.IntegrityError("PDF snapshot differs from its saved source revision.")
    for ref in data["references"]:
        if store.get(workspace, ref["id"])["sha256"] != ref["sha256"]:
            raise project_store.IntegrityError("PDF evidence reference changed.")
    raw = store.blob(workspace, doc["sha256"])
    if len(raw) != doc["bytes"] or not raw.startswith(b"%PDF-"):
        raise project_store.IntegrityError("Saved PDF bytes differ from the report record.")
    return raw

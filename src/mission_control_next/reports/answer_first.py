"""What a check's report says first: the answer, why, what changed, and each check by name.

We read three saved reports the way a user would (mio, Mustache, termcolor; 3 December 2026). They were
short and honest, and they hid the answer. termcolor's said "Tests failed" when its one test had passed on
both machines and only the line endings differed. mio's, our best result, never quoted the failure or showed
the one line that changed. Two thirds of a page was limits.

This module holds what such a report was missing. Everything here is read from the check's saved records;
nothing is worked out again and nothing is run.

A check keeps the report format it started with (`FORMAT`, in its root record), so a check saved before this
reads exactly as it did.
"""

import re
from typing import Any, Optional

from mission_control_next.reports import outcomes

FORMAT = "answer-first-v1"
GENERATOR_VERSION = "journey-report-v11-answer-first"

CHECK_ROWS = 40  # checks listed by name; a longer list ends with how many more there are
DIFFERENCES = 5  # checks whose first differing line is quoted
DIFF_LINES = 80  # lines of an accepted change shown; the whole change is in the ZIP
ERROR_LINES = 12  # lines quoted from the step that stopped a run
FAILED_NAMES = 12  # failed checks named in the cause
FINDINGS = 10  # findings from before the build
LINE = 160  # characters of one quoted line

LIMITS_HEADING = "What this does not show"
# The older report's sentence for a check finished with no final test result. Under this format the runs are
# listed one by one, and a check whose target did run is not said to have skipped it.
_SKIPPED = "Final target build/tests were deliberately skipped. This source is not runtime verified."
# The older report says this whenever the target did not match. It is misleading where the two were compared:
# the first real report made this way (termcolor, 4 December 2026) quoted the line that differs and then said
# there was no "original comparison".
_NOT_ESTABLISHED = (
    "No original-to-target behavioral equivalence is established. "
    "Passing target tests alone does not provide an original comparison."
)
COMPARED = (
    "The target was compared with the original and is not the same. "
    "What differs is given above; nothing here shows the two behave the same."
)
_ZIP = "The ZIP contains "
_ERROR = re.compile(r"\berror\b|\bFAILED\b|\*\*\*Failed|runtime error:|Assertion|undefined reference")
_SPACE = "\u00a0"  # a paragraph folds ordinary spaces together; code keeps its columns with this one


def applies(root: Any) -> bool:
    """A check started under this format. One that reviews a translation keeps the report it has."""
    return root["document"].get("report") == FORMAT and not root["document"].get("translation_review")


def seen(text: Any) -> str:
    """One quoted line of output with what cannot be seen written out: \\n, \\r, \\t and a space at the end."""
    text = str(text)[:LINE]
    text = text.replace("\\", "\\\\").replace("\r", "\\r").replace("\n", "\\n").replace("\t", "\\t")
    return text[:-1] + "\\x20" if text.endswith(" ") else text


def columns(text: Any) -> str:
    """A line of code or of a table, with its spaces kept as they are."""
    return str(text)[: LINE * 2].replace("\t", "    ").replace(" ", _SPACE) or _SPACE


def first_difference(original: Any, target: Any) -> Optional[tuple[int, str, str]]:
    """Where two outputs first differ: the line's number and that line on each side (None when they are equal).

    Lines keep their endings, so "hello\\n" against "hello\\r\\n" shows as a difference in the ending.
    """
    if not isinstance(original, str) or not isinstance(target, str) or original == target:
        return None
    left, right = original.splitlines(keepends=True), target.splitlines(keepends=True)
    for number, (a, b) in enumerate(zip(left, right), 1):
        if a != b:
            return number, seen(a), seen(b)
    number = min(len(left), len(right)) + 1
    return (
        number,
        seen(left[number - 1]) if len(left) >= number else "(nothing more)",
        seen(right[number - 1]) if len(right) >= number else "(nothing more)",
    )


def runs(value: Any, root: Any) -> list[dict[str, Any]]:
    """Every recorded run in order: which machine, what source, and how it ended."""
    original, target = (value.get("plan") or {}).get("original"), root["document"].get("target")
    rows = []
    for record in value.get("executions", []):
        doc = record["document"]
        on_target = doc["label"] == "Target tests"
        rows.append(
            dict(
                record=record["id"],
                label=doc["label"],
                machine=outcomes.platform_name(target if on_target else original),
                passed=bool(doc["passed"]),
                checks=doc.get("test_count"),
                run=(doc.get("run") or {}).get("id"),
                changed=bool(on_target and doc.get("source_revision") not in (None, root["revision_id"])),
            )
        )
    return rows


def _stopping_step(result: Any) -> Any:
    return next((s for s in result.get("stages", []) if s.get("reason") or s.get("exit_code") not in (None, 0)), None)


def cause(result: Any) -> Optional[dict[str, Any]]:
    """Why a run did not pass, in the words its own records give: what stopped it, and the lines that say so.

    None for a run that passed. `kind` is one of evidence, sanitizer, build, check, stopped or differs.
    """
    if not result or result.get("passed"):
        return None
    evidence = result.get("evidence_failure")
    if evidence:
        return dict(kind="evidence", words=evidence["message"], lines=[])
    report = (result.get("sanitizers") or {}).get("report")
    if report:
        words = "The sanitizer stopped the run at undefined behaviour."
        return dict(kind="sanitizer", words=words, lines=[str(report["message"])[: LINE * 2]])
    step = _stopping_step(result)
    if not step:
        words = "Every step ran. What it printed, or which tests it listed, is not the same."
        return dict(kind="differs", words=words, lines=[])
    text = (step.get("stdout") or "") + "\n" + (step.get("stderr") or "")
    quoted = [line.strip()[:LINE] for line in text.splitlines() if _ERROR.search(line)][:ERROR_LINES]
    if not quoted:
        quoted = [line.strip()[:LINE] for line in text.splitlines() if line.strip()][-3:]
    name = step.get("name") or "a step"
    if step.get("reason"):
        return dict(kind="stopped", words="The step “%s” was stopped: %s." % (name, step["reason"]), lines=quoted)
    if step.get("phase") in ("build", "dependency"):
        words = "It did not build: the step “%s” ended with exit status %s." % (name, step.get("exit_code"))
        return dict(kind="build", words=words, lines=quoted)
    failed = [c["name"] for c in outcomes.check_statuses(result) if c["status"] == "Failed" and c.get("name")]
    words = "The step “%s” ended with exit status %s." % (name, step.get("exit_code"))
    if failed:
        more = "" if len(failed) <= FAILED_NAMES else ", and %d more" % (len(failed) - FAILED_NAMES)
        words += " Failed: " + ", ".join(str(n) for n in failed[:FAILED_NAMES]) + more + "."
    return dict(kind="check", words=words, lines=quoted)


def _outputs(result: Any, rules: Any) -> dict[str, tuple]:
    return outcomes.case_outputs((result or {}).get("stages", []), rules, set()) if result else {}


def differences(original: Any, target: Any) -> list[dict[str, Any]]:
    """For each check whose output differs, the first line that differs, on each machine."""
    proof = (target or {}).get("output_comparison") or {}
    rules = proof.get("rules")
    left, right = _outputs(original, rules), _outputs(target, rules)
    rows = []
    for name in proof.get("different", [])[:DIFFERENCES]:
        if name not in left or name not in right:
            continue
        for stream, index in (("output", 0), ("error output", 1)):
            found = first_difference(left[name][index], right[name][index])
            if found:
                rows.append(dict(name=name, stream=stream, line=found[0], original=found[1], target=found[2]))
                break
        else:
            if left[name][2] != right[name][2]:
                both = dict(original=str(left[name][2]), target=str(right[name][2]))
                rows.append(dict(both, name=name, stream="exit status", line=0))
    return rows


def check_rows(original: Any, target: Any) -> list[dict[str, str]]:
    """Each check by name: how it ended on each machine and whether what it printed was the same."""
    proof = (target or {}).get("output_comparison") or {}
    before = {c["name"]: c["status"] for c in outcomes.check_statuses(original)} if original else {}
    after = {c["name"]: c["status"] for c in outcomes.check_statuses(target)} if target else {}
    rows = []
    for name in list(dict.fromkeys([*before, *after])):
        if name in proof.get("different", []):
            printed = "printed something different"
        elif name in proof.get("not_kept", []):
            printed = "output too long to keep whole, not compared"
        elif name in proof.get("missing", []):
            printed = "output not recorded on both, not compared"
        elif name in before and name in after and proof:
            printed = "printed the same"
        else:
            printed = ""
        both = dict(original=before.get(name, "not run"), target=after.get(name, "not run"))
        rows.append(dict(both, name=str(name), printed=printed))
    return rows


def _latest(value: Any, label: str, revision: Any = None) -> Any:
    return next(
        (
            r["document"]
            for r in reversed(value.get("executions", []))
            if r["document"]["label"] == label
            and (revision is None or r["document"].get("source_revision") == revision)
        ),
        None,
    )


def display(value: Any, root: Any) -> dict[str, Any]:
    """The heading and detail of a check that has not been packaged yet, such as one whose target just failed."""
    recorded = value.get("recorded_outcome")
    if recorded:
        return recorded
    if value.get("imported_baseline") or not value.get("executions"):
        return {}
    candidate = value["candidate_revision"]
    return outcomes.describe(
        root["document"],
        (value.get("plan") or {}).get("original"),
        candidate,
        [r["document"] for r in value["executions"]],
        None,
        value.get("target_decision"),
        candidate != root["revision_id"],
    )


def lead(detail: str, names: tuple) -> str:
    """The outcome's detail without the start of what each machine printed.

    The older report begins a difference with up to 140 characters from each machine. In the first real report
    made this way the two starts read the same, were cut in the middle of a word and filled half a page; the
    line that differs is quoted under "Why". The rest of the detail is kept word for word.
    """
    start = names[0] + " returned "
    most = len(start) + len(names[1] + " returned ") + 2 * (140 + 2)
    at = detail.find(_ZIP)
    return detail[at:] if detail.startswith(start) and 0 < at <= most else detail


def summary(value: Any, root: Any) -> dict[str, Any]:
    """What a tool can read: every run, the cause of each that did not pass, and each check by name."""
    original = _latest(value, "Original baseline")
    target = _latest(value, "Target tests", value["candidate_revision"])
    failed = [
        dict(record=r["id"], label=r["document"]["label"], cause=cause(r["document"]))
        for r in value.get("executions", [])
        if not r["document"]["passed"]
    ]
    return dict(
        format=FORMAT,
        runs=runs(value, root),
        not_passed=failed,
        checks=check_rows(original, target)[:400],
        differences=differences(original, target),
    )


def limits(p: Any, heading: Any, value: Any) -> Any:
    """How the older report's limits are written under this format: the same sentences, under a plain heading.

    What the older report wrote before its limits heading comes after it here, so the limits are one section.
    Two sentences are left out where they would mislead. A check whose target did run is not said to have
    skipped its final tests: the runs are listed above, each with how it ended. And the page's own prompt
    ("Connect a provider ...") is not a limit, where the cause of the failure is already given above.
    One is said differently: a target that was compared with the original and did not match is not said to
    have no "original comparison" (`COMPARED`).
    """
    target = _latest(value, "Target tests", value["candidate_revision"])
    ran = target is not None
    compared = bool(target and (target.get("output_comparison") or target.get("comparison")))
    told = any(not r["document"]["passed"] for r in value.get("executions", []))
    prompt = value["state"].get("failure_message")
    early: list[tuple] = []
    begun = False

    def write(text: str, *style: Any) -> None:
        nonlocal begun
        if text == "Material limitations":
            begun = True
            p(LIMITS_HEADING, heading)
            for held in early:
                p(*held)
        elif (ran and text == _SKIPPED) or (told and prompt and text == prompt):
            return
        elif compared and text == _NOT_ESTABLISHED:
            p(COMPARED, *style)
        elif begun:
            p(text, *style)
        else:
            early.append((text, *style))

    return write


def _write_why(p: Any, styles: Any, value: Any, listed: Any, original: Any, target: Any, names: Any) -> None:
    """Every run that did not pass, in order, so that a failure a later change fixed is still told."""
    settled = bool(target and target.get("passed"))
    told = False

    def begin() -> None:
        nonlocal told
        if not told:
            p("What went wrong before the change" if settled else "Why", styles["heading"])
            told = True

    for row, record in zip(listed, value.get("executions", [])):
        why = cause(record["document"])
        if not why:
            continue
        begin()
        source = " with the accepted change" if row["changed"] else ""
        p("%s on %s%s did not pass. %s" % (row["label"], row["machine"], source, why["words"]))
        for line in why["lines"]:
            p(columns(line), styles["code"])
    for row in differences(original, target):
        begin()
        where = "line %d of its %s" % (row["line"], row["stream"]) if row["line"] else "its exit status"
        p("%s differs at %s:" % (row["name"], where))
        width = max(len(names[0]), len(names[1]))
        p(columns(names[0].ljust(width) + "  " + row["original"]), styles["code"])
        p(columns(names[1].ljust(width) + "  " + row["target"]), styles["code"])


def _write_change(p: Any, styles: Any, value: Any, explanation: Any) -> None:
    proposal = value.get("proposal")
    p("What changed", styles["heading"])
    if proposal and proposal["response"]["decision"] == "patch" and value["state"].get("changed"):
        p(explanation(proposal["response"]["explanation"]))
        lines = (proposal.get("diff") or "").splitlines()
        for line in lines[:DIFF_LINES]:
            p(columns(line), styles["code"])
        if len(lines) > DIFF_LINES:
            p("%d more lines of this change are in the ZIP." % (len(lines) - DIFF_LINES))
    else:
        p("Nothing. The source is as it was uploaded.")
        if proposal:
            p(
                "A model's assessment, made before any run and not evidence of one: "
                + explanation(proposal["response"]["explanation"])
            )
    for attempt in value.get("attempts", []):
        reported = attempt["reported_model"] or "no model name"
        p(
            "Repair attempt %s: %s was asked; the provider reported %s; %s."
            % (attempt["number"], attempt["requested_model"] or "an unnamed model", reported, attempt["state"])
        )


def _write_runs(p: Any, styles: Any, value: Any, listed: Any, names: Any) -> None:
    p("What ran", styles["heading"])
    if not listed:
        p("Nothing was built or run on GitHub's machines.")
    for number, row in enumerate(listed, 1):
        count = row["checks"]
        checks = "" if count is None else ", %s %s" % (count, "check" if count == 1 else "checks")
        ended = "passed" if row["passed"] else "did not pass"
        source = " With the accepted change." if row["changed"] else ""
        p(
            "%d. %s on %s: %s%s. GitHub run %s.%s"
            % (number, row["label"], row["machine"], ended, checks, row["run"], source)
        )
    check = value.get("original_recheck") or {}
    if check.get("run_id"):
        ended = "passed" if check["passed"] else "did not pass"
        p("The changed source was then run again on %s: %s. GitHub run %s." % (names[0], ended, check["run_id"]))


def _write_checks(p: Any, styles: Any, original: Any, target: Any, names: Any) -> None:
    rows = check_rows(original, target)
    if not rows:
        return
    p("Each check", styles["heading"])
    shown = rows[:CHECK_ROWS]
    wide = [
        max(len(title), *(len(row[key]) for row in shown))
        for title, key in (("Check", "name"), *zip(names, ("original", "target")))
    ]
    titles = ("Check", names[0], names[1])
    p(
        columns("  ".join(title.ljust(width) for title, width in zip(titles, wide)) + "  What it printed"),
        styles["code"],
    )
    for row in shown:
        cells = (row["name"], row["original"], row["target"])
        p(
            columns("  ".join(cell.ljust(width) for cell, width in zip(cells, wide)) + "  " + row["printed"]),
            styles["code"],
        )
    if len(rows) > CHECK_ROWS:
        p("%d more checks are in assessment.json in the ZIP." % (len(rows) - CHECK_ROWS))


def _write_findings(p: Any, styles: Any, value: Any) -> None:
    findings = [f for f in (value.get("analysis") or {}).get("findings", []) if f.get("path")]
    if not findings:
        return
    p("Found by reading the code, before any build", styles["heading"])
    for finding in findings[:FINDINGS]:
        where = finding["path"] + (":" + str(finding["line"]) if finding.get("line") else "")
        p(where + "  " + str(finding.get("message", ""))[: LINE * 2])
    if len(findings) > FINDINGS:
        p("%d more are in the check's Analyze step." % (len(findings) - FINDINGS))


def write(
    p: Any, styles: dict[str, Any], value: Any, root: Any, shown: dict[str, Any], title: str, explanation: Any
) -> None:
    """The report before its limits: the answer, why, the change, the runs, each check, and what reading found."""
    keys = ((value.get("plan") or {}).get("original"), root["document"].get("target"))
    names = (outcomes.platform_name(keys[0]), outcomes.platform_name(keys[1]))
    original = _latest(value, "Original baseline")
    target = _latest(value, "Target tests", value["candidate_revision"])
    listed = runs(value, root)

    p(title, styles["heading"])
    p("From " + names[0] + " to " + names[1] + ".")
    if shown.get("detail"):
        p(lead(shown["detail"], names))
    _write_why(p, styles, value, listed, original, target, names)
    _write_change(p, styles, value, explanation)
    _write_runs(p, styles, value, listed, names)
    _write_checks(p, styles, original, target, names)
    _write_findings(p, styles, value)

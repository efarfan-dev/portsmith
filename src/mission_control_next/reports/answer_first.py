"""What a check's report says first: the answer, why, what changed, and each check by name.

We read three saved reports the way a user would (mio, Mustache, termcolor; 3 December 2026). They were
short and honest, and they hid the answer. termcolor's said "Tests failed" when its one test had passed on
both machines and only the line endings differed. mio's, our best result, never quoted the failure or showed
the one line that changed. Two thirds of a page was limits.

This module holds what such a report was missing. Everything here is read from the check's saved records;
nothing is worked out again and nothing is run.

A check keeps the report format it started with (`FORMAT`, in its root record), so a check saved before this
reads exactly as it did.

The second format (6 December 2026) came from reading the report of the first real check that went on
without tests one machine lacks and finished with an accepted difference (span-lite). For a check that had
finished, "Why" said three times only that a run "did not pass", and "What ran" said the same of the run
whose one difference a person had accepted. A report of this format says what stopped each run in the words
the check itself used, what the person chose then, and that an accepted run differs only as accepted.
"""

import re
from typing import Any, Optional

from mission_control_next.reports import outcomes

FORMAT = "answer-first-v3"
FIRST_FORMAT = "answer-first-v1"
SECOND_FORMAT = "answer-first-v2"
GENERATOR_VERSION = "journey-report-v11-answer-first"  # of the first format, whose reports are kept as they are
_GENERATORS = {
    FIRST_FORMAT: GENERATOR_VERSION,
    SECOND_FORMAT: "journey-report-v12-says-why",
    FORMAT: "journey-report-v13-says-the-choice",
}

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
    """A check started under one of these formats. One that reviews a translation keeps the report it has."""
    return root["document"].get("report") in _GENERATORS and not root["document"].get("translation_review")


def says_why(root: Any) -> bool:
    """A check started under the second format or a later one, whose report says what stopped each run."""
    return applies(root) and root["document"]["report"] in (SECOND_FORMAT, FORMAT)


def says_the_choice(root: Any) -> bool:
    """A check started under the third format. The first real report of the second (xml.c with valgrind,
    6 December 2026) did not say what the person chose after a stop for a missing program, and quoted
    CTest's heading alone. A report of the third format does the first and not the second; one of the
    second reads as it was made."""
    return applies(root) and root["document"]["report"] == FORMAT


def generator_version(root: Any) -> str:
    """The version of the report a check of one of these formats gets."""
    return _GENERATORS[root["document"]["report"]]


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


# --- The second format: what stopped each run, in the words the check itself used ----------------------------
ON_THE_WAY = "What stopped the check on the way"
WENT_ON = "A person then chose to go on without %s."
INSTALLED = "A person then chose to have %s installed on the build machines."
ACCEPTED_RUN = ("every test passed", "; %s, accepted")  # how the run ended, and after its count of checks
LACKS = ("stopped", ": this machine has no test named %s")
NO_PROGRAM = ("stopped", ": this machine has no program “%s” to start %s with")
# CTest's heading over its list of failed tests. Quoted alone, as the first real report of this format had it
# (xml.c, 6 December 2026), it says nothing: the tests are named in the sentence above it.
_ONLY_A_HEADING = "The following tests FAILED:"
LEFT_OUT = "left out"
NOT_COMPARED = "not compared: left out at a person's choice"
ONLY_AS_ACCEPTED = (
    "Every test that ran passed on both machines and printed the same. The one difference between the two runs "
    "is named above, and a person accepted it. Nothing here shows more than those tests do."
)
# What came back for a request to a model. The first format said "response received" of each: in Mustache's
# real report (3 December 2026) that was said of an answer refused for its form and of a question alike.
ANSWERS = {
    "patch": "it proposed a change",
    "needs_information": "it asked a question instead of proposing a change",
    "no_change": "it said that no change is needed",
}
_PAGE_PROMPT = " You can request a new proposal."  # what the page says beside the reason; not for a report
_SUITE_NAME = "existing_ctest_suite"
_SAID_BY_THE_CHECK = ("differs", "check", "build")
_SAID_TWICE = re.compile(r" The target differs from the original only in that, in [^.]*\.")


def _named(names: Any) -> str:
    names = [str(name) for name in names]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def accepted_run(value: Any, shown: Any) -> Optional[str]:
    """The record of the target run whose one difference a person accepted, when the check ended that way."""
    accepted = (shown or {}).get("accepted_difference")
    if not accepted:
        return None
    latest = next(
        (
            r
            for r in reversed(value.get("executions", []))
            if r["document"]["label"] == "Target tests"
            and r["document"].get("source_revision") == value["candidate_revision"]
        ),
        None,
    )
    return latest["id"] if latest and not latest["document"]["passed"] else None


def stops(value: Any, planned: Any, shown: Any = None, choice: bool = False) -> dict[str, dict[str, Any]]:
    """For each run that did not pass, by its record: what the check said had stopped it, the tests it found
    that machine to lack, which of those a person then went on without, and whether its one difference was
    accepted. `planned` gives the checks each run was sent with ({record: checks}); a run without them, or
    whose records do not say why, has no words of its own and keeps the general cause.

    With `choice` (the third format) a run stopped for want of a program also says which program and which
    tests, and whether a person then had it installed or went on without those tests.
    """
    from mission_control_next.workflow.guided import journey, why_stopped

    left_out = set((value.get("tests_left_out") or {}).get("tests") or [])
    accepted = accepted_run(value, shown)
    kind = ((shown or {}).get("accepted_difference") or {}).get("kind")
    told: dict[str, dict[str, Any]] = {}
    for record in value.get("executions", []):
        doc = record["document"]
        if doc["passed"]:
            continue
        checks = (planned or {}).get(str(record["id"]))
        on_target = doc["label"] == "Target tests"
        words = (why_stopped.of_the_target if on_target else why_stopped.of_the_original)(doc, checks)
        lacks = why_stopped.tests_the_machine_lacks(doc, checks)
        # Tests CTest could not start for want of a program the machine does not have, such as valgrind.
        unstarted, program = why_stopped.tests_whose_program_is_missing(doc, checks) if choice else ([], None)
        short = journey.ACCEPTED_SHORT.get(str(kind)) if record["id"] == accepted else None
        told[record["id"]] = dict(
            words=words,
            lacks=lacks,
            went_on=[name for name in (*lacks, *unstarted) if name in left_out],
            accepted=(short[0].lower() + short[1:]) if short else None,
        )
        if unstarted:
            had = value.get("tools_installed") or {}
            for_these = program in (had.get("tools") or []) and set(unstarted) <= set(had.get("tests") or [])
            told[record["id"]].update(no_program=dict(program=program, tests=unstarted, installed=bool(for_these)))
    return told


def attempt_words(attempt: Any, decision: Any) -> str:
    """One request to a model, with what came back: a reason nothing of its answer was used, or what the
    answer was (`decision`, from the answer's own record), or the state the request is in."""
    reported = attempt["reported_model"] or "no model name"
    asked = "Repair attempt %s: %s was asked; the provider reported %s" % (
        attempt["number"],
        attempt["requested_model"] or "an unnamed model",
        reported,
    )
    if attempt.get("reason"):
        return asked + ". " + str(attempt["reason"]).replace(_PAGE_PROMPT, "")
    return asked + "; " + ANSWERS.get(str(decision), attempt["state"]) + "."


def plain_lead(detail: str) -> str:
    """The first paragraph without our own name for a project's tests, and without the sentence that says a
    second time what the only difference is."""
    if detail.startswith(_ZIP + "the original source. Only "):
        detail = _SAID_TWICE.sub("", detail, count=1)
    # "differs in <our name for its tests>" says no more than "differs": the tests are all there is.
    detail = re.sub(r"\b(differs?) in %s\b" % _SUITE_NAME, r"\1", detail)
    return re.sub(r"\b%s\b" % _SUITE_NAME, "the project's own tests", detail)


def left_out_rows(value: Any) -> list[dict[str, str]]:
    """A row for each test a person chose to go on without: it is not among the checks, and the table says so."""
    names = (value.get("tests_left_out") or {}).get("tests") or []
    return [dict(name=str(name), original=LEFT_OUT, target=LEFT_OUT, printed=NOT_COMPARED) for name in names]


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


def summary(value: Any, root: Any, planned: Any = None, shown: Any = None) -> dict[str, Any]:
    """What a tool can read: every run, the cause of each that did not pass, and each check by name. Under the
    second format also what the check said had stopped each run (`stopped`) and the tests left out."""
    original = _latest(value, "Original baseline")
    target = _latest(value, "Target tests", value["candidate_revision"])
    failed = [
        dict(record=r["id"], label=r["document"]["label"], cause=cause(r["document"]))
        for r in value.get("executions", [])
        if not r["document"]["passed"]
    ]
    told = dict(
        format=root["document"]["report"],
        runs=runs(value, root),
        not_passed=failed,
        checks=check_rows(original, target)[:400],
        differences=differences(original, target),
    )
    if says_why(root):
        told.update(
            stopped=stops(value, planned, shown, says_the_choice(root)),
            left_out=[row["name"] for row in left_out_rows(value)],
        )
    return told


def limits(p: Any, heading: Any, value: Any, only_as_accepted: bool = False) -> Any:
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
            p(ONLY_AS_ACCEPTED if only_as_accepted else COMPARED, *style)
        elif begun:
            p(text, *style)
        else:
            early.append((text, *style))

    return write


def _write_why(
    p: Any,
    styles: Any,
    value: Any,
    listed: Any,
    original: Any,
    target: Any,
    names: Any,
    stopped: Any = None,
    choice: bool = False,
) -> None:
    """Every run that did not pass, in order, so that a failure a later change fixed is still told.

    `stopped` is given under the second format (`stops`): a run is then told in the check's own words, with
    what the person chose after it, and the run whose one difference was accepted is not told as a failure.
    """
    settled = bool(target and target.get("passed"))
    title = "What went wrong before the change" if settled else "Why"
    if stopped is not None:
        # A check that ended well without any change was stopped on the way, and nothing was changed.
        ended_well = settled or any(said["accepted"] for said in stopped.values())
        changed = any(row["changed"] for row in listed)
        title = "What went wrong before the change" if settled and changed else ON_THE_WAY if ended_well else "Why"
    told = False

    def begin() -> None:
        nonlocal told
        if not told:
            p(title, styles["heading"])
            told = True

    for row, record in zip(listed, value.get("executions", [])):
        why = cause(record["document"])
        if not why:
            continue
        said = (stopped or {}).get(record["id"]) or {}
        if said.get("accepted"):
            continue  # told in the first paragraph and under "What ran": it differs only as accepted
        begin()
        source = " with the accepted change" if row["changed"] else ""
        # The check's own words take the place of the general ones for a difference, a failed test and a
        # failed build. A stopped step, the sanitizer and lost evidence keep the words they had.
        words = said["words"] if said.get("words") and why["kind"] in _SAID_BY_THE_CHECK else why["words"]
        p("%s on %s%s did not pass. %s" % (row["label"], row["machine"], source, words))
        for line in why["lines"]:
            if choice and words is not why["words"] and line.strip() == _ONLY_A_HEADING:
                continue
            p(columns(line), styles["code"])
        if said.get("went_on"):
            p(WENT_ON % _named(said["went_on"]))
        if (said.get("no_program") or {}).get("installed"):
            p(INSTALLED % said["no_program"]["program"])
    for row in differences(original, target):
        begin()
        where = "line %d of its %s" % (row["line"], row["stream"]) if row["line"] else "its exit status"
        p("%s differs at %s:" % (row["name"], where))
        width = max(len(names[0]), len(names[1]))
        p(columns(names[0].ljust(width) + "  " + row["original"]), styles["code"])
        p(columns(names[1].ljust(width) + "  " + row["target"]), styles["code"])


def _write_change(p: Any, styles: Any, value: Any, explanation: Any, answers: Any = None) -> None:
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
        if answers is not None:
            p(attempt_words(attempt, answers.get(attempt["request_id"])))
            continue
        reported = attempt["reported_model"] or "no model name"
        p(
            "Repair attempt %s: %s was asked; the provider reported %s; %s."
            % (attempt["number"], attempt["requested_model"] or "an unnamed model", reported, attempt["state"])
        )


def _write_runs(p: Any, styles: Any, value: Any, listed: Any, names: Any, stopped: Any = None) -> None:
    p("What ran", styles["heading"])
    if not listed:
        p("Nothing was built or run on GitHub's machines.")
    for number, row in enumerate(listed, 1):
        count = row["checks"]
        checks = "" if count is None else ", %s %s" % (count, "check" if count == 1 else "checks")
        ended = "passed" if row["passed"] else "did not pass"
        said = (stopped or {}).get(row["record"]) or {}
        if said.get("accepted"):
            ended, checks = ACCEPTED_RUN[0], checks + ACCEPTED_RUN[1] % said["accepted"]
        elif said.get("lacks"):
            ended, checks = LACKS[0], checks + LACKS[1] % _named(said["lacks"])
        elif said.get("no_program"):
            missing = said["no_program"]
            ended, checks = NO_PROGRAM[0], checks + NO_PROGRAM[1] % (missing["program"], _named(missing["tests"]))
        source = " With the accepted change." if row["changed"] else ""
        p(
            "%d. %s on %s: %s%s. GitHub run %s.%s"
            % (number, row["label"], row["machine"], ended, checks, row["run"], source)
        )
    check = value.get("original_recheck") or {}
    if check.get("run_id"):
        ended = "passed" if check["passed"] else "did not pass"
        p("The changed source was then run again on %s: %s. GitHub run %s." % (names[0], ended, check["run_id"]))


def _write_checks(p: Any, styles: Any, original: Any, target: Any, names: Any, more: Any = ()) -> None:
    rows = check_rows(original, target)
    if not rows:
        return
    rows = [*rows, *more]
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
    p: Any,
    styles: dict[str, Any],
    value: Any,
    root: Any,
    shown: dict[str, Any],
    title: str,
    explanation: Any,
    planned: Any = None,
    answers: Any = None,
) -> None:
    """The report before its limits: the answer, why, the change, the runs, each check, and what reading found.

    `planned` is the checks each run was sent with, by its record, and `answers` what each request to a model
    came back as, by the request. Both are read under the second format only.
    """
    keys = ((value.get("plan") or {}).get("original"), root["document"].get("target"))
    names = (outcomes.platform_name(keys[0]), outcomes.platform_name(keys[1]))
    original = _latest(value, "Original baseline")
    target = _latest(value, "Target tests", value["candidate_revision"])
    listed = runs(value, root)

    p(title, styles["heading"])
    p("From " + names[0] + " to " + names[1] + ".")
    choice = says_the_choice(root)
    stopped = stops(value, planned, shown, choice) if says_why(root) else None
    if shown.get("detail"):
        first = lead(shown["detail"], names)
        p(plain_lead(first) if stopped is not None else first)
    _write_why(p, styles, value, listed, original, target, names, stopped, choice)
    _write_change(p, styles, value, explanation, (answers or {}) if stopped is not None else None)
    _write_runs(p, styles, value, listed, names, stopped)
    _write_checks(p, styles, original, target, names, left_out_rows(value) if stopped is not None else ())
    _write_findings(p, styles, value)

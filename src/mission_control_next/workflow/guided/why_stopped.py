"""Why a run that did not pass stopped a check, for the cases that used to say only that it failed.

On 5 December 2026 we checked 16 real libraries from Linux x64 to Windows x64. Eight checks stopped. Two
named a sanitizer's report. The other six said "The target failed", "Original baseline did not pass" or
"GitHub finished without a final worker receipt", and the reason had to be dug out of the run's records
each time:

- optional-lite, span-lite: the plan named a test (test-cpplatest) the project adds only on Windows, so
  CTest on Linux had 4 of the 5 tests the plan asked for. All 4 passed.
- xml.c: 2 of its 6 tests need valgrind, which the Linux machine does not have. CTest did not run them.
- magic_enum: the project built on Windows. Our own step after the build, which compiles each file again to
  keep its LLVM, then stopped at a file the project never compiles (a test that must fail to compile).
- cxxopts: every test passed on Windows and printed the same. The two lists of tests differ in the .exe
  and in where our own helper installed CMake, which one test names.
- tinyxml2: the build helper itself stopped with an error on Windows.

Each function here reads one finished run and returns a sentence, or None when the run is not such a case.
They only say what the run's own records say. None of them changes what passes.
"""

from typing import Any, Optional
import json
import re
import xml.etree.ElementTree as ET

STEP_OF_OURS = (
    "The project built. The step after the build, which compiles each file again to keep its LLVM for"
    " Portsmith's analysis, then stopped at {file} (exit {code}), and the tests were not run. That step is"
    " Portsmith's own; it is not part of the project's build."
)
STEP = "The project built. Then the step “{step}” stopped (exit {code}), and the tests were not run."
NOT_LISTED = "The plan names {tests}, and CTest {where} has no test of that name. {rest}"
THE_REST = {
    True: "The {count} it has all passed.",
    False: "The {count} it has did not all pass.",
}
NOT_RUN = "{count} of {total} tests did not run {where}: {tests}."
FAILED = "{count} of {total} tests failed {where}: {tests}."
NO_PROGRAM = " CTest could not find the program “{program}”."
LISTED_DIFFERENTLY = (
    "Every test passed on the target and printed the same as on the original, but the two machines do not"
    " list the same tests. {detail}"
)
ONLY_ONE_HAS = "{tests} {is_are} listed on the {side} only."
STARTED_DIFFERENTLY = (
    "{count} of {total} tests are started by a different command; {suffix}{name} by “{original}” on the original"
    " and “{target}” on the target."
)
ONLY_EXE = "{count} of those differ only in the .exe that Windows adds; "
HELPER_STOPPED = (
    " Portsmith's build helper stopped with an error of its own: “{error}”. That is a fault in the helper,"
    " not in the project."
)
# Since helper v28 a byte that is not UTF-8 is kept as its number (\\x81). A program can print those four
# characters too, so two outputs can read the same and not be the same bytes. The comparison holds them apart;
# without these words the check would say only "The target failed" and show no line that differs.
OTHER_BYTES = (
    "{checks} printed text that reads the same on both machines, but not the same bytes. At least one machine"
    " printed bytes that are not UTF-8; they are shown as their numbers, such as \\x81."
)
# xml.c to Windows (6 December 2026): its tests include <alloca.h>, which Windows does not have, and the build
# stopped there. That is exactly what a check is for, and the check said only "The target failed". A build that
# fails now quotes the first error the compiler or CMake printed.
BUILD_FAILED = "The project did not build {where}. The first error: “{error}”."
CONFIGURE_FAILED = "CMake could not set the project up {where}. Its first error: “{error}”."
# A compiler's or a linker's error, as Clang, GCC and Microsoft's tools write one.
_COMPILER_ERROR = re.compile(r"(?:^|[\s:)\]])error(?: [A-Z]{1,4}[0-9]{3,5})?: \S")
MOST_ERROR = 300
MOST_NAMES = 8


def _named(names: list) -> str:
    """Up to eight names, then how many more."""
    shown = ", ".join(str(n) for n in names[:MOST_NAMES])
    return shown + (" and %d more" % (len(names) - MOST_NAMES) if len(names) > MOST_NAMES else "")


def _stage(result: Any, name: str) -> Any:
    return next((s for s in (result or {}).get("stages") or [] if s.get("name") == name), None)


def _one_line(text: str) -> str:
    """One line a person can read: its spaces closed up, nothing that cannot be printed, and not too long."""
    plain = " ".join("".join(c if c.isprintable() else " " for c in text).split())
    return plain if len(plain) <= MOST_ERROR else plain[: MOST_ERROR - 1] + "…"


def _is_an_error(line: str) -> bool:
    """True for a line in which a compiler or linker reports an error, and not for a warning that only has the
    word in it."""
    found = _COMPILER_ERROR.search(line)
    if not found:
        return False
    before = line[: found.end()]
    return "warning: " not in before and "note: " not in before


def build_that_failed(result: Any, where: str) -> Optional[str]:
    """The first error of the step that builds the project, or of the step that sets it up, when that step
    failed by itself (it was not stopped for time or for what it printed). None when it printed no error
    line we know."""
    for stage in (result or {}).get("stages") or []:
        if stage.get("phase") != "build" or stage.get("state") != "failed":
            continue
        if stage.get("reason"):
            return None
        lines = ((stage.get("stdout") or "") + "\n" + (stage.get("stderr") or "")).splitlines()
        if str(stage.get("name", "")).endswith("configure"):
            at = next((i for i, line in enumerate(lines) if line.startswith("CMake Error")), None)
            if at is None:
                return None
            said = " ".join(line.strip() for line in lines[at : at + 3] if line.strip())
            return CONFIGURE_FAILED.format(where=where, error=_one_line(said))
        error = next((line for line in lines if _is_an_error(line)), None)
        return BUILD_FAILED.format(where=where, error=_one_line(error)) if error else None
    return None


def step_after_the_build(result: Any) -> Optional[str]:
    """A step that is neither the build nor a check stopped after the project had built."""
    stages = (result or {}).get("stages") or []
    built = any(s.get("name") == "build" and s.get("state") == "passed" and s.get("exit_code") == 0 for s in stages)
    stopped = next((s for s in stages if s.get("state") == "failed" or s.get("reason")), None)
    if not built or not stopped or stopped.get("phase") in ("build", "check", "repeat") or stopped.get("reason"):
        return None
    if str(stopped.get("name", "")).endswith("llvm-evidence"):
        file = _file_the_replay_stopped_at(stopped.get("stdout") or "")
        if file:
            return STEP_OF_OURS.format(file=file, code=stopped.get("exit_code"))
    return STEP.format(step=stopped.get("name"), code=stopped.get("exit_code"))


def _file_the_replay_stopped_at(printed: str) -> Optional[str]:
    """The source file of the first compile that failed, among the records the LLVM step prints one by one."""
    decoder, remaining = json.JSONDecoder(), printed.lstrip()
    while remaining:
        try:
            row, end = decoder.raw_decode(remaining)
        except ValueError:
            return None
        argv = row.get("argv") if isinstance(row, dict) else None
        if isinstance(argv, list) and argv and row.get("exit_code"):
            return re.split(r"[\\/]", str(argv[-1]))[-1] or None
        remaining = remaining[end:].lstrip()
    return None


def _suites(result: Any, checks: Any) -> list:
    """(the tests the plan names, the suite as the run recorded it, its step) for each CTest check."""
    found = []
    for check in checks or []:
        command = check.get("command") or []
        suite = ((result or {}).get("suites") or {}).get(check.get("name"))
        if command[:1] == ["{ctest}"] and isinstance(suite, dict):
            found.append((command[1:], suite, _stage(result, check["name"])))
    return found


def _statuses(step: Any) -> Optional[dict]:
    """Each test's name and whether it "passed", "failed" or did "not run", from CTest's own results."""
    try:
        cases = ET.fromstring((step or {}).get("ctest_junit") or "").iter("testcase")
    except ET.ParseError:
        return None
    statuses = {}
    for case in cases:
        if case.get("status") in ("notrun", "disabled") or case.find("skipped") is not None:
            statuses[case.get("name")] = "not run"
        elif case.get("status") != "run" or any(case.find(kind) is not None for kind in ("failure", "error")):
            statuses[case.get("name")] = "failed"
        else:
            statuses[case.get("name")] = "passed"
    return statuses or None


def planned_tests_not_listed(result: Any, checks: Any, where: str) -> Optional[str]:
    """The plan names tests that CTest does not have on this machine, and has every test CTest lists."""
    for wanted, suite, step in _suites(result, checks):
        names = suite.get("names") or []
        missing = [name for name in wanted if name not in names]
        if not names or not missing or any(name not in wanted for name in names):
            continue
        statuses = _statuses(step) or {}
        passed = bool(statuses) and sorted(statuses) == sorted(names) and set(statuses.values()) == {"passed"}
        rest = THE_REST[passed].format(count=len(names))
        return NOT_LISTED.format(tests=_named(missing), where=where, rest=rest)
    return None


def tests_the_machine_lacks(result: Any, checks: Any) -> list:
    """The tests the plan names that CTest does not have on this machine, when that is all that is wrong
    with the run: CTest lists no test the plan lacks, and every test it lists ran and passed. [] otherwise."""
    for wanted, suite, step in _suites(result, checks):
        names = suite.get("names") or []
        missing = [name for name in wanted if name not in names]
        if not names or not missing or any(name not in wanted for name in names):
            continue
        statuses = _statuses(step) or {}
        if sorted(statuses) == sorted(names) and set(statuses.values()) == {"passed"}:
            return missing
        return []
    return []


# A program a test is started with and that the machine is expected to have: a bare name, found by its PATH.
_PROGRAM_BY_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.+-]{0,63}")


def _programs_not_found(step: Any) -> dict:
    """For each test CTest could not start because it found no such program: that program, as CTest's own
    results name it ("Unable to find executable: valgrind")."""
    try:
        cases = list(ET.fromstring((step or {}).get("ctest_junit") or "").iter("testcase"))
    except ET.ParseError:
        return {}
    found = {}
    for case in cases:
        skipped = case.find("skipped")
        said = re.fullmatch(r"Unable to find executable: (\S+)\s*", case.findtext("system-out") or "")
        if case.get("status") == "notrun" and skipped is not None and said:
            if skipped.get("message") == "Unable to find executable":
                found[case.get("name")] = said.group(1)
    return found


def tests_whose_program_is_missing(result: Any, checks: Any, own: Any = ()) -> tuple:
    """(the tests, the program) when the only thing wrong with a run is that CTest could not start some
    tests because the machine has no such program, such as valgrind. ([], None) otherwise.

    Every planned test is listed and no other. The tests that did not run are exactly those CTest says it
    found no program for, all the same program, named by a bare name that is not one of the project's own
    (`own`). Every other test ran and passed, and at least one did.
    """
    for wanted, suite, step in _suites(result, checks):
        names = suite.get("names") or []
        statuses = _statuses(step) or {}
        if not names or sorted(statuses) != sorted(names) or (wanted and sorted(wanted) != sorted(names)):
            continue
        not_run = [name for name in names if statuses[name] == "not run"]
        without = _programs_not_found(step)
        programs = {without.get(name) for name in not_run}
        if (
            not not_run
            or len(programs) != 1
            or None in programs
            or any(statuses[name] != "passed" for name in names if name not in not_run)
            or len(not_run) >= len(names)
        ):
            return [], None
        program = str(programs.pop())
        if not _PROGRAM_BY_NAME.fullmatch(program) or program in set(own or ()):
            return [], None
        return not_run, program
    return [], None


def tests_that_did_not_pass(result: Any, checks: Any, where: str) -> Optional[str]:
    """Which of the tests CTest ran did not run or failed, when the run recorded each of them."""
    for _wanted, suite, step in _suites(result, checks):
        statuses = _statuses(step)
        if not statuses or sorted(statuses) != sorted(suite.get("names") or []):
            continue
        not_run = [name for name, status in statuses.items() if status == "not run"]
        failed = [name for name, status in statuses.items() if status == "failed"]
        said = []
        if not_run:
            said.append(NOT_RUN.format(count=len(not_run), total=len(statuses), where=where, tests=_named(not_run)))
            program = re.search(r"Could not find executable (\S+)", (step or {}).get("stdout") or "")
            if program:
                said[-1] += NO_PROGRAM.format(program=program.group(1))
        if failed:
            said.append(FAILED.format(count=len(failed), total=len(statuses), where=where, tests=_named(failed)))
        if said:
            return " ".join(said)
    return None


def _without_exe(word: Any) -> Any:
    return re.sub(r"\.exe(?=$|[\s\"'])", "", word) if isinstance(word, str) else word


def tests_listed_differently(target: Any) -> Optional[str]:
    """Every test passed and nothing printed differs, and the two lists of tests are still not the same."""
    output = (target or {}).get("output_comparison") or {}
    rows = [row for row in ((target or {}).get("comparison") or {}).get("checks", []) if not row.get("matched")]
    if not rows or output.get("different") or output.get("missing") or not output.get("complete"):
        return None
    for row in rows:
        expected, actual = row.get("expected") or {}, row.get("actual") or {}
        if row.get("fields") != {"inventory": False, "passed": True}:
            return None
        if expected.get("passed") is not True or actual.get("passed") is not True:
            return None
    expected, actual = rows[0]["expected"], rows[0]["actual"]
    original = {t.get("name"): t for t in expected.get("inventory") or [] if isinstance(t, dict)}
    there = {t.get("name"): t for t in actual.get("inventory") or [] if isinstance(t, dict)}
    for side, only in (
        ("target", [n for n in there if n not in original]),
        ("original", [n for n in original if n not in there]),
    ):
        if only:
            detail = ONLY_ONE_HAS.format(tests=_named(only), is_are="is" if len(only) == 1 else "are", side=side)
            return LISTED_DIFFERENTLY.format(detail=detail)
    differing = [name for name in original if original[name].get("command") != there[name].get("command")]
    if not differing:
        return LISTED_DIFFERENTLY.format(detail="They give the same tests different properties.")

    def plain(test: Any) -> Any:
        return [_without_exe(word) for word in test.get("command") or []]

    more = [name for name in differing if plain(original[name]) != plain(there[name])]
    name = (more or differing)[0]
    pair = next(
        ((a, b) for a, b in zip(original[name].get("command") or [], there[name].get("command") or []) if a != b),
        (" ".join(map(str, original[name].get("command") or [])), " ".join(map(str, there[name].get("command") or []))),
    )
    suffix = ONLY_EXE.format(count=len(differing) - len(more)) if more and len(more) < len(differing) else ""
    detail = STARTED_DIFFERENTLY.format(
        count=len(differing),
        total=len(original),
        suffix=suffix,
        name=name,
        original=str(pair[0])[:160],
        target=str(pair[1])[:160],
    )
    return LISTED_DIFFERENTLY.format(detail=detail)


def of_the_original(result: Any, checks: Any) -> Optional[str]:
    """Why an original run that did not pass stopped, or None when its records do not say."""
    where = "on the original"
    return (
        build_that_failed(result, where)
        or step_after_the_build(result)
        or planned_tests_not_listed(result, checks, where)
        or tests_that_did_not_pass(result, checks, where)
    )


def same_text_other_bytes(target: Any) -> Optional[str]:
    """Every check that did not match printed the same text as the original and ended the same way: what
    differs is bytes that are not UTF-8. None for any other run."""
    rows = [row for row in ((target or {}).get("comparison") or {}).get("checks", []) if not row.get("matched")]
    for row in rows:
        expected, actual, fields = row.get("expected") or {}, row.get("actual") or {}, row.get("fields") or {}
        if "stdout" not in fields or actual.get("reason"):
            return None
        if any(expected.get(k) != actual.get(k) for k in ("stdout", "stderr", "exit_code")):
            return None
        if actual.get("child_reaped") is not True or all(fields.get(k) for k in ("stdout", "stderr")):
            return None
    return OTHER_BYTES.format(checks=_named([row.get("name") for row in rows])) if rows else None


def of_the_target(result: Any, checks: Any) -> Optional[str]:
    """Why a target run that did not pass stopped, or None when its records do not say."""
    where = "on the target"
    return (
        build_that_failed(result, where)
        or step_after_the_build(result)
        or planned_tests_not_listed(result, checks, where)
        or tests_that_did_not_pass(result, checks, where)
        or tests_listed_differently(result)
        or same_text_other_bytes(result)
    )


def helper_error(log: bytes) -> str:
    """What the build helper's own Python error said, when a run's log has one ("" otherwise): the last
    line that names an error after Python's "Traceback"."""
    text = log.decode("utf-8", "replace")
    start = text.find("Traceback (most recent call last):")
    if start < 0:
        return ""
    last = ""
    for line in text[start:].splitlines()[1:]:
        # GitHub puts a time before each line of a log.
        line = re.sub(r"^.*?\d{4}-\d\d-\d\dT[\d:.]+Z ", "", line)
        if re.match(r"[A-Za-z_][\w.]*(Error|Exception|Exit|Interrupt)\b", line):
            last = line.strip()
    last = " ".join("".join(c if c.isprintable() else " " for c in last).split())
    return HELPER_STOPPED.format(error=last[:300]) if last else ""

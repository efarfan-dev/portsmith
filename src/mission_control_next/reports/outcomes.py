"""Read a branch outcome from the selected revision and its observed checks."""

import re
from typing import Any, Optional
from xml.etree import ElementTree

PLATFORMS = {
    "macos-x64": "macOS x86-64",
    "macos-arm64": "macOS Apple silicon",
    "linux-x64": "Linux x86-64",
    "linux-arm64": "Linux ARM64",
    "linux-riscv64": "Linux RISC-V",
    "linux-x86": "Linux x86 32-bit",
    "windows-x64": "Windows x64",
    "windows-arm64": "Windows ARM64",
}


def platform_name(key: Any) -> str:
    """Turn a target identifier into the platform label used in reports."""
    return PLATFORMS.get(key, "the selected platform")


def check_statuses(doc: dict) -> list:
    """Collect the checks and recorded outcomes visible in a build report."""
    checks = []
    for step in doc.get("stages", []):
        if step.get("phase") != "check":
            continue
        xml = step.get("ctest_junit")
        if xml and "<!DOCTYPE" not in xml and "<!ENTITY" not in xml:
            try:
                for case in ElementTree.fromstring(xml).iter("testcase"):
                    skipped = case.find("skipped") is not None or case.get("status") == "notrun"
                    failed = (
                        case.find("failure") is not None
                        or case.find("error") is not None
                        or case.get("status") == "fail"
                    )
                    checks.append(
                        dict(
                            name=case.get("name"),
                            status=(
                                "Skipped"
                                if skipped
                                else "Failed" if failed else "Passed" if case.get("status") == "run" else "Unconfirmed"
                            ),
                        )
                    )
                continue
            except ElementTree.ParseError:
                pass
        code = step.get("exit_code")
        checks.append(
            dict(
                name=step.get("name"),
                status="Passed" if code == 0 else "Failed" if code is not None else "Unconfirmed",
                exit_code=code,
            )
        )
    return checks


# Windows ends a program with this exit code when it cannot find a library (.dll) the program needs
# (STATUS_DLL_NOT_FOUND), and CTest writes it as the test's failure. On 4 December 2026 three of cJSON's 22
# tests ended this way on Windows x64: they use a library of cJSON's own that the build had put in another
# folder. The run said only "The target failed".
_DLL_NOT_FOUND = (0xC0000135, 0xC0000135 - (1 << 32))
_CTEST_DLL_NOT_FOUND = re.compile(r"\AExit code 0xc0000135\s*\Z", re.IGNORECASE)


def could_not_start(target: Any) -> dict:
    """For a run that built, and in which every check that failed could not start because Windows did not find
    a library: the names of those checks, and how many other checks ran. {} for any other run.

    A check that failed any other way makes it {}: then the run failed for more than this.
    """
    stages = (target or {}).get("stages", [])
    missing: list = []
    others = 0
    for stage in stages:
        if stage.get("phase") != "check":
            if stage.get("exit_code") not in (None, 0) or stage.get("reason"):
                return {}
            continue
        xml = stage.get("ctest_junit")
        if not xml:
            if stage.get("exit_code") in _DLL_NOT_FOUND:
                missing.append(stage.get("name"))
            elif stage.get("exit_code") not in (None, 0) or stage.get("reason"):
                return {}
            else:
                others += 1
            continue
        if len(xml.encode()) > JUNIT_BYTES or "<!" in xml:
            return {}
        try:
            cases = list(ElementTree.fromstring(xml).iter("testcase"))
        except ElementTree.ParseError:
            return {}
        for case in cases:
            failures = case.findall("failure")
            failed = bool(failures) or case.find("error") is not None or case.get("status") == "fail"
            if not failed:
                others += 1
            elif (
                failures
                and case.find("error") is None
                and all(_CTEST_DLL_NOT_FOUND.match(f.get("message") or "") for f in failures)
            ):
                missing.append(case.get("name"))
            else:
                return {}
    return dict(checks=missing, others=others) if missing else {}


# What CTest writes where it kept only part of a test's output. The last one is what the CMake that
# Portsmith pins really writes; a real check of tinyxml2 from Linux to Windows showed that it was not
# recognised, so two outputs cut off at 1,024 bytes were compared and called different.
_PART_KEPT_BEFORE = ("output truncated", "output has been truncated")
_PART_KEPT = _PART_KEPT_BEFORE + ("test output was removed since it exceeds the threshold",)
# Saved with a result made under these rules. A result without it is read as it was made.
_PARTIAL_OUTPUT_RULES = "output-kept-in-part-is-not-compared-v2"
_CMAKE_TIMING_RULES = "cmake-elapsed-times-v3"
# The same comparison as v3. A result made under it also names, for each check that differed only in
# the numbers it printed, the first lines that differ (`numbers_only`). On 3 December SPSCQueue printed
# "5 ns/iter" on Linux x64 and "9 ns/iter" on ARM64, and frozen printed a different random seed; the run
# said only that the output differed. The verdict stays exact: a wrong answer can be a number too.
_NUMBERS_SHOWN_RULES = "numbers-only-differences-shown-v4"
# The same comparison as v4, with one thing more. Helper v24 runs each check of the original a second time.
# Where a check's output differs from the target's only in what the original itself printed differently on
# that second run, the check is not counted as different: it is listed with the lines that show it
# (`changes_by_itself`). On 3 and 4 December SPSCQueue printed "5 ns/iter", then "7 ns/iter" on Linux x64 and
# "9 ns/iter" on ARM64, and each check could only fail. A result with no second run reads exactly as under v4.
_SELF_RULES = "what-changes-by-itself-is-set-aside-v5"
# The same comparison as v5, with one thing more. Google Test prints how long each test took, and that
# differs from run to run and from machine to machine. On 4 December 2026 fmt was checked from Linux x64 to
# ARM64 with everything its 23 tests printed compared for the first time (helper v24). 12 tests differed,
# and every line shown was one of Google Test's, such as "[       OK ] chrono_test.format_tm (65 ms)"
# against "(35 ms)". The original had printed the same time on both of its runs, so its second run proved
# nothing. Under v6 the number in such a line is not compared, for a test that CTest ran. The rest of the
# line is compared, and so is every other line. The checks concerned are listed (`test_times`).
_TEST_TIMES_RULES = "google-test-times-are-not-compared-v6"
# The same comparison as v6, with one thing more. The build helper works in a folder of its own, and that
# folder has a different name on each system: /tmp/mission-control-project on Linux and
# C:\mission-control-project on Windows. On 4 December 2026 cJSON was checked from Linux x64 to Windows x64
# and all 22 of its tests ran and passed there for the first time (helper v26). 21 of them still counted as
# different: each prints the full name of its own source file with every result, and nothing else in what
# they printed differed. That folder is ours, not the project's. Under v7, for a test that CTest ran, how
# that folder is named in a line, and "\" for "/" in the file name that follows it on Windows, is not
# compared. Everything else in the line is, and so is every other line. The checks concerned are listed
# (`source_folder`) with the two folders (`folders`), so the result can be read again as it was made.
_FOLDER_RULES = "our-build-folder-is-one-place-v7"
# The same comparison as v7, with one thing more. Since helper v27 a byte of CTest's results that is not
# UTF-8 is kept as its number, and since v28 so is such a byte in what any step prints: `\x81`. Two
# different bytes then read as "\x81" against "\x82", and v4 would name that a difference only in numbers.
# It is not one a person can weigh as a number: the two machines printed different bytes. Under v8 the two
# digits of a byte kept this way are not a number. Every other number in the line is one, as before. A
# result made under v7 reads as it was made.
_BYTES_RULES = "a-kept-byte-is-not-a-number-v8"
# The same comparison as v8, with one thing more. A test that a project runs under valgrind prints
# valgrind's own report beside what the program prints. That report names the machine: the process, the
# kernel, the processor, the folders its libraries are in. On 6 December 2026 all six of xml.c's tests passed
# on Linux x64 and on Linux ARM64, two of them under valgrind for the first time, and the check stopped for
# those lines. Under v9, for a test that CTest ran, valgrind's own lines are not compared, but for one: its
# count of errors, which must be the same on both machines. What the program itself prints is compared as
# before. The checks concerned are listed (`valgrind_lines`). A result made under v8 reads as it was made.
_VALGRIND_RULES = "valgrinds-own-lines-are-not-compared-v9"
_VALGRIND_SET_ASIDE = (_VALGRIND_RULES,)
_BYTES_NOT_NUMBERS = (_BYTES_RULES, *_VALGRIND_SET_ASIDE)
_FOLDER_ONE_PLACE = (_FOLDER_RULES, *_BYTES_NOT_NUMBERS)
_TIMES_LEFT_OUT = (_TEST_TIMES_RULES, *_FOLDER_ONE_PLACE)
_SECOND_RUN = (_SELF_RULES, *_TIMES_LEFT_OUT)
_NUMBERS_SHOWN = (_NUMBERS_SHOWN_RULES, *_SECOND_RUN)
_TIMING_IGNORED = (_CMAKE_TIMING_RULES, *_NUMBERS_SHOWN)
OUTPUT_RULES = _VALGRIND_RULES
# The most a record of one test run may hold (github.wire.JUNIT_BYTES; a self-test keeps the two equal).
# Helper v23 keeps what a passing test prints up to 64 KiB, so its record can pass 256 KiB. A record made
# by an earlier helper is never larger than that, and is read as it was.
JUNIT_BYTES = 2 * 1048576

# Capture the whole prefix and only discard the numeric field. Splitting preserves the
# exact prefix, spacing, units and line endings, and cannot collide with a printed placeholder.
_CMAKE_ELAPSED = re.compile(r"(?m)^((?:-- )?(?:Configuring|Generating) done \()[0-9]+(?:\.[0-9]+)?(?=s\)(?:\r?\n|\Z))")
# One whole line of Google Test's that ends with how long something took: a test ("[       OK ] a.b (12 ms)"),
# a suite ("[----------] 7 tests from a (12 ms total)") or the whole program ("[==========] 7 tests from 1
# test suite ran. (12 ms total)"). The two groups are everything but the number.
_GTEST_TIME = re.compile(
    r"(\[(?: {7}OK |  FAILED  |  SKIPPED )\] .* \()[0-9]+( ms\))\Z" r"|(\[(?:-{10}|={10})\] .* \()[0-9]+( ms total\))\Z"
)


def case_outputs(
    stages: list, rules: Optional[str] = None, not_kept: Optional[set] = None, by_ctest: Optional[set] = None
) -> dict:
    """An observed empty output is comparable. Missing or truncated output is unknown.

    With `rules` and `not_kept`, the names of tests whose output CTest kept only in part are added
    to `not_kept`: their output cannot be compared, which is not the same as it being absent.
    With `by_ctest`, the names of the tests CTest ran are added to it.
    """
    markers = _PART_KEPT if rules in (_PARTIAL_OUTPUT_RULES, *_TIMING_IGNORED) else _PART_KEPT_BEFORE
    values = {}
    for stage in stages:
        if stage.get("phase") != "check" or stage.get("reason"):
            continue
        xml = stage.get("ctest_junit")
        if not xml:
            if "stdout" in stage and "stderr" in stage:
                values[stage["name"]] = (stage["stdout"], stage["stderr"], stage.get("exit_code"))
            continue
        if len(xml.encode()) > JUNIT_BYTES or "<!" in xml:
            continue
        try:
            cases = ElementTree.fromstring(xml).findall("testcase")
        except ElementTree.ParseError:
            continue
        for case in cases:
            node = case.find("system-out")
            output = (node.text or "") if node is not None else None
            if output is None:
                continue
            if any(marker in output.lower() for marker in markers):
                if not_kept is not None:
                    not_kept.add(case.get("name"))
                continue
            error = case.findtext("system-err") or ""
            passed = case.get("status") == "run" and all(
                case.find(name) is None for name in ("failure", "error", "skipped")
            )
            values[case.get("name")] = (output, error, 0 if passed else 1)
            if by_ctest is not None:
                by_ctest.add(case.get("name"))
    return values


def second_outputs(stages: list, rules: Optional[str] = None) -> dict:
    """What each check printed on its second run of the original (helper v24), read as its first run is.

    A second run whose output was kept only in part is left out: it proves nothing.
    """
    again = [
        dict(stage, phase="check", name=stage["name"][: -len("-again")])
        for stage in stages
        if stage.get("phase") == "repeat" and stage["name"].endswith("-again")
    ]
    return case_outputs(again, rules)


def changes_by_itself(first: tuple, again: Optional[tuple], target: tuple) -> list:
    """The first lines that show a target's output differs from the original's only where the original's own
    second run does, each as [first run, second run, target] ([] when anything else differs, or nothing does).

    The three ended the same way, and every stream that differs does so only in such places (`wire.set_aside`).
    """
    from mission_control_next.github import wire  # the rule is the build helper's too

    if again is None or first == target or not first[2] == again[2] == target[2]:
        return []
    shown: list = []
    for a, b, t in zip(first[:2], again[:2], target[:2]):
        lines = wire.set_aside(a, b, t)
        if lines is None:
            return []
        shown.extend(lines)
    return shown[: wire.SET_ASIDE_LINES]


def _same_output(left: tuple, right: tuple, rules: Optional[str]) -> bool:
    """Compare the observed streams and exit status under the run's recorded rules."""
    if left == right:
        return True
    if rules not in _TIMING_IGNORED or left[2] != right[2]:
        return False
    return all(
        a == b or isinstance(a, str) and isinstance(b, str) and _CMAKE_ELAPSED.split(a) == _CMAKE_ELAPSED.split(b)
        for a, b in zip(left[:2], right[:2])
    )


def _only_its_time_differs(left: str, right: str) -> bool:
    """Two lines of Google Test's that are the same but for how long something took."""
    a, b = left.rstrip("\r\n"), right.rstrip("\r\n")
    if left[len(a) :] != right[len(b) :]:
        return False
    x, y = _GTEST_TIME.match(a), _GTEST_TIME.match(b)
    return x is not None and y is not None and x.groups() == y.groups()


def _times_as(reference: Any, text: Any) -> Any:
    """`text`, with each of Google Test's times written as `reference` has it.

    Only where the two have the same number of lines, and only in a line that is the same in both but for
    that time. Every other line is left as it was printed, so any other difference is still there.
    """
    if not isinstance(reference, str) or not isinstance(text, str) or reference == text:
        return text
    theirs, ours = reference.splitlines(keepends=True), text.splitlines(keepends=True)
    if len(theirs) != len(ours):
        return text
    return "".join(a if a != b and _only_its_time_differs(a, b) else b for a, b in zip(theirs, ours))


# One line of valgrind's own. "==123== " begins what it reports and "--123-- " what it tells when asked to
# say more (-v); the number is the process. A line that is only the mark is one too.
_VALGRIND_LINE = re.compile(r"(?:==[0-9]+==|--[0-9]+--)(?: |\r?\n|\Z)")
# The one line of its that is compared: how many errors it found, from how many places.
_VALGRIND_ERRORS = re.compile(r"==[0-9]+== (ERROR SUMMARY: .*?)\s*\Z", re.S)


def _apart_from_valgrind(text: str) -> tuple:
    """(the lines that are not valgrind's own, how many are, what it says of its count of errors each time)."""
    own, theirs, errors = [], 0, []
    for line in text.splitlines(keepends=True):
        if not _VALGRIND_LINE.match(line):
            own.append(line)
            continue
        theirs += 1
        counted = _VALGRIND_ERRORS.match(line)
        if counted:
            errors.append(counted[1])
    return own, theirs, errors


def _valgrind_as(reference: Any, text: Any) -> Any:
    """`text`, with valgrind's own lines as `reference` has them.

    Only where both hold such lines, each says how many errors it found, and the two say the same. What the
    program itself printed is then put, line for line and as `text` has it, where `reference` has its own
    lines, so every other difference is still there. Where the two do not hold the same number of the
    program's own lines, or valgrind's counts differ, `text` is left as it was printed.
    """
    if not isinstance(reference, str) or not isinstance(text, str) or reference == text:
        return text
    theirs, _, counted_there = _apart_from_valgrind(reference)
    ours, _, counted_here = _apart_from_valgrind(text)
    # A report that does not say its count, or is on one machine only, has no count to agree on.
    if not counted_there or counted_there != counted_here or len(theirs) != len(ours):
        return text
    left = iter(ours)
    return "".join(line if _VALGRIND_LINE.match(line) else next(left) for line in reference.splitlines(keepends=True))


def _with_valgrind_of(reference: tuple, output: tuple) -> tuple:
    """What a check printed (`output`), with valgrind's own lines as `reference` printed them."""
    return (*(_valgrind_as(a, b) for a, b in zip(reference[:2], output[:2])), *output[2:])


def _with_times_of(reference: tuple, output: tuple) -> tuple:
    """What a check printed (`output`), with Google Test's times as `reference` printed them."""
    return (*(_times_as(a, b) for a, b in zip(reference[:2], output[:2])), *output[2:])


# What may follow the folder in one printed file name: anything but white space and the characters a
# Windows file name cannot hold. A name with a space in it ends early, and the rest is compared as it is.
_NAME_AFTER_FOLDER = r'([^\s:*?"<>|]*)'


def _folder_pattern(folder: Any) -> Any:
    """What finds the build helper's folder in something a program printed, with the name that follows it.

    `folder` is as a run's request names it, with "/" between its parts ("C:/mission-control-project").
    On Windows a program may print it with either slash and the drive letter in either case. On other
    systems it is found only as it is written. "…-project2" is another folder and is not found.
    """
    if not isinstance(folder, str) or not folder.strip("/"):
        return None
    if re.match(r"[A-Za-z]:/", folder):
        found = "[%s%s]:" % (folder[0].lower(), folder[0].upper())
        found += "".join(r"[\\/]" if c == "/" else re.escape(c) for c in folder[2:])
        return re.compile(found + r"(?![\w.\-])" + _NAME_AFTER_FOLDER), True
    return re.compile(re.escape(folder) + r"(?![\w.\-])" + _NAME_AFTER_FOLDER), False


def _apart_from_folder(line: str, found: Any) -> tuple:
    """A printed line as the text around each place it names the folder, each such place as it was written,
    and the file name after the folder in each, with "/" between its parts.

    Nothing is written in the folder's place, so no word a program prints can be taken for it.
    """
    pattern, windows = found
    around, written, names, at = [], [], [], 0
    for place in pattern.finditer(line):
        around.append(line[at : place.start()])
        written.append(place.group(0))
        names.append(place.group(1).replace("\\", "/") if windows else place.group(1))
        at = place.end()
    around.append(line[at:])
    return around, written, names


def _folder_as(reference: Any, text: Any, found: tuple) -> Any:
    """`text`, with the build helper's folder written as `reference` has it.

    Only where the two have the same number of lines, and only in a line that names the folder as often as
    the reference's line does, with the same file name after it each time. Everything around those places is
    left as it was printed, and so is every other line, so any other difference is still there.
    """
    if not isinstance(reference, str) or not isinstance(text, str) or reference == text:
        return text
    theirs, ours = reference.splitlines(keepends=True), text.splitlines(keepends=True)
    if len(theirs) != len(ours):
        return text

    def as_there(a: str, b: str) -> str:
        if a == b:
            return b
        around, _, here = _apart_from_folder(b, found[1])
        _, written, there = _apart_from_folder(a, found[0])
        if not here or here != there:
            return b
        return "".join(text + place for text, place in zip(around, [*written, ""]))

    return "".join(as_there(a, b) for a, b in zip(theirs, ours))


def _with_folder_of(reference: tuple, output: tuple, folders: tuple) -> tuple:
    """What a check printed (`output`), with the build helper's folder as `reference` printed it."""
    return (*(_folder_as(a, b, folders) for a, b in zip(reference[:2], output[:2])), *output[2:])


_NUMBER = re.compile(r"[0-9]+(?:\.[0-9]+)?")
# v8: a number does not begin inside a byte kept as its number (`\x81`, two digits of sixteen after `\x`).
_NUMBER_OUTSIDE_A_KEPT_BYTE = re.compile(r"(?<!\\x)(?<!\\x[0-9a-f])[0-9]+(?:\.[0-9]+)?")
NUMBER_LINES = 3


def numbers_only(left: tuple, right: tuple, rules: Optional[str] = None) -> list:
    """The first lines that differ, when two outputs differ only in the numbers they print ([] otherwise).

    Exit status equal, the same lines in the same order, and each line the same once every number in it
    is set aside. Only lines are given back, at most three, each cut to 160 characters. Under v8 a byte
    kept as its number is not a number.
    """
    number = _NUMBER_OUTSIDE_A_KEPT_BYTE if rules in _BYTES_NOT_NUMBERS else _NUMBER
    if left == right or left[2] != right[2]:
        return []
    lines = []
    for a, b in zip(left[:2], right[:2]):
        if a == b:
            continue
        if not isinstance(a, str) or not isinstance(b, str):
            return []
        first, second = a.splitlines(keepends=True), b.splitlines(keepends=True)
        if len(first) != len(second):
            return []
        for x, y in zip(first, second):
            if x == y:
                continue
            if number.split(x) != number.split(y):
                return []
            lines.append([x.rstrip("\r\n")[:160], y.rstrip("\r\n")[:160]])
    return lines[:NUMBER_LINES]


def compare_outputs(
    left: dict,
    right: dict,
    names: list,
    not_kept: Optional[set] = None,
    *,
    rules: Optional[str] = None,
    again: Optional[dict] = None,
    by_ctest: Optional[set] = None,
    folders: Any = None,
) -> dict:
    """Which checks printed something different, and which could not be compared.

    `not_kept` names tests whose output was kept only in part on either machine. They are listed
    as such: whether each passed is still compared, what it printed is not, and they do not count
    as missing. The key appears only when there are any.

    `again` is what each check printed on the original's second run (`second_outputs`). Under v5 a check that
    differs only where the original differs from itself is listed under `changes_by_itself`, not as different.

    `by_ctest` names the tests CTest ran on the target (`case_outputs`). Under v6 the times Google Test
    prints for such a test are not compared, and a test in which they differed is listed under `test_times`.

    `folders` names the folder the build helper worked in on the original and on the target, as each run's
    request has it. Under v7 how that folder is named in a line of such a test is not compared, and a test
    in which it differed is listed under `source_folder`, with `folders`.

    Under v9 valgrind's own lines in what such a test printed are not compared, but for its count of errors,
    and a test in which they differed is listed under `valgrind_lines`.
    """
    partly = [name for name in names if name in (not_kept or ())]
    missing = [name for name in names if (name not in left or name not in right) and name not in partly]
    timed = []
    foldered = []
    under_valgrind = []
    found = None
    if rules in _FOLDER_ONE_PLACE and isinstance(folders, (list, tuple)) and len(folders) == 2:
        found = tuple(_folder_pattern(folder) for folder in folders)
        found = found if all(found) else None
    if rules in _TIMES_LEFT_OUT and by_ctest:
        right = dict(right)
        for name in names:
            if name not in by_ctest or name not in left or name not in right:
                continue
            if rules in _VALGRIND_SET_ASIDE:
                # First of the three: it puts the lines back in step, which the two after it need.
                target = _with_valgrind_of(left[name], right[name])
                if target != right[name]:
                    under_valgrind.append(name)
                    right[name] = target
            if found:
                target = _with_folder_of(left[name], right[name], found)
                if target != right[name]:
                    foldered.append(name)
                    right[name] = target
            target = _with_times_of(left[name], right[name])
            if target != right[name]:
                timed.append(name)
                right[name] = target
    different = [
        name for name in names if name in left and name in right and not _same_output(left[name], right[name], rules)
    ]
    by_itself = {}
    if rules in _SECOND_RUN and again:
        for name in different:
            lines = changes_by_itself(left[name], again.get(name), right[name])
            if lines:
                by_itself[name] = lines
        different = [name for name in different if name not in by_itself]
    result = dict(complete=bool(names) and not missing, different=different, missing=missing)
    if partly:
        result["not_kept"] = partly
    if by_itself:
        result["changes_by_itself"] = by_itself
    if timed:
        result["test_times"] = timed
    if foldered:
        result["source_folder"] = foldered
        result["folders"] = list(folders)
    if under_valgrind:
        result["valgrind_lines"] = under_valgrind
    if rules in _NUMBERS_SHOWN:
        shown = {name: numbers_only(left[name], right[name], rules) for name in different}
        if any(shown.values()):
            result["numbers_only"] = {name: lines for name, lines in shown.items() if lines}
    if rules:
        result["rules"] = rules
    return result


def _said_of_itself(proof: dict, original_name: str, target_name: str) -> str:
    """One sentence, with a space after it, for a result that set aside what the original prints differently by
    itself ("" for any other result, so every other detail reads as it did)."""
    by_itself = proof.get("changes_by_itself") or {}
    if not by_itself:
        return ""
    name, lines = next(iter(by_itself.items()))
    first, again, there = (text.strip() for text in lines[0])
    more = f" and {len(by_itself) - 1} more" if len(by_itself) > 1 else ""
    return (
        f"Part of what {name}{more} printed changes from one run to the next on {original_name} itself "
        f"(“{first}”, then “{again}”; {target_name} printed “{there}”). That part was not compared. "
    )


def _said_of_times(proof: dict) -> str:
    """One sentence, with a space after it, for a result that left Google Test's own times out ("" for any
    other result, so every other detail reads as it did)."""
    timed = proof.get("test_times") or []
    if not timed:
        return ""
    more = f" and {len(timed) - 1} more" if len(timed) > 1 else ""
    return (
        f"Google Test prints how long each test took. Those times differed in {timed[0]}{more} and were not compared. "
    )


def _said_of_folder(proof: dict) -> str:
    """One sentence, with a space after it, for a result that read the build helper's folder as one place
    ("" for any other result, so every other detail reads as it did)."""
    named = proof.get("source_folder") or []
    if not named:
        return ""
    more = f" and {len(named) - 1} more" if len(named) > 1 else ""
    return (
        f"{named[0]}{more} printed the name of the folder the build ran in, which is a different folder on each "
        "machine. That name was not compared. "
    )


def _said_of_valgrind(proof: dict) -> str:
    """One sentence, with a space after it, for a result that set valgrind's own lines aside ("" for any other
    result, so every other detail reads as it did)."""
    named = proof.get("valgrind_lines") or []
    if not named:
        return ""
    more = f" and {len(named) - 1} more" if len(named) > 1 else ""
    return (
        f"{named[0]}{more} ran under valgrind, whose own report names the machine it ran on. That report was "
        "not compared, but for its count of errors, which is the same on both. "
    )


def describe(
    root: Any, original_key: Any, revision: Any, runs: Any, imported: Any, target_decision: Any, changed: Any
) -> dict:
    """Explain what can be concluded from the original and target check results."""
    original_name = platform_name(original_key)
    target_name = platform_name(root.get("target"))
    provider = "Claude" if root.get("provider") == "claude" else "Codex"
    detail = "The ZIP contains " + (provider + "’s changes." if changed else "the original source.")
    original = next(
        (
            r
            for r in reversed(runs)
            if r.get("label") == "Original baseline"
            and r.get("authenticated")
            and r.get("source_revision") == root.get("revision_id")
        ),
        None,
    )
    target = next(
        (
            r
            for r in reversed(runs)
            if r.get("label") == "Target tests" and r.get("authenticated") and r.get("source_revision") == revision
        ),
        None,
    )
    baseline = (
        check_statuses(original)
        if original
        else [
            dict(name=c["name"], status="Passed" if c["result"] in ("Passed", "Exit 0") else c["result"])
            for c in (imported or {}).get("cases", [])
        ]
    )
    original_passes = sum(c["status"] == "Passed" for c in baseline)
    original_phrase = f"{original_passes}/{len(baseline)} checks passed on {original_name}" if baseline else ""
    status = "Unconfirmed"
    proof = None
    matched = False
    if target is None:
        if target_decision == "skip_tests":
            status = "Skipped"
            if changed:
                heading = target_name + " checks haven’t run"
                if original_phrase:
                    detail += " " + original_phrase + "."
            else:
                phrase = target_name + " testing skipped" if original_phrase else target_name + " checks haven’t run"
                heading = " · ".join(p for p in (original_phrase, phrase) if p)
        else:
            heading = " · ".join(p for p in (original_phrase, target_name + " result unconfirmed") if p)
    else:
        actual = check_statuses(target)
        names = [c["name"] for c in actual]
        passed = sum(c["status"] == "Passed" for c in actual)
        checks_passed = bool(actual) and passed == len(actual)
        status = (
            "Passed" if checks_passed else "Failed" if any(c["status"] == "Failed" for c in actual) else "Unconfirmed"
        )
        if not actual:
            built = any(
                s.get("name") == "build" and s.get("exit_code") == 0 and not s.get("reason")
                for s in target.get("stages", [])
            )
            failed = any(
                s.get("phase") == "build" and s.get("exit_code") not in (None, 0) for s in target.get("stages", [])
            )
            heading = (
                "Build failed on " if failed else "Built on " if built else "Execution incomplete on "
            ) + target_name
            status = "Failed" if failed else "Unconfirmed"
        else:
            # Read the outputs by the rules the result was made under, so a saved run reads as it did.
            rules = (target.get("output_comparison") or {}).get("rules")
            partly: Optional[set] = set() if rules else None
            left = case_outputs(original.get("stages", []), rules, partly) if original else {}
            if imported:
                left.update(
                    {
                        c["name"]: (c["stdout"], c.get("stderr", ""), c.get("exit_code", 0))
                        for c in imported.get("cases", [])
                        if "stdout" in c
                    }
                )
            by_ctest: set = set()
            right = case_outputs(target.get("stages", []), rules, partly, by_ctest)
            again = second_outputs(original.get("stages", []), rules) if original and rules in _SECOND_RUN else None
            # The two folders are kept with a result that needed them, so it reads as it was made.
            folders = (target.get("output_comparison") or {}).get("folders")
            proof = compare_outputs(
                left, right, names, partly, rules=rules, again=again, by_ctest=by_ctest, folders=folders
            )
            comparison = target.get("comparison") or {}
            if (
                checks_passed
                and target.get("matched")
                and comparison.get("matched")
                and proof["complete"]
                and not proof["different"]
            ):
                matched = True
                heading = (
                    f"All {len(names)} checks matched on {target_name}"
                    if len(names) != 1
                    else f"One check matched on {target_name}"
                )
            elif proof["different"]:
                heading = proof["different"][0] + " differed on " + target_name
                name = proof["different"][0]
                lines = (proof.get("numbers_only") or {}).get(name)
                if lines:
                    # Only for a result made under v4: the lines that differ, not the start of each output.
                    detail = (
                        f"Only numbers differ. {original_name} printed “{lines[0][0].strip()}”; "
                        f"{target_name} printed “{lines[0][1].strip()}”. " + detail
                    )
                else:
                    detail = (
                        f'{original_name} returned {left[name][0].strip()[:140] or "(empty)"}. {target_name} returned {right[name][0].strip()[:140] or "(empty)"}. '
                        + detail
                    )
            elif checks_passed:
                heading = f"{passed}/{len(actual)} target checks passed on {target_name}"
            else:
                heading = f"{passed}/{len(actual)} checks passed on {target_name}"
            detail = (
                _said_of_itself(proof, original_name, target_name)
                + _said_of_times(proof)
                + _said_of_folder(proof)
                + _said_of_valgrind(proof)
                + detail
            )
    return dict(
        heading=heading,
        detail=detail,
        matched=matched,
        target_status=status,
        original_passed=original_passes,
        original_count=len(baseline),
        output_comparison=proof,
    )

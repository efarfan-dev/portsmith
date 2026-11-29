"""What a real repository needs before it can be planned like one of the examples.

Two things, both decided from the saved files alone:

* Hidden and settings files (`.github/`, `.gitignore`, `.clang-format`) are left out of what is
  sent to the build machine, and listed, so they no longer stop the whole project. Data files
  travel as they are, text or not: a test may read them.
* A library's tests, declared through its own helper functions and switched on by its own option,
  are read (see cmake_reading), its test program becomes the program that is built and run, and
  the option is turned on for the build. Each of these is written into the plan as a note.
"""

from pathlib import PurePosixPath
import re
from typing import Any, Optional

import mission_control_next.file_handling.policy as file_policy
from mission_control_next.baseline_creation import cmake_reading

PART = r"[A-Za-z0-9_][A-Za-z0-9_.+ -]{0,63}"  # the same rule as wire.path
TARGET = r"[A-Za-z_][A-Za-z0-9_.-]{0,79}"  # the same rule as wire.configuration has for a target
BUILD_KINDS = ("source", "header", "module", "included_implementation", "build_file", "dependency_manifest")


# Each reason a file stays behind, for one file and for several.
MANY = {
    "hidden or settings file": ("hidden or settings file", "hidden or settings files"),
    "name the build machine does not accept": (
        "file with a name the build machine does not accept",
        "files with names the build machine does not accept",
    ),
}


def stays_behind(name: str) -> Optional[str]:
    """Why a file is not sent to the build machine, or None when it is sent."""
    parts = PurePosixPath(name).parts
    if any(part.startswith(".") for part in parts) or parts[-1] == "auth.json":
        return "hidden or settings file"
    if file_policy.classify(name).get("kind") in BUILD_KINDS:
        return None  # a file the build may read is never dropped quietly; the build rules decide
    if len(name) > 180 or not all(re.fullmatch(PART, part) for part in parts):
        return "name the build machine does not accept"
    return None


def leave_out(files: dict[str, bytes], mapping: dict[str, str]) -> list[dict[str, str]]:
    """Remove the files that stay behind from both tables and say which, and why."""
    left = []
    for name in sorted(files):
        reason = stays_behind(name)
        if reason:
            left.append({"path": name, "reason": reason})
            del files[name]
            del mapping[name]
    return left


def left_out_note(left: list[dict[str, str]]) -> str:
    """Explain which files the proposed build leaves out and what that omission means."""
    groups: dict[str, list[str]] = {}
    for row in left:
        groups.setdefault(row["reason"], []).append(row["path"])
    parts = [
        "%d %s (%s%s)"
        % (len(paths), MANY[reason][len(paths) > 1], ", ".join(paths[:3]), ", …" if len(paths) > 3 else "")
        for reason, paths in groups.items()
    ]
    return (
        "Left out of the build, because a build does not read them: "
        + "; ".join(parts)
        + ". If the build does need one of them it will fail and say so."
    )


def _programs_not_built(reading: Any, named: list) -> dict[str, list[str]]:
    """{program: [tests that run it]} for tests whose command is a plain program name the project does not build.

    xml.c runs two of its tests under valgrind, which the build machines do not have; those two failed the
    whole baseline until they were taken out. A path, a name still holding `${...}` and CMake's own
    `$<...>` are not plain names: a script in the project travels with it, and the rest is not known here.
    """
    found: dict[str, list[str]] = {}
    for test in named:
        program, name = cmake_reading.test_program(test["arguments"]), cmake_reading.test_name(test["arguments"])
        if program and name and program not in reading.executables and re.fullmatch(r"[A-Za-z0-9_.+-]{1,64}", program):
            found.setdefault(program, []).append(name)
    return found


def here_only(declarations: list, library: dict) -> list:
    """The tests the plain inspection listed, without those the build files build only for another system."""
    elsewhere = set(library.get("elsewhere", []))
    if not elsewhere:
        return declarations
    return [
        d for d in declarations if d["system"] != "ctest" or cmake_reading.test_name(d["arguments"]) not in elsewhere
    ]


def _test_programs(reading: Any, named: list) -> list[str]:
    """The programs the project builds that its tests run, when there are several: the one built under
    the fewest conditions first, so the one kept for analysis is the likeliest to exist on every machine.

    A test that runs something the project does not build (CMake itself, a script) names no program
    here; it still runs with the rest of the suite.
    """
    order: list[str] = []
    for test in named:
        program = cmake_reading.test_program(test["arguments"])
        if program and program in reading.executables and program not in order and re.fullmatch(TARGET, program):
            order.append(program)
    if len(order) < 2:
        return []
    return sorted(order, key=lambda name: (len(reading.executables[name]["conditions"]), order.index(name)))


# What CMake's own names for the system say about a machine. Anything else in a condition is not decided here.
SYSTEMS = {"WIN32": ("windows",), "UNIX": ("linux", "macos"), "APPLE": ("macos",), "LINUX": ("linux",)}


def built_for(conditions: list[str], system: Optional[str]) -> bool:
    """False only when the build files plainly build this for another system: under `if(WIN32)` on Linux,
    under its `else()` on Windows. A condition that is anything but one of CMake's names for the system,
    alone or negated, is not decided, and the test counts as built."""
    for text in conditions:
        found = re.fullmatch(r"(?i:not)\s*\(?\s*([A-Z0-9]+)\s*\)?|([A-Z0-9]+)", text.strip())
        name = found and (found[1] or found[2])
        if system and name in SYSTEMS and (system in SYSTEMS[name]) == bool(found and found[1]):
            return False
    return True


def library_tests(
    files: dict[str, bytes],
    declarations: list,
    literal_targets: list,
    chosen_target: Any,
    system: Optional[str] = None,
    target_system: Optional[str] = None,
) -> dict:
    """What reading the build files adds to a plan. Empty when it adds nothing.

    elsewhere:    tests the build files do not build for `system`, or for `target_system` when it is given:
                  a test one of the two machines does not have cannot be compared, so it is not a check.
    declarations: tests found by following helper functions that the plain inspection did not list.
    options:      the project's own switches to turn on so those tests are built.
    program:      the test program, when the project has no single literal executable.
    test_program: its name, when the build files show it is built only together with the tests.
    notes:        one sentence for each of the above, for the person reviewing the plan.
    """
    try:
        reading = cmake_reading.read(files)
    except (ValueError, IndexError, KeyError, TypeError, RecursionError):
        return {}
    if reading is None:
        return {}
    listed = {cmake_reading.test_name(d["arguments"]) for d in declarations if d["system"] == "ctest"}
    named = [t for t in reading.tests if cmake_reading.test_name(t["arguments"])]
    here = [
        name
        for t in named
        for name in [cmake_reading.test_name(t["arguments"])]
        if name and not built_for(t["conditions"], system)
    ]
    # Built for this system and not for the one the check is against: mio's Windows tests, checked against Linux.
    there = [
        name
        for t in named
        for name in [cmake_reading.test_name(t["arguments"])]
        if name and name not in here and target_system and not built_for(t["conditions"], target_system)
    ]
    elsewhere = here + there
    named = [t for t in named if cmake_reading.test_name(t["arguments"]) not in elsewhere]
    extra, seen = [], set(listed)
    for test in named:
        name = cmake_reading.test_name(test["arguments"])
        if name not in seen:
            seen.add(name)
            extra.append({k: test[k] for k in ("path", "line", "system", "arguments")})
    result: dict[str, Any] = {"notes": []}
    if elsewhere:
        result["elsewhere"] = elsewhere
    if here:
        result["notes"].append(
            "%d test%s built only for another system (%s). %s not exist on this one, so %s not among the checks."
            % (
                len(here),
                " is" if len(here) == 1 else "s are",
                ", ".join(here[:8]),
                "It does" if len(here) == 1 else "They do",
                "it is" if len(here) == 1 else "they are",
            )
        )
    if there:
        result["notes"].append(
            "%d test%s built for this system and not for the one being checked against (%s). There is nothing "
            "there to compare %s with, so %s not among the checks."
            % (
                len(there),
                " is" if len(there) == 1 else "s are",
                ", ".join(there[:8]),
                "it" if len(there) == 1 else "them",
                "it is" if len(there) == 1 else "they are",
            )
        )
    if extra:
        result["declarations"] = extra
        result["notes"].append(
            "%d more test%s declared through the project's own helper functions; read from its build files."
            % (len(extra), " is" if len(extra) == 1 else "s are")
        )
    needed = _programs_not_built(reading, named)
    if needed:
        tests = sum(len(names) for names in needed.values())
        result["notes"].append(
            "%d test%s a program the build files do not show being built (%s). If the build machine does not have "
            "it, %s there, and can be taken out of the checks: %s."
            % (
                tests,
                " runs" if tests == 1 else "s run",
                ", ".join(sorted(needed)),
                "that test fails" if tests == 1 else "those tests fail",
                ", ".join(name for program in sorted(needed) for name in needed[program][:8]),
            )
        )
    conditions = [c for t in named for c in t["conditions"]]
    programs = {cmake_reading.test_program(t["arguments"]) for t in named}
    program = programs.pop() if len(programs) == 1 else None
    several = [] if program else _test_programs(reading, named)
    if several:
        program = several[0]
    built = reading.executables.get(program) if program else None
    # A project with one named product keeps that product, even when its tests run another program.
    selected = chosen_target or (literal_targets[0] if len(literal_targets) == 1 else program)
    if isinstance(selected, str) and (selected_build := reading.executables.get(selected)):
        output = cmake_reading.runtime_executable(selected, selected_build)
        if output is None:
            result["program"] = {"target": selected}
            result["runtime_question"] = (
                f"Where does CMake write the {selected} executable relative to the build folder "
                f"({selected_build['path']})?"
            )
        elif output != selected or (not chosen_target and len(literal_targets) != 1):
            result["program"] = {"target": selected, "executable": output}
    if program and built and not chosen_target and len(literal_targets) != 1:
        if several:
            result["programs"] = several
            result["notes"].append(
                "The project's tests run through %d test programs (%s). Each is built and run on every machine its "
                "build files build it for; %s is the one kept for analysis."
                % (len(several), ", ".join(several[:8]), program)
            )
        else:
            result["notes"].append(
                "The project's tests run through its test program, %s; that is what is checked." % program
            )
    if program and built and (several or set(built["conditions"]) & set(conditions)):
        # Built only when the tests are, or one of several programs the tests run: a test runner,
        # not the project's product, so it is checked through the tests and not with made-up inputs.
        result["test_program"] = program
    if built:
        conditions += built["conditions"]
    on, unread = cmake_reading.switches(reading, conditions)
    if on and len(on) <= 16:
        result["options"] = sorted(on)
        result["notes"].append(
            "Turned on the project's own switch %s for this build: its tests are only built when it is on."
            % ", ".join(v.split("=")[0] for v in sorted(on))
        )
    if unread:
        result["notes"].append(
            "Some tests sit behind a condition that a switch cannot meet (%s); they may not be built."
            % "; ".join(sorted(set(unread))[:3])
        )
    return result if len(result) > 1 or result["notes"] else {}  # "notes" alone, and empty, adds nothing

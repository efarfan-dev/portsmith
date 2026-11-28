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


def library_tests(files: dict[str, bytes], declarations: list, literal_targets: list, chosen_target: Any) -> dict:
    """What reading the build files adds to a plan. Empty when it adds nothing.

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
    extra, seen = [], set(listed)
    for test in named:
        name = cmake_reading.test_name(test["arguments"])
        if name not in seen:
            seen.add(name)
            extra.append({k: test[k] for k in ("path", "line", "system", "arguments")})
    result: dict[str, Any] = {"notes": []}
    if extra:
        result["declarations"] = extra
        result["notes"].append(
            "%d more test%s declared through the project's own helper functions; read from its build files."
            % (len(extra), " is" if len(extra) == 1 else "s are")
        )
    conditions = [c for t in named for c in t["conditions"]]
    programs = {cmake_reading.test_program(t["arguments"]) for t in named}
    program = programs.pop() if len(programs) == 1 else None
    built = reading.executables.get(program) if program else None
    # Only when the build files name no single program outright. A project that does name one keeps
    # it: Thermal Drift's tests run a small checking program, yet the product is thermal_drift.
    if program and built and not chosen_target and len(literal_targets) != 1:
        folder = built["folder"]
        result["program"] = {"target": program, "executable": (folder + "/" if folder else "") + program}
        result["notes"].append(
            "The project's tests run through its test program, %s; that is what is checked." % program
        )
    if program and built and set(built["conditions"]) & set(conditions):
        # Built only when the tests are: a test runner, not the project's product.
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

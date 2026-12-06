"""What a real repository needs before it can be planned like one of the examples.

Six things, all decided from the saved files alone:

* Hidden and settings files (`.github/`, `.gitignore`, `.clang-format`) are left out of what is
  sent to the build machine, and listed, so they no longer stop the whole project. Data files
  travel as they are, text or not: a test may read them.
* A library's tests, declared through its own helper functions and switched on by its own option,
  are read (see cmake_reading), its test program becomes the program that is built and run, and
  the option is turned on for the build.
* A test program the project builds but never lists in CTest is run as it is, when there is
  exactly one and the project keeps its tests in files of their own.
* A Conan recipe that asks for no packages only says how to publish the library. It is read as
  data, never run, and left out of the build.
* CMake's preset files hold saved settings that a person picks by name. Our build picks none, so
  they are left out too.
* A test in a build file that the project's own build never reads does not exist in that build. A
  test behind a switch that needs an outside package is not built, because the switch stays off.

Each of these is written into the plan as a note. Anything that is not plain is left alone, and
the plan stops and says what is missing.
"""

import ast

from pathlib import PurePosixPath
import posixpath
import re
from typing import Any, Optional

import mission_control_next.file_handling.policy as file_policy
from mission_control_next.baseline_creation import cmake_reading
from mission_control_next.github import wire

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
    "Conan recipe that asks for no packages": (
        "Conan recipe that asks for no packages",
        "Conan recipes that ask for no packages",
    ),
    "saved CMake settings (presets)": (
        "file of saved CMake settings (presets)",
        "files of saved CMake settings (presets)",
    ),
}
PRESETS = ("CMakePresets.json", "CMakeUserPresets.json")
RECIPE = "conanfile.py"
RECIPE_BYTES = 65536
# How a recipe asks for other packages, by any of the names Conan 1 and 2 give it.
ASKS = re.compile(r"(?:\w+_)?requires(?:_\w+)?|(?:\w+_)?requirements|__\w+")
# Python's own ways to run text as code, or to reach a name without writing it.
REACHES = frozenset("exec eval compile setattr getattr vars globals locals type open input".split())


def asks_for_no_packages(raw: bytes) -> bool:
    """True only when a Conan recipe, read as data and never run, plainly asks for no other package.

    It must be ordinary classes built on ConanFile and nothing else, must import only Conan and `os`,
    and must not name any of Conan's ways to ask for a package, even inside text. A recipe that
    reaches for anything that could add one while it runs is not plain, and the answer is False.
    """
    if len(raw) > RECIPE_BYTES:
        return False
    try:
        tree = ast.parse(raw)
        classes = 0
        for node in ast.walk(tree):
            names: list[Any] = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
                if any(name.split(".")[0] not in ("conan", "conans", "os") for name in names):
                    return False
            elif isinstance(node, ast.ImportFrom):
                names = [alias.name for alias in node.names]
                if node.level or (node.module or "").split(".")[0] not in ("conan", "conans", "os") or "*" in names:
                    return False
            elif isinstance(node, ast.ClassDef):
                classes += 1
                if node.keywords or node.decorator_list or len(node.bases) != 1:
                    return False
                parent = node.bases[0]
                if not isinstance(parent, ast.Name) or parent.id != "ConanFile":
                    return False
            elif isinstance(node, ast.Name) and node.id in REACHES:
                return False
            for field in ("id", "attr", "name", "arg", "asname"):
                names.append(getattr(node, field, None))
            if isinstance(node, ast.Constant):
                names.append(node.value)
            if any(isinstance(name, str) and ASKS.fullmatch(name) for name in names):
                return False
        return classes == 1
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return False


def stays_behind(name: str, raw: Optional[bytes] = None) -> Optional[str]:
    """Why a file is not sent to the build machine, or None when it is sent.

    A Conan recipe is decided by what is in it, so it only ever stays behind when `raw` is given.
    """
    parts = PurePosixPath(name).parts
    if parts[-1] == RECIPE and raw is not None and asks_for_no_packages(raw):
        return "Conan recipe that asks for no packages"
    if any(part.startswith(".") for part in parts) or parts[-1] == "auth.json":
        return "hidden or settings file"
    if name in PRESETS:
        return "saved CMake settings (presets)"  # only read when a build names one of them; ours never does
    if file_policy.classify(name).get("kind") in BUILD_KINDS:
        return None  # a file the build may read is never dropped quietly; the build rules decide
    if len(name) > 180 or not all(re.fullmatch(PART, part) for part in parts):
        return "name the build machine does not accept"
    return None


def recipes_only_publish(files: dict[str, bytes]) -> bool:
    """True when every Conan recipe asks for nothing, no package list sits beside them, and no build file uses Conan.

    A recipe's own `test_package` folder tries out the published package; the project's build never enters it.
    """
    recipes = [name for name in files if PurePosixPath(name).name == RECIPE]
    if not recipes or any(PurePosixPath(n).name in wire.DEPENDENCY_MANIFESTS and n not in recipes for n in files):
        return False
    trials = {posixpath.join(posixpath.dirname(name), "test_package") for name in recipes}
    for name, raw in files.items():
        path = PurePosixPath(name)
        if path.name != "CMakeLists.txt" and path.suffix.lower() != ".cmake":
            continue
        if b"conan" in raw.lower() and posixpath.dirname(name) not in trials:
            return False
    return all(asks_for_no_packages(files[name]) for name in recipes)


def leave_out(files: dict[str, bytes], mapping: dict[str, str]) -> list[dict[str, str]]:
    """Remove the files that stay behind from both tables and say which, and why."""
    left = []
    recipes = recipes_only_publish(files)
    for name in sorted(files):
        reason = stays_behind(name, files[name] if recipes else None)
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
        program = cmake_reading.test_program(test["arguments"], reading.executables, test.get("binary"))
        name = cmake_reading.test_name(test["arguments"])
        if program and name and program not in reading.executables and re.fullmatch(r"[A-Za-z0-9_.+-]{1,64}", program):
            found.setdefault(program, []).append(name)
    return found


def here_only(declarations: list, library: dict) -> list:
    """The tests the plain inspection listed, without those the build files build only for another system."""
    elsewhere, apart = set(library.get("elsewhere", [])), library.get("apart", [])
    if not elsewhere and not apart:
        return declarations
    return [
        d
        for d in declarations
        if d["system"] != "ctest" or cmake_reading.test_name(d["arguments"]) not in elsewhere and d["path"] not in apart
    ]


def _separate_projects(reading: Any) -> set[str]:
    """Folders that a test builds as a project of its own (ctest --build-and-test <folder>) and that the project's
    own build never reads: magic_enum's test/installed_module, whose own test was planned as a check on
    3 December although nothing but that one test ever builds it. Read from the top folder and from the
    test's own folder, since this reader does not follow CMAKE_CURRENT_SOURCE_DIR into a folder."""
    folders = set()
    for test in reading.tests:
        arguments = test["arguments"]
        if "--build-and-test" not in arguments or arguments.index("--build-and-test") + 1 >= len(arguments):
            continue
        source = arguments[arguments.index("--build-and-test") + 1]  # one with a variable left in names no file
        for folder in {
            posixpath.normpath(source),
            posixpath.normpath(posixpath.join(posixpath.dirname(test["path"]), source)),
        }:
            build = folder + "/CMakeLists.txt"
            if not folder.startswith("..") and build in reading.files and build not in reading.included:
                folders.add(folder)
    return folders


def _apart(reading: Any, declarations: list, places: dict[str, str]) -> list[dict]:
    """Listed tests in build files that the project's own build never reads, such as a separate project that
    tries out the installed library. Unless every build file this one brings in was read, only those in a
    folder another test builds as a project of its own. A test that is also in the project's own build counts
    as that one. `places` gives the saved name of each file."""
    separate = {places.get(f + "/CMakeLists.txt", f + "/CMakeLists.txt") for f in _separate_projects(reading)}
    read = {places.get(name, name) for name in reading.included}
    ours = set(places.values()) if places else set(reading.files)
    built = {cmake_reading.test_name(test["arguments"]) for test in reading.tests} - {None}
    return [
        d
        for d in declarations
        if d["system"] == "ctest"
        and d["path"] in ours
        and d["path"] not in read
        and (not reading.partial or d["path"] in separate)
        and cmake_reading.test_name(d["arguments"]) not in built
    ]


def _behind_packages(reading: Any, named: list, outside: set[str]) -> dict[str, tuple[str, list[str]]]:
    """{switch: (package, [its tests])} for tests that are only built with a switch that is off by default and
    that needs an outside package. Empty when that would leave no test at all: then the package is what is
    missing, and the plan says so."""
    found: dict[str, tuple[str, list[str]]] = {}
    for package, conditions in reading.packages:
        switch = next((c for c in reversed(conditions) if reading.options.get(c) is False), None)
        if package in outside and switch and switch not in found:
            names = [cmake_reading.test_name(t["arguments"]) or "" for t in named if switch in t["conditions"]]
            if names:
                found[switch] = (package, names)
    left = {name for _, names in found.values() for name in names}
    return found if any(cmake_reading.test_name(t["arguments"]) not in left for t in named) else {}


def _test_programs(reading: Any, named: list) -> list[str]:
    """The programs the project builds that its tests run, when there are several: the one built under
    the fewest conditions first, so the one kept for analysis is the likeliest to exist on every machine.

    A test that runs something the project does not build (CMake itself, a script) names no program
    here; it still runs with the rest of the suite.
    """
    order: list[str] = []
    for test in named:
        program = cmake_reading.test_program(test["arguments"], reading.executables, test.get("binary"))
        if program and program in reading.executables and program not in order and re.fullmatch(TARGET, program):
            order.append(program)
    if len(order) < 2:
        return []
    return sorted(order, key=lambda name: (len(reading.executables[name]["conditions"]), order.index(name)))


# A project's own switch for running its tests under valgrind (jansson's JANSSON_TEST_WITH_VALGRIND).
VALGRIND = re.compile(r"[A-Za-z0-9_]*(?:VALGRIND|MEMCHECK)[A-Za-z0-9_]*")


def valgrind_switch(reading: Any, conditions: list[str]) -> bool:
    """True when a test is built only under the project's own valgrind switch, declared and off by default."""
    return any(VALGRIND.fullmatch(c) and reading.options.get(c) is False for c in conditions)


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


# The CMake generator the build helper uses on each system (github/wire.py): Ninja on Windows, Makefiles elsewhere.
GENERATOR = re.compile(r"(NOT\s+)?(?:\$\{)?CMAKE_GENERATOR\}?\s+(STREQUAL|MATCHES)\s+([A-Za-z0-9|^$.()]{1,80})")


def generator_built(conditions: list[str], system: Optional[str]) -> bool:
    """False only when a condition is a plain `A AND B ...` and one part asks for a CMake generator the build
    helper does not use on `system`. magic_enum builds two module tests only with Ninja; on Linux, where the
    helper uses Makefiles, they were planned as checks that could never run."""
    if not system:
        return True
    used = "Ninja" if system == "windows" else "Unix Makefiles"
    for text in conditions:
        if " OR " in text or "(" in text.replace("(?", ""):
            continue
        for part in text.split(" AND "):
            found = GENERATOR.fullmatch(part.strip())
            if not found:
                continue
            try:
                meets = used == found[3] if found[2] == "STREQUAL" else bool(re.search(found[3], used))
            except re.error:
                continue
            if meets == bool(found[1]):
                return False
    return True


TEST_WORDS = {"test", "tests", "unittest", "unittests"}


def unlisted_test_program(reading: Any, literal_targets: list, test_files: set[str]) -> Optional[str]:
    """The one test program a project builds without ever listing a test in CTest, or None when that is not plain.

    Its name must say it is a test, and it must be built from the files the project keeps its tests in. It must
    be built under nothing but the project's own switches, so it is the same on both machines: `if(WIN32)`
    is not a switch. Two such programs, or one
    product beside it that is already the program being checked, is a choice for a person.
    """
    found = []
    for name, built in reading.executables.items():
        if not re.fullmatch(TARGET, name) or not TEST_WORDS & set(re.split(r"[^a-z0-9]+", name.lower())):
            continue
        sources = {posixpath.normpath(posixpath.join(built["folder"], source)) for source in built["sources"]}
        folder = posixpath.normpath(built["folder"] or ".")
        own_folder = posixpath.basename(folder) in ("test", "tests") and any(
            posixpath.dirname(path) == folder for path in test_files
        )
        if sources & test_files or own_folder:
            found.append(name)
    if len(found) != 1 or (len(literal_targets) == 1 and literal_targets != found):
        return None
    conditions = reading.executables[found[0]]["conditions"]
    return None if cmake_reading.switches(reading, conditions)[1] else found[0]


def _left_out_notes(
    reading: Any, here: list, never: list, under_valgrind: list, there: list, behind: dict, separate: list, apart: list
) -> list[str]:
    """One sentence for each kind of test that is left out of the checks, in the order a plan lists them."""
    notes: list[str] = []
    if here:
        notes.append(
            "%d test%s built only for another system (%s). %s not exist on this one, so %s not among the checks."
            % (
                len(here),
                " is" if len(here) == 1 else "s are",
                ", ".join(here[:8]),
                "It does" if len(here) == 1 else "They do",
                "it is" if len(here) == 1 else "they are",
            )
        )
    if never:
        notes.append(
            "%d test%s declared only for a compiler that neither of this check's build machines uses (%s), so "
            "%s not among the checks."
            % (
                len(never),
                " is" if len(never) == 1 else "s are",
                ", ".join(never[:8]),
                "it is" if len(never) == 1 else "they are",
            )
        )
    if under_valgrind:
        notes.append(
            "%d test%s built only when the project's own switch %s is on, to run under valgrind, which the "
            "build machines do not have. The switch is left off, so %s not among the checks."
            % (
                len(under_valgrind),
                " is" if len(under_valgrind) == 1 else "s are",
                ", ".join(sorted({c for t in reading.tests for c in t["conditions"] if VALGRIND.fullmatch(c)})[:3]),
                "it is" if len(under_valgrind) == 1 else "they are",
            )
        )
    if there:
        notes.append(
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
    for switch, (package, names) in behind.items():
        notes.append(
            "%d test%s only built with the project's own switch %s (%s). That switch needs the package %s, which "
            "is not fetched, so it stays off and %s not among the checks."
            % (
                len(names),
                " is" if len(names) == 1 else "s are",
                switch,
                ", ".join(names[:8]),
                package,
                "that test is" if len(names) == 1 else "those tests are",
            )
        )
    if apart:
        notes.append(
            "%d test%s in a build file that the project's own build never reads (%s). %s not exist in that build, "
            "so %s not among the checks."
            % (
                len(separate),
                " is" if len(separate) == 1 else "s are",
                ", ".join(apart[:3]),
                "It does" if len(separate) == 1 else "They do",
                "it is" if len(separate) == 1 else "they are",
            )
        )
    return notes


# What libFuzzer is told when it is to make up inputs and keep going: yyjson's test_fuzzer runs its fuzzer
# with -dict=fuzzer.dict -max_total_time=300. On 3 December that was the one test the plan could name, and
# the check ran out of time on the runner. Such a test is never the same twice, so it cannot be compared.
LIBFUZZER_OPTIONS = ("-max_total_time=", "-runs=", "-dict=", "-fork=", "-jobs=", "-workers=")


def fuzzes(arguments: list) -> bool:
    """Whether a test's arguments tell libFuzzer to make up inputs (a fuzzer run on fixed inputs alone does not)."""
    return any(isinstance(a, str) and a.startswith(LIBFUZZER_OPTIONS) for a in arguments)


def _either_way(reading: Any, named: list) -> dict[str, list[str]]:
    """{switch: [tests]} for tests built only with one of the project's own switches on, when the project sets
    that switch off and other tests are built only with it off. The switch stays as the project sets it:
    argtable3's test_static is built in the else() of if(BUILD_SHARED_LIBS), and turning the switch on for
    test_shared left it out of the build."""
    off = set()
    for test in named:
        for condition in test["conditions"]:
            negated = re.fullmatch(
                r"not \(([A-Za-z_][A-Za-z0-9_]{0,63})\)|NOT ([A-Za-z_][A-Za-z0-9_]{0,63})", condition
            )
            if negated:
                off.add(negated[1] or negated[2])
    found: dict[str, list[str]] = {}
    for switch in sorted(off):
        if reading.options.get(switch) is not False:
            continue
        on = (switch, "not (NOT %s)" % switch)  # if(S), or the else() of if(NOT S)
        names = [cmake_reading.test_name(t["arguments"]) or "" for t in named if set(on) & set(t["conditions"])]
        if names:
            found[switch] = names
    return found


READS_A_NAME = frozenset("if elseif else endif while endwhile message".split())
WHOLE_NAME = r"\$\{([A-Za-z0-9_]{1,80})\}"  # one `${NAME}` and nothing else


def _copies_a_package_not_fetched(reading: Any, name: str, outside: set[str], unfetched: set[str]) -> bool:
    """True when the project's build files give `name` one value only: the found-name of a package Portsmith
    does not fetch, or of one part of it.

    jsoncpp writes `set(PYTHONINTERP_FOUND ${Python3_Interpreter_FOUND})` and then `if(PYTHONINTERP_FOUND)`
    around two of its three tests. With Python3 not fetched, the name is never true and those tests are never
    built. Every build file is read as text for this, not only the ones the build reaches: a `set` of the
    name to anything else, anywhere, a `set` of a name put together from pieces, or any other command
    handed the name, and the answer is no.

    `set(${out} ...)`, the way a function hands back a result, is let through: the name it sets had to be
    handed to it, and a command handed this name is already a no. Not seen: a name put together piece by
    piece inside one variable and then set through it. Such a test would be built and not compared.
    """
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,79}", name):
        return False
    copies, asked_for = 0, set()  # and every package any build file asks CMake to find
    for path, raw in reading.files.items():
        if PurePosixPath(path).name != "CMakeLists.txt" and not path.endswith(".cmake"):
            continue
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            return False
        for command, tokens, _ in cmake_reading.commands(text):
            if command == "find_package" and tokens:
                asked_for.add(str(tokens[0]))
            if command == "set" and tokens and "$" in tokens[0] and not re.fullmatch(WHOLE_NAME, tokens[0]):
                return False  # a name put together from pieces could be this one
            if command == "set" and tokens and tokens[0] == name:
                values = [token for token in tokens[1:] if token != "PARENT_SCOPE"]
                held = re.fullmatch(WHOLE_NAME, values[0]) if len(values) == 1 else None
                if not held or held[1] in reading.variables:
                    return False
                if held[1] not in unfetched and not any(
                    re.fullmatch(re.escape(package) + r"_[A-Za-z0-9]{1,40}_FOUND", held[1]) for package in outside
                ):
                    return False
                copies += 1
            elif command not in READS_A_NAME and name in tokens:
                return False  # option(), list(), unset(), a function of the project's: each may change it
    # The found-name of a package that is found some other way is that package's to set.
    found_otherwise = any(name in (package + "_FOUND", package.upper() + "_FOUND") for package in asked_for - outside)
    return copies > 0 and not found_otherwise


def _never_or_maybe(reading: Any, named: list, outside: set[str]) -> tuple[list[str], list[str]]:
    """Tests built only when a package Portsmith does not fetch is found (fmt's cuda-test, `if (CUDA_FOUND)`;
    jsoncpp's two tests behind a name it copies from Python3's found-name),
    and tests built only with a switch whose default the project works out under conditions planning cannot
    settle (fmt's module-test, `if (FMT_MODULE)`, whose default follows FMT_USE_MODULES)."""
    unfetched = {package.upper() + "_FOUND" for package in outside} | {package + "_FOUND" for package in outside}
    never, maybe = [], []
    for test in named:
        name = cmake_reading.test_name(test["arguments"]) or ""
        parts = [
            part.strip()
            for condition in test["conditions"]
            if " OR " not in condition and "(" not in condition
            for part in condition.split(" AND ")
        ]
        if any(
            part in unfetched
            and part not in reading.variables
            or _copies_a_package_not_fetched(reading, part, outside, unfetched)
            for part in parts
        ):
            never.append(name)
        elif any(part in reading.unsettled for part in parts):
            maybe.append(name)
    return never, maybe


def _set_aside_notes(
    packaging: list, fuzzing: list, generated: list, either: dict, never_found: list, maybe: list
) -> list:
    """One sentence for the tests set aside because they are not the kind that can be compared."""
    notes = []
    if packaging:
        notes.append(
            "%d test%s a separate CMake project as the test (%s). Such a test checks how the project is packaged, "
            "not what its code computes, and needs settings from the project's own builds, so %s not among the "
            "checks."
            % (
                len(packaging),
                " builds" if len(packaging) == 1 else "s build",
                ", ".join(packaging[:8]),
                "it is" if len(packaging) == 1 else "they are",
            )
        )
    if fuzzing:
        notes.append(
            "%d test%s a fuzzer that makes up its own inputs until it is stopped (%s). What it does is never the "
            "same twice, so %s not among the checks."
            % (
                len(fuzzing),
                " runs" if len(fuzzing) == 1 else "s run",
                ", ".join(fuzzing[:8]),
                "it is" if len(fuzzing) == 1 else "they are",
            )
        )
    if generated:
        notes.append(
            "%d test%s built only with a CMake generator that one of this check's build machines does not use "
            "(%s), so %s not among the checks."
            % (
                len(generated),
                " is" if len(generated) == 1 else "s are",
                ", ".join(generated[:8]),
                "it is" if len(generated) == 1 else "they are",
            )
        )
    for switch, names in either.items():
        notes.append(
            "%d test%s only built with the project's own switch %s on (%s), and other tests only with it off. The "
            "project sets it off, so it stays off and %s not among the checks."
            % (
                len(names),
                " is" if len(names) == 1 else "s are",
                switch,
                ", ".join(names[:8]),
                "that test is" if len(names) == 1 else "those tests are",
            )
        )
    if never_found:
        notes.append(
            "%d test%s only built when a package Portsmith does not fetch is found (%s), so %s not among the checks."
            % (
                len(never_found),
                " is" if len(never_found) == 1 else "s are",
                ", ".join(never_found[:8]),
                "it is" if len(never_found) == 1 else "they are",
            )
        )
    if maybe:
        notes.append(
            "%d test%s only built with one of the project's own switches that the project turns on or off by itself, "
            "depending on the compiler or the C++ version (%s). Whether %s built cannot be known before the build, "
            "so %s not among the checks."
            % (
                len(maybe),
                " is" if len(maybe) == 1 else "s are",
                ", ".join(maybe[:8]),
                "it is" if len(maybe) == 1 else "they are",
                "it is" if len(maybe) == 1 else "they are",
            )
        )
    return notes


def library_tests(
    files: dict[str, bytes],
    declarations: list,
    literal_targets: list,
    chosen_target: Any,
    system: Optional[str] = None,
    target_system: Optional[str] = None,
    test_files: Optional[set[str]] = None,
    places: Optional[dict[str, str]] = None,
    outside: Optional[set[str]] = None,
) -> dict:
    """What reading the build files adds to a plan. Empty when it adds nothing.

    elsewhere:    tests the build files do not build for `system`, or for `target_system` when it is given:
                  a test one of the two machines does not have cannot be compared, so it is not a check.
                  A test that is only built with a switch that needs an outside package is here too.
    apart:        build files with tests that the project's own build never reads.
    declarations: tests found by following helper functions that the plain inspection did not list.
    options:      the project's own switches to turn on so those tests are built.
    program:      the test program, when the project has no single literal executable.
    test_program: its name, when the build files show it is built only together with the tests.
    test_run:     a test program the project builds and never lists in CTest, run as it is.
    notes:        one sentence for each of the above, for the person reviewing the plan.
    """
    try:
        reading = cmake_reading.read(files, {name for name in (system, target_system) if name})
    except (ValueError, IndexError, KeyError, TypeError, RecursionError):
        return {}
    if reading is None:
        return {}
    separate = _apart(reading, declarations, places or {})
    apart = sorted({d["path"] for d in separate})
    declarations = [d for d in declarations if d["system"] != "ctest" or d["path"] not in apart]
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
    # Tests that exist only when the project's own valgrind switch is on, which it is not by default.
    # jansson's memcheck__ tests ran its tests under valgrind, which the build machines do not have, and
    # turning the switch on to build them made half its first ten checks fail before anything was compared.
    under_valgrind = [
        name
        for t in named
        for name in [cmake_reading.test_name(t["arguments"])]
        if name and name not in here + there and valgrind_switch(reading, t["conditions"])
    ]
    # Declared only in a branch that never runs with the build machines' compilers: optional-lite's
    # `else()` for a compiler with no standard-version flags. The text of the build files still lists them.
    declared = {cmake_reading.test_name(t["arguments"]) for t in reading.tests}
    never = sorted({name for name in reading.never_built if name not in declared})
    # A test that configures and builds a separate CMake project (ctest --build-and-test), such as fmt's
    # find-package-test: it checks how the project is packaged, not what its code computes, and it takes
    # settings from the project's own CI. On 2 December fmt's four such tests failed before anything ran.
    packaging = [
        name
        for t in named
        for name in [cmake_reading.test_name(t["arguments"])]
        if name and name not in here + there + under_valgrind + never and "--build-and-test" in t["arguments"]
    ]
    fuzzing = [
        name
        for t in named
        for name in [cmake_reading.test_name(t["arguments"])]
        if name and name not in here + there + under_valgrind + never + packaging and fuzzes(t["arguments"])
    ]
    # Built only with a CMake generator one of the two build machines does not use: magic_enum's module tests.
    generated = [
        name
        for t in named
        for name in [cmake_reading.test_name(t["arguments"])]
        if name
        and name not in here + there + under_valgrind + never + packaging + fuzzing
        and not all(generator_built(t["conditions"], s) for s in (system, target_system))
    ]
    elsewhere = here + there + under_valgrind + never + packaging + fuzzing + generated
    named = [t for t in named if cmake_reading.test_name(t["arguments"]) not in elsewhere]
    never_found, maybe = _never_or_maybe(reading, named, outside or set())
    elsewhere += [name for name in never_found + maybe if name not in elsewhere]
    named = [t for t in named if cmake_reading.test_name(t["arguments"]) not in elsewhere]
    either = _either_way(reading, named)
    elsewhere += [name for names in either.values() for name in names if name not in elsewhere]
    named = [t for t in named if cmake_reading.test_name(t["arguments"]) not in elsewhere]
    behind = _behind_packages(reading, named, outside or set())
    elsewhere += [name for _, names in behind.values() for name in names if name not in elsewhere]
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
    result["notes"] += _left_out_notes(reading, here, never, under_valgrind, there, behind, separate, apart)
    result["notes"] += _set_aside_notes(packaging, fuzzing, generated, either, never_found, maybe)
    if apart:
        result["apart"] = apart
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
    programs = {cmake_reading.test_program(t["arguments"], reading.executables, t.get("binary")) for t in named}
    program = programs.pop() if len(programs) == 1 else None
    several = [] if program else _test_programs(reading, named)
    if several:
        program = several[0]
    unlisted = None
    if not reading.tests and not listed and not chosen_target and test_files:
        unlisted = unlisted_test_program(reading, literal_targets, test_files)
    if unlisted:
        program = result["test_run"] = unlisted
        conditions = list(reading.executables[unlisted]["conditions"])
        result["notes"].append(
            "The project builds one test program, %s, and does not list it in CTest. It is run as it is, with no "
            "input, and has to finish without an error." % unlisted
        )
    built = reading.executables.get(program) if program else None
    # A project with one named product keeps that product, even when its tests run another program.
    selected = chosen_target or unlisted or (literal_targets[0] if len(literal_targets) == 1 else program)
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
    if program and built and not unlisted and not chosen_target and len(literal_targets) != 1:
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

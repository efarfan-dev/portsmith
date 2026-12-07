"""the data-only Clang run contract. uploaded code runs on GitHub only.

old fixture readers stay apart so old evidence keeps its meaning. this profile takes bounded
source and config, never fixture names.
"""

import base64
import configparser
import json
from pathlib import PurePosixPath
import re
import time

from mission_control_next.github.data import encode
from mission_control_next.github.data import decode
from mission_control_next.github.data import sha
from mission_control_next.github.data import identity
from mission_control_next.github.data import manifest

PROFILE = "project-execution-ci-v1"
REPOSITORY = None  # no default destination for normal users. old requests keep theirs.
WORKFLOW = ".github/workflows/byteorder-repaired-build.yml"
PREFIX = "reviewed project execution "
WORKSPACE = "/tmp/mission-control-project"
PLATFORMS = {
    "linux-x64": {"os": "linux", "cpu": "x86_64"},
    "linux-arm64": {"os": "linux", "cpu": "arm64"},
    "linux-x86": {"os": "linux", "cpu": "i686"},
    "linux-riscv64": {"os": "linux", "cpu": "riscv64"},
    "macos-x64": {"os": "macos", "cpu": "x86_64"},
    "macos-arm64": {"os": "macos", "cpu": "arm64"},
    "windows-x64": {"os": "windows", "cpu": "x86_64"},
    "windows-arm64": {"os": "windows", "cpu": "arm64"},
}
RUNNERS = {
    "linux-x64": "ubuntu-24.04",
    "linux-arm64": "ubuntu-24.04-arm",
    "linux-x86": "ubuntu-24.04",
    "macos-x64": "macos-15-intel",
    "macos-arm64": "macos-15",
    "windows-x64": "windows-2025",
    "windows-arm64": "windows-11-arm",
}
TRIPLES = {
    "linux-x64": "x86_64-linux-gnu",
    "linux-arm64": "aarch64-linux-gnu",
    "linux-x86": "i686-linux-gnu",
    "linux-riscv64": "riscv64-linux-gnu",
    "macos-x64": "x86_64-apple-darwin",
    "macos-arm64": "arm64-apple-darwin",
    "windows-x64": "x86_64-pc-windows-msvc",
    "windows-arm64": "aarch64-pc-windows-msvc",
}
# a platform with no GitHub machine of its own is built and tested on another one (v31):
# 32-bit x86 Linux on the 64-bit x86 Linux machine, which runs 32-bit programs as is.
BUILT_ON = {"linux-x86": "linux-x64"}
_UP_TO_V17 = dict(
    job_minutes=60,
    build_seconds=900,
    dependency_seconds=600,
    check_seconds=300,
    output_bytes=262144,
    source_bytes=4 * 1048576,
    artifact_bytes=32 * 1048576,
    retries=0,
)
_V18 = dict(_UP_TO_V17, include_dirs=20)
# real-size projects: up to 4000 files, 2 MiB a file, 16 MiB in all. a result holds the source twice
# (report + files), so 16 MiB of source is about 38 MiB before any build.
_V19 = dict(
    _V18,
    source_bytes=16 * 1048576,
    artifact_bytes=64 * 1048576,
    source_files=4000,
    source_file_bytes=2 * 1048576,
    artifact_files=8192,
    tests=25,
)
# v23 keeps a passing test's output up to 64 KiB (CTest alone keeps 1,024 bytes), and one test run's
# record up to 2 MiB. what CTest cut off was never compared.
_V23 = dict(_V19, passed_output_bytes=65536, junit_bytes=2 * 1048576)
# v24 runs each original check a second time, after all of them. what a test prints differently on
# the same machine (a time, a seed, an address) is then known and not taken for a machine difference.
# the second run decides nothing else: pass or fail is the first run.
_V24 = dict(_V23, original_test_runs=2)
# v25 can build a Windows CMake project with Microsoft's compiler, when someone picks it for a check.
# clang-cl calls itself Clang, so a project that adds -Wall for Clang gets every warning there is
# (cJSON's -Werror stopped its build). people who build those on Windows use Microsoft's compiler.
_V25 = dict(_V24, windows_compilers=2)
# v26 can run a Windows check with the build's own library folders on its path, when picked.
# Linux builds write library paths into each program; Windows doesn't, so tests using the project's
# own DLL couldn't start (0xC0000135). at most this many folders.
_V26 = dict(_V25, windows_library_folders=32)
# v28 reads the CMake the helper installs as one place. a project can start a test with CMake itself
# (`add_test(NAME x COMMAND ${CMAKE_COMMAND} -P check.cmake)`), and CTest then lists our CMake's full
# path, which differs per system. that folder is ours, like the build folder. read as this many places.
_V28 = dict(_V26, helper_cmake_places=1)
# v29 knows the helper's Mac folder by both names. the helper works in /private/tmp/mission-control-project;
# /tmp links to /private/tmp on every Mac, and CMake and CTest use the link name. before this no CTest
# library could finish a check to a Mac. the folder has this many names there.
_V29 = dict(_V28, mac_folder_names=2)
# v30 can put valgrind on a Linux build machine, when picked. some projects run tests under it
# (xml.c runs two of six that way) and GitHub's Linux machines don't have it. installed from Ubuntu's
# own packages by two commands the plan shows. this many tools can be asked for.
_V30 = dict(_V29, linux_tools=1)
# the one tool, and how a Linux build machine gets it.
LINUX_TOOLS = {
    "valgrind": [
        ["sudo", "apt-get", "update"],
        ["sudo", "apt-get", "install", "-y", "--no-install-recommends", "valgrind"],
    ]
}
# v31 can build and test for 32-bit x86 Linux. code that keeps a pointer in an `int` or counts on a
# 64-bit `long` breaks there. GitHub has no 32-bit machine, but its 64-bit x86 Linux one runs 32-bit
# programs as is, and its Clang has the 32-bit sanitizer library. the 32-bit C and C++ libraries come
# from Ubuntu's packages by two commands the plan shows. this many 32-bit platforms.
_V31 = dict(_V30, linux_32_bit=1)
# v32 takes C90 code (CMake's C_STANDARD 90): zip asks for it and v31 refused it before anything ran.
# for a CMake project the standard is the project's own; it's only checked. this many C standards.
LIMITS = dict(_V31, c_standards=4)
C_STANDARDS = ("c90", "c99", "c11", "c17")
# what the 64-bit Linux machine needs before it can build 32-bit, and how it gets it.
LINUX_32_BIT = (
    ["sudo", "apt-get", "update"],
    ["sudo", "apt-get", "install", "-y", "--no-install-recommends", "gcc-multilib", "g++-multilib"],
)
# most a test run record may hold, for every reader in the app. records from helpers before v23
# are never over 256 KiB, so they read the same.
JUNIT_BYTES = LIMITS["junit_bytes"]
# the limits a check's page shows: the same eight for every helper release.
SHOWN_LIMITS = tuple(_UP_TO_V17)
SOURCE_FILES = LIMITS["source_files"]
SOURCE_FILE_BYTES = LIMITS["source_file_bytes"]
# the dispatch message holds about 60 KiB. a request that fits rides in it; a bigger one is uploaded
# to the build repo first and fetched by fingerprint (jobs.py: GitHub.dispatch; worker:
# tools/ci/project_execution.py: reviewed_request). C/C++ files a build may name, and how long
# their list may be as one argument.
SOURCE_UNITS = 256
SOURCE_UNITS_TEXT = 20000
INLINE_REQUEST = 60000
REFERENCE_BYTES = 24 * 1048576
REQUEST_BYTES = 32 * 1048576
# app side only (the worker's copy doesn't need it): limits of older reviewed workers.
# a request reviewed for one keeps its limits; it runs at that worker's fixed tag, which enforces
# them, so the app must still recognize such requests after limits go up.
_UP_TO_V11 = dict(
    job_minutes=60,
    build_seconds=180,
    dependency_seconds=600,
    check_seconds=60,
    output_bytes=16384,
    source_bytes=24576,
    artifact_bytes=32 * 1048576,
    retries=0,
)
# v12 and v13 took real-size projects but cut any command off at 16 KiB of output.
# a verbose build of a few dozen files prints more than that.
_UP_TO_V13 = dict(_UP_TO_V11, build_seconds=900, check_seconds=300, source_bytes=4 * 1048576)
# up to v17 the commands differed too, not just limits. v18 and v18b build and test exactly like
# v19, so their requests keep the smaller limits and today's commands.
_EARLIER_COMMANDS = (_UP_TO_V11, dict(_UP_TO_V11, job_minutes=20, check_seconds=15), _UP_TO_V13, _UP_TO_V17)
# v19-v22 build and test like v23 except CTest keeps 1,024 bytes of passing output (`whole_output`).
# v23 ran each original check once: no second runs.
# v24 builds like v25, one compiler on Windows: names no other.
# v25 builds like v26, leaves a Windows check's path alone.
# v26 has v27's limits and commands; reads CTest results in the machine's encoding, and its LLVM step
# stops at a file the build didn't compile. read as before.
# v26 and v27 build like v28, and compare the CMake they install by full name per machine.
# v28 builds like v29, knows its Mac folder by one name.
# v29 builds like v30, can't put a tool on a Linux machine.
# v30 builds like v31, can't build 32-bit Linux.
# v31 builds like v32, can't build C90 code.
EARLIER_LIMITS = (*_EARLIER_COMMANDS, _V18, _V19, _V23, _V24, _V25, _V26, _V28, _V29, _V30, _V31)
PHASES = {
    "original": "baseline",
    "target-analysis": "analysis",
    "target-build": "build",
    "target-verify": "verification",
    "target-check": "target tests",
}
WORKER_RELEASE = "native-c90-v32"
# one CMake on every runner, installed by the helper from Kitware's build and checked by fingerprint
# (worker_template/.github/workflows/). 3.31 is the last series that still configures projects
# written for CMake < 3.5 (4.0 refuses them), so old projects keep their own policy settings.
# the worker builds with no other.
CMAKE_VERSION = "3.31.10"
SOURCE = {".c", ".cc", ".cpp", ".cxx"}
HEADERS = {".h", ".hh", ".hpp", ".hxx"}
# files read as text here or by the build tools: must be UTF-8. anything else is the project's data
# (an image, a binary test input) and travels as raw bytes.
TEXT_SUFFIXES = SOURCE | HEADERS | {".cmake", ".mk", ".inc", ".inl", ".ipp", ".tpp", ".ixx", ".cppm"}
TEXT_NAMES = {
    "CMakeLists.txt",
    "CMakePresets.json",
    "CMakeUserPresets.json",
    "Makefile",
    "makefile",
    "GNUmakefile",
    "conanfile.txt",
    "conanfile.py",
    "conan.lock",
    "vcpkg.json",
    "vcpkg-configuration.json",
}


def read_as_text(name):
    return PurePosixPath(name).suffix.lower() in TEXT_SUFFIXES or PurePosixPath(name).name in TEXT_NAMES


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def path(value, directory=False):
    require(isinstance(value, str) and 0 < len(value) <= 180, "Select a bounded project-relative path.")
    if value == "." and directory:
        return value
    parts = PurePosixPath(value).parts
    require(
        value == "/".join(parts)
        and not value.startswith("/")
        and all(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.+ -]{0,63}", p) and p not in (".", "..") for p in parts),
        "Execution paths must be relative, without traversal or shell expressions.",
    )
    return value


def source_files(files):
    require(
        isinstance(files, dict)
        and 0 < len(files) <= SOURCE_FILES
        and all(isinstance(v, bytes) and len(v) <= SOURCE_FILE_BYTES for v in files.values())
        and sum(len(v) for v in files.values()) <= LIMITS["source_bytes"],
        "GitHub execution supports at most 4000 files, 2 MiB a file and 16 MiB in all; reduce the submitted execution scope.",
    )
    require(
        len({n.casefold() for n in files}) == len(files),
        "Source paths conflict on the selected case-insensitive platform.",
    )
    for name, raw in files.items():
        path(name)
        if read_as_text(name):
            require(b"\0" not in raw, "Source and build files must be UTF-8 text without NULs.")
            raw.decode("utf-8")
        require(
            not any(p in (".git", ".github", ".ssh", ".codex", ".claude") for p in PurePosixPath(name).parts)
            and PurePosixPath(name).name not in (".env", "auth.json"),
            "Authentication and CI configuration are outside project execution source.",
        )
    return files


def platform_id(value):
    for key, platform in PLATFORMS.items():
        if value == platform:
            return key
    raise ValueError("Choose a supported operating system and CPU pair.")


def built_on(platform):
    """the machine a platform builds and tests on: itself, unless it's built on another's (v31)."""
    key = platform_id(platform)
    return PLATFORMS[BUILT_ON.get(key, key)]


_CMAKE_TOKENS = re.compile(
    r"(?P<bracket>#?\[(?P<equals>=*)\[)|#[^\r\n]*"
    r'|(?P<quoted>"(?:\\.|[^"\\])*(?:"|\\?\Z))|(?P<parenthesis>[()])'
    r'|(?P<bare>(?:\\.|[^\s;()#"\\])+)',
    re.S,
)
_PACKAGE_NAME = re.compile(r"[A-Za-z0-9_.+-]+")


def _cmake_declarations(text, wanted=("find_package", "project", "add_library")):
    """read literal commands as data, including arguments over several lines and past comments.

    `wanted` None -> read every command, with or without arguments.
    """
    position, depth, command = 0, 0, ""
    while token := _CMAKE_TOKENS.search(text, position):
        raw = token[0]
        position = token.end()
        literal = None
        if token["bracket"]:
            closing = "]" + token["equals"] + "]"
            end = text.find(closing, position)
            if end < 0:
                return
            literal = text[position:end]
            literal = literal[2:] if literal.startswith("\r\n") else literal.removeprefix("\n")
            position = end + len(closing)
        if raw.startswith("#"):
            continue
        if token["quoted"] and (len(raw) < 2 or not raw.endswith('"')):
            return
        if token["parenthesis"]:
            if raw == "(":
                if not depth:
                    arguments = []
                    tail = position
                depth += 1
            elif depth:
                depth -= 1
                if not depth and (arguments or wanted is None and command):
                    yield command, arguments, text[tail : token.start()].strip()
            continue
        if not depth:
            command = raw.lower() if token["bare"] else ""
        elif wanted is None or command in wanted:
            if not arguments:
                tail = position
            arguments.append(literal if literal is not None else raw[1:-1] if token["quoted"] else raw)


_OFF = ("OFF", "NO", "FALSE", "0")
# commands that only read a switch. anything else naming one might set it, so it's not known off.
_ONLY_READ = ("if", "elseif", "else", "endif", "add_feature_info", "mark_as_advanced", "message")
# set only by CMake's Xcode generator. the build machines use Ninja or Makefiles, so never set (v22):
# yyjson asks for XCTest, REQUIRED, under if(XCODE) inside its tests switch.
_GENERATOR_ONLY = ("XCODE",)
GENERATOR_ONLY = _GENERATOR_ONLY  # app side only: planning words a package these keep off differently


def _cmake_switches_off(texts, options):
    """switches that stay off, as {(where it's known, name)}: "" = every file, or one file.

    off = declared with option(), off by default, not turned on by the reviewed options, and named by
    no other command in any build file. a cmake_dependent_option() must be off whether its condition
    holds or not. a name still holding ${...} can differ per file, so it's only known in the file that
    declares it. a name built with ${...} elsewhere could be any name with the same start and end.
    XCODE is off by the same rule. this only decides what's worth trying: configure also tells CMake
    not to look for these packages, so a required one stops it with an error.
    """
    declared, named, built = {}, set(), set()
    for file, text in texts.items():
        for command, args, _ in _cmake_declarations(text, None):
            off = None
            if command == "option" and args:
                off = len(args) == 2 or len(args) == 3 and args[2].upper() in _OFF
                args, used = args[:1], args[2:]
            elif command == "cmake_dependent_option" and len(args) == 5:
                off = args[2].upper() in _OFF and args[4].upper() in _OFF
                args, used = args[:1], args[2:]
            else:
                used = [] if command in _ONLY_READ else args
            if off is not None:
                declared.setdefault(args[0], []).append((file, off))
            for argument in used:
                # a name inside a longer argument counts too, like -DSWITCH=ON or "SWITCH;OTHER".
                argument = argument.replace("-D", " ")
                # ${NAME} reads NAME and can never set it: magic_enum passes its switch on as
                # "-DMAGIC_ENUM_EXPECT_FMT=${MAGIC_ENUM_MODULE_WITH_FMT}" (v21).
                named.update(
                    re.findall(r"[A-Za-z_][A-Za-z0-9_]*", re.sub(r"\$\{[A-Za-z_][A-Za-z0-9_]*\}", " ", argument))
                )
                for part in re.split(r"[;=\s]", argument):
                    if "${" in part:
                        ends = part.partition("${")[0], part.rpartition("}")[2]
                        if any(ends):
                            built.add(ends)
    turned_on = {option.partition("=")[0] for option in options if not option.endswith("=OFF")}
    unfinished = sum("${" in name for name in declared)
    if len(declared) * len(built) + unfinished * (len(declared) + len(named) + len(turned_on)) > 1000000:
        return set()  # way more than anyone writes, and comparing them all would be slow
    result = set()
    for name, rows in declared.items():
        if name in named or name in turned_on or not all(off for _, off in rows):
            continue
        if "${" in name:
            start, end = name.partition("${")[0], name.rpartition("}")[2]
            others = named | turned_on | {other for other in declared if other != name}
            if len(rows) == 1 and not any(other.startswith(start) and other.endswith(end) for other in others):
                result.add((rows[0][0], name))
        elif not any(name.startswith(start) and name.endswith(end) for start, end in built):
            result.add(("", name))
    for name in _GENERATOR_ONLY:
        # off by the same rule as a switch, unless the project declares, sets or builds a name like it.
        if name not in declared and name not in named and name not in turned_on:
            if not any(name.startswith(start) and name.endswith(end) for start, end in built):
                result.add(("", name))
    return result


def _cmake_package_calls(file, text, off):
    """every find_package call in a file: arguments, text, and the switch that keeps it from running."""
    blocks = [None]  # per open if(), the outermost off switch, counting those around it
    for command, args, tail in _cmake_declarations(text, None):
        if command == "if":
            name = args[0] if len(args) == 1 else None
            blocks.append(blocks[-1] or (name if {("", name), (file, name)} & off else None))
        elif command in ("elseif", "else") and len(blocks) > 1:
            blocks[-1] = blocks[-2]
        elif command == "endif" and len(blocks) > 1:
            blocks.pop()
        elif command == "find_package" and args:
            yield args, tail, blocks[-1]


# commands that bring in build files other than a written-out add_subdirectory(). with any of
# them we don't know which files are read, so no folder is kept off.
_BRINGS_IN = ("subdirs", "cmake_language", "fetchcontent_makeavailable", "fetchcontent_populate", "externalproject_add")


def _cmake_build_file(parent, written):
    """the CMakeLists.txt that add_subdirectory(written) names from `parent`, or None."""
    if not written or written.startswith("/") or ":" in written or "$" in written or "\\" in written:
        return None
    parts = list(PurePosixPath(parent).parent.parts)
    for part in written.split("/"):
        if part == "..":
            if not parts:
                return None  # above the project
            parts.pop()
        elif part not in ("", "."):
            parts.append(part)
    return "/".join(parts + ["CMakeLists.txt"])


def _cmake_files_kept_off(texts, off):
    """build files only an off switch brings in, as {file: switch}.

    CMake reads a folder's CMakeLists.txt only when an add_subdirectory() names it. a file whose every
    such call sits inside an if() for an off switch, or in a file that's itself kept off, is never read,
    nor anything it asks for. only known when every add_subdirectory() writes its folder out, none is
    in a function(), macro() or .cmake file, and nothing brings files in another way; else nothing is
    kept off. CMake is told not to look for those packages too, so a wrong answer stops the build.
    """
    children = {}  # parent file -> [(child file, switch or None)]
    for file, text in texts.items():
        blocks, defining = [None], 0
        for command, args, _ in _cmake_declarations(text, None):
            if command in _BRINGS_IN:
                return {}
            if command in ("function", "macro"):
                defining += 1
            elif command in ("endfunction", "endmacro"):
                defining = max(0, defining - 1)
            elif command == "if":
                name = args[0] if len(args) == 1 else None
                blocks.append(blocks[-1] or (name if {("", name), (file, name)} & off else None))
            elif command in ("elseif", "else") and len(blocks) > 1:
                blocks[-1] = blocks[-2]
            elif command == "endif" and len(blocks) > 1:
                blocks.pop()
            elif command == "add_subdirectory":
                child = _cmake_build_file(file, args[0]) if args else None
                if child is None or defining or PurePosixPath(file).name != "CMakeLists.txt":
                    return {}
                children.setdefault(file, []).append((child, blocks[-1]))
    read, waiting = {"CMakeLists.txt"}, ["CMakeLists.txt"]
    while waiting:
        for child, switch in children.get(waiting.pop(), ()):
            if switch is None and child not in read:
                read.add(child)
                waiting.append(child)
    result, changed = {}, True
    while changed:
        changed = False
        for parent, rows in children.items():
            for child, switch in rows:
                known = switch or (result.get(parent) if parent not in read else None)
                if child in texts and child not in read and child not in result and known:
                    result[child] = known
                    changed = True
    return result


def _cmake_packages(files, *, earlier=False, options=()):
    """outside packages, whether the helper must leave them to review, and those a switch keeps off."""
    root = files.get("CMakeLists.txt", b"").decode()
    if earlier:
        own = {
            name.casefold() for name in re.findall(r"\b(?:project|add_library)\s*\(\s*([A-Za-z0-9_+-]+)", root, re.I)
        }
    else:
        own = {
            args[0].casefold()
            for command, args, _ in _cmake_declarations(root)
            if command != "find_package" and _PACKAGE_NAME.fullmatch(args[0])
        }
    texts = {
        name: raw.decode()
        for name, raw in files.items()
        if PurePosixPath(name).name == "CMakeLists.txt" or PurePosixPath(name).suffix.lower() == ".cmake"
    }
    packages, kept_off = [], {}
    for text in texts.values():
        if "find_package" not in text.lower():
            continue
        if earlier:
            calls = (
                (name, tail.strip(), True)
                for name, tail in re.findall(r"\bfind_package\s*\(\s*([A-Za-z0-9_+-]+)([^)]{0,200})\)", text, re.I)
            )
        else:
            calls = (
                (args[0], tail, "REQUIRED" in args[1:] or not _PACKAGE_NAME.fullmatch(args[0]))
                for command, args, tail in _cmake_declarations(text)
                if command == "find_package"
            )
        packages.extend((dict(name=name, declaration=tail), required) for name, tail, required in calls)

    def outside(package):
        return package["name"] != "Threads" and package["name"].casefold() not in own

    required = any(needed for package, needed in packages if outside(package))
    if required and not earlier:
        # only a project that would stop here gets read again for switches that keep those packages off.
        off = _cmake_switches_off(texts, options)
        folders = _cmake_files_kept_off(texts, off) if off else {}
        calls = (
            [
                (args, tail, switch or folders.get(file))
                for file, text in texts.items()
                for args, tail, switch in _cmake_package_calls(file, text, off)
            ]
            if off
            else []
        )
        required = not off
        for args, _, switch in calls:
            if outside(dict(name=args[0])) and ("REQUIRED" in args[1:] or not _PACKAGE_NAME.fullmatch(args[0])):
                if switch and _PACKAGE_NAME.fullmatch(args[0]):
                    kept_off.setdefault(args[0], switch)
                else:
                    required = True
    return [p for p, _ in packages], [p for p, _ in packages if outside(p)], required, dict(sorted(kept_off.items()))


DEPENDENCY_MANIFESTS = ("conanfile.txt", "conanfile.py", "conan.lock", "vcpkg.json", "vcpkg-configuration.json")


def dependency_metadata(files, manager=None, *, earlier=False, options=()):
    """read declarations as data; no install, no recipe import, no lookup."""
    original_files = files
    if manager == "conan":
        files = {n: v for n, v in files.items() if n not in ("vcpkg.json", "vcpkg-configuration.json")}
    elif manager == "vcpkg":
        files = {n: v for n, v in files.items() if n not in ("conanfile.txt", "conanfile.py", "conan.lock")}
    managers = [
        m
        for m, names in [("conan", ("conanfile.txt", "conanfile.py")), ("vcpkg", ("vcpkg.json",))]
        if any(n in files for n in names)
    ]
    result = dict(
        manager=managers[0] if len(managers) == 1 else "none",
        manifests=[],
        declared=[],
        pinned=False,
        missing=[],
        documentation=[],
        setup_state="Not run",
    )
    result["available_managers"] = [
        m
        for m, names in [("conan", ("conanfile.txt", "conanfile.py")), ("vcpkg", ("vcpkg.json",))]
        if any(n in original_files for n in names)
    ]
    result["manifests"] = [name for name in DEPENDENCY_MANIFESTS if name in files]
    if not earlier:
        result["manifests"].extend(
            name for name in sorted(files) if "/" in name and PurePosixPath(name).name in DEPENDENCY_MANIFESTS
        )
    if len(managers) > 1:
        result["manager"] = "selection-required"
        result["missing"].append(
            "Both Conan and vcpkg manifests exist. Select the existing manager to use; neither is migrated or removed."
        )
        result["per_manager"] = {}
        for chosen in managers:
            try:
                result["per_manager"][chosen] = dependency_metadata(
                    original_files, chosen, earlier=earlier, options=options
                )
            except (ValueError, KeyError, TypeError) as error:
                result["per_manager"][chosen] = dict(missing=[str(error)])
        result["declared"] = [r for row in result["per_manager"].values() for r in row.get("declared", [])]
        return result
    if "conanfile.txt" in files:
        parser = configparser.ConfigParser(interpolation=None, allow_no_value=True, delimiters=("=",), strict=True)
        parser.optionxform = str
        parser.read_string(files["conanfile.txt"].decode())
        require(
            not set(parser.sections()) - {"requires", "tool_requires", "generators", "options"},
            "Unsupported Conan manifest section; review the supported Conan2 CMake configuration.",
        )
        for section in ("requires", "tool_requires"):
            result["declared"] += (
                [dict(reference=k, manager="conan", kind=section) for k in parser[section]]
                if parser.has_section(section)
                else []
            )
        if parser.has_section("generators"):
            require(
                not set(parser["generators"]) - {"CMakeDeps", "CMakeToolchain", "VirtualRunEnv", "VirtualBuildEnv"},
                "Review a supported Conan2 CMake generator; unknown generators are not activated.",
            )
        result["pinned"] = bool(result["declared"]) and all(
            re.fullmatch(r"[A-Za-z0-9_.+-]+/[A-Za-z0-9_.+-]+(?:#[a-f0-9]{32,40})?", r["reference"])
            for r in result["declared"]
        )
        if not result["pinned"]:
            result["missing"].append(
                "Conan requirements need explicit versions; version ranges or Python recipes need a reviewed configuration change."
            )
        result["documentation"] += [
            "https://docs.conan.io/2/reference/commands/install.html",
            "https://docs.conan.io/2/reference/tools/cmake/cmakedeps.html",
        ]
    elif "conanfile.py" in files:
        result["missing"].append(
            "Python Conan recipes require an explicit supported configuration; automatic recipe execution is not enabled. Preserve the recipe and review a data-only Conan2 manifest."
        )
    if "vcpkg.json" in files:
        value = decode(files["vcpkg.json"])
        require(isinstance(value, dict), "Invalid vcpkg manifest.")
        result["declared"] += [
            dict(
                reference=r if isinstance(r, str) else r.get("name"),
                constraint=r if isinstance(r, dict) else None,
                manager="vcpkg",
            )
            for r in value.get("dependencies", [])
        ]
        require(
            not value.get("overlay-ports") and not value.get("overlay-triplets"),
            "Custom vcpkg overlays require a separate supported configuration review.",
        )
        if "vcpkg-configuration.json" in files:
            registry = decode(files["vcpkg-configuration.json"])
            require(
                not registry.get("registries")
                and registry.get("default-registry", {}).get("kind", "builtin") == "builtin",
                "Custom vcpkg registries are outside this bounded execution profile; preserve the configuration and review supported dependency setup.",
            )
        result["baseline"] = value.get("builtin-baseline")
        result["pinned"] = bool(re.fullmatch("[a-f0-9]{40}", str(result["baseline"])))
        if not result["pinned"]:
            result["missing"].append(
                "vcpkg execution needs the existing builtin-baseline commit pinned in vcpkg.json. Review adding a baseline; versions are not selected silently."
            )
        result["documentation"] += [
            "https://learn.microsoft.com/vcpkg/consume/manifest-mode",
            "https://learn.microsoft.com/vcpkg/reference/vcpkg-json",
        ]
    found, outside, required, kept_off = _cmake_packages(files, earlier=earlier, options=options)
    result["cmake_packages"], result["external_packages"] = found, outside
    if not managers and outside:
        if required or result["manifests"]:
            result["missing"].append(
                "CMake declares libraries without a managed resolution. Review dependency configuration; documentation lookup does not install them."
            )
        else:
            result["optional_packages"] = sorted({package["name"] for package in outside})
            if kept_off:
                result["packages_kept_off"] = kept_off
    return result


def inspect(files):
    source_files(files)
    names = sorted(n for n in files if PurePosixPath(n).suffix.lower() in SOURCE)
    mains = [n for n in names if re.search(r"\bmain\s*\(", files[n].decode())]
    targets = re.findall(
        r"\badd_executable\s*\(\s*([A-Za-z_][A-Za-z0-9_.-]{0,79})\s", files.get("CMakeLists.txt", b"").decode(), re.I
    )
    deps = dependency_metadata(files)
    cmake = "CMakeLists.txt" in files
    missing = list(deps["missing"])
    if "CMakePresets.json" in files or "CMakeUserPresets.json" in files:
        missing.append(
            "Existing CMake presets must be reviewed; this execution profile currently uses an explicit root CMake target, not automatic preset selection. Preserve the preset and supply a reviewed supported configuration."
        )
    if cmake and len(targets) != 1:
        missing.append("Select the existing CMake executable target and its build-relative executable path.")
    if not cmake and any(n.endswith(".c") for n in names) and any(not n.endswith(".c") for n in names):
        missing.append(
            "Mixed C/C++ compilation requires the existing root CMake configuration; direct compilation will not reinterpret C as C++."
        )
    if not cmake and len(mains) != 1:
        missing.append("Select exactly one executable entry point and its C/C++ source files.")
    if not names:
        missing.append("No supported C or C++ source was found.")
    if not cmake and deps["manager"] != "none":
        missing.append(
            "Managed dependencies currently require the existing root CMake project; review build instructions."
        )
    config = dict(
        version=1,
        build=dict(
            system="cmake" if cmake else "direct",
            target=targets[0] if len(targets) == 1 else "program",
            executable=targets[0] if len(targets) == 1 else "program",
            sources=names,
            include_dirs=sorted(
                {".", *(str(PurePosixPath(n).parent) for n in files if PurePosixPath(n).suffix.lower() in HEADERS)}
            ),
            c_standard="c11",
            cxx_standard="c++17",
            definitions=[],
        ),
        dependencies=dict(
            manager=deps["manager"],
            manifest="conanfile.txt" if "conanfile.txt" in files else "vcpkg.json" if "vcpkg.json" in files else None,
            tool_version="2.27.1" if deps["manager"] == "conan" else deps.get("baseline"),
        ),
        sanitizers=["undefined"],
    )
    return dict(
        state="Configuration required" if missing else "Ready for review",
        missing=missing,
        detected=dict(sources=names, main_candidates=mains, executable_targets=targets),
        config=config,
        dependencies=deps,
    )


def configuration(files, value, *, earlier=False):
    source_files(files)
    require(
        set(value)
        in (
            {"version", "build", "dependencies", "sanitizers"},
            {"version", "build", "dependencies", "sanitizers", "test_harnesses"},
            {"version", "build", "dependencies", "sanitizers", "test_harnesses", "build_modes"},
        )
        and value["version"] == 1,
        "Unknown execution configuration.",
    )
    require(
        "CMakePresets.json" not in files and "CMakeUserPresets.json" not in files,
        "CMake preset selection is not yet supported by this bounded profile. Preserve the presets and review a supported configuration; they are never silently ignored.",
    )
    b, d = value["build"], value["dependencies"]
    require(
        set(b) - {"options", "compiler", "library_path", "tools"}
        == {"system", "target", "executable", "sources", "include_dirs", "c_standard", "cxx_standard", "definitions"},
        "Unknown build configuration fields.",
    )
    # a project's own ON/OFF switches, like the one that builds its tests. never a command option.
    require(
        "options" not in b
        or (
            b["system"] == "cmake"
            and isinstance(b["options"], list)
            and 0 < len(b["options"]) <= 16
            and len(set(b["options"])) == len(b["options"])
            and all(
                isinstance(v, str)
                and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}=(?:ON|OFF)", v)
                and not v.startswith(("CMAKE_", "VCPKG_", "CONAN_"))
                for v in b["options"]
            )
        ),
        "Build switches must be the project's own ON/OFF options of its root CMake project.",
    )
    require(
        b["system"] in ("direct", "cmake") and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]{0,79}", b["target"]),
        "Select direct C/C++ compilation or the existing root CMake target.",
    )
    path(b["executable"])
    require(
        b["c_standard"] in C_STANDARDS and b["cxx_standard"] in ("c++11", "c++14", "c++17", "c++20"),
        "Unsupported language standard.",
    )
    require(
        isinstance(b["sources"], list)
        and 0 < len(b["sources"]) <= SOURCE_UNITS
        and len(set(b["sources"])) == len(b["sources"])
        and all(n in files and PurePosixPath(n).suffix.lower() in SOURCE for n in b["sources"])
        and len(json.dumps(b["sources"], separators=(",", ":"))) <= SOURCE_UNITS_TEXT,
        "Select existing C/C++ translation units without duplicates.",
    )
    include_limit = 16 if earlier else LIMITS["include_dirs"]
    require(
        isinstance(b["include_dirs"], list) and len(b["include_dirs"]) <= include_limit, "Too many include directories."
    )
    for directory in b["include_dirs"]:
        path(directory, True)
        require(
            directory == "." or any(n.startswith(directory + "/") for n in files),
            "Include directory is absent from the submitted source.",
        )
    require(
        isinstance(b["definitions"], list)
        and len(b["definitions"]) <= 16
        and all(re.fullmatch("[A-Za-z_][A-Za-z0-9_]*(?:=[A-Za-z0-9_+.-]{1,80})?", v) for v in b["definitions"]),
        "Definitions must be bounded compiler definitions, not command options.",
    )
    require(
        value["sanitizers"] in ([], ["undefined"], ["signed-integer-overflow"]),
        "Supported sanitizer policy is undefined-behavior checks or explicitly disabled.",
    )
    require(
        set(d) == {"manager", "manifest", "tool_version"} and d["manager"] in ("none", "conan", "vcpkg"),
        "Select one existing dependency manager.",
    )
    metadata = dependency_metadata(
        files, d["manager"] if d["manager"] != "none" else None, earlier=earlier, options=b.get("options", ())
    )
    if d["manager"] == "none":
        require(
            not metadata["manifests"]
            and (not metadata["external_packages"] or metadata.get("optional_packages"))
            and d["manifest"] is None
            and d["tool_version"] is None,
            "Declared dependencies cannot be silently skipped. Select and review the existing manager.",
        )
    elif d["manager"] == "conan":
        require(
            b["system"] == "cmake"
            and d["manifest"] == "conanfile.txt"
            and "conanfile.txt" in files
            and d["tool_version"] == "2.27.1",
            "Conan execution supports existing conanfile.txt with reviewed Conan2.27.1 and root CMake.",
        )
        require(metadata["pinned"], "Conan requirements must preserve explicit version constraints.")
    else:
        require(
            b["system"] == "cmake"
            and d["manifest"] == "vcpkg.json"
            and "vcpkg.json" in files
            and metadata.get("baseline") == d["tool_version"]
            and metadata["pinned"],
            "vcpkg execution requires its exact existing builtin-baseline commit and root CMake.",
        )
    # Microsoft's compiler for the Windows build (v25). no UB sanitizer, no LLVM output, and a test
    # harness is built by Clang, so plain CMake projects only.
    require(
        "compiler" not in b
        or (
            b["compiler"] == "msvc"
            and b["system"] == "cmake"
            and d["manager"] == "none"
            and not value.get("test_harnesses")
            and not value.get("build_modes")
        ),
        "Microsoft's compiler can be chosen only for a CMake project that gets no libraries through Conan or "
        "vcpkg and has no test harness or build mode of ours.",
    )
    # a Windows check with the build's own library folders on its path (v26). only the build's: the one
    # value names the build folder, and only a CMake build makes such libraries here.
    require(
        "library_path" not in b or (b["library_path"] == "build" and b["system"] == "cmake"),
        "Only the build's own library folders can be put on the path of a Windows check, for a CMake project.",
    )
    # a tool the project's tests start with, put on a Linux build machine (v30). only valgrind, only
    # for CMake projects: their tests are CTest's, where such a test lives.
    require(
        "tools" not in b or (b["tools"] == ["valgrind"] and b["system"] == "cmake"),
        "Only valgrind can be put on a Linux build machine, for a CMake project.",
    )
    modes = value.get("build_modes", [])
    require(isinstance(modes, list) and len(modes) <= 3, "Review at most3 optimization/sanitizer modes.")
    for mode in modes:
        require(
            set(mode) == {"name", "optimization", "sanitizers"}
            and re.fullmatch("[A-Za-z][A-Za-z0-9_-]{0,31}", mode["name"])
            and mode["optimization"] in ("O0", "O2")
            and mode["sanitizers"] in ([], ["undefined"], ["signed-integer-overflow"]),
            "Invalid frozen build mode.",
        )
    require(len({m["name"] for m in modes}) == len(modes), "Build mode names must be distinct.")
    harnesses = value.get("test_harnesses", [])
    require(isinstance(harnesses, list) and len(harnesses) <= 8, "Review at most8 auxiliary test harnesses.")
    for h in harnesses:
        require(
            set(h) == {"name", "files", "sources", "include_dirs"}
            and re.fullmatch("[A-Za-z][A-Za-z0-9_-]{0,47}", h["name"]),
            "Invalid auxiliary harness configuration.",
        )
        require(
            isinstance(h["files"], dict)
            and 0 < len(h["files"]) <= 8
            and all(isinstance(v, str) and len(v) <= 12000 for v in h["files"].values()),
            "Review bounded test source bytes.",
        )
        auxiliary = source_files({n: base64.b64decode(raw, validate=True) for n, raw in h["files"].items()})
        require(not set(auxiliary) & set(files), "Test harness source must stay outside production project source.")
        require(
            isinstance(h["sources"], list)
            and h["sources"]
            and all(n in files and PurePosixPath(n).suffix.lower() in SOURCE for n in h["sources"]),
            "Select the existing production translation units used by this harness.",
        )
        require(
            isinstance(h["include_dirs"], list) and len(h["include_dirs"]) <= 16, "Invalid harness include directories."
        )
        for folder in h["include_dirs"]:
            path(folder, True)
    require(len({h["name"] for h in harnesses}) == len(harnesses), "Auxiliary harness names must be distinct.")
    if b["system"] == "cmake":
        require("CMakeLists.txt" in files, "Root CMakeLists.txt is missing.")
    else:
        require(
            not (any(n.endswith(".c") for n in b["sources"]) and any(not n.endswith(".c") for n in b["sources"])),
            "Mixed C/C++ translation units require a root CMake configuration.",
        )
        require(
            sum(bool(re.search(r"\bmain\s*\(", files[n].decode())) for n in b["sources"]) == 1,
            "Select one recognizable main() for the direct executable.",
        )
    return value


def normalize(checks):
    require(
        isinstance(checks, list) and 0 < len(checks) <= 64,
        "Review one to16 input-only checks, reusing existing project tests.",
    )
    names = []
    for c in checks:
        require(
            set(c) in ({"name", "command", "inputs", "behavior"}, {"name", "command", "inputs", "behavior", "mode"})
            and re.fullmatch("[A-Za-z0-9_-]{1,48}", c["name"]),
            "Invalid input-only check.",
        )
        require(
            c["name"] not in ("configure", "build", "dependencies", "compiler") and c["name"] not in names,
            "Check names must be unique and separate from build operations.",
        )
        require(
            set(c["inputs"]) == {"stdin"}
            and isinstance(c["inputs"]["stdin"], str)
            and len(c["inputs"]["stdin"].encode()) <= 8192
            and "\0" not in c["inputs"]["stdin"],
            "Invalid stdin.",
        )
        cmd = c["command"]
        require(
            isinstance(cmd, list)
            and 1 <= len(cmd) <= 33
            and (cmd[0] in ("{program}", "{ctest}") or re.fullmatch(r"\{harness:[A-Za-z][A-Za-z0-9_-]{0,47}\}", cmd[0]))
            and all(isinstance(a, str) and len(a) <= 1024 and "\0" not in a for a in cmd),
            "Checks must invoke the configured program or existing CTest suite; no shell.",
        )
        if cmd[0] == "{ctest}":
            require(
                not c["inputs"]["stdin"]
                and len(cmd) <= 1 + LIMITS["tests"]
                and len(set(cmd[1:])) == len(cmd) - 1
                and all(re.fullmatch(r"[A-Za-z0-9_.+:-]{1,96}", n) for n in cmd[1:]),
                "Select up to 25 literal CTest names without arguments or stdin.",
            )
        require(
            isinstance(c["behavior"], str) and 0 < len(c["behavior"]) <= 512,
            "Describe each proposed check without expected answers.",
        )
        if "mode" in c:
            require(bool(re.fullmatch("[A-Za-z][A-Za-z0-9_-]{0,31}", c["mode"])), "Invalid check mode.")
        names.append(c["name"])
        if c["command"][0] == "{ctest}":
            names.append(c["name"] + "-inventory")
    require(
        len(names) == len(set(names)) and sum(c["command"][0] == "{ctest}" for c in checks) <= 1,
        "Check/inventory names must be distinct; reuse one existing CTest suite.",
    )
    return checks


def execution_root(platform):
    return (
        "C:/mission-control-project"
        if platform["os"] == "windows"
        else ("/private" if platform["os"] == "macos" else "") + WORKSPACE
    )


def executable_name(name, platform):
    return name + ".exe" if platform["os"] == "windows" and not name.lower().endswith(".exe") else name


def conan_profile(platform, config, clang_major):
    """native compiler and C runtime identity; Windows LLVM uses MSVC, never libstdc++."""
    platform_id(platform)  # refuses a platform we don't support
    values = dict(
        os="Windows" if platform["os"] == "windows" else "Macos" if platform["os"] == "macos" else "Linux",
        arch="armv8" if platform["cpu"] == "arm64" else "x86_64",
        compiler="apple-clang" if platform["os"] == "macos" else "clang",
    )
    values["compiler.version"] = str(clang_major)
    if platform["os"] == "windows":
        values.update(
            {"compiler.runtime": "static", "compiler.runtime_type": "Release", "compiler.runtime_version": "v144"}
        )
    else:
        values["compiler.libcxx"] = "libc++" if platform["os"] == "macos" else "libstdc++11"
    values.update({"compiler.cppstd": config["build"]["cxx_standard"].replace("c++", ""), "build_type": "Release"})
    conf = "tools.build:jobs=1\ntools.cmake.cmaketoolchain:user_presets=\n"
    if platform["os"] == "windows":
        conf += 'tools.cmake.cmaketoolchain:generator=Ninja\ntools.build:compiler_executables={"c":"clang","cpp":"clang++"}\n'
    return "[settings]\n" + "".join(k + "=" + v + "\n" for k, v in values.items()) + "[conf]\n" + conf


def cmake_driver(config, platform):
    """the Clang driver a CMake project is configured with here.

    on Windows that's clang-cl, Clang's Microsoft-style driver. CMake then sets MSVC and the project
    takes the settings its Windows users get (cwalk only defines _CRT_SECURE_NO_WARNINGS under MSVC).
    still Clang. projects whose libraries come through vcpkg or Conan keep clang: their profiles name
    clang and haven't been shown to hold up under clang-cl. direct builds aren't CMake, keep clang too.
    """
    windows = platform["os"] == "windows"
    if windows and config["build"]["system"] == "cmake" and config["dependencies"]["manager"] == "none":
        # "cl" is Microsoft's own compiler, when someone picked it for this check (v25).
        return "cl" if config["build"].get("compiler") == "msvc" else "clang-cl"
    return "clang"


def toolchain(config, platform, earlier=False):
    """a request's reviewed toolchain. `earlier` = the shape helpers up to v15 reviewed.

    that shape has no CMake pin and no driver. a request saved with it keeps its own commands
    (steps(..., toolchain=...)), so a saved run reads as it did.
    """
    value = dict(
        policy="Native preinstalled Clang/LLVM, CMake; reviewed dependency setup only. Binaries built from source, not retained IR.",
        clang_major=20 if platform["os"] == "windows" else 17 if platform["os"] == "macos" else 18,
        sanitizers=config["sanitizers"],
        commands=[["clang", "--version"], ["clang++", "--version"], ["cmake", "--version"]],
    )
    if earlier:
        return value
    driver = cmake_driver(config, platform)
    value["policy"] = (
        "Native preinstalled Clang/LLVM; CMake " + CMAKE_VERSION + " installed by the build helper and checked;"
        " reviewed dependency setup only. Binaries built from source, not retained IR."
    )
    value["commands"] += [["ctest", "--version"], *([["clang-cl", "--version"]] if driver == "clang-cl" else [])]
    if driver == "cl":
        # with no argument, cl prints its name and version and compiles nothing.
        value["policy"] = (
            "Microsoft's C/C++ compiler from the preinstalled Visual Studio tools, chosen for this check; CMake "
            + CMAKE_VERSION
            + " installed by the build helper and checked. No sanitizer and no LLVM output with this compiler."
            " Binaries built from source."
        )
        value["commands"] += [["cl"]]
        value["sanitizers"] = []
    value.update(cmake=CMAKE_VERSION, driver=driver)
    return value


def cacheable_packages(files, config, platform):
    if platform != PLATFORMS["windows-x64"] or config["dependencies"]["manager"] != "vcpkg":
        return False
    if "vcpkg-configuration.json" in files or config.get("build_modes"):
        return False
    doc = decode(files["vcpkg.json"])
    allowed = {"name", "version", "version-string", "version-semver", "description", "dependencies", "builtin-baseline"}
    return (
        not set(doc) - allowed
        and bool(doc.get("dependencies"))
        and all(isinstance(n, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]*", n) for n in doc["dependencies"])
    )


def _steps(files, config, checks, platform, phase, driver="clang", *, earlier=False, whole_output=False):
    """fixed commands; every uploaded build instruction runs remotely."""
    configuration(files, config, earlier=earlier)
    normalize(checks)
    require(
        not any(c["command"][0] == "{ctest}" for c in checks) or config["build"]["system"] == "cmake",
        "Existing CTest checks require the root CMake project; direct builds cannot invent a suite.",
    )
    key = platform_id(platform)
    windows = platform["os"] == "windows"
    root = execution_root(platform)
    src, build = root + "/source", root + "/build"
    b, d = config["build"], config["dependencies"]
    clang = "clang++" if any(PurePosixPath(n).suffix.lower() != ".c" for n in b["sources"]) else "clang"
    result = []

    def add(name, argv, kind="build", stdin=""):
        result.append(dict(name=name, argv=argv, phase=kind, stdin=stdin))

    # a 32-bit build (v31) is only for projects with no outside library: Conan and vcpkg would fetch
    # 64-bit ones. and no valgrind beside it: nobody has run a 32-bit program under it here.
    require(
        key not in BUILT_ON or d["manager"] == "none",
        "A project that needs outside libraries cannot be built for 32-bit Linux yet.",
    )
    require(
        key not in BUILT_ON or not b.get("tools"),
        "valgrind is not installed beside a 32-bit build yet.",
    )
    if phase != "target-verify":
        # 32-bit C and C++ libraries first (v31): nothing configures without them.
        for at, argv in enumerate(LINUX_32_BIT if key in BUILT_ON else ()):
            add("32-bit-libraries" + ("-list" if not at else ""), list(argv), "dependency")
        # a tool picked for this check (v30) is installed first, on Linux only: the same plan is the
        # target's, and a Windows or Mac target has no such package.
        for tool in b.get("tools", []) if platform["os"] == "linux" else []:
            for at, argv in enumerate(LINUX_TOOLS[tool]):
                add("tool-" + tool + ("-list" if not at else ""), list(argv), "dependency")
        _dependency_steps(d, root, windows, add, src, files, config, platform)
        flags = _compiler_flags(b, key, windows, config)
        _configure_steps(
            b, src, build, windows, flags, d, root, platform, files, config, add, phase, checks, clang, driver, earlier
        )
        _harness_and_build_steps(phase, config, add, b, flags, src, root, build, platform)
        _analysis_steps(phase, windows, b, d, add, src, root, driver, key)
    _check_steps(phase, checks, add, build, root, b, config, platform, whole_output)
    return result


def _dependency_steps(d, root, windows, add, src, files, config, platform):
    """steps that fetch the project's libraries through Conan or vcpkg, at its pinned versions."""
    if d["manager"] == "conan":
        python = root + ("/tools/Scripts/python.exe" if windows else "/tools/bin/python")
        add("dependency-tools", ["python" if windows else "python3", "-m", "venv", root + "/tools"], "dependency")
        add(
            "dependency-tool-install",
            [python, "-m", "pip", "install", "--disable-pip-version-check", "conan==" + d["tool_version"]],
            "dependency",
        )
        args = [
            root + ("/tools/Scripts/conan.exe" if windows else "/tools/bin/conan"),
            "install",
            src + "/conanfile.txt",
            "--profile:host",
            root + "/conan-profile",
            "--profile:build",
            root + "/conan-profile",
            "--build=missing",
            "--output-folder",
            root + "/dependencies",
            "--format=json",
            "--out-file",
            root + "/resolved-graph.json",
            "--lockfile-out",
            root + "/resolved.lock",
        ]
        if "conan.lock" in files:
            args += ["--lockfile", src + "/conan.lock"]
        parser = configparser.ConfigParser(allow_no_value=True, interpolation=None)
        parser.optionxform = str
        parser.read_string(files["conanfile.txt"].decode())
        generators = list(parser["generators"]) if parser.has_section("generators") else []
        for generator in ("CMakeDeps", "CMakeToolchain"):
            if generator not in generators:
                args += ["-g", generator]
        add("dependencies", args, "dependency")
        add(
            "dependency-policy",
            [
                "python" if windows else "python3",
                "tools/ci/project_execution.py",
                "dependency-policy",
                "--root",
                root,
            ],
            "dependency",
        )
    elif d["manager"] == "vcpkg":
        add(
            "dependency-checkout",
            ["git", "clone", "--filter=blob:none", "https://github.com/microsoft/vcpkg.git", root + "/vcpkg"],
            "dependency",
        )
        add(
            "dependency-pin",
            ["git", "-C", root + "/vcpkg", "checkout", "--detach", d["tool_version"]],
            "dependency",
        )
        add(
            "dependency-bootstrap",
            (
                ["cmd.exe", "/d", "/c", root + "/vcpkg/bootstrap-vcpkg.bat", "-disableMetrics"]
                if windows
                else [root + "/vcpkg/bootstrap-vcpkg.sh", "-disableMetrics"]
            ),
            "dependency",
        )
        if cacheable_packages(files, config, platform):
            add(
                "dependency-package-install",
                [
                    root + "/vcpkg/vcpkg.exe",
                    "install",
                    "--triplet=x64-windows-static",
                    "--x-manifest-root=" + root + "/package-manifest",
                    "--x-install-root=" + root + "/packages-installed",
                    "--binarysource=clear",
                    "--binarysource=files," + root + "/package-cache,readwrite",
                ],
                "dependency",
            )


def _compiler_flags(b, key, windows, config):
    """compiler options every build of this project gets here."""
    flags = ["-O2", "-Wall", "-Wextra", "-fno-color-diagnostics", *["-D" + v for v in b["definitions"]]]
    if key in ("macos-arm64", "linux-x64", "windows-arm64", "linux-x86"):
        flags.append("--target=" + TRIPLES[key])
    if windows and b["system"] == "direct":
        flags += ["-fms-runtime-lib=static"]
    if config["sanitizers"]:
        flags += ["-fsanitize=" + ",".join(config["sanitizers"]), "-fno-sanitize-recover=all"]
    return flags


def _clang_cl_flags(b, key, config):
    """_compiler_flags in clang-cl's spelling, for a CMake project built with clang-cl.

    clang-cl reads -Wall as /Wall (= -Weverything) and ignores -O0; /W4 is -Wall -Wextra. definitions,
    --target, color and sanitizer options are the same words. the UBSan runtime is named in each object,
    and the helper puts Clang's runtime folder on the linker's LIB path, since CMake runs the linker.
    """
    flags = ["/O2", "/W4", "-fno-color-diagnostics", *["-D" + v for v in b["definitions"]]]
    if key == "windows-arm64":
        flags.append("--target=" + TRIPLES[key])
    if config["sanitizers"]:
        flags += ["-fsanitize=" + ",".join(config["sanitizers"]), "-fno-sanitize-recover=all"]
    return flags


def _cl_flags(b):
    """what Microsoft's compiler gets beyond the project's own settings: the reviewed definitions, nothing
    else. warnings and optimization are the project's and CMake's, like its own Windows users get.
    no UB sanitizer there, so none asked for.
    """
    return ["-D" + v for v in b["definitions"]]


def _configure_steps(
    b, src, build, windows, flags, d, root, platform, files, config, add, phase, checks, clang, driver, earlier
):
    """configure: CMake when the project uses it, a direct compile otherwise."""
    if b["system"] == "cmake":
        if driver == "clang-cl":
            # _INIT, not the flags themselves: CMake adds its Windows defaults (like /EHsc, without which C++
            # exceptions are off), same as for the project's own users.
            cl = " ".join(_clang_cl_flags(b, platform_id(platform), config))
            compilers = ["-DCMAKE_C_COMPILER=clang-cl", "-DCMAKE_CXX_COMPILER=clang-cl"]
            options = ["-DCMAKE_C_FLAGS_INIT=" + cl, "-DCMAKE_CXX_FLAGS_INIT=" + cl]
        elif driver == "cl":
            cl = " ".join(_cl_flags(b))
            compilers = ["-DCMAKE_C_COMPILER=cl", "-DCMAKE_CXX_COMPILER=cl"]
            options = ["-DCMAKE_C_FLAGS_INIT=" + cl, "-DCMAKE_CXX_FLAGS_INIT=" + cl] if cl else []
        else:
            compilers = ["-DCMAKE_C_COMPILER=clang", "-DCMAKE_CXX_COMPILER=clang++"]
            options = ["-DCMAKE_C_FLAGS=" + " ".join(flags), "-DCMAKE_CXX_FLAGS=" + " ".join(flags)]
        argv = [
            "cmake",
            "-S",
            src,
            "-B",
            build,
            "-G",
            "Ninja" if windows else "Unix Makefiles",
            "-DCMAKE_BUILD_TYPE=Release",
            *compilers,
            "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON",
            *options,
            "-DCMAKE_FIND_USE_PACKAGE_REGISTRY=OFF",
            "-DCMAKE_FIND_USE_SYSTEM_PACKAGE_REGISTRY=OFF",
        ]
        if windows:
            argv += ["-DCMAKE_POLICY_DEFAULT_CMP0091=NEW", "-DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded"]
        if d["manager"] == "conan":
            argv += ["-DCMAKE_TOOLCHAIN_FILE=" + root + "/dependencies/conan_toolchain.cmake"]
        elif d["manager"] == "vcpkg":
            argv += [
                "-DCMAKE_TOOLCHAIN_FILE=" + root + "/vcpkg/scripts/buildsystems/vcpkg.cmake",
                "-DVCPKG_TARGET_TRIPLET="
                + (
                    ("arm64" if platform["cpu"] == "arm64" else "x64")
                    + "-"
                    + {"macos": "osx", "windows": "windows-static", "linux": "linux"}[platform["os"]]
                ),
            ]
        if cacheable_packages(files, config, platform):
            argv += ["-DVCPKG_INSTALLED_DIR=" + root + "/packages-installed", "-DVCPKG_MANIFEST_INSTALL=OFF"]
        argv += ["-D" + v for v in b.get("options", [])]
        if d["manager"] == "none" and not earlier:
            argv += [
                "-DCMAKE_DISABLE_FIND_PACKAGE_" + name + "=TRUE"
                for name in dependency_metadata(files, options=b.get("options", ())).get("optional_packages", [])
            ]
        add("configure", argv)
        add(
            "build",
            [
                "cmake",
                "--build",
                build,
                "--target",
                (
                    "all"
                    if phase != "target-analysis" and any(c["command"][0] == "{ctest}" for c in checks)
                    else b["target"]
                ),
                "--parallel",
                "1",
                "--verbose",
            ],
        )
    else:
        add(
            "build",
            [
                clang,
                "-std=" + b["cxx_standard" if clang == "clang++" else "c_standard"],
                *flags,
                *sum((["-I", src + ("/" + n if n != "." else "")] for n in b["include_dirs"]), []),
                *[src + "/" + n for n in b["sources"]],
                "-o",
                build + "/" + executable_name(b["executable"], platform),
            ],
        )


def _harness_and_build_steps(phase, config, add, b, flags, src, root, build, platform):
    """build the project and any test harnesses with it."""
    if phase != "target-analysis":
        for h in config.get("test_harnesses", []):
            add(
                "harness-build-" + h["name"],
                [
                    "clang",
                    "-std=" + b["c_standard"],
                    *flags,
                    *sum((["-I", src + ("/" + n if n != "." else "")] for n in h["include_dirs"]), []),
                    *[
                        root + "/harnesses/" + h["name"] + "/" + n
                        for n in sorted(h["files"])
                        if PurePosixPath(n).suffix.lower() in SOURCE
                    ],
                    *[src + "/" + n for n in h["sources"]],
                    "-o",
                    build + "/" + executable_name("harness-" + h["name"], platform),
                ],
            )


def _analysis_steps(phase, windows, b, d, add, src, root, driver="clang", key=None):
    """write out LLVM's intermediate form for inspection. nothing runs.

    None for a Microsoft-compiler build: its compile commands aren't Clang's.
    """
    if driver == "cl":
        return
    if phase == "target-analysis" or (windows and phase == "target-check"):
        # LLVM is made from source on this target. these IR files are for diagnosis only,
        # never claimed as the input of target builds.
        for i, name in enumerate(b["sources"]):
            compiler = "clang" if name.endswith(".c") else "clang++"
            (
                add(
                    "llvm-" + str(i),
                    [
                        compiler,
                        "-S",
                        "-emit-llvm",
                        "-g",
                        "-O0",
                        "-fno-color-diagnostics",
                        # for a platform built on another's machine, the LLVM form is that platform's too.
                        *(["--target=" + TRIPLES[key]] if key in BUILT_ON else []),
                        "-std=" + b["c_standard" if compiler == "clang" else "cxx_standard"],
                        *["-D" + v for v in b["definitions"]],
                        *sum((["-I", src + ("/" + n if n != "." else "")] for n in b["include_dirs"]), []),
                        *[src + "/" + name],
                        "-o",
                        root + "/ir/" + str(i) + ".ll",
                    ],
                    "analysis",
                )
                if d["manager"] == "none" and b["system"] == "direct"
                else None
            )
        if b["system"] == "cmake":
            add(
                "llvm-evidence",
                [
                    "python" if windows else "python3",
                    "tools/ci/project_execution.py",
                    "emit-ir",
                    "--root",
                    root,
                    "--sources-json",
                    json.dumps(b["sources"], separators=(",", ":")),
                ],
                "analysis",
            )


def _check_steps(phase, checks, add, build, root, b, config, platform, whole_output=False):
    """run the reviewed checks: the project's own tests and any saved input cases."""
    if phase in ("original", "target-verify", "target-check"):
        for c in checks:
            if c["command"][0] == "{ctest}":
                selected = c["command"][1:]
                match = ["-R", "^(" + "|".join(re.escape(n) for n in selected) + ")$"] if selected else []
                add(
                    c["name"] + "-inventory", ["ctest", "--test-dir", build, *match, "--show-only=json-v1"], "inventory"
                )
                add(
                    c["name"],
                    [
                        "ctest",
                        "--test-dir",
                        build,
                        *match,
                        "--output-on-failure",
                        "--no-tests=error",
                        *(["--test-output-size-passed", str(LIMITS["passed_output_bytes"])] if whole_output else []),
                        "--output-junit",
                        root + "/" + c["name"] + "-junit.xml",
                    ],
                    "check",
                )
            else:
                executable = b["executable"]
                if c["command"][0].startswith("{harness:"):
                    name = c["command"][0][9:-1]
                    require(
                        name in [h["name"] for h in config.get("test_harnesses", [])],
                        "Select and review the existing auxiliary harness source before execution; it is never silently omitted.",
                    )
                    executable = "harness-" + name
                add(
                    c["name"],
                    [build + "/" + executable_name(executable, platform), *c["command"][1:]],
                    "check",
                    c["inputs"]["stdin"],
                )


# ---- what a check prints differently on the same machine (v24) ----
# a field = a run of letters, digits and . _ : + -, so a number, a time or an address is one field.
_FIELD = re.compile(r"([0-9A-Za-z_.:+\-]+)")
SET_ASIDE_LINES = 3


def _line_set_aside(first, again, target):
    if target == first:
        return True
    if first == again:
        return False
    a, b, t = _FIELD.split(first), _FIELD.split(again), _FIELD.split(target)
    # same shape twice: the target may differ only where the two runs differed by themselves.
    if len(a) == len(b):
        return len(t) == len(a) and all(x == z or x != y for x, y, z in zip(a, b, t))
    # different shape the second time: the target must keep what both runs start and end with.
    most = min(len(first), len(again))
    head = 0
    while head < most and first[head] == again[head]:
        head += 1
    tail = 0
    while tail < most - head and first[-1 - tail] == again[-1 - tail]:
        tail += 1
    return (
        len(target) >= head + tail and target[:head] == first[:head] and (not tail or target[-tail:] == first[-tail:])
    )


def set_aside(first, again, target):
    """does `target` differ from `first` only where `again` (a second run on first's machine) does too?

    None if anything else differs. otherwise the first lines that show it, each [first, again, target],
    cut to 160 chars; [] when they're the same. line by line, so an extra line or a line ending is a
    difference.
    """
    if first == target:
        return []
    if not all(isinstance(v, str) for v in (first, again, target)):
        return None
    a, b, t = (v.splitlines(keepends=True) for v in (first, again, target))
    if not len(a) == len(b) == len(t):
        return None
    shown = []
    for x, y, z in zip(a, b, t):
        if x == z:
            continue
        if not _line_set_aside(x, y, z):
            return None
        if len(shown) < SET_ASIDE_LINES:
            shown.append([v.rstrip("\r\n")[:160] for v in (x, y, z)])
    return shown


def mac_short_folder(report):
    """the other name of the helper's Mac folder: without `/private` in front. None for other systems,
    and when the folder isn't under /private/tmp.

    /tmp links to /private/tmp on every Mac. the helper uses the full name; CMake and CTest use the link.
    """
    plan = report["request"]["capture_plan"]
    workspace = plan["runner"]["workspace"]
    if plan["platform"]["os"] != "macos" or not isinstance(workspace, str):
        return None
    return workspace[len("/private") :] if workspace.startswith("/private/tmp/") else None


def by_its_full_name(text, workspace, short):
    """`text` with the helper's folder written by its full name wherever the link name is used.

    only whole folder names: at the start or after a char that can't be in a file name, and followed by
    `/`, the end, or such a char. /var/tmp/mission-control-project and /tmp/mission-control-project2
    are other folders.
    """
    if not short or not isinstance(text, str) or short not in text:
        return text
    return re.sub(r"(?<![\w./-])" + re.escape(short) + r"(?=/|$|[^\w.-])", lambda _: workspace, text)


# tools that come with the helper's CMake, in one folder.
HELPER_TOOLS = ("cmake", "ctest", "cpack")


def helper_cmake_place(report):
    """where the helper's own CMake is on this report's machine: its folder, and whether it's Windows.
    None when the report doesn't say.

    the report names the CMake the helper found and ran (`environment.tools`). Windows file names ignore
    case and slash direction, so the folder is kept lowercase with `/`.
    """
    tools = (report.get("environment") or {}).get("tools")
    found = tools.get("cmake") if isinstance(tools, dict) else None
    path = found.get("path") if isinstance(found, dict) else None
    if not isinstance(path, str):
        return None
    windows = report["request"]["capture_plan"]["platform"]["os"] == "windows"
    plain = path.replace("\\", "/").lower() if windows else path
    folder, _, name = plain.rpartition("/")
    if not folder or name != ("cmake.exe" if windows else "cmake"):
        return None
    return folder, windows


def helper_tool(word, place):
    """`{helper-cmake}` (or ctest, cpack) when this word is that tool in the helper's CMake folder, whole;
    None for any other word, or when the folder isn't known.
    """
    if not place or not isinstance(word, str):
        return None
    folder, windows = place
    plain = word.replace("\\", "/").lower() if windows else word
    for tool in HELPER_TOOLS:
        if plain == folder + "/" + tool + (".exe" if windows else ""):
            return "{helper-" + tool + "}"
    return None


def second_runs(report):
    """each check's result on its second original run, by check name."""
    stages = (report.get("response") or {}).get("stages", report.get("stages", []))
    return {s["name"][: -len("-again")]: s for s in stages if s["phase"] == "repeat" and s["name"].endswith("-again")}


def _again(commands):
    """each check again, after all of them. only name, phase and CTest's record file differ."""
    again = []
    for c in commands:
        if c["phase"] != "check":
            continue
        argv = list(c["argv"])
        if argv[0] == "ctest" and "--output-junit" in argv:
            argv[-1] = argv[-1][: -len("-junit.xml")] + "-again-junit.xml"
        again.append(dict(c, name=c["name"] + "-again", phase="repeat", argv=argv))
    names = [c["name"] for c in commands + again]
    require(len(names) == len(set(names)), "A check is named like the second run of another check; rename one of them.")
    return commands + again


def steps(files, config, checks, platform, phase, *, toolchain=None, earlier=False, whole_output=False, twice=False):
    """the commands for a plan. `toolchain` is a saved request's: one from before v16 keeps clang.

    `whole_output` is for helpers from v23 (keep passing output up to 64 KiB). off unless we know the
    helper running it is one, so every plan for an older helper, and every saved one, reads the same.
    `twice` is the same for v24+, which runs each original check a second time.
    """
    configuration(files, config, earlier=earlier)
    normalize(checks)
    if toolchain is None:
        driver = cmake_driver(config, platform)
    else:
        driver = toolchain.get("driver", "clang")
    if not config.get("build_modes"):
        result = _steps(files, config, checks, platform, phase, driver, earlier=earlier, whole_output=whole_output)
        return _again(result) if twice and phase == "original" else result
    result = []
    for mode in config["build_modes"]:
        subset = [{k: v for k, v in c.items() if k != "mode"} for c in checks if c.get("mode") == mode["name"]]
        require(subset, "Each frozen build mode needs its original reviewed inputs.")
        selected = {k: v for k, v in config.items() if k != "build_modes"}
        selected = dict(selected, sanitizers=mode["sanitizers"])
        for command in _steps(
            files, selected, subset, platform, phase, driver, earlier=earlier, whole_output=whole_output
        ):
            command = dict(command)
            if command["phase"] != "check":
                command["name"] = mode["name"] + "-" + command["name"]
            command["mode"] = mode["name"]
            root = execution_root(platform)

            def relocate(argument, root=root, mode=mode):
                for folder in ("build", "ir"):
                    argument = re.sub(
                        re.escape(root + "/" + folder) + r"(?=/|$)",
                        root + "/" + folder + "/" + mode["name"],
                        argument,
                        count=1,
                    )
                return argument

            # only the executable is a path in a check. the rest of argv is frozen user input and never
            # gets path substitution.
            command["argv"] = (
                [relocate(command["argv"][0]), *command["argv"][1:]]
                if command["phase"] == "check"
                else [relocate(a) for a in command["argv"]]
            )
            if command["phase"] != "check":

                def optimization(argument, mode=mode):
                    if argument == "-O2":
                        return "-" + mode["optimization"]
                    for flag in ("-DCMAKE_C_FLAGS=", "-DCMAKE_CXX_FLAGS="):
                        if argument.startswith(flag + "-O2 "):
                            return flag + "-" + mode["optimization"] + argument[len(flag + "-O2") :]
                    # clang-cl ignores -O0; its words are /Od and /O2.
                    for flag in ("-DCMAKE_C_FLAGS_INIT=", "-DCMAKE_CXX_FLAGS_INIT="):
                        if argument.startswith(flag + "/O2 "):
                            cl = {"O0": "/Od", "O2": "/O2"}[mode["optimization"]]
                            return flag + cl + argument[len(flag + "/O2") :]
                    return argument

                command["argv"] = [optimization(a) for a in command["argv"]]
            if command["name"].endswith("llvm-evidence"):
                command["argv"] += ["--mode", mode["name"]]
            result.append(command)
    result = [s for s in result if s["phase"] != "check"] + [s for s in result if s["phase"] == "check"]
    return _again(result) if twice and phase == "original" else result


def describe(files, checks, platform, nonce, config, *, earlier=False):
    configuration(files, config, earlier=earlier)
    normalize(checks)
    key = platform_id(platform)
    require(re.fullmatch("[a-f0-9]{32}", nonce), "Invalid execution correlation identity.")
    require(
        key in RUNNERS,
        "No matching native runner is configured for this CPU. Target-aware local analysis is available; runtime checks remain untested.",
    )
    return dict(
        provider=PROFILE,
        platform=platform,
        runner=RUNNERS[key],
        workspace=execution_root(platform),
        source_files={n: base64.b64encode(raw).decode() for n, raw in sorted(files.items())},
        config=config,
        config_sha256=identity(config),
        toolchain=toolchain(config, platform),
        limits=LIMITS,
    )


def request(plan, commit, phase, *, build=None, repository=None):
    require(phase in PHASES, "Unsupported execution phase.")
    result = dict(
        version=1,
        profile=PROFILE,
        repository=repository,
        workflow=WORKFLOW,
        source_revision=commit,
        phase=phase,
        capture_plan=plan,
        capture_plan_sha256=identity(plan),
        created_at=plan["created_at"],
        expires_at=plan["expires_at"],
        build=build,
    )
    result["review_sha256"] = identity(result)
    validate(result)
    return result


def validate(value, *, historical=True):
    require(
        set(value)
        == {
            "version",
            "profile",
            "repository",
            "workflow",
            "source_revision",
            "phase",
            "capture_plan",
            "capture_plan_sha256",
            "created_at",
            "expires_at",
            "build",
            "review_sha256",
        }
        and value["version"] == 1
        and value["profile"] == PROFILE
        and isinstance(value["repository"], str)
        and re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", value["repository"])
        and value["workflow"] == WORKFLOW,
        "Unknown shared execution profile or missing explicit repository.",
    )
    require(
        re.fullmatch("[a-f0-9]{40}", value["source_revision"]) and value["phase"] in PHASES,
        "Unknown producer or operation.",
    )
    require(
        value["review_sha256"] == identity({k: v for k, v in value.items() if k != "review_sha256"}),
        "Reviewed execution request changed.",
    )
    p = value["capture_plan"]
    r = p["runner"]
    require(
        all(
            re.fullmatch("[a-f0-9]{32}", str(p.get(k, "")))
            for k in ("id", "revision", "execution_source_revision", "original_revision")
        )
        and all(
            re.fullmatch("[a-f0-9]{64}", str(p.get(k, "")))
            for k in ("source_sha256", "current_source_sha256", "original_source_sha256")
        ),
        "Execution and current-source revision identities must be explicit.",
    )
    if value["phase"] == "target-analysis":
        require(
            p["execution_source_revision"] == p["original_revision"]
            and p["source_sha256"] == p["original_source_sha256"],
            "Target analysis must compile unchanged original source.",
        )
    else:
        require(
            p["execution_source_revision"] == p["revision"] and p["current_source_sha256"] == p["source_sha256"],
            "Accepted/current-source execution revision changed.",
        )
    require(
        identity(p) == value["capture_plan_sha256"]
        and value["created_at"] == p["created_at"]
        and value["expires_at"] == p["expires_at"]
        and 0 < value["expires_at"] - value["created_at"] <= 901,
        "Invalid plan identity or lifetime.",
    )
    require(
        historical or value["created_at"] <= time.time() + 30 and value["expires_at"] >= time.time(),
        "Execution review expired.",
    )
    require(
        isinstance(r.get("source_files"), dict)
        and len(r["source_files"]) <= SOURCE_FILES
        and all(
            isinstance(s, str) and len(s) <= 4 * ((SOURCE_FILE_BYTES + 2) // 3) for s in r["source_files"].values()
        ),
        "Source payload exceeds its bound.",
    )
    files = source_files({n: base64.b64decode(raw, validate=True) for n, raw in r["source_files"].items()})
    require(
        p["manifest"] == manifest(files) and p["source_sha256"] == identity(manifest(files)),
        "Source bytes differ from the reviewed immutable revision.",
    )
    earlier = r.get("limits") in _EARLIER_COMMANDS
    expected = describe(files, p["checks"], p["platform"], p["nonce"], r["config"], earlier=earlier)
    if r.get("limits") in EARLIER_LIMITS:
        expected = dict(expected, limits=r["limits"])
    # a request reviewed for a helper up to v15 has no CMake pin or driver in its toolchain.
    if isinstance(r, dict) and r.get("toolchain") == toolchain(r["config"], p["platform"], earlier=True):
        expected = dict(expected, toolchain=r["toolchain"])
    require(r == expected, "Commands, dependencies, configuration or platform changed.")
    # only a request for v25+ may name Microsoft's compiler: older ones have no such build.
    require(
        "compiler" not in r["config"]["build"] or "windows_compilers" in r["limits"],
        "This request names Microsoft's compiler, which its build helper does not have.",
    )
    # nor may a request for a helper before v26 ask for library folders on a check's path.
    require(
        "library_path" not in r["config"]["build"] or "windows_library_folders" in r["limits"],
        "This request asks for the build's library folders on a check's path, which its build helper cannot do.",
    )
    # nor may a request for a helper before v30 ask for a tool on its build machine.
    require(
        "tools" not in r["config"]["build"] or "linux_tools" in r["limits"],
        "This request asks for a tool on the build machine, which its build helper cannot install.",
    )
    # nor may a request for a helper before v31 be for a platform built on another's machine.
    require(
        platform_id(p["platform"]) not in BUILT_ON or "linux_32_bit" in r["limits"],
        "This request is for 32-bit Linux, which its build helper cannot build.",
    )
    # nor may a request for a helper before v32 be for C90 code.
    require(
        r["config"]["build"]["c_standard"] != "c90" or "c_standards" in r["limits"],
        "This request is for C90 code, which its build helper cannot build.",
    )
    baseline = p.get("baseline_reference")
    if value["phase"] not in ("original", "target-check"):
        require(
            isinstance(baseline, dict)
            and set(baseline)
            == {"record", "run_id", "artifact", "artifact_sha256", "report_sha256", "source_sha256", "profile"}
            and re.fullmatch("[1-9][0-9]*", baseline["run_id"])
            and re.fullmatch("[a-f0-9]{32}", baseline["record"])
            and all(
                re.fullmatch("[a-f0-9]{64}", baseline[k]) for k in ("artifact_sha256", "report_sha256", "source_sha256")
            )
            and baseline["profile"] in (PROFILE, "dojo-arithmetic-ci-v1"),
            "Target operation requires the exact authenticated original artifact reference.",
        )
    if baseline:
        require(
            baseline["source_sha256"] == p["original_source_sha256"]
            and baseline.get("record") == p.get("baseline")
            and re.fullmatch(
                ("arithmetic" if baseline["profile"] == "dojo-arithmetic-ci-v1" else "project-execution")
                + "-"
                + baseline["run_id"]
                + "-[a-f0-9]{64}",
                baseline["artifact"],
            ),
            "Original source, artifact or baseline record identity changed.",
        )
    cache = p.get("build_cache")
    if cache:
        require(
            set(cache) == {"requested", "mode", "label", "reused", "reason"}
            and type(cache["requested"]) is bool
            and cache["mode"] == "fresh"
            and cache["label"] == "Fresh build"
            and cache["reused"] is False,
            "The reviewed GitHub profile cannot assert unobserved build-cache reuse.",
        )
    lock = p.get("dependency_lock")
    if lock:
        require(
            set(lock) == {"data_base64", "sha256", "origin"}
            and isinstance(lock["data_base64"], str)
            and len(lock["data_base64"]) <= 16384
            and re.fullmatch("[a-f0-9]{32}", lock["origin"])
            and sha(base64.b64decode(lock["data_base64"], validate=True)) == lock["sha256"],
            "Frozen original dependency lock changed.",
        )
    require((value["phase"] == "original") == (p["mode"] == "original"), "Original/target scope changed.")
    if value["phase"] == "target-verify":
        b = value["build"]
        require(
            isinstance(b, dict)
            and set(b) == {"run_id", "artifact", "report_sha256", "artifact_sha256", "record", "plan_sha256"}
            and re.fullmatch("[1-9][0-9]*", b["run_id"])
            and re.fullmatch("[a-f0-9]{32}", b["record"])
            and all(re.fullmatch("[a-f0-9]{64}", b[k]) for k in ("report_sha256", "artifact_sha256", "plan_sha256"))
            and re.fullmatch("project-execution-" + b["run_id"] + "-[a-f0-9]{64}", b["artifact"]),
            "Verification requires an exact successful retained build.",
        )
    else:
        require(value["build"] is None, "Unexpected retained build.")
    require(
        len(encode(value)) <= REQUEST_BYTES,
        "Source, inputs and review exceed the reviewed request bound. Reduce execution scope.",
    )
    return files


def fits_the_dispatch_message(value):
    """can this request ride inside the dispatch message?"""
    return len(base64.b64encode(encode(value))) <= INLINE_REQUEST


def packed(value):
    """a request too big for the dispatch message, packed for upload to the build repo."""
    import zlib

    raw = zlib.compress(encode(value), 9)
    require(len(raw) <= REFERENCE_BYTES, "Source, inputs and review exceed the upload bound. Reduce execution scope.")
    return raw


def reference(blob, raw):
    """what the dispatch message carries instead of an uploaded request: where it is and its fingerprint."""
    require(
        bool(re.fullmatch("[a-f0-9]{40}", str(blob))), "GitHub returned no usable identity for the uploaded request."
    )
    return {"reference": {"blob": blob, "sha256": sha(raw), "bytes": len(raw)}}


def upload_ref(value):
    """the name that keeps an uploaded request in the build repo until its run is collected."""
    return "refs/portsmith/requests/" + value["review_sha256"][:32]


def tag(commit):
    return "project-execution-" + commit[:12]


def artifact(value, run):
    return "project-execution-" + str(run) + "-" + value["review_sha256"]


def approved_steps(request):
    p = request["capture_plan"]
    commands = steps(
        validate(request),
        p["runner"]["config"],
        p["checks"],
        p["platform"],
        request["phase"],
        toolchain=p["runner"]["toolchain"],
        earlier=p["runner"]["limits"] in _EARLIER_COMMANDS,
        whole_output="passed_output_bytes" in p["runner"]["limits"],
        twice="original_test_runs" in p["runner"]["limits"],
    )
    if p.get("dependency_lock"):
        for command in commands:
            if command["name"].endswith("dependencies"):
                argv = command["argv"]
                if "--lockfile" in argv:
                    i = argv.index("--lockfile")
                    argv[i + 1] = p["runner"]["workspace"] + "/frozen-conan.lock"
                else:
                    argv += ["--lockfile", p["runner"]["workspace"] + "/frozen-conan.lock"]
    return commands


def evidence_failure_message(kind, path):
    """the public sentence for a bounded failure while collecting worker output."""
    require(
        isinstance(path, str)
        and 0 < len(path) <= 512
        and all(c.isprintable() for c in path)
        and not path.startswith("/")
        and ".." not in path.split("/"),
        "Invalid evidence failure location.",
    )
    if kind == "missing_executable":
        require(path.startswith("build/"), "Invalid missing executable location.")
        return "The expected executable is missing from " + path + "."
    require(kind == "storage_bound", "Unknown evidence failure.")
    return "Evidence at " + path + " exceeds the reviewed storage bound."


def verify_evidence_failure(response, retained):
    """check a receipt that stopped without keeping any deliverables."""
    if "evidence_failure" not in response:
        return None
    failure = response["evidence_failure"]
    require(
        isinstance(failure, dict)
        and set(failure) == {"kind", "path", "message"}
        and failure["message"] == evidence_failure_message(failure["kind"], failure["path"])
        and not retained
        and "source_added" not in response,
        "Invalid evidence failure receipt.",
    )
    return failure


def verify_response(request, report, files):
    source = validate(request)
    p = request["capture_plan"]
    require(
        report.get("record_sha256") == identity({k: v for k, v in report.items() if k != "record_sha256"})
        and report.get("request") == request,
        "Report differs from its reviewed request.",
    )
    response = report["response"]
    require(
        response.get("source_sha256") == p["source_sha256"]
        and response.get("plan_sha256") == identity(p)
        and response.get("platform") == p["platform"]
        and response.get("source_manifest_after") == p["manifest"]
        and response.get("simulated") is False,
        "Receipt source/plan/platform changed.",
    )
    failure = verify_evidence_failure(response, {n for n in files if n.startswith("retained/")})
    expected = approved_steps(request)
    stages = response["stages"]
    require((bool(stages) or failure) and len(stages) <= len(expected), "Missing or extra process evidence.")
    for i, (stage, step) in enumerate(zip(stages, expected)):
        require(
            all(stage.get(k) == step[k] for k in ("name", "argv", "stdin", "phase")),
            "Executed command differs from approval.",
        )
        require(
            type(stage.get("exit_code")) is int
            and type(stage.get("child_reaped")) is bool
            and stage.get("state") == ("passed" if stage["exit_code"] == 0 and not stage.get("reason") else "failed"),
            "Process status contradicts its evidence.",
        )
        for stream in ("stdout", "stderr"):
            raw = files["streams/" + str(i) + "-" + stream]
            require(
                len(raw) <= LIMITS["output_bytes"]
                and raw.decode(errors="backslashreplace") == stage[stream]
                and sha(raw) == stage[stream + "_sha256"],
                "Process stream differs from retained bytes.",
            )
        if failure is None and len(stages) < len(expected) and i == len(stages) - 1:
            require(
                stage["exit_code"] != 0 or stage.get("reason"),
                "Approved commands were omitted without a recorded failure.",
            )
    require(
        response.get("cleanup_confirmed")
        == (all(s["child_reaped"] for s in stages) and response.get("workspace_cleanup_confirmed") is True),
        "Cleanup assertion differs from process evidence.",
    )
    cache = report.get("dependencies", {}).get("package_cache")
    if cache and request["phase"] != "target-verify":
        scope = cache["scope"]
        require(
            cacheable_packages(source, p["runner"]["config"], p["platform"])
            and cache["key"] == identity(scope)
            and scope["manifest_sha256"] == sha(source["vcpkg.json"])
            and scope["producer"] == request["source_revision"]
            and scope["platform"] == p["platform"],
            "Package cache scope differs from the reviewed manifest or producer.",
        )
        prefix = "retained/package-cache/"
        packages = {n[len(prefix) :]: raw for n, raw in files.items() if n.startswith(prefix)}
        require(manifest(packages) == cache.get("archives", []), "Binary package archive identity changed.")
        if cache.get("state") == "hit":
            step = next((s for s in stages if s["name"] == "dependency-package-install"), {})
            counts = re.findall(
                r"(?im)^Restored\s+(\d+)\s+package", step.get("stdout", "") + "\n" + step.get("stderr", "")
            )
            require(
                packages
                and step.get("exit_code") == 0
                and sum(map(int, counts)) == cache["manager_restored"] > 0
                and cache.get("source_run") == p.get("baseline_reference", {}).get("run_id"),
                "A package cache hit needs authenticated original packages and manager restore output.",
            )
    retained = report.get("retained_files", [])
    require(
        retained == manifest({n: raw for n, raw in files.items() if n.startswith("retained/")}),
        "Retained artifact manifest changed.",
    )
    for entry in p["manifest"]:
        if (
            failure is None
            and request["phase"] in ("original", "target-build", "target-analysis", "target-check")
            and any(s["name"] == "build" and s["exit_code"] == 0 for s in stages)
        ):
            require(
                files.get("retained/source/" + entry["path"]) == source[entry["path"]],
                "Retained source differs from accepted source.",
            )
    # files the project's own build wrote into its source folder (a generated header, say). every
    # submitted file is unchanged, as checked above; these are extra, and each is kept.
    added = response.get("source_added")
    if added is not None:
        prefix = "retained/source/"
        extra = {
            n[len(prefix) :]: raw for n, raw in files.items() if n.startswith(prefix) and n[len(prefix) :] not in source
        }
        require(
            isinstance(added, list) and bool(added) and added == manifest(extra),
            "Files added to the source folder differ from the retained ones.",
        )
    require(
        (
            report.get("build_input") == "source"
            if request["phase"] != "target-verify"
            else report.get("build_input") == "retained-binary"
        ),
        "Build input must accurately identify source or retained binaries.",
    )
    return response

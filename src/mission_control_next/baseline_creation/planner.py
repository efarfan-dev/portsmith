"""Saved inspection → reviewable original-platform commands. No subprocesses."""

from typing import Any, Optional
from pathlib import Path

from copy import deepcopy
from pathlib import PurePosixPath
import posixpath
import re
import time
from uuid import uuid4

import mission_control_next.workflow.records.journal as store
import mission_control_next.file_handling.policy as file_policy
from mission_control_next.file_handling import encodings
from mission_control_next.storage import project_store
import mission_control_next.github.wire as wire
from mission_control_next.baseline_creation import real_projects
from mission_control_next.storage.identities import identity


def _root(report: Any, files: dict[str, bytes], selected: Optional[str]) -> str:
    if selected is not None:
        wire.path(selected, True)
        return selected
    candidates = report["build"]["root_candidates"]
    if len(candidates) == 1:
        return candidates[0]
    if not candidates:
        # Preserve a common archive folder, including supporting files.
        parents = {str(PurePosixPath(n).parent) for n in files}
        return parents.pop() if len(parents) == 1 else "."

    # A real repository usually has more than one CMakeLists.txt: the project's own at the top and
    # others below it for a demo, examples or tests. The one that contains all the others is the
    # project. Two that sit side by side are two projects, and choosing between them is not ours.
    def contains(outer: str, inner: str) -> bool:
        return outer == "." or inner == outer or inner.startswith(outer + "/")

    outermost = [c for c in candidates if all(contains(c, other) for other in candidates)]
    if len(outermost) == 1:
        return outermost[0]
    raise ValueError("Several build roots exist. Select build_root explicitly; none was preferred.")


def _top_wrapper(originals: dict[str, bytes], root: str) -> Optional[tuple[str, str, str]]:
    """(top folder, CMakeLists.txt to write at the top, the note that says so) when the project's only CMake build
    is in a folder below the upload's top folder, and the top has none of its own. utf8.h keeps its one
    CMakeLists.txt in test/ and builds ../utf8.h from there: with test/ as the root, the plan left utf8.h out."""
    parents = [str(PurePosixPath(name).parent) for name in originals]
    top = posixpath.commonpath(parents) if parents and all(p != "." for p in parents) else "."
    if top in ("", "/"):
        top = "."
    inside = "" if root == top else root if top == "." else root[len(top) + 1 :] if root.startswith(top + "/") else ""
    if not inside or (top + "/CMakeLists.txt" if top != "." else "CMakeLists.txt") in originals:
        return None
    wire.path(inside)
    text = (
        "# Written by Portsmith. The project's only CMake build is in %s/ and uses files above it, so this\n"
        "# file builds that folder from the top of the upload. No file of the project is changed.\n"
        "cmake_minimum_required(VERSION 3.16)\n"
        "project(portsmith_top LANGUAGES C CXX)\n"
        "enable_testing()\n"
        "add_subdirectory(%s)\n" % (inside, inside)
    )
    note = (
        "The project's only CMake build is in %s/ and uses files above it. Portsmith adds a CMakeLists.txt at the "
        "top of the upload that only adds that folder, so the whole upload is built; no file of the project is "
        "changed." % inside
    )
    return top, text, note


def _rooted(originals: dict[str, bytes], root: str, options: dict) -> tuple[str, dict, dict, Any]:
    """The build root, the execution name of each file under it, its files, and the top wrapper if one is needed."""
    prefix = "" if root == "." else root + "/"
    # A root changes execution-relative names only; no source byte is rewritten.
    mapping = {n[len(prefix) :]: n for n in originals if n.startswith(prefix)}
    chosen = options.get("build_root") is not None
    wrapped = None if len(mapping) == len(originals) or chosen else _top_wrapper(originals, root)
    if wrapped:
        prefix = "" if wrapped[0] == "." else wrapped[0] + "/"
        mapping = {n[len(prefix) :]: n for n in originals if n.startswith(prefix)}
    return (wrapped[0] if wrapped else root), mapping, {n: originals[p] for n, p in mapping.items()}, wrapped


def make_rules(text: str) -> dict[str, dict[str, list[str]]]:
    """A Makefile's plain rules, {target: {"needs": prerequisites, "recipe": lines}}, read as text.

    Only a line that names one target, such as `test-bin: picohttpparser.c test.c`, starts a rule, and
    only the lines that begin with a tab after it are its recipe. Assignments (`CC?=gcc`, `X := y`),
    patterns and anything else are not rules here. Nothing is run.
    """
    rules: dict[str, dict[str, list[str]]] = {}
    current = None
    for line in text.splitlines():
        if line.startswith("\t"):
            if current is not None:
                rules[current]["recipe"].append(line.strip())
            continue
        current = None
        found = re.match(r"([A-Za-z0-9_./+-]+)[ \t]*:(?![:=])([^=;#]*)$", line)
        if found:  # a pattern such as %.o: %.c never matches: % is not in a target name here
            current = found[1]
            rules.setdefault(current, {"needs": [], "recipe": []})["needs"] += found[2].split()
    return rules


def _make_program(rules: dict[str, dict[str, list[str]]], start: list[str]) -> str:
    """The one program these targets build: a rule whose recipe writes `-o $@`, reached through prerequisites."""
    seen, waiting, built = set(), list(start), []
    while waiting:
        target = waiting.pop(0)
        if target in seen or target not in rules:
            continue
        seen.add(target)
        if any(re.search(r"(?:^|\s)-o\s*\$@(?:\s|$)", line) for line in rules[target]["recipe"]):
            built.append(target)
        waiting += [need for need in rules[target]["needs"] if "$" not in need]
    return built[0] if len(set(built)) == 1 else ""


def make_files_missing(files: dict[str, bytes], rules: dict[str, dict[str, list[str]]], program: str) -> list[str]:
    """Files the rule for `program` needs that are not in the upload, such as a git submodule's sources."""
    if program not in rules:
        return []
    return sorted(
        need
        for need in rules[program]["needs"]
        if "$" not in need and need not in rules and "." in PurePosixPath(need).name and need not in files
    )


def _make_bridge(files: dict[str, bytes], report: Any, root: str, selected: Any) -> Any:
    """Invoke the original Make graph in a disposable copy, through the worker."""
    targets = [
        t["name"]
        for t in report["build"]["targets"]
        if t["system"] == "make" and str(PurePosixPath(t["path"]).parent) == root
    ]
    build_target = selected.get("target", "all" if "all" in targets else (targets[0] if targets else ""))
    tests = [
        t["target"]
        for t in report["tests"]["declarations"]
        if t["system"] == "make" and str(PurePosixPath(t["path"]).parent) == root
    ]
    if "test_targets" in selected:
        if (
            not isinstance(selected["test_targets"], list)
            or not all(isinstance(t, str) for t in selected["test_targets"])
            or set(selected["test_targets"]) != set(tests)
        ):
            raise ValueError("The original Make test targets must all be retained as a list.")
    outputs = re.findall(
        r"(?:^|\s)-o\s+([A-Za-z0-9_./+-]+)", files.get("Makefile", files.get("makefile", b"")).decode()
    )
    executable = selected.get("executable", outputs[0] if len(set(outputs)) == 1 else "")
    if not executable and "executable" not in selected:
        # `$(CC) -o $@ ...` names no program in the text: the program is the target's own name. Followed from
        # the test targets, then from the build target; picohttpparser's `test` needs `test-bin`, built so.
        rules = make_rules(files.get("Makefile", files.get("makefile", b"")).decode())
        executable = _make_program(rules, tests + [build_target])
        missing = make_files_missing(files, rules, executable)
        if missing:
            raise ValueError(
                "The Makefile needs %s to build %s, and %s not in the upload. A git submodule is left out of "
                "GitHub's Download ZIP; upload the project with it."
                % (", ".join(missing[:4]), executable, "it is" if len(missing) == 1 else "they are")
            )
    wire.path(executable)
    wire.path(build_target)
    for name in tests:
        wire.path(name)
    bridge = [
        "cmake_minimum_required(VERSION 3.16)",
        "project(mc_make_bridge LANGUAGES C CXX)",
        "find_program(MC_MAKE make REQUIRED)",
        'file(COPY "${CMAKE_CURRENT_SOURCE_DIR}/" DESTINATION "${CMAKE_CURRENT_BINARY_DIR}/make-source")',
        "add_custom_target(mc_make ALL",
        ' COMMAND "${MC_MAKE}" -C "${CMAKE_CURRENT_BINARY_DIR}/make-source" ' + build_target,
        ' COMMAND "${CMAKE_COMMAND}" -E copy "${CMAKE_CURRENT_BINARY_DIR}/make-source/'
        + executable
        + '" "${CMAKE_CURRENT_BINARY_DIR}/program"',
        " VERBATIM)",
        "enable_testing()",
    ]
    for index, name in enumerate(tests):
        bridge.append(
            "add_test(NAME make_"
            + str(index)
            + ' COMMAND "${MC_MAKE}" -C "${CMAKE_CURRENT_BINARY_DIR}/make-source" '
            + name
            + ")"
        )
    return "\n".join(bridge) + "\n", tests


def _test_files(report: Any) -> set[str]:
    """The project's own test sources: those the saved inspection calls tests, and those named like one."""
    saved = {r["path"] for r in report["files"] if "test" in r["roles"] and "source" in r["roles"]}
    return saved | file_policy.tests_by_name(report["files"])


def _existing_test_files(report: Any, library: Any) -> list[str]:
    """The test sources a plan records. They are what make an error exit of a test program a failed test."""
    if library.get("test_run"):
        return sorted(_test_files(report))
    return [r["path"] for r in report["files"] if "test" in r["roles"] and "source" in r["roles"]]


def _test_program_check(program: str) -> dict[str, Any]:
    """The check that runs a project's own test program, which CTest does not list."""
    return dict(
        name="project_test_program",
        command=["{program}"],
        inputs={"stdin": ""},
        behavior="Run the project's own test program, %s, with no input. An error exit is a failed test." % program,
    )


def _packages_kept_off(config: Any, files: dict[str, bytes]) -> dict[str, str]:
    """The packages this build would need if a switch that is off were on, as {package: switch}."""
    if not config or config["build"]["system"] != "cmake" or config["dependencies"]["manager"] != "none":
        return {}
    try:
        found = wire.dependency_metadata(files, options=config["build"].get("options", ()))
    except (ValueError, UnicodeError, KeyError, TypeError):
        return {}
    return found.get("packages_kept_off", {})


def _v21_refuses(config: Any, files: dict[str, bytes]) -> bool:
    """Whether build helper v21, which may be the one installed, stops at a package this plan keeps off: one
    that only CMake's Xcode generator asks for, say (yyjson). Asked of v21's own archived rules."""
    from mission_control_next.github import worker

    try:
        rules = worker.archived_rules(worker.V21)
        found = rules.dependency_metadata(files, options=config["build"].get("options", ()))
    except (ValueError, UnicodeError, KeyError, TypeError):
        return True
    return bool(found["missing"])


def _package_note(name: str, switch: Optional[str]) -> str:
    """Say what happens with a package that is not fetched, and which switch keeps it off, if one does."""
    if switch is None:
        return f"Optional CMake package {name} is not fetched. The project is built without it."
    if switch in wire.GENERATOR_ONLY:
        return (
            f"CMake package {name} is only asked for when CMake makes an Xcode project, which the build machines "
            "never do. It is not fetched, and the build stops with an error if it is needed after all."
        )
    named = "" if "$" in switch else f" ({switch})"
    return (
        f"CMake package {name} is only needed with a switch that is off{named}. It is not fetched, and the "
        "build stops with an error if it is needed after all."
    )


def _optional_package_notes(config: Any, detected: Any, kept_off: dict[str, str]) -> list[str]:
    """Say which optional packages the project is built without."""
    if not config or config["dependencies"]["manager"] != "none":
        return []
    names = detected["dependencies"].get("optional_packages", [])
    return [_package_note(name, kept_off.get(name)) for name in names]


def _read_build_files(
    files: dict[str, bytes], mapping: dict[str, str], report: Any, detected: Any, chosen: Any, platforms: list
) -> dict[str, Any]:
    """What following the project's own CMake files adds to the plan, between the original and the target."""
    test_files = _test_files(report)
    systems = [wire.PLATFORMS[name]["os"] if name in wire.PLATFORMS else None for name in platforms]
    return real_projects.library_tests(
        files,
        report["tests"]["declarations"],
        detected["detected"]["executable_targets"],
        chosen,
        systems[0],
        systems[1],
        {name for name, saved in mapping.items() if saved in test_files},
        mapping,
        {package["name"] for package in detected["dependencies"].get("external_packages", [])},
    )


def proposal(
    workspace: Path,
    project: str,
    *,
    platform: str,
    revision: Optional[str] = None,
    options: Any = None,
    use_saved_advice: bool = True,
    target: Optional[str] = None,
) -> tuple[dict[str, Any], dict[str, bytes]]:
    """Describe a candidate baseline and the source it would use for owner review."""
    if options is not None and not isinstance(options, dict):
        raise ValueError("Plan configuration must be a JSON object.")
    options = deepcopy(options or {})
    allowed = {"build_root", "build", "dependencies", "sanitizers", "checks", "generated_files", "make"}
    if set(options) - allowed:
        raise ValueError("Unknown plan configuration fields: " + ", ".join(sorted(set(options) - allowed)))
    for key in ("build", "dependencies", "generated_files", "make"):
        if key in options and not isinstance(options[key], dict):
            raise ValueError(key + " must be a JSON object.")
    view, originals, _ = project_store._load(workspace, project, revision)
    from mission_control_next.workflow.repairs.revisions import promotion

    promoted = promotion(workspace, view["revision"]["id"])
    if promoted and promoted["document"].get("purpose") == "source_translation":
        raise ValueError(
            "A translated child cannot replace original reference observations. Prepare the baseline on its retained original reference revision, then separately build/verify the translated child."
        )
    report = view["inspection"]
    if platform not in wire.PLATFORMS:
        raise ValueError("Select an original platform by operating system and CPU.")
    root, mapping, files, wrapped = _rooted(originals, _root(report, originals, options.get("build_root")), options)
    prefix = "" if root == "." else root + "/"
    missing, warnings = [], ["Static configuration is a proposal until the remote compiler and tests confirm it."]
    if len(files) != len(originals):
        missing.append(
            "Selected build root excludes saved files. Repackage the complete project or choose a root retaining every file."
        )
    left_out = real_projects.leave_out(files, mapping)
    # What the build reads: the upload, and a top CMakeLists.txt that Portsmith writes when it must.
    readable = dict(files, **{"CMakeLists.txt": wrapped[1].encode()}) if wrapped else files
    # What Portsmith decided for a real repository; the run's log says each one to the person.
    notes = [real_projects.left_out_note(left_out)] if left_out else []
    recoded = encodings.note(
        {
            row["path"]: {"from": row["converted_from"], "prints": row.get("prints_converted_text", False)}
            for row in report["files"]
            if row.get("converted_from")
        }
    )
    if recoded:
        notes.append(recoded)
    try:
        detected = wire.inspect(readable)
    except (ValueError, UnicodeError) as error:
        detected = {"config": None, "dependencies": report["dependencies"]}
        missing.append(str(error))
    config = deepcopy(detected["config"])
    checks: list[dict[str, Any]]
    generated: dict[str, str]
    checks, generated, advice_id = [], {}, None
    if wrapped:
        generated["CMakeLists.txt"], note = wrapped[1:]
        notes.append(note)
    test_assumptions: list[str]
    test_questions: list[dict[str, Any]]
    test_assumptions, test_questions = [], []
    declarations = report["tests"]["declarations"]
    library = (
        _read_build_files(
            readable, mapping, report, detected, options.get("build", {}).get("target"), [platform, target]
        )
        if config and "CMakeLists.txt" in readable
        else {}
    )
    if library:
        # What reading the build files adds goes through the same doors a person's choices do.
        declarations = real_projects.here_only(declarations, library) + library.get("declarations", [])
        build = options.setdefault("build", {})
        for key, value in library.get("program", {}).items():
            build.setdefault(key, value)
        if library.get("options"):
            build.setdefault("options", library["options"])
        notes.extend(library["notes"])
    warnings.extend(notes)
    ctest = [d for d in declarations if d["system"] == "ctest"]
    make = [
        b for b in report["build"]["files"] if b["system"] == "make" and str(PurePosixPath(b["path"]).parent) == root
    ]
    has_cmake = "CMakeLists.txt" in readable
    checks = _note_missing_build_details(
        config, has_cmake, detected, options, missing, report, make, files, root, generated, warnings, ctest, checks
    )
    if config and not checks and library.get("test_run"):
        checks = [_test_program_check(library["test_run"])]
    kept_off = _packages_kept_off(config, readable)
    optional_notes = _optional_package_notes(config, detected, kept_off)
    notes.extend(optional_notes)
    warnings.extend(optional_notes)
    # Reuse existing individual test executables as well as declared suites.
    existing_test_files = _existing_test_files(report, library)
    if not checks and existing_test_files:
        missing.append(
            "Existing test sources were found without a supported suite declaration. Configure their complete entry point/consumer and checks; no tests were discarded."
        )
    checks, test_questions, advice_id, test_assumptions = _checks_from_saved_advice(
        checks,
        existing_test_files,
        workspace,
        view,
        use_saved_advice,
        root,
        config,
        platform,
        missing,
        generated,
        test_assumptions,
        test_questions,
        advice_id,
    )
    question = library.get("runtime_question") if not options.get("build", {}).get("executable") else None
    if question:
        test_questions.append(dict(id="cmake-runtime-output", question=question))
        missing.append(question)
    missing, checks = _apply_requested_checks(
        options, checks, ctest, make, missing, existing_test_files, config, prefix, generated, files
    )
    language_conflict = bool(
        config
        and config["build"]["system"] == "direct"
        and any(
            file_policy.classify(name).get("language") == "C++" and PurePosixPath(name).suffix.lower() == ".c"
            for name in config["build"]["sources"]
        )
    )
    if language_conflict:
        missing.append(
            "The checked direct-worker compiler selection cannot preserve case-sensitive C++ .C inputs. Keep source unchanged and review an existing/generated CMake build or a compatible worker update; do not rename or reinterpret it as C."
        )
    if config and question:
        config["build"].pop("executable", None)
    if config and not test_questions and not language_conflict:
        try:
            wire.configuration(readable, config)
            wire.normalize(checks)
            commands = wire.steps(readable, config, checks, wire.PLATFORMS[platform], "original")
        except (ValueError, TypeError, KeyError) as error:
            missing.append(str(error))
            commands = []
    else:
        commands = []
    return {
        "project_id": project,
        "revision_id": view["revision"]["id"],
        "source_tree_sha256": view["revision"]["tree_sha256"],
        "inspection_sha256": identity(report),
        "platform": wire.PLATFORMS[platform],
        "platform_selection": "Explicit original-platform selection; not inferred from the host",
        "build_root": root,
        "source_mapping": mapping,
        "generated_files": generated,
        "inspection": dict(
            {k: report[k] for k in ("project_type", "build", "tests", "dependencies", "requirements")},
            **(
                {"tests": dict(report["tests"], declarations=declarations)}
                if library.get("declarations") or library.get("elsewhere") or library.get("apart")
                else {}
            ),
        ),
        "existing_test_files": existing_test_files,
        "configuration": config,
        "checks": checks,
        "advice_id": advice_id,
        "test_assumptions": test_assumptions,
        "test_questions": test_questions,
        "dependency_setup": detected["dependencies"],
        "commands": commands,
        "missing_configuration": list(dict.fromkeys(missing)),
        "warnings": warnings,
        "state": "Configuration required" if missing else "Ready for exact review",
        "source_sharing_sha256": identity(
            {"revision": view["revision"]["id"], "tree": view["revision"]["tree_sha256"], "root": root}
        ),
        **({"left_out": left_out} if left_out else {}),
        **({"test_program": library["test_program"]} if library.get("test_program") else {}),
        **({"test_run": library["test_run"]} if library.get("test_run") else {}),
        **({"test_programs": library["programs"]} if library.get("programs") else {}),
        **({"tests_elsewhere": library["elsewhere"]} if library.get("elsewhere") else {}),
        **({"packages_kept_off": kept_off} if kept_off else {}),
        **({"packages_need_v22": True} if kept_off and _v21_refuses(config, readable) else {}),
        **({"notes": notes} if notes else {}),
    }, files


def _note_missing_build_details(
    config: Any,
    has_cmake: Any,
    detected: Any,
    options: Any,
    missing: Any,
    report: Any,
    make: Any,
    files: Any,
    root: Any,
    generated: Any,
    warnings: Any,
    ctest: Any,
    checks: Any,
) -> list[dict[str, Any]]:
    """Fill in the build settings the project's own files state, and list what a person still has to choose."""
    if config:
        if (
            has_cmake
            and len(detected["detected"]["executable_targets"]) != 1
            and not options.get("build", {}).get("target")
        ):
            missing.append(
                "Select the existing CMake executable target and build-relative executable path explicitly; multiple or no literal targets were detected."
            )
        # Respect the project's declared standards.
        for setting in report["build"]["settings"]:
            value = setting.get("value")
            if (
                setting.get("variable") in ("CMAKE_C_STANDARD", "CMAKE_CXX_STANDARD")
                and isinstance(value, list)
                and len(value) == 1
            ):
                key = "c_standard" if setting["variable"] == "CMAKE_C_STANDARD" else "cxx_standard"
                config["build"][key] = ("c" if key == "c_standard" else "c++") + value[0]
        for key in ("build", "dependencies", "sanitizers"):
            if key in options:
                if key == "build":
                    config[key].update(options[key])
                else:
                    config[key] = options[key]
        if make and not has_cmake:
            try:
                bridge, tests = _make_bridge(files, report, root, options.get("make", {}))
                generated["CMakeLists.txt"] = bridge
                config["build"].update(system="cmake", target="mc_make", executable="program")
                config["sanitizers"] = []
                warnings.append(
                    "Make bridge copies the original tree into the remote build directory and runs its existing targets. Original Make flags remain authoritative; sanitizer coverage is not asserted for this graph."
                )
                if tests:
                    checks = [
                        dict(
                            name="existing_make_suite",
                            command=["{ctest}"],
                            inputs={"stdin": ""},
                            behavior="Run every existing Make test target: " + ", ".join(tests),
                        )
                    ]
            except ValueError as error:
                missing.append("Make configuration: select make.target and make.executable. " + str(error))
        elif ctest:
            checks = [
                dict(
                    name="existing_ctest_suite",
                    command=["{ctest}"],
                    inputs={"stdin": ""},
                    behavior="Run the entire existing CTest suite without filters; retain remote inventory and JUnit results.",
                )
            ]
    return checks


def _checks_from_saved_advice(
    checks: Any,
    existing_test_files: Any,
    workspace: Path,
    view: Any,
    use_saved_advice: Any,
    root: Any,
    config: Any,
    platform: str,
    missing: Any,
    generated: Any,
    test_assumptions: Any,
    test_questions: Any,
    advice_id: Any,
) -> Any:
    """When a project has no tests of its own, use the checks a model suggested earlier and a person saved."""
    if not checks and not existing_test_files:
        saved_advice = [
            r
            for r in store.records(workspace, view["revision"]["id"])
            if use_saved_advice and r["kind"] == "advice-result" and r["document"].get("build_root") == root
        ]
        # Advice for a different reviewed build/platform is not silently reused.
        saved_advice = [
            r
            for r in saved_advice
            if store.get(workspace, r["parent_id"], "advice-request")["document"]["configuration"] == config
            and store.get(workspace, r["parent_id"], "advice-request")["document"].get(
                "platform", wire.PLATFORMS[platform]
            )
            == wire.PLATFORMS[platform]
        ]
        if saved_advice:
            advice = saved_advice[-1]
            value = advice["document"]["proposal"]
            test_assumptions = value.get("assumptions", [])
            test_questions = value.get("questions", [])
            if value.get("state") == "needs_information":
                missing.extend(
                    "Test planning needs information [" + q["id"] + "]: " + q["question"] for q in test_questions
                )
            checks, generated_advice = value["checks"], value["generated_files"]
            generated.update(generated_advice)
            advice_id = advice["id"]
            if config:
                config["build"].update(value["build"])
        else:
            missing.append(
                "Suitable existing tests absent. Request revision-bound Codex input/check advice, or supply reviewed input-only checks and a separate harness."
            )
    return checks, test_questions, advice_id, test_assumptions


def _apply_requested_checks(
    options: Any,
    checks: Any,
    ctest: Any,
    make: Any,
    missing: Any,
    existing_test_files: Any,
    config: Any,
    prefix: Any,
    generated: Any,
    files: Any,
) -> Any:
    """Apply checks a person asked for. A project's own test suite can be added to, never cut down."""
    if "checks" in options:
        replacement = options["checks"]
        if checks and (ctest or make):
            if not all(c in replacement for c in checks):
                raise ValueError(
                    "The full existing test suite must be preserved without filters or reduced membership."
                )
        checks = replacement
        missing = [m for m in missing if not m.startswith("Suitable existing tests absent.")]
        if existing_test_files and not (ctest or make):
            # A direct test build must include every saved test translation unit.
            selected = set((config or {}).get("build", {}).get("sources", []))
            if all(n[len(prefix) :] in selected for n in existing_test_files):
                missing = [m for m in missing if not m.startswith("Existing test sources")]
    generated.update(options.get("generated_files", {}))
    for name, text in generated.items():
        if name in files:
            raise ValueError("Generated harness/bridge conflicts with original source: " + name)
        if name != "CMakeLists.txt" and not name.startswith("mc_generated/"):
            raise ValueError("Generated harnesses must remain in mc_generated/.")
        if not isinstance(text, str):
            raise ValueError("Generated files must be source strings.")
        files[name] = text.encode()
    return missing, checks


def prepare(
    workspace: Path,
    project: str,
    *,
    platform: str,
    revision: Optional[str] = None,
    options: Any = None,
    renew: bool = False,
) -> dict[str, Any]:
    """Save a reviewable baseline plan for a project revision and target."""
    value, files = proposal(workspace, project, platform=platform, revision=revision, options=options)
    return prepare_proposal(workspace, value, files, renew=renew)


def prepare_proposal(workspace: Path, value: Any, files: dict[str, bytes], *, renew: bool = False) -> dict[str, Any]:
    """Bind a complete proposal to an approval record before any work can run."""
    if value["missing_configuration"]:
        return value
    records = store.records(workspace, value["revision_id"])
    plans = [r for r in records if r["kind"] == "plan"]

    def same_proposal(old: Any) -> bool:
        return all(
            old["document"].get(k, [] if k in ("test_assumptions", "test_questions") else None) == v
            for k, v in value.items()
        )

    frozen = [r for r in records if r["kind"] == "result" and r["document"].get("frozen")]
    if frozen:
        old_claim = store.get(workspace, frozen[-1]["parent_id"], "claim")
        old = store.get(workspace, old_claim["parent_id"], "plan")
        if not renew and same_proposal(old):
            return old
        raise ValueError(
            "A successful baseline is frozen for this revision; reopen its original plan. Changed inputs require a new submission/revision."
        )
    from mission_control_next.github.repository import execution_binding as execution_binding

    connection = execution_binding(workspace, required=False)
    for old in reversed(plans):
        if not renew and same_proposal(old) and (connection is None or old["document"].get("connection") == connection):
            return old
    if connection is None:
        value["state"] = "Execution connection required"
        value["missing_configuration"].append(
            "Connect your GitHub account, select a private execution repository and check/install its generic worker. No developer destination is assumed."
        )
        return value
    fingerprint = identity(dict(proposal=value, connection=connection))
    for old in reversed(plans):
        if old["document"].get("planning_sha256") == fingerprint and not renew:
            return old
    for claim in [r for r in records if r["kind"] in ("claim", "analysis-claim")]:
        if store.child(workspace, claim, "result" if claim["kind"] == "claim" else "analysis-result") is None:
            raise ValueError(
                "An existing dispatch needs reconciliation before another plan can be prepared: " + claim["parent_id"]
            )
    identifier, nonce, now = uuid4().hex, uuid4().hex, int(time.time())
    digest = wire.identity(wire.manifest(files))
    capture = dict(
        id=identifier,
        revision=value["revision_id"],
        execution_source_revision=value["revision_id"],
        original_revision=value["revision_id"],
        source_sha256=digest,
        current_source_sha256=digest,
        original_source_sha256=digest,
        manifest=wire.manifest(files),
        checks=value["checks"],
        platform=value["platform"],
        nonce=nonce,
        mode="original",
        created_at=now,
        expires_at=now + 900,
        existing_test_sources=value["existing_test_files"],
        runner=wire.describe(files, value["checks"], value["platform"], nonce, value["configuration"]),
    )
    capture["execution_connection"] = {
        "id": connection["id"],
        "account_id": connection["account"]["id"],
        "repository_id": connection["repository"]["id"],
        "owner_id": connection["repository"]["owner"]["id"],
    }
    value["connection"] = connection
    value["planning_sha256"] = fingerprint
    producer = connection["worker"]["commit"]
    repository = connection["repository"]["full_name"]
    value["request"] = wire.request(capture, producer, "original", repository=repository)
    # The commands this request will run. They are the proposal's own, and since helper v23 the test command
    # also asks CTest to keep what a passing test prints (`whole_output`).
    value["commands"] = wire.approved_steps(value["request"])
    value["review_sha256"] = value["request"]["review_sha256"]
    value["authorization"] = {
        "scope": "Execute this exact original-platform source/configuration/input plan once on the unchanged published GitHub worker",
        "repository": repository,
        "producer_commit": producer,
        "expires_at": now + 900,
        "review_sha256": value["review_sha256"],
    }
    return store.append(workspace, value["revision_id"], "plan", value, identifier=identifier)[0]

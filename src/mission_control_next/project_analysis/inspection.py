"""look at a project as data. no compiler, script, import or shell runs."""

from typing import Any, Iterator, Union
import json
from pathlib import PurePosixPath
import posixpath
import re

import mission_control_next.file_handling.policy as policy
from mission_control_next.storage.identities import source_manifest

VERSION = "static-project-inspection-v1"
TEXT_LIMIT = 1024 * 1024


def mask_non_code(text: str, cmake: bool = False) -> str:
    """hide comments and literal contents, keep offsets and line breaks."""
    result = list(text)
    i = 0
    # cmake: a BOM up front isn't code (semver's test/CMakeLists.txt lost its first command to one).
    if cmake and text.startswith("﻿"):
        result[0], i = " ", 1
    while i < len(text):
        end = None
        if cmake and text[i] == "\\":
            # cmake escape outside quotes: `\"` isn't a string, `\(` isn't a paren.
            # semver: SEMVER_CONFIG_FILE=\"x.hpp\" hid the rest of the file.
            end = min(i + 2, len(text))
        elif cmake and text[i] in "#[":
            start = i + (text[i] == "#")
            bracket = re.match(r"\[(=*)\[", text[start:])
            if bracket:
                close = "]" + bracket[1] + "]"
                stop = text.find(close, start + bracket.end())
                end = len(text) if stop < 0 else stop + len(close)
            elif text[i] == "#":
                stop = text.find("\n", i)
                end = len(text) if stop < 0 else stop
        elif not cmake and text.startswith("//", i):
            stop = text.find("\n", i)
            end = len(text) if stop < 0 else stop
        elif not cmake and text.startswith("/*", i):
            stop = text.find("*/", i + 2)
            end = len(text) if stop < 0 else stop + 2
        if end is None and not cmake and text.startswith('R"', i):
            raw = re.match(r'R"([^()\\\s]{0,16})\(', text[i:])
            if raw:
                close = ")" + raw[1] + '"'
                stop = text.find(close, i + raw.end())
                end = len(text) if stop < 0 else stop + len(close)
        # cmake has no single-quoted strings: `it's` in an argument is just text.
        if end is None and text[i] in (('"',) if cmake else ('"', "'")):
            # a C++ digit separator isn't the start of a char literal.
            separator = (
                text[i] == "'" and i > 0 and i + 1 < len(text) and text[i - 1].isalnum() and text[i + 1].isalnum()
            )
            if not separator:
                quote = text[i]
                end = i + 1
                while end < len(text):
                    if text[end] == "\\":
                        end += 2
                    elif text[end] == quote:
                        end += 1
                        break
                    else:
                        end += 1
                end = min(end, len(text))
        if end is None:
            i += 1
            continue
        for index in range(i, end):
            if text[index] not in "\r\n":
                result[index] = " "
        i = end
    return "".join(result)


def line_at(text: str, offset: int) -> int:
    """source offset -> the line shown with a finding."""
    return text.count("\n", 0, offset) + 1


def cmake_commands(text: str) -> Iterator[Any]:
    """find supported CMake declarations, never reading comments as commands."""
    masked = mask_non_code(text, cmake=True)
    pattern = (
        r"\b(project|add_executable|add_library|add_test|find_package|set|target_compile_features|enable_testing)\s*\("
    )
    for match in re.finditer(pattern, masked, re.I):
        depth, end = 1, match.end()
        while end < len(masked) and depth:
            depth += (masked[end] == "(") - (masked[end] == ")")
            end += 1
        if depth:
            continue
        body = text[match.end() : end - 1]
        yield match[1].lower(), cmake_tokens(body), line_at(text, match.start())


class Quoted(str):
    """a CMake argument in double quotes. CMake passes it as one argument, semicolons and all."""


def cmake_tokens(body: str, quoted: bool = False) -> list:
    """the arguments of a CMake declaration.

    with `quoted`, a double-quoted argument comes back as `Quoted` (still a str).
    """
    result, i = [], 0
    while i < len(body):
        if body[i].isspace() or body[i] == ";":
            i += 1
            continue
        if body[i] == "#":
            bracket = re.match(r"#\[(=*)\[", body[i:])
            stop = body.find("]" + bracket[1] + "]", i + bracket.end()) if bracket else body.find("\n", i)
            i = len(body) if stop < 0 else stop + (len(bracket[1]) + 2 if bracket else 1)
            continue
        if body[i] == '"':
            start = i = i + 1
            while i < len(body) and body[i] != '"':
                i += 2 if body[i] == "\\" else 1
            result.append(Quoted(body[start:i]) if quoted else body[start:i])
            i += 1
        else:
            start = i
            while i < len(body) and not body[i].isspace() and body[i] not in ";#":
                i += 1
            result.append(body[start:i])
    return result


def strict_json(text: str) -> dict:
    """refuse ambiguous JSON, so a manifest means one thing."""

    def unique(pairs: list) -> dict:
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate JSON key")
            result[key] = value
        return result

    def invalid_constant(value: Any) -> None:
        raise ValueError("Non-JSON numeric constant: " + value)

    value = json.loads(text, object_pairs_hook=unique, parse_constant=invalid_constant)
    json.dumps(value, allow_nan=False)  # refuse number overflow before encoding the report.
    return value


def conan_sections(text: Any) -> Any:
    """keep INI-like section lines; '=' inside a version range isn't a separator."""
    result: dict[Any, Any]
    result, section = {}, None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        heading = re.fullmatch(r"\[([A-Za-z_][\w.-]*)\]\s*(?:#.*)?", line)
        if heading:
            section = heading[1]
            if section in result:
                raise ValueError("Duplicate manifest section")
            result[section] = []
        elif section is None:
            raise ValueError("Expected a manifest section")
        else:
            result[section].append(line)
    return result


def inspect_project(upload: Any) -> Any:
    """sum up accepted files, build declarations, dependencies and tests, for review."""
    files = {row["path"]: dict(row, **policy.classify(row["path"])) for row in source_manifest(upload.files)}
    texts: dict[Any, Any]
    issues, texts = [], {}

    def issue(code: str, message: str, paths: Union[list, tuple] = (), severity: str = "review") -> None:
        value = {"code": code, "severity": severity, "message": message, "paths": list(paths)}
        if value not in issues:
            issues.append(value)

    _note_what_each_file_is(upload, files, texts, issue)

    modules, entry_points, includes = _code_facts(files, texts, issue)

    build_files, targets, package_requests, test_declarations, settings = _build_descriptions(files, texts, issue)

    manifests = _dependency_manifests(files, texts, issue)

    systems = sorted({r["system"] for r in build_files})
    cmake_projects = [n for n in files if PurePosixPath(n).name == "CMakeLists.txt"]
    make_projects = [n for n in files if PurePosixPath(n).name in ("Makefile", "makefile", "GNUmakefile")]
    sources = [r for r in files.values() if "source" in r["roles"] and "test" not in r["roles"]]
    headers = [r for r in files.values() if r["kind"] == "header" and "test" not in r["roles"]]
    fragments = [r for r in files.values() if "included_implementation" in r["roles"]]
    project_type, managers = _project_level_findings(
        cmake_projects,
        make_projects,
        issue,
        modules,
        files,
        headers,
        sources,
        fragments,
        entry_points,
        build_files,
        targets,
        manifests,
        package_requests,
        test_declarations,
    )
    counts: dict[Any, Any] = {}
    for row in files.values():
        for role in row["roles"]:
            counts[role] = counts.get(role, 0) + 1
    return {
        "version": VERSION,
        "classification_policy": policy.VERSION,
        "project_type": project_type,
        "tree_sha256": upload.tree_sha256,
        "file_count": len(files),
        "total_bytes": sum(r["size"] for r in files.values()),
        "directories": list(upload.directories),
        "counts_by_role": counts,
        "files": list(files.values()),
        "possible_entry_points": entry_points,
        "includes": includes,
        "modules": modules,
        "build": {
            "systems": systems,
            "files": build_files,
            "targets": targets,
            "settings": settings,
            "root_candidates": sorted({str(PurePosixPath(n).parent) for n in cmake_projects + make_projects}),
            "commands_evaluated": False,
        },
        "tests": {"declarations": test_declarations, "executed": False},
        "dependencies": {
            "managers": managers,
            "manifests": manifests,
            "cmake_packages": package_requests,
            "setup": "Not run",
        },
        "requirements": issues,
        "inspection_state": "Complete; configuration review required",
        "execution_state": "Not implemented / Not run",
        "limitations": [
            "Lexical/static hints only; not a compiler or a complete CMake/Make interpreter.",
            "Macros, conditional branches, generated files and dynamic build logic require explicit configuration.",
            _what_is_kept(upload),
        ],
    }


def _what_is_kept(upload: Any) -> str:
    """same words as always, unless source came in an older encoding or the upload had links: then what's
    kept isn't, file for file, the bytes sent.
    """
    converted = getattr(upload, "converted", None) or {}
    if not converted:
        kept = "All accepted file bytes and the original upload are retained unchanged."
    else:
        kept = (
            "The original upload is retained unchanged. %d source file%s that arrived in an older encoding %s kept "
            "as UTF-8 %s; every other accepted file is retained byte for byte."
            % (
                len(converted),
                "" if len(converted) == 1 else "s",
                "is" if len(converted) == 1 else "are",
                "a copy" if len(converted) == 1 else "copies",
            )
        )
    return kept + _what_links_became(upload)


def _named(names: list, most: int = 5) -> str:
    more = "" if len(names) <= most else " and %d more" % (len(names) - most)
    return ", ".join(names[:most]) + more


def _what_links_became(upload: Any) -> str:
    """one or two sentences, each with a leading space, for an upload with links ("" otherwise, so other
    projects read the same).
    """
    followed = getattr(upload, "links", None) or {}
    left_out = getattr(upload, "links_left_out", None) or {}
    said = ""
    if followed:
        one = len(followed) == 1
        said += " %d link%s in the upload point%s at %s inside the project and %s kept as %s of %s: %s." % (
            len(followed),
            "" if one else "s",
            "s" if one else "",
            "a file" if one else "files",
            "is" if one else "are",
            "a copy" if one else "copies",
            "that file" if one else "those files",
            _named(sorted(followed)),
        )
    if left_out:
        one = len(left_out) == 1
        said += " %d link%s point%s at a folder or at nothing in the project and %s left out: %s." % (
            len(left_out),
            "" if one else "s",
            "s" if one else "",
            "was" if one else "were",
            _named(sorted(left_out)),
        )
    return said


def _note_what_each_file_is(upload: Any, files: dict, texts: dict, issue: Any) -> Any:
    """each file's encoding, the text of readable ones, and a flag on what can't be built."""
    # a file in an older encoding is kept as a UTF-8 copy; the row says what it was.
    converted = getattr(upload, "converted", None) or {}
    for name, raw in upload.files.items():
        row = files[name]
        if name in converted:
            row["converted_from"] = converted[name]["from"]
            row["prints_converted_text"] = bool(converted[name]["prints"])
        if name in (getattr(upload, "links", None) or {}):
            # a link in the upload, kept as a copy of the file it points at.
            row["link_to"] = upload.links[name]
        try:
            text = raw.decode("utf-8-sig")
            row["encoding"] = "utf-8-bom" if raw.startswith(b"\xef\xbb\xbf") else "utf-8"
            if len(raw) <= TEXT_LIMIT:
                texts[name] = text
            else:
                issue(
                    "deep_inspection_limit",
                    "File preserved, but detailed static hints are limited to 1 MiB per text file; review a smaller inspection scope.",
                    [name],
                )
        except UnicodeDecodeError:
            row["encoding"] = "binary-or-other-encoding"
            issue(
                "binary_supporting_file",
                "Supporting bytes are preserved. A later execution plan must explicitly support these assets; they cannot be silently omitted.",
                [name],
            )
        if row["kind"] == "unsupported_source":
            issue(
                "unsupported_language",
                row["language"]
                + " is preserved but is outside the initial native C/C++ build scope; review an appropriate toolchain.",
                [name],
                "unsupported",
            )
        if "prebuilt_artifact" in row["roles"]:
            issue(
                "prebuilt_artifact",
                "Prebuilt bytes are preserved, not trusted as a compatible build. Supply source or review platform-specific linkage.",
                [name],
            )


def _code_facts(files: dict, texts: dict, issue: Any) -> Any:
    """what the source says: where programs start, what each file includes, any modules."""
    entry_points, includes, modules = [], [], []
    for name, row in files.items():
        if row["kind"] not in ("source", "header", "module", "included_implementation") or name not in texts:
            continue
        text = texts[name]
        masked = mask_non_code(text)
        for match in re.finditer(
            r"(?<![\w:])main\s*\([^;{}]{0,2048}\)\s*(?:noexcept\s*)?(?:->[^;{}]{1,256})?\{", masked
        ):
            entry_points.append(
                {
                    "path": name,
                    "line": line_at(text, match.start()),
                    "test": "test" in row["roles"],
                    "confidence": "lexical hint, not compiler verified",
                }
            )
        for match in re.finditer(r"\b(export\s+)?module\s+([A-Za-z_][\w.:]*)\s*;", masked):
            if "module" not in row["roles"]:
                row["roles"].append("module")
            row["kind"] = "module"
            modules.append(
                {
                    "path": name,
                    "line": line_at(text, match.start()),
                    "name": match[2],
                    "unit": "interface" if match[1] else "implementation",
                }
            )
        for match in re.finditer(r'\bimport\s+(?:([A-Za-z_][\w.:]*)|<([^>\n]+)>|"([^"\n]+)")\s*;', text):
            if masked[match.start() : match.start() + 6] != "import":
                continue
            modules.append(
                {
                    "path": name,
                    "line": line_at(text, match.start()),
                    "import": match[1] or match[2] or match[3],
                    "form": "named_module" if match[1] else "header_unit",
                }
            )
            if "module_consumer" not in row["roles"]:
                row["roles"].append("module_consumer")
        pattern = r'(?m)^\s*#\s*include\s*(?:"([^"\n]+)"|<([^>\n]+)>|([A-Za-z_]\w*))'
        for match in re.finditer(pattern, text):
            hash_offset = text.find("#", match.start(), match.end())
            if masked[hash_offset] != "#":
                continue
            include = {"path": name, "line": line_at(text, hash_offset)}
            if match[1]:
                requested = match[1]
                candidates = [posixpath.normpath(str(PurePosixPath(name).parent / requested)), requested]
                resolved = next((p for p in candidates if p in files), None)
                include.update(form="quoted", requested=requested, resolved=resolved)
                if resolved:
                    included = files[resolved]
                    if included["kind"] in ("source", "module", "included_implementation"):
                        included["kind"] = "included_implementation"
                        if "included_implementation" not in included["roles"]:
                            included["roles"].append("included_implementation")
                        issue(
                            "included_translation_unit",
                            "This implementation is included by another file. Review compilation units to avoid duplicate definitions; no compile list was guessed.",
                            [name, resolved],
                        )
                else:
                    possible = sorted(p for p in files if p.endswith("/" + requested))
                    include["possible_with_include_path"] = possible
                    issue(
                        "include_path_required" if possible else "quoted_include_missing",
                        (
                            "Review include directories for this header."
                            if possible
                            else "Quoted include is absent. Add the required file or declare its generator/dependency; inspection does not generate it."
                        ),
                        [name, requested],
                        "missing",
                    )
            elif match[2]:
                include.update(
                    form="system",
                    requested=match[2],
                    resolved=None,
                    scope="Availability requires the selected toolchain/dependency setup; not tested.",
                )
            else:
                include.update(form="macro", requested=match[3], resolved=None)
                issue(
                    "macro_include",
                    "Macro-expanded include cannot be resolved statically; review preprocessor definitions and generated files.",
                    [name],
                )
            includes.append(include)
    return modules, entry_points, includes


def _build_descriptions(files: dict, texts: dict, issue: Any) -> Any:
    """what the build files say: targets, settings, declared tests and the libraries they want.

    build files are only read, never run.
    """
    build_files, targets, settings, test_declarations, package_requests = [], [], [], [], []
    for name, row in files.items():
        if row["kind"] != "build_file":
            continue
        build_files.append({"path": name, "system": row["system"]})
        text = texts.get(name)
        if row["system"] == "cmake-preset":
            issue(
                "cmake_presets",
                "Presets are preserved. Initial execution needs an explicitly reviewed supported configuration; presets are not applied during inspection.",
                [name],
                "unsupported",
            )
        elif row["system"] not in ("cmake", "make"):
            issue(
                "other_build_system",
                "Build file is preserved, but "
                + row["system"]
                + " is outside the initial direct/Make/CMake inspection scope; supply build requirements.",
                [name],
                "unsupported",
            )
        if text is None:
            continue
        if row["system"] == "cmake":
            for command, args, line in cmake_commands(text):
                if command in ("add_executable", "add_library"):
                    targets.append(
                        {
                            "path": name,
                            "line": line,
                            "system": "cmake",
                            "kind": command,
                            "name": args[0] if args else None,
                            "arguments": args[1:],
                            "evaluated": False,
                        }
                    )
                    for argument in args[1:]:
                        if "$" in argument:
                            issue(
                                "dynamic_build_input",
                                "CMake variables/generator expressions require configuration to resolve; no source list was guessed.",
                                [name],
                            )
                        elif policy.classify(argument)["kind"] in (
                            "source",
                            "header",
                            "module",
                            "included_implementation",
                        ):
                            candidate = posixpath.normpath(str(PurePosixPath(name).parent / argument))
                            if candidate not in files:
                                issue(
                                    "declared_source_missing",
                                    "A literal CMake source/header path is absent. Include it or review its generator/conditional configuration.",
                                    [name, argument],
                                    "missing",
                                )
                elif command == "find_package":
                    package_requests.append({"path": name, "line": line, "arguments": args, "installed": False})
                elif command == "add_test":
                    test_declarations.append({"path": name, "line": line, "system": "ctest", "arguments": args})
                elif (
                    command == "set"
                    and args
                    and args[0]
                    in (
                        "CMAKE_C_STANDARD",
                        "CMAKE_CXX_STANDARD",
                        "CMAKE_C_COMPILER",
                        "CMAKE_CXX_COMPILER",
                        "CMAKE_C_FLAGS",
                        "CMAKE_CXX_FLAGS",
                    )
                ):
                    settings.append(
                        {"path": name, "line": line, "variable": args[0], "value": args[1:], "evaluated": False}
                    )
                elif command == "target_compile_features":
                    settings.append({"path": name, "line": line, "target_compile_features": args, "evaluated": False})
        elif row["system"] == "make":
            for line, value in enumerate(text.splitlines(), 1):
                if value.startswith("\t"):
                    continue
                include = re.match(r"\s*(-?include|sinclude)\s+([^#]+)", value)
                if include:
                    for argument in include[2].split():
                        if "$" in argument:
                            issue(
                                "dynamic_make_include",
                                "Make include needs variable expansion; review configuration without executing it during inspection.",
                                [name],
                            )
                        elif posixpath.normpath(str(PurePosixPath(name).parent / argument)) not in files:
                            issue(
                                "make_include_missing",
                                "Referenced Make include is absent; supply it or review whether it is generated/optional.",
                                [name, argument],
                                "missing" if include[1] == "include" else "review",
                            )
                assignment = re.match(r"\s*(CC|CXX|CPPFLAGS|CFLAGS|CXXFLAGS|LDFLAGS|LDLIBS)\s*[:?+]?=\s*(.*)", value)
                if assignment:
                    settings.append(
                        {
                            "path": name,
                            "line": line,
                            "variable": assignment[1],
                            "value": assignment[2],
                            "evaluated": False,
                        }
                    )
                    continue
                target = re.match(r"^([^#\s][^:=]*?)\s*:(?!=)", value)
                if target:
                    for token in target[1].split():
                        if token.startswith(".") or "$" in token:
                            continue
                        targets.append(
                            {
                                "path": name,
                                "line": line,
                                "system": "make",
                                "kind": "target",
                                "name": token,
                                "evaluated": False,
                            }
                        )
                        if token.casefold() in ("test", "tests", "check"):
                            test_declarations.append({"path": name, "line": line, "system": "make", "target": token})
    return build_files, targets, package_requests, test_declarations, settings


def _dependency_manifests(files: dict, texts: dict, issue: Any) -> Any:
    """the vcpkg and Conan files in the project, and what each declares."""
    manifests = []
    for name, row in files.items():
        if row["kind"] != "dependency_manifest":
            continue
        result = {"path": name, "manager": row["system"], "setup": "Not run", "declarations": []}
        manifests.append(result)
        if name not in texts:
            issue(
                "manifest_not_inspected",
                "Dependency manifest is preserved but could not be read within text inspection bounds; review its encoding/size.",
                [name],
                "missing",
            )
            continue
        try:
            base = PurePosixPath(name).name
            if base == "conanfile.py":
                result["inspection"] = "Python recipe retained; never imported or executed."
                issue(
                    "conan_python_recipe",
                    "Review this recipe and supported dependency configuration before execution; inspection never runs Python recipes.",
                    [name],
                    "unsupported",
                )
            elif base == "conanfile.txt":
                sections = result["sections"] = conan_sections(texts[name])
                result["declarations"] = [
                    reference
                    for section in ("requires", "tool_requires", "test_requires")
                    for reference in sections.get(section, [])
                ]
            else:
                value = strict_json(texts[name])
                if not isinstance(value, dict):
                    raise ValueError("Manifest must be an object")
                result["declarations"] = value.get("dependencies", value.get("requires", []))
                result["version_constraints"] = {
                    k: value[k]
                    for k in (
                        "builtin-baseline",
                        "overrides",
                        "version",
                        "version-string",
                        "version-semver",
                        "version-date",
                        "port-version",
                    )
                    if k in value
                }
                if "configuration" in value or "default-registry" in value or "registries" in value:
                    result["registry_configuration"] = {
                        k: value[k] for k in ("configuration", "default-registry", "registries") if k in value
                    }
        except (ValueError, RecursionError):
            result["inspection"] = "Invalid or unsupported manifest syntax; original bytes retained."
            issue(
                "manifest_syntax",
                "Correct the preserved manifest syntax (including duplicate keys); no requirements were selected or installed.",
                [name],
                "missing",
            )
    return manifests


def _project_level_findings(
    cmake_projects: list,
    make_projects: list,
    issue: Any,
    modules: list,
    files: dict,
    headers: list,
    sources: list,
    fragments: list,
    entry_points: list,
    build_files: list,
    targets: list,
    manifests: list,
    package_requests: list,
    test_declarations: list,
) -> Any:
    """findings about the whole project: what kind it is and what needs a person's call."""
    if cmake_projects and make_projects:
        project_type = "mixed_build_project"
        issue(
            "select_build_system",
            "CMake and Make entry points coexist; choose the intended build root/target. Neither is silently preferred.",
            cmake_projects + make_projects,
        )
    elif cmake_projects:
        project_type = "cmake_project"
    elif make_projects:
        project_type = "make_project"
    elif modules or any("module" in r["roles"] for r in files.values()):
        project_type = "cpp_module_project"
    elif headers and not sources:
        project_type = "header_only_library"
    elif len(sources) == 1 and len(files) == 1:
        project_type = "standalone_source"
    elif sources:
        project_type = "source_project"
    elif fragments:
        project_type = "included_implementation_fragment"
    else:
        project_type = "unsupported_or_incomplete_project"
    production_main = [r for r in entry_points if not r["test"]]
    if build_files:
        issue(
            "review_build_configuration",
            "Review the existing build root, target, compiler/toolchain and settings. Static target hints do not establish an executable or compiler command.",
            [r["path"] for r in build_files],
        )
    elif project_type == "header_only_library":
        issue(
            "consumer_required",
            "Header-only input is valid. Supply or select a consumer/test harness and include directories before build verification; main() is not required in a library.",
        )
    else:
        issue(
            "build_configuration_required",
            "Choose the intended executable, library or component build and its translation units; no compiler command was guessed.",
        )
    if sources and not production_main and not targets:
        issue(
            "project_purpose_required",
            "No production main() definition was recognized. This may be a valid library/component; select its consumer or library target rather than inventing main().",
        )
    if len(production_main) > 1:
        issue(
            "multiple_entry_points",
            "Several possible entry points were found; choose the relevant executable target instead of compiling them together.",
            [r["path"] for r in production_main],
        )
    if modules or any("module" in r["roles"] for r in files.values()):
        issue(
            "module_configuration",
            "C++ module units/imports need an explicit module-capable compiler, language standard and build graph. The initial execution profile does not automatically build modules.",
            [r["path"] for r in files.values() if "module" in r["roles"] or "module_consumer" in r["roles"]],
            "unsupported",
        )
    managers = sorted({r["manager"] for r in manifests})
    if len(managers) > 1:
        issue(
            "choose_dependency_manager",
            "Both Conan and vcpkg are present. Review which existing configuration applies; neither was migrated or installed.",
            [r["path"] for r in manifests],
        )
    if package_requests and not manifests:
        issue(
            "dependency_configuration_required",
            "CMake declares find_package requirements; review toolchain/platform library availability and dependency setup before building.",
            [r["path"] for r in package_requests],
        )
    if not test_declarations and not any("test" in r["roles"] for r in files.values()):
        issue(
            "test_inputs_required",
            "No existing test declaration/file was recognized. Review meaningful program inputs or a library consumer; inspection does not invent tests or expected outputs.",
        )
    from mission_control_next.github import wire

    if len(files) > wire.SOURCE_FILES or sum(r["size"] for r in files.values()) > wire.LIMITS["source_bytes"]:
        issue(
            "planned_execution_limit",
            "Upload is preserved, but exceeds the 4000-file/16-MiB execution scope. Review a complete smaller scope before execution.",
        )
    return project_type, managers

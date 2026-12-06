"""Deterministic projections of authenticated compiler streams and retained IR.

No compiler, build instruction or submitted source executes in this module.
Every finding keeps its raw stream/line reference; IR never asserts portability.
"""

from typing import Any
from pathlib import PurePosixPath
import posixpath
import re
import shlex

import mission_control_next.github.wire as wire
from mission_control_next.storage.identities import identity
from mission_control_next.storage.identities import sha256
from mission_control_next.storage.project_store import IntegrityError


# The most compile commands read back from one build: one per source file a project of the largest
# size its build helper admitted could have. Helpers before v19 admitted 2,000 files and did not
# write that in the request.
CONTEXTS = 2000


def most_contexts(capture: Any) -> Any:
    """The limit of the helper this run was made for. A saved summary is made again and compared
    each time it is opened, so a run must always be read with its own limit, never today's."""
    return capture["runner"].get("limits", {}).get("source_files", CONTEXTS)


def summarize(plan: Any, report: Any, files: Any, *, projection_version: int = 2) -> Any:
    """Project Clang diagnostics and limitations into the analysis view shown to the owner."""
    if projection_version not in (1, 2):
        raise IntegrityError("Unsupported analysis projection version.")
    request = plan["request"]
    capture = request["capture_plan"]
    root = capture["runner"]["workspace"]
    stages = report["response"]["stages"]
    expected = wire.approved_steps(request)
    mapping = plan["source_mapping"]

    def relative(path: Any, cwd: Any = None) -> Any:
        path = path.strip('"')
        if cwd and not path.startswith("/"):
            path = posixpath.normpath(cwd + "/" + path)
        for prefix in (root + "/source/", root + "/build/make-source/"):
            if path.startswith(prefix):
                return path[len(prefix) :]
        if path in mapping or path in plan["generated_files"]:
            return path
        return None

    def reference(path: Any, line: Any = None, column: Any = None, cwd: Any = None) -> Any:
        member = relative(path, cwd)
        return {
            "raw_path": path,
            "execution_path": member,
            "original_path": mapping.get(member),
            "generated_harness": member in plan["generated_files"],
            "line": line,
            "column": column,
        }

    findings = []
    location = re.compile(r"^(.*?):(\d+)(?::(\d+))?:\s*(fatal error|error|warning|note):\s*(.*)$")
    cmake = re.compile(r"^CMake (Error|Warning)(?: \([^)]*\))? at (.*?):(\d+)(?: \([^)]*\))?:\s*(.*)$")

    def diagnostics(text: str, stage_index: Any, stream: Any, scope: str = "process", cwd: Any = None) -> None:
        for number, line in enumerate(text.splitlines(), 1):
            match = location.match(line)
            cm = cmake.match(line)
            category = None
            ref = None
            severity = None
            message = None
            if match:
                path, ln, col, severity, message = match.groups()
                ref = reference(path, int(ln), int(col) if col else None, cwd)
                category = "source_compile"
            elif cm:
                severity, path, ln, message = cm.groups()
                severity = severity.lower()
                ref = reference(path, int(ln))
                category = "configuration"
            elif re.search(
                r"(?:undefined reference|undefined symbol|ld(?:\.lld)?: error|linker command failed|library not found)",
                line,
                re.I,
            ):
                severity = "warning" if re.search(r"\bwarning:", line, re.I) else "error"
                message = line
                category = "linker"
            elif re.match(
                r"^(?:clang(?:\+\+)?(?:-\d+)?: (?:fatal )?(?:error|warning):|CMake Error|CMake Warning)", line
            ):
                severity = "warning" if line.startswith("CMake Warning") or re.search(r"\bwarning:", line) else "error"
                message = line
                category = "configuration" if line.startswith("CMake") else "compiler_invocation"
            elif stages[stage_index]["phase"] == "dependency" and re.search(r"\b(?:ERROR|Error|error):", line):
                severity = "error"
                message = line
                category = "dependency_setup"
            if severity:
                stage = stages[stage_index]
                if stage["phase"] == "dependency":
                    category = "dependency_setup"
                row = {
                    "severity": severity,
                    "category": category,
                    "message": message,
                    "location": ref,
                    "evidence": {
                        "member": "streams/" + str(stage_index) + "-" + stream,
                        "line": number if scope == "process" else None,
                        "nested_line": number if scope != "process" else None,
                        "scope": scope,
                        "stage": stage["name"],
                        "stream_sha256": stage[stream + "_sha256"],
                    },
                    "raw": line,
                }
                row["id"] = identity(row)
                findings.append(row)

    for i, stage in enumerate(stages):
        for stream in ("stdout", "stderr"):
            # Read replay diagnostics from JSON stderr, not JSON field lines.
            # Keep version 1 for immutable historical summaries.
            if (
                projection_version >= 2
                and stream == "stdout"
                and stage["phase"] == "analysis"
                and stage["name"].endswith("llvm-evidence")
            ):
                continue
            diagnostics(stage[stream], i, stream)

    contexts: list[Any] = []
    database_state = "Not produced"
    database_issues: list[Any] = []
    databases = [
        (n, raw) for n, raw in files.items() if n.startswith("retained/build/") and n.endswith("compile_commands.json")
    ]
    build, database_state, completed_targets = _compile_contexts(
        databases, contexts, relative, reference, capture, database_issues, stages, root, database_state
    )

    ir: list[Any] = []
    ir_records: list[Any] = []
    _llvm_ir_units(files, ir_records, stages, root, relative, capture, ir, reference, diagnostics)
    build_ok = bool(build and build["exit_code"] == 0 and not build.get("reason") and build["child_reaped"])
    failed = next((s for s in stages if s["exit_code"] or s.get("reason") or not s["child_reaped"]), None)
    completed = report["response"].get("cleanup_confirmed") is True
    outcome, completed, requested, produced, ir_reason, limits = _outcome_of(
        failed, findings, capture, ir, plan, contexts, database_state, build_ok, completed
    )
    source_files = [n for n in mapping if PurePosixPath(n).suffix.lower() in (".c", ".cc", ".cpp", ".cxx")]
    observed = {r["source"]["execution_path"] for r in contexts if r["build_invocation_observed"]}
    declared = [t["name"] for t in plan["scope"]["declared_targets"] if "name" in t]
    action = {
        "dependency_setup_failure": "Resolve the recorded target dependency setup problem, then prepare and review a new analysis attempt.",
        "configuration_failure": "Review the actual configuration diagnostics and target dependency/compiler settings before another attempt.",
        "ir_generation_failure": "Review the IR replay/helper logs and coverage; successful build evidence remains available.",
        "build_failure_without_source_diagnostic": "Inspect the original build logs; no compiler compatibility cause was established.",
    }.get(outcome, "Review the target compiler findings and coverage; target repair remains a later milestone.")
    if not completed:
        action = "Resolve the recorded infrastructure/resource problem; original baseline remains preserved."
    result = {
        "outcome": outcome,
        "completed": completed,
        "frozen": False,
        "project_id": plan["project_id"],
        "revision_id": plan["revision_id"],
        "plan_id": capture["id"],
        "request_review_sha256": request["review_sha256"],
        "github": report["ci"],
        "worker_producer_commit": request["source_revision"],
        "source_tree_sha256": plan["source_tree_sha256"],
        "baseline_plan_id": plan["baseline_plan_id"],
        "target_platform": report["response"]["platform"],
        "environment": report["environment"],
        "dependencies": report["dependencies"],
        "compilation": {
            "selected_target": capture["runner"]["config"]["build"]["target"],
            "succeeded": build_ok,
            "exit_code": build["exit_code"] if build else None,
            "completed_targets_from_logs": completed_targets,
        },
        "findings": findings,
        "compile_commands": {
            "state": database_state,
            "members": [n for n, _ in databases],
            "contexts": contexts,
            "unexamined_databases": database_issues,
        },
        "llvm_ir": {
            "files": ir,
            "available_count": sum(r["available"] for r in ir),
            "requested_sources_without_ir": [n for n in requested if n not in produced],
            "explanation": ir_reason,
        },
        "coverage": {
            "requested_sources": requested,
            "build_invocations_observed_for": [
                r["source"]["execution_path"] for r in contexts if r["build_invocation_observed"]
            ],
            "production_translation_units": source_files,
            "production_units_without_observed_build_invocation": [n for n in source_files if n not in observed],
            "declared_targets_without_completion_marker": [n for n in declared if n not in completed_targets],
            "headers": "Preserved and included according to the actual compiler context; not independent translation units.",
            "compile_context_only": [
                r["source"]["execution_path"] for r in contexts if not r["build_invocation_observed"]
            ],
            "executed_operations": [s["name"] for s in stages],
            "unexecuted_operations": expected[len(stages) :],
            "limitations": limits,
        },
        "cleanup_confirmed": report["response"].get("cleanup_confirmed"),
        "stages": stages,
        "portability": "Not established by compilation or IR; runtime comparison and repair are later milestones.",
        "next_action": action,
    }
    if projection_version >= 2:
        result["projection_version"] = projection_version
    return result


def _compile_contexts(
    databases: Any,
    contexts: Any,
    relative: Any,
    reference: Any,
    capture: Any,
    database_issues: Any,
    stages: Any,
    root: Any,
    database_state: Any,
) -> Any:
    """Read the compile databases a build left behind: which file was compiled with which options."""
    most = most_contexts(capture)
    mebibytes = 1 if most <= CONTEXTS else 4
    for member, raw in databases:
        try:
            if len(raw) > mebibytes * 1048576:
                raise ValueError("Compile database exceeds the %d MiB parsing limit." % mebibytes)
            rows = wire.decode(raw)
            if not isinstance(rows, list) or not 0 < len(rows) <= most or len(rows) + len(contexts) > most:
                raise ValueError("Compile database is not a nonempty bounded array (%d total contexts maximum)." % most)
            parsed = []
            for row in rows:
                argv = row.get("arguments") or shlex.split(row["command"])
                if not isinstance(argv, list) or not argv or not all(isinstance(a, str) for a in argv):
                    raise ValueError("Invalid compile arguments.")
                path = relative(row["file"], row.get("directory"))
                output = row.get("output") or (argv[argv.index("-o") + 1] if "-o" in argv else "")
                target = re.search(r"CMakeFiles/([^/]+)\.dir/", output)
                parsed.append(
                    {
                        "source": reference(row["file"], cwd=row.get("directory")),
                        "directory": row.get("directory"),
                        "argv": argv,
                        "target": target[1] if target else None,
                        "database_member": member,
                        "database_sha256": sha256(raw),
                        "requested_for_ir": path in capture["runner"]["config"]["build"]["sources"],
                        "build_invocation_observed": False,
                        "build_stream_lines": [],
                    }
                )
            contexts.extend(parsed)
            database_state = "Available"
        except (ValueError, TypeError, KeyError, IndexError, AttributeError) as error:
            database_issues.append(
                {
                    "member": member,
                    "sha256": sha256(raw),
                    "reason": str(error),
                    "scope": "Entire database left unexamined; no context subset was silently truncated. Original bytes remain accessible.",
                }
            )
    if database_issues:
        database_state = "Partially available" if contexts else "Unavailable; inspect retained database"
    build = next((s for s in stages if s["name"].endswith("build") and s["phase"] == "build"), None)
    if not contexts and capture["runner"]["config"]["build"]["system"] == "direct" and build:
        for source in capture["runner"]["config"]["build"]["sources"]:
            contexts.append(
                {
                    "source": reference(root + "/source/" + source),
                    "directory": None,
                    "argv": build["argv"],
                    "target": capture["runner"]["config"]["build"]["target"],
                    "database_member": None,
                    "requested_for_ir": True,
                    "build_invocation_observed": True,
                    "build_stream_lines": [],
                    "context_kind": "Explicit reviewed direct compile/link driver command; per-unit completion is not independently observed",
                }
            )
    completed_targets = []
    if build:
        for number, line in enumerate(build["stdout"].splitlines(), 1):
            target = re.search(r"\bBuilt target ([A-Za-z_][A-Za-z0-9_.-]*)", line)
            if target and target[1] not in completed_targets:
                completed_targets.append(target[1])
            for context in contexts:
                raw_path = context["source"]["raw_path"]
                if raw_path in line and re.search(r"(?:clang|clang\+\+|gcc|g\+\+)(?:-\d+)?\b.*\s-c\s", line):
                    context["build_invocation_observed"] = True
                    context["build_stream_lines"].append(number)
    return build, database_state, completed_targets


def _llvm_ir_units(
    files: Any,
    ir_records: Any,
    stages: Any,
    root: Any,
    relative: Any,
    capture: Any,
    ir: Any,
    reference: Any,
    diagnostics: Any,
) -> None:
    """Match each LLVM intermediate file the run kept to the source file and command that produced it."""
    for name, raw in files.items():
        if name.startswith("retained/ir/") and name.endswith("commands.json"):
            rows = wire.decode(raw)
            if not isinstance(rows, list) or len(rows) > most_contexts(capture):
                raise IntegrityError("Invalid bounded IR command evidence.")
            ir_records.extend(rows)
    # A failed replay may only report completed invocations on stdout.
    if not ir_records:
        import json

        for stage in stages:
            if stage["phase"] == "analysis" and stage["name"].endswith("llvm-evidence"):
                remaining = stage["stdout"].lstrip()
                decoder = json.JSONDecoder()
                while remaining:
                    try:
                        row, end = decoder.raw_decode(remaining)
                    except ValueError:
                        break
                    if isinstance(row, dict) and "argv" in row:
                        ir_records.append(row)
                    remaining = remaining[end:].lstrip()
    for stage in stages:
        if stage["phase"] == "analysis" and "-emit-llvm" in stage["argv"]:
            ir_records.append(dict(stage, cwd=None))
    # A v21 helper keeps an .ll file only while it fits, and names the others here (see retain_ir there).
    # No earlier helper writes this file, so a missing .ll in an earlier run is still an integrity error.
    left_out = set(files.get("retained/ir-left-out.txt", b"").decode().split())
    for row in ir_records:
        argv = row["argv"]
        output = argv[argv.index("-o") + 1] if "-o" in argv else None
        member = "retained/" + output[len(root) + 1 :] if output and output.startswith(root + "/") else None
        sources = [
            arg for arg in argv if relative(arg, row.get("cwd")) in capture["runner"]["config"]["build"]["sources"]
        ]
        present = bool(member in files)
        digest = sha256(files[member]) if present else None
        left = not present and member is not None and member.removeprefix("retained/") in left_out
        if row.get("llvm_sha256") and row["llvm_sha256"] != digest and not left:
            raise IntegrityError("IR bytes differ from the authenticated compiler invocation record.")
        ir.append(
            {
                **({"left_out": True} if left else {}),
                # A file the project's own build did not compile (helper v27): the LLVM step went on past it.
                **({"not_built": True} if row.get("not_built") is True else {}),
                "source": reference(sources[-1], cwd=row.get("cwd")) if sources else None,
                "member": member,
                "sha256": digest,
                "available": present and row["exit_code"] == 0 and not row.get("reason"),
                "argv": argv,
                "cwd": row.get("cwd"),
                "exit_code": row["exit_code"],
                "reason": row.get("reason"),
                "child_reaped": row.get("child_reaped"),
            }
        )
        # Keep compiler locations tied to the raw replay stream.
        for index, stage in enumerate(stages):
            if stage["phase"] == "analysis" and stage["name"].endswith("llvm-evidence"):
                diagnostics(row.get("stderr", ""), index, "stdout", scope="IR replay record stderr", cwd=row.get("cwd"))
                break


def _outcome_of(
    failed: Any,
    findings: Any,
    capture: Any,
    ir: Any,
    plan: Any,
    contexts: Any,
    database_state: Any,
    build_ok: Any,
    completed: Any,
) -> Any:
    """Name how the analysis ended, and say why no intermediate files exist when there are none."""
    if failed and (failed.get("reason") or not failed["child_reaped"]):
        outcome = "execution_resource_or_cleanup_failure"
        completed = False
    elif failed and failed["phase"] == "dependency":
        outcome = "dependency_setup_failure"
    elif failed and failed["name"].endswith("configure"):
        outcome = "configuration_failure"
    elif failed and failed["phase"] == "build":
        categories = {f["category"] for f in findings if f["severity"] in ("error", "fatal error")}
        outcome = (
            "source_compilation_failure"
            if "source_compile" in categories
            else "linker_failure" if "linker" in categories else "build_failure_without_source_diagnostic"
        )
    elif failed and failed["phase"] == "analysis":
        outcome = "ir_generation_failure"
    else:
        outcome = "target_build_completed"
    if not completed and not failed:
        outcome = "execution_resource_or_cleanup_failure"
    requested = capture["runner"]["config"]["build"]["sources"]
    produced = {r["source"]["execution_path"] for r in ir if r["available"] and r["source"]}
    limits = list(plan["scope"]["limitations"])
    if len(contexts) > most_contexts(capture):
        raise IntegrityError("Compile context coverage exceeded its bound; no subset was claimed complete.")
    if database_state != "Available" and capture["runner"]["config"]["build"]["system"] == "cmake":
        limits.append(
            "No compile_commands.json was produced; per-file compile context is unavailable. Make custom recipes also do not supply it through the existing CMake bridge."
        )
    if not build_ok:
        ir_reason = "Unavailable or partial: the target build failed/stopped before the planned IR phase."
    elif failed and failed["phase"] == "analysis":
        ir_reason = "IR emission failed or was incomplete; inspect the actual replay/helper logs."
    else:
        ir_reason = "IR artifacts are diagnostics only; they do not establish runtime behavior or portability."
    return outcome, completed, requested, produced, ir_reason, limits

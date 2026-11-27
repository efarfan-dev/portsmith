"""Intake, reviewed GitHub baselines and unchanged-source compiler analysis."""

import mission_control_next.codex.connection as codex_connection
import mission_control_next.github.account as github_account
from mission_control_next.github.wire import PLATFORMS
import mission_control_next.storage.settings as settings

import argparse
import json
import sqlite3
from pathlib import Path
from mission_control_next.file_handling.downloads import save as save_download

from mission_control_next import application
from mission_control_next.storage.identities import sha256
from mission_control_next.file_handling.validation import UploadError
from mission_control_next.storage.project_store import IntegrityError


def _parser():
    """Every command Portsmith accepts on the command line, and the options of each."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--workspace",
        type=Path,
        default=application.WORKSPACE,
        help="Application workspace (default: ~/.mission-control-next). Acceptance must select an isolated path explicitly.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("init", "status", "policy", "projects", "reviews"):
        commands.add_parser(name)
    server = commands.add_parser(
        "serve", help="Serve the local frontend and shared API; saved reviews never imply approval or verification."
    )
    server.add_argument("--port", type=int, default=8765)
    hardware = commands.add_parser(
        "system-info", help="Optional backend-host RAM inventory; not target/program memory."
    )
    hardware.add_argument("--detect", action="store_true")
    configure = commands.add_parser(
        "configure", help="Save explicit original/target OS+CPU and user configuration without authorizing work."
    )
    configure.add_argument("project")
    configure.add_argument("--revision")
    configure.add_argument("--original", required=True, choices=tuple(PLATFORMS))
    configure.add_argument("--target", required=True, choices=tuple(PLATFORMS))
    configure.add_argument("--config", type=Path)
    configure.add_argument("--target-config", type=Path)
    configure.add_argument("--target-memory-gib", type=float)
    inspect = commands.add_parser("inspect", help="Validate and inspect without saving a project.")
    inspect.add_argument("path", type=Path)
    intake = commands.add_parser("import", help="Validate, inspect and save an immutable project.")
    intake.add_argument("path", type=Path)
    intake.add_argument("--name")
    reopen = commands.add_parser("open", help="Reopen an exact saved project ID.")
    reopen.add_argument("project")
    reopen.add_argument("--revision")
    read = commands.add_parser("read-file", help="Recover original file bytes, without overwriting an existing file.")
    read.add_argument("project")
    read.add_argument("path")
    read.add_argument("--revision")
    read.add_argument("--output", type=Path)
    for name in ("plan", "prepare-test-advice", "suggest-tests"):
        command = commands.add_parser(name)
        command.add_argument("project")
        command.add_argument("--revision")
        command.add_argument("--platform", required=True, choices=tuple(PLATFORMS))
        command.add_argument("--config", type=Path, help="Reviewed JSON build/check options; never executed locally.")
        if name == "suggest-tests":
            command.add_argument(
                "--approve-source", required=True, help="Exact prepare-test-advice source/memory hash."
            )
            command.add_argument(
                "--answers",
                type=Path,
                help="JSON answers keyed by saved essential question IDs; does not modify source.",
            )
        elif name == "plan":
            command.add_argument(
                "--renew",
                action="store_true",
                help="Create a new review version for an expired, unclaimed plan. Never executes or repeats a completed baseline.",
            )
    memory = commands.add_parser(
        "memory", help="Read bounded source-linked history from this project only; no model or execution."
    )
    memory.add_argument("project")
    memory.add_argument("--revision")
    memory.add_argument("--query")
    memory.add_argument("--max-items", type=int, default=6)
    memory.add_argument("--max-bytes", type=int, default=12288)
    context = commands.add_parser(
        "codex-context", help="Reopen the exact immutable saved Codex payload, including frozen memory."
    )
    context.add_argument("project")
    context.add_argument("request")
    context.add_argument("--revision")
    analysis = commands.add_parser("plan-analysis")
    analysis.add_argument("project")
    analysis.add_argument("--revision")
    analysis.add_argument("--baseline-plan")
    analysis.add_argument("--target", required=True, choices=tuple(PLATFORMS))
    analysis.add_argument(
        "--config",
        type=Path,
        help="Reviewed target build/dependency/sanitizer options; no source edits or check replacement.",
    )
    analysis.add_argument("--renew", action="store_true")
    build = commands.add_parser(
        "plan-target-build", help="Prepare an unchanged or accepted-revision build; never dispatches."
    )
    build.add_argument("project")
    build.add_argument("--analysis", required=True)
    build.add_argument("--revision")
    build.add_argument("--renew", action="store_true")
    verification = commands.add_parser(
        "plan-verification", help="Prepare frozen tests against a successful retained target build."
    )
    verification.add_argument("build_plan")
    verification.add_argument("--renew", action="store_true")
    target = commands.add_parser("open-target")
    target.add_argument("plan")
    execution_review = commands.add_parser(
        "review-execution", help="Record exact execution approval only; does not dispatch."
    )
    execution_review.add_argument("plan")
    execution_review.add_argument("--approve", required=True)
    execution_review.add_argument("--actor", required=True)
    renewal = commands.add_parser(
        "renew-target-review",
        help="Refresh only expired request identity/lifetime from a recorded unchanged target approval; never dispatches.",
    )
    renewal.add_argument("plan")
    for name in ("execute-baseline", "execute-analysis", "execute-target-build", "execute-verification"):
        execute = commands.add_parser(name)
        execute.add_argument("plan")
        execute.add_argument("--approve", required=True, help="Exact prepared review_sha256.")
        execute.add_argument("--actor", required=True)
        execute.add_argument(
            "--no-wait",
            action="store_true",
            help="Save the attempt and return after the first observation; resume it later without dispatching again.",
        )
        execute.add_argument("--timeout", type=int, default=4500)
    resume = commands.add_parser(
        "resume", help="Monitor an existing approved attempt and import evidence; never dispatches."
    )
    resume.add_argument("plan")
    resume.add_argument("--timeout", type=int, default=4500)
    reconcile = commands.add_parser("reconcile-baseline")
    reconcile.add_argument("plan")
    reconcile.add_argument("--run")
    saved = commands.add_parser("open-baseline")
    saved.add_argument("plan")
    saved_analysis = commands.add_parser("open-analysis")
    saved_analysis.add_argument("plan")
    for name in ("prepare-repair", "request-repair"):
        repair = commands.add_parser(
            name, help="Prepare/request an evidence-bound Codex repair assessment; no source application or execution."
        )
        repair.add_argument("project")
        repair.add_argument("--analysis", required=True, help="Exact completed target-analysis plan.")
        repair.add_argument("--revision")
        repair.add_argument(
            "--requirements", type=Path, help="JSON array of explicit user behavior/unit/error requirements."
        )
        repair.add_argument(
            "--editable",
            action="append",
            help="Optional existing source/header/documentation path; tests/build stay read-only.",
        )
        if name == "request-repair":
            repair.add_argument("--approve-source", required=True, help="Exact prepared source/evidence context hash.")
            repair.add_argument("--actor", required=True)
            repair.add_argument("--answers", type=Path, help="JSON answers keyed by saved essential question IDs.")
    reopen_repair = commands.add_parser("open-repair")
    reopen_repair.add_argument("request")
    validate = commands.add_parser(
        "validate-repair", help="Validate an already saved response after recovery; never sends a model request."
    )
    validate.add_argument("request")
    revise = commands.add_parser(
        "request-repair-revision",
        help="Ask Codex to address saved request_changes feedback; reuses the contract and original source.",
    )
    revise.add_argument("request")
    revise.add_argument("--approve-source", required=True)
    revise.add_argument("--actor", required=True)
    patch = commands.add_parser(
        "repair-diff", help="Recover the exact unapplied proposed diff without overwriting a file."
    )
    patch.add_argument("request")
    patch.add_argument("--output", type=Path)
    review = commands.add_parser(
        "review-repair",
        help="Record a candidate-choice decision only; never promote source, change policy or authorize execution.",
    )
    review.add_argument("request")
    review.add_argument("--approve", required=True)
    review.add_argument("--decision", required=True, choices=("accept", "reject", "request_changes"))
    review.add_argument("--actor", required=True)
    review.add_argument("--feedback", default="")
    promote = commands.add_parser(
        "promote-repair",
        help="Create an immutable new source revision from an already accepted exact proposal; never executes.",
    )
    promote.add_argument("request")
    promote.add_argument("--approve", required=True, help="Exact accepted patch review hash.")
    export = commands.add_parser(
        "prepare-export",
        help="Save a validated exact source ZIP; verification is claimed only with its successful plan.",
    )
    export.add_argument("project")
    export.add_argument("--revision")
    export.add_argument("--verification-plan")
    download = commands.add_parser("download-export")
    download.add_argument("export")
    download.add_argument("--output", type=Path)
    report = commands.add_parser(
        "generate-report", help="Save an evidence PDF, including honest failed/partial/unverified assessments."
    )
    report.add_argument("project")
    report.add_argument("--revision")
    report_download = commands.add_parser("download-report")
    report_download.add_argument("report")
    report_download.add_argument("--output", type=Path)
    for name in ("prepare-translation", "request-translation"):
        translation = commands.add_parser(
            name, help="Reviewed language-agnostic C/C++ comment/private-name translation; never executes source."
        )
        translation.add_argument("project")
        translation.add_argument("--revision")
        translation.add_argument("--path", action="append")
        if name == "request-translation":
            translation.add_argument("--approve-source", required=True)
            translation.add_argument("--actor", required=True)
            translation.add_argument("--answers", type=Path)
    translated = commands.add_parser("open-translation")
    translated.add_argument("request")
    translated = commands.add_parser("revise-translation")
    translated.add_argument("request")
    translated.add_argument("--approve-source", required=True)
    translated.add_argument("--actor", required=True)
    for name in ("prepare-annotations", "request-annotations"):
        reading = commands.add_parser(name)
        reading.add_argument("project")
        reading.add_argument("--revision")
        reading.add_argument("--path", action="append")
        if name == "request-annotations":
            reading.add_argument("--approve-source", required=True)
            reading.add_argument("--actor", required=True)
    reading_open = commands.add_parser("open-annotations")
    reading_open.add_argument("request")
    cache = commands.add_parser("check-build-cache")
    cache.add_argument("project")
    cache.add_argument("--revision")
    cache.add_argument("--scope", choices=("original", "target"), default="target")
    cache_store = commands.add_parser("cache-build")
    cache_store.add_argument("plan")
    cache_read = commands.add_parser("download-cache")
    cache_read.add_argument("cache")
    cache_read.add_argument("--output", type=Path)
    cache_lookup = commands.add_parser("lookup-cache")
    cache_lookup.add_argument("cache")
    cache_lookup.add_argument("--key", required=True)
    cache_find = commands.add_parser("find-build-cache")
    cache_find.add_argument("plan")
    cache_reuse = commands.add_parser("reuse-build-cache")
    cache_reuse.add_argument("plan")
    cache_reuse.add_argument("cache")
    cache_reuse.add_argument("--actor", required=True)
    for name in ("dependency-context", "dependency-documents"):
        dependency = commands.add_parser(name)
        dependency.add_argument("project")
        dependency.add_argument("--revision")
        if name == "dependency-documents":
            dependency.add_argument("--renew", action="store_true")
    evidence = commands.add_parser("evidence", help="List authenticated saved evidence members and hashes, offline.")
    evidence.add_argument("plan")
    member = commands.add_parser(
        "read-evidence", help="Recover an exact saved evidence member without overwriting a file."
    )
    member.add_argument("plan")
    member.add_argument("path")
    member.add_argument("--output", type=Path)
    for name in (
        "connections-status",
        "codex-status",
        "codex-login",
        "codex-logout",
        "codex-disconnect",
        "github-status",
        "github-login",
        "github-disconnect",
        "preflight",
        "worker-prepare",
    ):
        connection_command = commands.add_parser(name)
        if name == "codex-status":
            connection_command.add_argument(
                "--refresh",
                action="store_true",
                help="Ask the official client to refresh authentication before account/read; no model request.",
            )
    codex_connect = commands.add_parser("codex-connect")
    device_signin = commands.add_parser("codex-device-signin")
    device_signin.add_argument("--request", required=True)
    codex_connect.add_argument(
        "--home",
        type=Path,
        help="Explicit existing private Codex home outside source/projects; default creates an empty user-owned home.",
    )
    codex_connect.add_argument("--label", default="My Codex")
    github_connect = commands.add_parser("github-connect")
    github_connect.add_argument(
        "--user", required=True, help="Must match the current authenticated gh identity; no automatic switch."
    )
    github_connect.add_argument("--config-dir", type=Path)
    repository = commands.add_parser("github-repository")
    repository.add_argument("repository", help="Explicit owner/private-repository")
    worker_check = commands.add_parser("worker-check")
    worker_check.add_argument(
        "--producer", help="Existing compatible worker's immutable 40-hex commit, not a submitted source revision."
    )
    worker_publish = commands.add_parser("worker-publish")
    worker_publish.add_argument(
        "--approve",
        required=True,
        help="Exact prepared worker setup review hash; publishes reviewed infrastructure changes only.",
    )
    return parser


def _run(args):
    """Carry out one command and return its result. Each command hands over to an application service."""
    if args.command == "system-info":
        from mission_control_next.project_analysis.hardware import local_memory

        result = local_memory(args.detect)
    elif args.command == "configure":
        from mission_control_next.project_analysis.inspection import strict_json

        options = strict_json(args.config.read_text()) if args.config else None
        target_options = strict_json(args.target_config.read_text()) if args.target_config else None
        result = application.configure_project(
            args.project,
            args.original,
            args.target,
            args.revision,
            options,
            args.target_memory_gib,
            args.workspace,
            target_options=target_options,
        )
    elif args.command == "connections-status":
        result = application.connection_status(args.workspace)
    elif args.command == "codex-device-signin":
        result = codex_connection.run_prepared_signin(args.workspace, args.request)
    elif args.command == "codex-connect":
        result = application.connect_codex(args.home, args.label, args.workspace)
    elif args.command == "github-connect":
        result = application.connect_github(args.user, args.config_dir, args.workspace)
    elif args.command == "github-repository":
        result = application.select_execution_repository(args.repository, args.workspace)
    elif args.command in (
        "codex-status",
        "github-status",
        "codex-login",
        "codex-logout",
        "github-login",
        "codex-disconnect",
        "github-disconnect",
    ):
        if args.command.endswith("disconnect"):
            result = settings.disconnect(args.workspace, args.command.split("-")[0])
        elif args.command == "codex-status":
            result = codex_connection.codex_status(args.workspace, refresh=args.refresh)
        elif args.command in ("codex-login", "codex-logout"):
            result = codex_connection.codex_login(args.workspace, logout=args.command == "codex-logout")
        else:
            function = {
                "codex-status": codex_connection.codex_status,
                "github-status": github_account.github_status,
                "github-login": github_account.github_login,
            }[args.command]
            result = function(args.workspace)
    elif args.command == "preflight":
        result = application.execution_preflight(args.workspace)
    elif args.command == "worker-prepare":
        result = application.prepare_worker(args.workspace)
    elif args.command == "worker-publish":
        result = application.publish_worker(args.approve, args.workspace)
    elif args.command == "worker-check":
        from mission_control_next.github.worker import check

        result = check(args.workspace, args.producer)
    elif args.command == "init":
        result = application.initialize(args.workspace)
    elif args.command == "status":
        result = application.status(args.workspace)
    elif args.command == "policy":
        result = application.upload_policy()
    elif args.command == "inspect":
        result = application.inspect_path(args.path)
    elif args.command == "import":
        result = application.import_path(args.path, args.name, args.workspace)
    elif args.command == "open":
        result = application.open_project(args.project, args.revision, args.workspace)
    elif args.command == "projects":
        result = application.projects(args.workspace)
    elif args.command == "memory":
        result = application.retrieve_memory(
            args.project, args.revision, args.query, args.max_items, args.max_bytes, args.workspace
        )
    elif args.command == "codex-context":
        result = application.codex_request_context(args.project, args.request, args.revision, args.workspace)
    elif args.command == "reviews":
        result = application.pending_reviews(args.workspace)
    elif args.command in ("plan", "prepare-test-advice", "suggest-tests"):
        from mission_control_next.project_analysis.inspection import strict_json

        options = strict_json(args.config.read_text()) if args.config else None
        if args.command == "plan":
            result = application.plan_baseline(
                args.project, args.platform, args.revision, options, args.workspace, renew=args.renew
            )
        elif args.command == "prepare-test-advice":
            result = application.prepare_test_advice(
                args.project, args.platform, args.revision, options, args.workspace
            )
        else:
            answers = strict_json(args.answers.read_text()) if args.answers else None
            result = application.suggest_tests(
                args.project,
                args.platform,
                args.approve_source,
                args.revision,
                options,
                args.workspace,
                answers=answers,
            )
    elif args.command == "plan-analysis":
        from mission_control_next.project_analysis.inspection import strict_json

        options = strict_json(args.config.read_text()) if args.config else None
        result = application.plan_analysis(
            args.project, args.target, args.revision, args.baseline_plan, options, args.workspace, renew=args.renew
        )
    elif args.command == "plan-target-build":
        result = application.plan_target_build(
            args.project, args.analysis, args.revision, args.workspace, renew=args.renew
        )
    elif args.command == "plan-verification":
        result = application.plan_verification(args.build_plan, args.workspace, renew=args.renew)
    elif args.command == "review-execution":
        result = application.review_execution(args.plan, args.approve, args.actor, args.workspace)
    elif args.command == "renew-target-review":
        result = application.renew_target_review(args.plan, args.workspace)
    elif args.command in ("execute-baseline", "execute-analysis", "execute-target-build", "execute-verification"):
        function = {
            "execute-baseline": application.execute_baseline,
            "execute-analysis": application.execute_analysis,
        }.get(args.command, application.execute_target)
        if args.command in ("execute-target-build", "execute-verification"):
            from mission_control_next.workflow.journal import get

            get(
                args.workspace,
                args.plan,
                "build-plan" if args.command == "execute-target-build" else "verification-plan",
            )
        result = function(
            args.plan, args.approve, args.actor, args.workspace, wait=not args.no_wait, timeout_seconds=args.timeout
        )
    elif args.command == "reconcile-baseline":
        result = application.reconcile_baseline(args.plan, args.run, args.workspace)
    elif args.command == "open-baseline":
        result = application.open_baseline(args.plan, args.workspace)
    elif args.command == "open-analysis":
        result = application.open_analysis(args.plan, args.workspace)
    elif args.command == "open-target":
        from mission_control_next.workflow.journal import get

        if get(args.workspace, args.plan)["kind"] not in ("build-plan", "verification-plan"):
            raise ValueError("Choose a target build or verification plan.")
        result = application.open_baseline(args.plan, args.workspace)
    elif args.command in ("prepare-repair", "request-repair"):
        from mission_control_next.project_analysis.inspection import strict_json

        requirements = strict_json(args.requirements.read_text()) if args.requirements else None
        if args.command == "prepare-repair":
            result = application.prepare_repair(
                args.project, args.analysis, args.revision, requirements, args.editable, args.workspace
            )
        else:
            answers = strict_json(args.answers.read_text()) if args.answers else None
            result = application.request_repair(
                args.project,
                args.analysis,
                args.approve_source,
                args.actor,
                args.revision,
                requirements,
                args.editable,
                args.workspace,
                answers=answers,
            )
    elif args.command == "open-repair":
        result = application.open_repair(args.request, args.workspace)
    elif args.command == "validate-repair":
        result = application.validate_repair(args.request, args.workspace)
    elif args.command == "request-repair-revision":
        result = application.request_repair_revision(args.request, args.approve_source, args.actor, args.workspace)
    elif args.command == "review-repair":
        result = application.review_repair(
            args.request, args.approve, args.decision, args.actor, args.feedback, args.workspace
        )
    elif args.command == "promote-repair":
        result = application.promote_repair(args.request, args.approve, args.workspace)
    elif args.command == "prepare-export":
        result = application.export_source(args.project, args.revision, args.verification_plan, args.workspace)
    elif args.command == "download-export":
        raw = application.read_export(args.export, args.workspace)
        args.output = save_download(
            raw,
            args.workspace,
            args.command
            + "-"
            + sha256(raw)[:16]
            + (
                ".zip"
                if args.command in ("download-export", "download-cache")
                else ".pdf" if args.command == "download-report" else ".diff"
            ),
            args.output,
        )
        result = {"export_id": args.export, "output": str(args.output), "bytes": len(raw), "sha256": sha256(raw)}
    elif args.command == "generate-report":
        result = application.generate_report(args.project, args.revision, args.workspace)
    elif args.command == "download-report":
        raw = application.read_report(args.report, args.workspace)
        args.output = save_download(
            raw,
            args.workspace,
            args.command
            + "-"
            + sha256(raw)[:16]
            + (
                ".zip"
                if args.command in ("download-export", "download-cache")
                else ".pdf" if args.command == "download-report" else ".diff"
            ),
            args.output,
        )
        result = {"report_id": args.report, "output": str(args.output), "bytes": len(raw), "sha256": sha256(raw)}
    elif args.command == "prepare-translation":
        result = application.prepare_translation(args.project, args.revision, args.path, args.workspace)
    elif args.command == "request-translation":
        from mission_control_next.project_analysis.inspection import strict_json

        answers = strict_json(args.answers.read_text()) if args.answers else None
        result = application.request_translation(
            args.project, args.approve_source, args.actor, args.revision, args.path, answers, args.workspace
        )
    elif args.command == "open-translation":
        result = application.open_translation(args.request, args.workspace)
    elif args.command == "revise-translation":
        result = application.revise_translation(args.request, args.approve_source, args.actor, args.workspace)
    elif args.command == "prepare-annotations":
        result = application.prepare_annotations(args.project, args.revision, args.path, args.workspace)
    elif args.command == "request-annotations":
        result = application.request_annotations(
            args.project, args.approve_source, args.actor, args.revision, args.path, args.workspace
        )
    elif args.command == "open-annotations":
        result = application.open_annotations(args.request, args.workspace)
    elif args.command == "check-build-cache":
        result = application.check_build_cache(args.project, args.revision, args.scope, args.workspace)
    elif args.command == "cache-build":
        result = application.store_build_cache(args.plan, args.workspace)
    elif args.command == "lookup-cache":
        result = application.lookup_build_cache(args.cache, args.key, args.workspace)
    elif args.command == "find-build-cache":
        result = application.find_build_cache(args.plan, args.workspace)
    elif args.command == "reuse-build-cache":
        result = application.reuse_build_cache(args.plan, args.cache, args.actor, args.workspace)
    elif args.command == "download-cache":
        raw = application.read_build_cache(args.cache, args.workspace)
        args.output = save_download(
            raw,
            args.workspace,
            args.command
            + "-"
            + sha256(raw)[:16]
            + (
                ".zip"
                if args.command in ("download-export", "download-cache")
                else ".pdf" if args.command == "download-report" else ".diff"
            ),
            args.output,
        )
        result = {
            "cache_id": args.cache,
            "output": str(args.output),
            "bytes": len(raw),
            "sha256": sha256(raw),
            "fresh_build": False,
            "fresh_behavior_check": False,
        }
    elif args.command == "dependency-context":
        result = application.dependency_context(args.project, args.revision, args.workspace)
    elif args.command == "dependency-documents":
        result = application.dependency_documents(args.project, args.revision, args.renew, args.workspace)
    elif args.command == "repair-diff":
        raw = application.repair_diff(args.request, args.workspace)
        args.output = save_download(
            raw,
            args.workspace,
            args.command
            + "-"
            + sha256(raw)[:16]
            + (
                ".zip"
                if args.command in ("download-export", "download-cache")
                else ".pdf" if args.command == "download-report" else ".diff"
            ),
            args.output,
        )
        result = {
            "request": args.request,
            "output": str(args.output),
            "bytes": len(raw),
            "sha256": sha256(raw),
            "source_applied": False,
        }
    elif args.command == "resume":
        result = application.resume_execution(args.plan, args.workspace, timeout_seconds=args.timeout)
    elif args.command == "evidence":
        result = application.execution_evidence(args.plan, args.workspace)
    elif args.command == "read-evidence":
        raw = application.read_execution_evidence(args.plan, args.path, args.workspace)
        args.output = save_download(raw, args.workspace, Path(args.path).name, args.output)
        result = {
            "plan": args.plan,
            "member": args.path,
            "output": str(args.output),
            "bytes": len(raw),
            "sha256": sha256(raw),
        }
    else:
        raw = application.read_file(args.project, args.path, args.revision, args.workspace)
        args.output = save_download(raw, args.workspace, Path(args.path).name, args.output)
        result = {
            "project": args.project,
            "path": args.path,
            "output": str(args.output),
            "bytes": len(raw),
            "sha256": sha256(raw),
            "scope": "Original file bytes; not a build or verified export.",
        }
    return result


def main(argv=None):
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "serve":
            from mission_control_next.api import serve

            serve(args.workspace, args.port)
            return 0
        result = _run(args)
    except (UploadError, IntegrityError) as error:
        from mission_control_next.public_data import safe_message

        parser.exit(
            2, json.dumps({"error": type(error).__name__, "message": safe_message(error, args.workspace)}) + "\n"
        )
    except (OSError, ValueError, sqlite3.Error) as error:
        from mission_control_next.public_data import safe_message

        parser.exit(
            1, json.dumps({"error": type(error).__name__, "message": safe_message(error, args.workspace)}) + "\n"
        )
    from mission_control_next.public_data import response

    print(json.dumps(response(result, args.workspace), indent=2, sort_keys=True))
    return 0

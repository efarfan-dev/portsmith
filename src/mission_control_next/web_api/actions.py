"""The actions a page may ask for, by name, and the one function that carries each out.

A request can only name an operation from the list in `operations`; it cannot reach any other
function. Before an operation runs, its arguments are checked against that function's own
signature and type hints (see api_requests.check_arguments).
"""

from pathlib import Path
from typing import Any, Callable

from mission_control_next import application as app
from mission_control_next.web_api import public_data
from mission_control_next.web_api.requests import check_arguments
from mission_control_next.storage import library
from mission_control_next.workflow.guided import portable_baseline


def operations() -> dict[str, Callable[..., Any]]:
    """Explicit callable surface; request data cannot select arbitrary methods."""
    from mission_control_next.ai.shared import login
    from mission_control_next.ai.shared import english_source

    return {
        "english-source": english_source.prepare,
        "save-project": library.save,
        "delete-project": library.delete_saved,
        "delete-draft": library.delete_draft,
        "delete-history": library.delete_history,
        "finish-draft": library.release,
        "draft-route": library.route,
        "provider-login": login.begin,
        "provider-login-status": login.poll,
        "provider-login-cancel": login.cancel,
        "provider-local-account": login.local_account,
        "provider-use-local": login.use_local,
        "baseline-file-import": portable_baseline.import_file,
        "baseline-file-compare": portable_baseline.compare_saved,
        "journey-original-recheck": app.prepare_original_recheck,
        "journey-select-model": app.select_journey_model,
        "journey-start": app.start_journey,
        "journey-decide": app.decide_journey,
        "journey-control": app.control_journey,
        "journey-comparison": app.compare_journey,
        "journey-decide-both": app.decide_journeys,
        "new-attempt": app.new_attempt,
        "rename-project": app.rename_project,
        "prepare-explanation": app.prepare_explanation,
        "request-explanation": app.request_explanation,
        "open-explanation": app.open_explanation,
        "prepare-execution-cancellation": app.prepare_execution_cancellation,
        "cancel-execution": app.cancel_execution,
        "claude-api-select": app.select_claude_api_key,
        "claude-code-account": app.claude_code_account,
        "claude-code-select": app.select_claude_code,
        "claude-check": app.claude_status,
        "claude-connect": app.connect_claude,
        "comparison-mode": app.comparison_mode,
        "prepare-comparison": app.prepare_comparison,
        "create-comparison": app.create_comparison,
        "open-comparison": app.open_comparison,
        "cancel-model-request": app.cancel_model_request,
        "cancel-model-operation": app.cancel_model_operation,
        "model-operation": app.model_operation,
        "plan": app.plan_baseline,
        "suggest-tests": app.suggest_tests,
        "prepare-test-advice": app.prepare_test_advice,
        "open-translation": app.open_translation,
        "execute-baseline": app.execute_baseline,
        "plan-analysis": app.plan_analysis,
        "execute-analysis": app.execute_analysis,
        "resume": app.resume_execution,
        "open-execution": app.open_baseline,
        "evidence": app.execution_evidence,
        "prepare-repair": app.prepare_repair,
        "request-repair": app.request_repair,
        "open-repair": app.open_repair,
        "validate-repair": app.validate_repair,
        "review-repair": app.review_repair,
        "request-repair-revision": app.request_repair_revision,
        "promote-repair": app.promote_repair,
        "plan-target-build": app.plan_target_build,
        "plan-verification": app.plan_verification,
        "execute-target": app.execute_target,
        "review-execution": app.review_execution,
        "renew-target-review": app.renew_target_review,
        "prepare-candidate-export": app.export_candidate,
        "prepare-export": app.export_source,
        "codex-connect": app.connect_codex,
        "github-repositories": app.eligible_repositories,
        "github-create-private": app.create_private_repository,
        "github-connect": app.connect_github,
        "github-repository": app.select_execution_repository,
        "preflight": app.execution_preflight,
        "worker-prepare": app.prepare_worker,
        "worker-publish": app.publish_worker,
        "configure-project": app.configure_project,
        "disconnect": app.disconnect_connection,
        "worker-check": app.check_worker,
        "generate-report": app.generate_report,
        "prepare-annotations": app.prepare_annotations,
        "request-annotations": app.request_annotations,
        "open-annotations": app.open_annotations,
        "check-build-cache": app.check_build_cache,
        "store-build-cache": app.store_build_cache,
        "lookup-build-cache": app.lookup_build_cache,
        "find-build-cache": app.find_build_cache,
        "reuse-build-cache": app.reuse_build_cache,
        "dependency-context": app.dependency_context,
        "dependency-documents": app.dependency_documents,
        "connection-check": app.connection_check,
        "codex-signin": app.prepare_codex_signin,
        "codex-signin-complete": app.finish_codex_signin,
        "github-discover": app.discover_github_account,
        "github-signin": app.github_signin_instructions,
    }


def call(workspace: Path, operation: str, arguments: Any) -> Any:
    """Dispatch a validated browser action with the workspace and scope selected for the request."""
    function = operations().get(operation)
    if function is None:
        raise ValueError("Unknown operation; use the documented application services.")
    if not isinstance(arguments, dict) or "workspace" in arguments:
        raise ValueError("Arguments must be an object; storage is selected at server startup.")
    arguments = dict(arguments)
    comparison = arguments.pop("comparison", None)
    branch = arguments.pop("branch", None)
    if comparison or branch:
        if not comparison or not branch:
            raise ValueError("Supply both comparison and branch identities.")
        from mission_control_next.workflow.workspace.comparison import perform

        return perform(workspace, comparison, branch, operation, arguments)
    from mission_control_next.ai.shared import model_operations

    if operation in model_operations.OPERATIONS:
        wait = arguments.pop("wait", True)
        source_actor = arguments.pop("source_actor", arguments.get("actor"))
        if type(wait) is not bool:
            raise ValueError("Choose synchronous or asynchronous request explicitly.")
        if not wait:
            check_arguments(operation, function, arguments)
            return model_operations.schedule(workspace, operation, arguments, source_actor)
    if operation in ("execute-baseline", "execute-analysis", "execute-target"):
        arguments.setdefault("wait", False)
    check_arguments(operation, function, arguments)
    return function(workspace=workspace, **arguments)


def public_result(workspace: Path, operation: str, value: Any, arguments: Any = None) -> Any:
    """What the page is shown of an operation's result. Sign-in results are reduced to public facts."""
    from mission_control_next.storage.settings import load

    if operation in (
        "connection-check",
        "codex-signin-complete",
        "codex-connect",
        "github-connect",
        "claude-connect",
        "claude-check",
        "claude-code-select",
        "claude-api-select",
    ):
        provider = (
            (arguments or {}).get("provider")
            or value.get("provider")
            or ("github" if operation == "github-connect" else "claude" if operation.startswith("claude-") else "codex")
        )
        selected = load(workspace).get(provider)
        return public_data.connection(provider, value, selected)
    if operation in ("codex-signin", "github-signin"):
        import shlex

        from mission_control_next.startup.processes import module_command

        argv = module_command("mission_control_next", "--workspace", str(workspace))
        argv += ["codex-device-signin", "--request", value["id"]] if operation == "codex-signin" else ["github-login"]
        return dict(
            id=value.get("id"),
            command=shlex.join(argv),
            message="Run in Terminal using the official sign-in flow, then check the connection here.",
        )
    return public_data.response(value, workspace)

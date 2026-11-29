"""Two independent namespaces of the same application workflow, never two engines.

The common original/frozen references are explicitly attributed as reused tool
work. Models, proposals, reviews, private revisions and target receipts stay apart.
"""

from typing import Any
from pathlib import Path
from copy import deepcopy
from uuid import uuid4

from mission_control_next.storage import project_store, settings, workflow_scope as scopes, memory
from mission_control_next.storage.identities import identity
from mission_control_next.workflow.records import journal
from mission_control_next.ai.claude import api as claude
from mission_control_next.ai.codex.client import MODEL, CLI_VERSION

READ_OPERATIONS = {
    "open-explanation",
    "open-execution",
    "evidence",
    "open-repair",
    "open-translation",
    "open-annotations",
    "check-build-cache",
    "find-build-cache",
    "dependency-context",
    "dependency-documents",
}
OPERATIONS = READ_OPERATIONS | {
    "prepare-execution-cancellation",
    "cancel-execution",
    "prepare-candidate-export",
    "prepare-explanation",
    "request-explanation",
    "plan",
    "prepare-test-advice",
    "suggest-tests",
    "plan-analysis",
    "prepare-repair",
    "request-repair",
    "validate-repair",
    "review-repair",
    "request-repair-revision",
    "promote-repair",
    "plan-target-build",
    "plan-verification",
    "review-execution",
    "execute-baseline",
    "execute-analysis",
    "execute-target",
    "resume",
    "renew-target-review",
    "prepare-export",
    "generate-report",
    "prepare-annotations",
    "request-annotations",
    "configure-project",
    "store-build-cache",
    "lookup-build-cache",
    "reuse-build-cache",
    "cancel-model-request",
    "cancel-model-operation",
    "model-operation",
}


def availability(workspace: Path, refresh: bool = False) -> Any:
    """Report whether both provider connections support starting a comparison."""
    config = settings.load(workspace)
    selected = config.get("claude")
    if refresh:
        status = claude.check(workspace)
    else:
        status = dict(
            provider="claude",
            ready=False,
            connected=False,
            state="configured_unverified" if selected and selected.get("active") else "disconnected",
            message=(
                "Check the selected Claude API connection."
                if selected and selected.get("active")
                else "Connect Claude to compare independent workflows."
            ),
            inference_verified=False,
        )
    enabled = bool(refresh and status["ready"] and config.get("comparison_enabled"))
    if refresh and not status["ready"] and config.get("comparison_enabled"):
        config["comparison_enabled"] = False
        settings.save(workspace, config)
    return dict(
        implemented=True,
        enabled=enabled,
        requested=bool(config.get("comparison_enabled")),
        claude=status,
        live_comparison_verified=False,
        notice="Same workflow and frozen conditions; separate source sharing, decisions and execution approvals. No work starts by changing views.",
    )


def set_mode(workspace: Path, enabled: Any) -> Any:
    """Save the owner's preference for showing provider comparisons."""
    if type(enabled) is not bool:
        raise ValueError("Choose comparison mode on or off explicitly.")
    if enabled:
        claude.binding(workspace)
    value = settings.load(workspace)
    value["comparison_enabled"] = enabled
    settings.save(workspace, value)
    return dict(enabled=enabled, started_work=False, preserved_branches=True)


def _all_records(workspace: Path, project: str) -> Any:
    from mission_control_next.storage.project_store import _read_connection

    with _read_connection(workspace) as connection:
        return [
            journal._record(r)
            for r in connection.execute(
                "SELECT b.* FROM baseline_records b JOIN source_revisions s ON s.id=b.revision_id WHERE s.project_id=? ORDER BY b.rowid",
                (project,),
            )
        ]


def sessions(workspace: Path, project: str) -> Any:
    """List the saved comparisons belonging to the selected project."""
    with scopes.suspend():
        project_store.open_project(workspace, project)
        return [
            r
            for r in _all_records(workspace, project)
            if r["kind"] == "comparison-session" and not r.get("workflow_branch")
        ]


def _descendants(records: Any, roots: Any) -> Any:
    found = set(roots)
    for _ in range(12):
        more = {r["id"] for r in records if r["parent_id"] in found}
        if more <= found:
            return sorted(found)
        found |= more
    raise ValueError("Evidence ancestry exceeds the bounded comparison scope.")


def prepare(workspace: Path, project: str, revision: Any = None, attempt: Any = None) -> Any:
    """Show the common comparison conditions and participating model accounts for approval."""
    if attempt is not None and (
        not isinstance(attempt, str) or len(attempt) != 32 or any(c not in "0123456789abcdef" for c in attempt)
    ):
        raise ValueError("A new comparison requires an exact 32-character attempt identity.")
    from mission_control_next import application as app
    from mission_control_next.workflow.repairs.revisions import comparison_revision

    with scopes.suspend():
        view = project_store.open_project(workspace, project, revision)
        original = comparison_revision(workspace, project, view["revision"]["id"])
        model = app.project_workspace(project, original, workspace)
        baseline = model.get("baseline")
        if not baseline or not baseline.get("result") or not baseline["result"]["document"]["frozen"]:
            return dict(
                ready=False,
                state="Shared original baseline required",
                original_revision=original,
                project_id=project,
                next_action="Use the ordinary workflow to review and record the original baseline once. Both providers will use those same approved frozen checks.",
                model_requested=False,
            )
        source = project_store.open_project(workspace, project, original)
        saved = baseline["plan"]["document"]
        if saved["source_tree_sha256"] != source["revision"]["tree_sha256"]:
            raise ValueError("The retained baseline does not bind the exact original source snapshot.")
        history = [
            r
            for r in _all_records(workspace, project)
            if not r.get("workflow_branch") and not r["kind"].startswith("comparison-")
        ]
        analysis = model.get("analysis")
        roots = [baseline["plan"]["id"]]
        if not analysis or not analysis.get("result") or not analysis.get("analysis", {}).get("completed"):
            return dict(
                ready=False,
                state="Shared target analysis required",
                project_id=project,
                original_revision=original,
                next_action="Review the unchanged original-source compiler analysis once. Both providers will use the same actual findings and approved tool scope.",
                model_requested=False,
            )
        roots.append(analysis["plan"]["id"])
        common = dict(
            project_id=project,
            original_revision=original,
            tree_sha256=source["revision"]["tree_sha256"],
            original=model["settings"]["original"],
            target=model["settings"]["target"],
            settings=deepcopy(model["settings"]),
            baseline_plan=baseline["plan"]["id"],
            baseline_result=baseline["result"]["id"],
            checks=deepcopy(saved["checks"]),
            worker=deepcopy(saved.get("connection", {})),
            analysis_plan=analysis["plan"]["id"] if len(roots) > 1 else None,
            repair_paths=sorted(
                r["path"]
                for r in source["inspection"]["files"]
                if "test" not in r["roles"]
                and set(r["roles"]) & {"source", "header", "included_implementation", "documentation"}
                and not set(r["roles"]) & {"build_file", "dependency_manifest", "prebuilt_artifact"}
            ),
            approval_policy="Separate exact source-sharing, patch and execution decisions; no inherited approval",
            tool_permissions="No model tools; the same reviewed GitHub compiler/worker services",
            comparison_policy="Existing frozen CLI/CTest rules, unchanged",
        )
        if not common["target"]:
            return dict(
                ready=False,
                state="Target environment required",
                project_id=project,
                original_revision=original,
                next_action="Choose the same target for both providers before preparing independent workflows.",
                model_requested=False,
            )
        snapshot = memory.retrieve(workspace, project, revision=original)
        context = dict(
            conditions=common,
            conditions_sha256=identity(common),
            memory=snapshot,
            shared_records=_descendants(history, roots),
            historical_records=[r["id"] for r in history],
            historical_revisions=sorted({r["revision_id"] for r in history}),
            providers=dict(
                codex=dict(provider="codex", model=MODEL, client=CLI_VERSION),
                claude=dict(
                    provider="claude",
                    model=(
                        settings.load(workspace).get("claude", {}).get("model")
                        if settings.load(workspace).get("claude")
                        else None
                    ),
                    client=claude.CLIENT,
                ),
            ),
            requirements=[],
            shared_evidence_notice="Original baseline and eligible unchanged-source compiler analysis are reused with their real receipt IDs. They are provider-independent tool evidence, not Claude model results.",
        )
        context["providers"]["codex"]["request_settings"] = dict(
            reasoning_effort="medium", tools="disabled", structured_output=True, max_response_bytes=65536
        )
        context["providers"]["claude"]["request_settings"] = dict(
            reasoning="Provider default; not equivalent to Codex medium reasoning",
            tools="disabled",
            structured_output=True,
            max_output_tokens=claude.MAX_OUTPUT,
        )
        if attempt is not None:
            context["attempt_id"] = attempt
        return dict(
            ready=True,
            project_id=project,
            original_revision=original,
            context=context,
            review_sha256=identity(context),
            model_requested=False,
        )


def create(
    workspace: Path, project: str, approved_hash: Any, actor: Any, revision: Any = None, attempt: Any = None
) -> Any:
    """Start a saved comparison with independently scoped provider branches."""
    if not isinstance(actor, str) or not actor.strip():
        raise ValueError("Identify who prepared the independent workflow branches.")
    prepared = prepare(workspace, project, revision, attempt)
    if not prepared["ready"]:
        return prepared
    if approved_hash != prepared["review_sha256"]:
        raise ValueError(
            "Review the exact original source, frozen conditions and shared evidence before preparing branches."
        )
    selected = claude.binding(workspace)
    if selected["model"] != prepared["context"]["providers"]["claude"]["model"]:
        raise ValueError("Claude model changed; review the comparison conditions again.")
    context = prepared["context"]
    context["connections"] = dict(claude=selected, codex=deepcopy(settings.load(workspace).get("codex")))
    # Reuse an identical prepared comparison; do not create another attempt on reload.
    signature = identity(context)
    with scopes.suspend():
        old = next((r for r in reversed(sessions(workspace, project)) if r["document"]["signature"] == signature), None)
        if old:
            return open_session(workspace, old["id"])
        identifier = uuid4().hex
        doc = dict(
            signature=signature,
            project_id=project,
            original_revision=prepared["original_revision"],
            context=context,
            actor=actor.strip(),
            source_review_sha256=approved_hash,
            execution_authorized=False,
            models_requested=False,
        )
        record = journal.append(
            workspace,
            prepared["original_revision"],
            "comparison-session",
            doc,
            key="comparison-session:" + signature,
            identifier=identifier,
        )[0]
        for provider in ("codex", "claude"):
            with scopes.use(scope(workspace, record["id"], provider)):
                settings_doc = deepcopy(context["conditions"]["settings"])
                journal.append(
                    workspace,
                    prepared["original_revision"],
                    "project-settings",
                    settings_doc,
                    key="comparison-settings",
                )
                journal.append(
                    workspace,
                    prepared["original_revision"],
                    "comparison-evidence",
                    dict(
                        provider=provider,
                        original_revision=prepared["original_revision"],
                        baseline_plan=context["conditions"]["baseline_plan"],
                        analysis_plan=context["conditions"]["analysis_plan"],
                        reuse="Same authenticated provider-independent tool receipts; no AI result or approval was relabeled",
                    ),
                    key="shared-evidence-association",
                )
                journal.append(
                    workspace,
                    prepared["original_revision"],
                    "comparison-selection",
                    dict(
                        project_id=project,
                        session_id=record["id"],
                        provider=provider,
                        revision_id=prepared["original_revision"],
                    ),
                    key="selection:initial",
                )
        return open_session(workspace, record["id"])


def scope(workspace: Path, session: Any, provider: Any) -> Any:
    """Recover the approved project context for one provider's comparison branch."""
    if provider not in ("codex", "claude"):
        raise ValueError("Choose the Codex or Claude branch.")
    with scopes.suspend():
        record = journal.get(workspace, session, "comparison-session")
    doc = record["document"]
    context = doc["context"]
    return dict(
        context,
        session_id=record["id"],
        provider=provider,
        project_id=doc["project_id"],
        original_revision=doc["original_revision"],
    )


def open_branch(workspace: Path, session: Any, provider: Any) -> Any:
    """Read one provider's working revision and progress inside its comparison branch."""
    from mission_control_next import application as app

    with scopes.use(scope(workspace, session, provider)) as current:
        model = app.project_workspace(current["project_id"], workspace=workspace)
        if provider == "claude":
            for field in ("status_label", "next_message", "action_label"):
                if isinstance(model["presentation"].get(field), str):
                    model["presentation"][field] = model["presentation"][field].replace("Codex", "Claude")
        model["comparison"] = dict(
            session_id=session,
            provider=provider,
            conditions_sha256=current["conditions_sha256"],
            conditions=current["conditions"],
            shared_evidence_notice=current["shared_evidence_notice"],
            provider_settings=current["providers"][provider],
            live_comparison_verified=False,
        )
        return model


def dependency_comparison(workspace: Path, project: str, original: Any, model: Any) -> Any:
    """Reuse bounded static inspection; header hints never imply installation."""
    from mission_control_next.file_handling.archives import pack
    from mission_control_next.file_handling.validation import validate_upload
    from mission_control_next.project_analysis.inspection import inspect_project

    original_view, files, _ = project_store._load(workspace, project, original)
    report = model["project"]["inspection"]
    proposal = (model.get("repair") or {}).get("proposal")
    if proposal and proposal["document"]["response"]["decision"] == "patch":
        for edit in proposal["document"]["response"]["edits"]:
            files[edit["path"]] = edit["content"].encode()
        candidate = validate_upload("comparison-candidate.zip", pack(files, original_view["manifest"]["directories"]))
        if candidate.tree_sha256 != proposal["document"]["candidate_tree_sha256"]:
            raise project_store.IntegrityError("Dependency inspection differs from the exact candidate source.")
        report = inspect_project(candidate)

    def headers(value: Any) -> Any:
        return {(row["form"], row["requested"]) for row in value.get("includes", [])}

    before = original_view["inspection"]
    added = sorted(headers(report) - headers(before))
    removed = sorted(headers(before) - headers(report))
    unchanged = before["dependencies"] == report["dependencies"]
    text = (
        "Declared dependency manifests unchanged."
        if unchanged
        else "Declared dependency inspection differs; review exact manifests."
    )
    text += (
        " Added header hints: " + ", ".join(name for form, name in added) + "."
        if added
        else " No added header hints found."
    )
    return dict(
        summary=text + " Static hints only; installation and toolchain availability require actual execution evidence.",
        source_tree_sha256=report["tree_sha256"],
        added_header_hints=[dict(form=form, requested=name) for form, name in added],
        removed_header_hints=[dict(form=form, requested=name) for form, name in removed],
        declared_before=before["dependencies"],
        declared_candidate=report["dependencies"],
        limitations=report["limitations"],
    )


def open_session(workspace: Path, session: Any) -> Any:
    """Read both branches and whether their results support a comparison."""
    with scopes.suspend():
        record = journal.get(workspace, session, "comparison-session")
    branches = {p: open_branch(workspace, session, p) for p in ("codex", "claude")}
    summaries = {}
    for provider, model in branches.items():
        repair = model.get("repair") or {}
        proposal = (repair.get("proposal") or {}).get("document", {})
        response = proposal.get("response", {})
        metadata = (repair.get("response") or {}).get("document", {}).get("metadata", {})
        rejected = bool(repair.get("review") and repair["review"]["document"]["decision"] == "reject")
        failed = bool(
            repair.get("failure")
            or (model.get("build") and model["build"].get("build", {}).get("succeeded") is False)
            or (model.get("verification") and model["verification"].get("verification", {}).get("verified") is False)
        )
        terminal = bool(model["verified"] or rejected or failed)
        dependencies = dependency_comparison(
            workspace, record["document"]["project_id"], record["document"]["original_revision"], model
        )
        summaries[provider] = dict(
            provider=provider,
            revision_id=model["project"]["revision"]["id"],
            tree_sha256=model["project"]["revision"]["tree_sha256"],
            verified=model["verified"],
            terminal=terminal,
            status=model["presentation"]["status_label"],
            pending_action=model["primary"]["kind"] if model["primary"] else None,
            changed_files=[e["path"] for e in response.get("edits", [])],
            patch_bytes=len(proposal.get("diff", "").encode()),
            dependencies=dependencies["summary"],
            dependency_details=dependencies,
            findings=(model.get("analysis") or {}).get("analysis", {}).get("findings", []),
            finding_resolution="Review candidate and actual target evidence; proposed edits alone do not resolve a finding.",
            usage=metadata.get("usage"),
            provider_elapsed_seconds=metadata.get("elapsed_seconds"),
            queue_seconds=None,
            coverage=(model.get("verification") or {})
            .get("verification", {})
            .get("scope", "Only the approved frozen inputs; no universal portability claim."),
        )
    both = all(b["verified"] for b in branches.values())
    complete = all(v["terminal"] for v in summaries.values())
    return dict(
        session=record,
        branches=branches,
        summary=summaries,
        both_verified=both,
        complete=complete,
        state=(
            "Both branches verified for the same frozen checks"
            if both
            else (
                "Both attempts terminal; inspect their separate outcomes"
                if complete
                else "Independent workflows; comparison incomplete"
            )
        ),
        no_automatic_winner=True,
    )


def perform(workspace: Path, session: Any, provider: Any, operation: Any, arguments: Any) -> Any:
    """Apply a permitted operation within the selected provider's comparison branch."""
    from mission_control_next.web_api import server as api

    if operation not in OPERATIONS:
        raise ValueError("This operation is outside the shared comparison workflow.")
    with scopes.use(scope(workspace, session, provider)) as current:
        args = dict(arguments)
        if args.get("project", current["project_id"]) != current["project_id"]:
            raise ValueError("A comparison cannot target another project.")
        if args.get("target", current["conditions"]["target"]) != current["conditions"]["target"]:
            raise ValueError("Both providers must keep the reviewed target environment.")
        if args.get("analysis_plan") and args["analysis_plan"] != current["conditions"]["analysis_plan"]:
            raise ValueError("Use the same retained source-bound analysis for both providers.")
        if args.get("baseline_plan") and args["baseline_plan"] != current["conditions"]["baseline_plan"]:
            raise ValueError("Use the same frozen original baseline for both providers.")
        if args.get("requirements", current["requirements"]) != current["requirements"]:
            raise ValueError(
                "Use the same reviewed task/instructions for both providers; prepare another comparison to change them."
            )
        for key in ("identifier", "plan_id", "build_plan", "analysis_plan", "baseline_plan"):
            if args.get(key):
                record = journal.get(workspace, args[key])
                if (
                    operation not in READ_OPERATIONS
                    and key in ("identifier", "plan_id")
                    and record["id"] in current["shared_records"]
                    and operation
                    in (
                        "review-execution",
                        "execute-baseline",
                        "execute-analysis",
                        "execute-target",
                        "resume",
                        "renew-target-review",
                    )
                ):
                    raise ValueError(
                        "This is preserved shared evidence; its review/job must not be repeated in another branch."
                    )
        if (
            args.get("editable_paths") is not None
            and sorted(args["editable_paths"]) != current["conditions"]["repair_paths"]
        ):
            raise ValueError("Both providers must use the same reviewed file-change scope.")
        if args.get("options") is not None:
            expected = (
                current["conditions"]["settings"]["target_options"]
                if operation == "plan-analysis"
                else current["conditions"]["settings"]["options"]
            )
            if args["options"] != expected:
                raise ValueError("Both providers must use the same reviewed compiler/dependency/test configuration.")
        if operation == "configure-project":
            expected = current["conditions"]["settings"]
            for key in ("original", "target", "options", "target_options", "target_memory_gib"):
                if args.get(key, expected.get(key)) != expected.get(key):
                    raise ValueError(
                        "Both providers must retain the same reviewed environments, tools and frozen inputs."
                    )
        return api.call(workspace, operation, args)


def material(context: Any) -> Any:
    """Extract the common request content used to establish equivalent starting conditions."""
    return {k: v for k, v in context.items() if k not in ("model", "client", "comparison_scope")}


def check_initial_context(workspace: Any, document: Any) -> Any:
    """Verify that the first model request matches the approved comparison conditions."""
    current = scopes.active()
    context = document.get("context", document)
    if (
        not current
        or context.get("revision_id") != current["original_revision"]
        or document.get("revision_for")
        or document.get("user_answers")
    ):
        return
    # Compare only initial, same-role information. No peer proposal is read or sent.
    with scopes.suspend():
        records = _all_records(workspace, current["project_id"])
    for record in records:
        branch = record.get("workflow_branch")
        other = record["document"]
        c = other.get("context", other)
        if (
            branch
            and branch["session_id"] == current["session_id"]
            and branch["provider"] != current["provider"]
            and record["kind"] in ("repair-request", "translation-request", "advice-request", "annotation-request")
            and c.get("revision_id") == current["original_revision"]
            and c.get("prompt_version") == context.get("prompt_version")
            and not other.get("revision_for")
            and not other.get("user_answers")
        ):
            if material(c) != material(context):
                raise ValueError(
                    "Initial provider contexts differ in source, instructions, evidence or file scope. Review a new matched comparison; no source was sent."
                )

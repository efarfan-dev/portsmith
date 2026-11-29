"""Read-only presentation and saved user configuration, shared by every transport."""

from copy import deepcopy
from pathlib import Path
from typing import Any, Optional, Protocol

import mission_control_next.workflow.records.journal as store
from mission_control_next.storage import project_store
import mission_control_next.github.wire as worker_wire
from mission_control_next.storage.identities import identity


class _ActionFactory(Protocol):
    def __call__(self, label: str, kind: str, arguments: dict[str, Any], **extra: Any) -> dict[str, Any]: ...


def configure(
    workspace: Path,
    project: str,
    *,
    revision: Optional[str] = None,
    original: str,
    target: str,
    options: object = None,
    target_options: object = None,
    target_memory_gib: Optional[float] = None,
) -> dict[str, Any]:
    """Save approved original and target settings for the selected project revision."""
    view = project_store.open_project(workspace, project, revision)
    if original not in worker_wire.PLATFORMS or target not in worker_wire.PLATFORMS:
        raise ValueError("Select supported OS and CPU environments; equal CPUs are permitted.")
    if options is not None and not isinstance(options, dict):
        raise ValueError("Build/dependency options must be a JSON object.")
    if target_options is not None and (
        not isinstance(target_options, dict) or set(target_options) - {"build", "dependencies", "sanitizers"}
    ):
        raise ValueError(
            "Target options may review build/dependencies/sanitizers; they cannot replace source or frozen tests."
        )
    history = store.records(workspace, view["revision"]["id"])
    frozen = [r for r in history if r["kind"] == "result" and r["document"].get("frozen")]
    if frozen:
        claim = store.get(workspace, frozen[-1]["parent_id"])
        baseline = store.get(workspace, claim["parent_id"])
        if worker_wire.PLATFORMS[original] != baseline["document"]["platform"]:
            raise ValueError(
                "The original platform is bound to a frozen baseline. Preserve it; another original requires a new submission/revision."
            )
        prior: dict[str, Any] = next((r["document"] for r in reversed(history) if r["kind"] == "project-settings"), {})
        if (options or {}) != prior.get("options", {}):
            raise ValueError(
                "Original build/test configuration is frozen. Review target overrides separately; do not replace the baseline."
            )
    promoted = next((r for r in history if r["kind"] == "source-promotion"), None)
    if promoted and promoted["document"].get("purpose") != "source_translation":
        baseline = store.get(workspace, promoted["document"]["baseline_plan_id"])
        analysis = store.get(workspace, promoted["document"]["analysis_plan_id"])
        if (
            worker_wire.PLATFORMS[original] != baseline["document"]["platform"]
            or worker_wire.PLATFORMS[target] != analysis["document"]["platform"]
        ):
            raise ValueError(
                "This accepted candidate is bound to its reviewed original/target pair. Analyze a new target from the original source rather than silently redirecting the repair."
            )
    if promoted and promoted["document"].get("purpose") == "source_translation":
        from mission_control_next.workflow.repairs.revisions import comparison_revision
        from mission_control_next.workflow.runs.execution import project_baselines

        reference = comparison_revision(workspace, project, view["revision"]["id"])
        reference_baseline: Optional[dict[str, Any]] = next(
            (
                r
                for r in reversed(project_baselines(workspace, reference))
                if r["result"] and r["result"]["document"]["frozen"]
            ),
            None,
        )
        if reference_baseline and worker_wire.PLATFORMS[original] != reference_baseline["plan"]["document"]["platform"]:
            raise ValueError("The translated source must retain its frozen original platform/reference.")
    if target_memory_gib is not None and (
        type(target_memory_gib) not in (int, float) or not 0 < target_memory_gib <= 1048576
    ):
        raise ValueError("Declare a positive target memory budget in GiB, or leave it unspecified.")
    value = dict(
        original=original,
        target=target,
        options=deepcopy(options or {}),
        target_options=deepcopy(target_options or {}),
        target_memory_gib=target_memory_gib,
        memory_notice="User-declared target constraint; no program-fit guarantee or measured program memory",
    )
    return store.append(
        workspace,
        view["revision"]["id"],
        "project-settings",
        value,
        key="project-settings:" + view["revision"]["id"] + ":" + identity(value),
    )[0]


def present(workspace: Path, view: dict[str, Any]) -> dict[str, Any]:
    """Assemble the older workspace view from the project's saved records."""
    view = deepcopy(view)
    revision = view["revision"]["id"]
    records = store.records(workspace, revision)
    settings = next((r["document"] for r in reversed(records) if r["kind"] == "project-settings"), None)
    baselines = view.get("baselines", [])
    analyses = view.get("analyses", [])
    targets = view.get("target_executions", [])
    repairs = view.get("repairs", [])
    frozen = next((b for b in reversed(baselines) if b["result"] and b["result"]["document"]["frozen"]), None)
    if settings is None:
        settings = dict(
            original=worker_wire.platform_id(frozen["plan"]["document"]["platform"]) if frozen else None,
            target=worker_wire.platform_id(analyses[-1]["plan"]["document"]["platform"]) if analyses else None,
            options={},
            target_options={},
            target_memory_gib=None,
        )
    settings.setdefault("target_options", {})
    if view.get("inherited_evidence"):
        from mission_control_next.workflow.runs.execution import reopen

        if view["inherited_evidence"]["baseline_plan_id"]:
            frozen = reopen(workspace, view["inherited_evidence"]["baseline_plan_id"])
        if view["inherited_evidence"]["analysis_plan_id"]:
            analyses = [reopen(workspace, view["inherited_evidence"]["analysis_plan_id"])]
        if frozen:
            settings.setdefault("original", worker_wire.platform_id(frozen["plan"]["document"]["platform"]))
        if frozen and not settings.get("original"):
            settings["original"] = worker_wire.platform_id(frozen["plan"]["document"]["platform"])
        if analyses and not settings.get("target"):
            settings["target"] = worker_wire.platform_id(analyses[-1]["plan"]["document"]["platform"])
        if not repairs:
            from mission_control_next.workflow.repairs.repair import reopen as open_repair

            repairs = [open_repair(workspace, view["source_promotion"]["promotion"]["document"]["request_id"])]
    if settings.get("target"):
        analyses = [
            a for a in analyses if a["plan"]["document"]["platform"] == worker_wire.PLATFORMS[settings["target"]]
        ]
        if settings.get("target_options") and frozen:
            desired = deepcopy(frozen["plan"]["document"]["configuration"])
            for key, value in settings["target_options"].items():
                if key == "build" and isinstance(value, dict):
                    desired[key].update(value)
                else:
                    desired[key] = value
            analyses = [a for a in analyses if a["plan"]["document"]["configuration"] == desired]
        targets = [a for a in targets if a["plan"]["document"]["platform"] == worker_wire.PLATFORMS[settings["target"]]]
        if analyses:
            targets = [a for a in targets if a["plan"]["document"]["analysis_plan_id"] == analyses[-1]["plan"]["id"]]
        elif not view.get("source_promotion"):
            targets = []
    analysis = analyses[-1] if analyses else None
    repair = repairs[-1] if repairs else None
    build = next((t for t in reversed(targets) if t["plan"]["kind"] == "build-plan"), None)
    cached = view.get("cached_build")
    if cached and (not analysis or cached["prepared_plan"]["document"]["analysis_plan_id"] != analysis["plan"]["id"]):
        cached = None
    if cached:
        build = cached["origin_build"]
    verify = next((t for t in reversed(targets) if t["plan"]["kind"] == "verification-plan"), None)
    stages = [
        dict(name=n, state="Not run") for n in ("Inspect", "Baseline", "Analyze", "Repair", "Review", "Build", "Verify")
    ]
    stages[0]["state"] = "Complete"
    stages[1]["state"] = "Frozen" if frozen else baselines[-1]["state"] if baselines else "Plan required"
    if analysis:
        stages[2]["state"] = analysis["state"]
    no_patch = bool(
        repair and repair.get("proposal") and repair["proposal"]["document"]["response"]["decision"] == "no_change"
    )
    portable = bool(
        analysis and analysis.get("analysis", {}).get("compilation", {}).get("succeeded") and (not repair or no_patch)
    )
    if portable:
        stages[3]["state"] = stages[4]["state"] = "Not needed"
    if repair:
        stages[3]["state"] = "Proposal saved" if repair["proposal"] else repair["state"]
        stages[4]["state"] = repair["state"]
    if view.get("source_promotion"):
        stages[3]["state"] = "Proposal saved"
        stages[4]["state"] = "Accepted; new revision"
    if build:
        stages[5]["state"] = build["state"]
    if cached:
        stages[5]["state"] = "Cached successful target build; not fresh"
    if verify:
        stages[6]["state"] = verify["state"]
    reference_revision = (
        view.get("inherited_evidence", {}).get("original_revision", revision)
        if view.get("translation_promotion")
        else revision
    )
    primary: Optional[dict[str, Any]] = None

    def action(label: str, kind: str, arguments: dict[str, Any], **extra: Any) -> dict[str, Any]:
        return dict(label=label, kind=kind, arguments=arguments, **extra)

    pending = next((b for b in reversed(baselines + analyses + targets) if b["claim"] and not b["result"]), None)
    primary = _next_action(
        pending,
        action,
        settings,
        frozen,
        baselines,
        view,
        reference_revision,
        analysis,
        repair,
        no_patch,
        portable,
        revision,
        build,
        verify,
        cached,
        primary,
    )
    # Keep state tied to the selected environment and configuration.
    # Ignore completed results from other targets.
    selected_next = view["workflow"]["next_action"]
    if primary and primary["kind"] in ("configure", "plan", "plan-analysis"):
        selected_next = (
            primary["label"]
            + " for the selected saved source and environment configuration. Existing evidence is preserved."
        )
        view["workflow"].update(state=primary["label"], next_action=selected_next)
    from mission_control_next.ai.shared.reading_view import reopen as open_annotations

    reading = []
    for record in records:
        if record["kind"] == "annotation-request":
            try:
                reading.append(open_annotations(workspace, record["id"]))
            except ValueError as error:
                reading.append(
                    dict(
                        state="Reading view unavailable; workflow unaffected",
                        error=str(error),
                        result=None,
                        failure=None,
                    )
                )
    from mission_control_next.ai.shared.translation import reopen as open_translation

    translations = [open_translation(workspace, r["id"]) for r in records if r["kind"] == "translation-request"]
    model = dict(
        translations=translations,
        project=view,
        settings=settings,
        stages=stages,
        primary=primary,
        analysis=analysis,
        baseline=frozen,
        build=build,
        cached_build=cached,
        verification=verify,
        repair=repair,
        running_plan=pending["plan"]["id"] if pending else None,
        exports=[r for r in records if r["kind"] in ("source-export", "pdf-report")],
        remote_task=(
            dict(
                state=pending["state"],
                run_status=pending.get("run", {}).get("status"),
                run_id=pending.get("run", {}).get("id"),
                recovery_required=bool(pending.get("last_error")),
            )
            if pending
            else None
        ),
        annotations=[r for r in records if r["kind"].startswith("annotation-")],
        annotation_views=reading,
        next_action=selected_next,
        verified=bool(verify and verify.get("verification", {}).get("verified")),
    )
    if not frozen and settings.get("original"):
        from mission_control_next.baseline_creation.planner import proposal

        try:
            model["test_plan"], _ = proposal(
                workspace,
                view["project"]["id"],
                revision=reference_revision,
                platform=settings["original"],
                options=settings["options"],
            )
        except ValueError as error:
            model["planning_error"] = str(error)
    from mission_control_next.workflow.workspace.presentation import describe

    model["presentation"] = describe(model)
    return model


def _next_action(
    pending: Optional[dict[str, Any]],
    action: _ActionFactory,
    settings: dict[str, Any],
    frozen: Optional[dict[str, Any]],
    baselines: list[dict[str, Any]],
    view: dict[str, Any],
    reference_revision: str,
    analysis: Optional[dict[str, Any]],
    repair: Optional[dict[str, Any]],
    no_patch: bool,
    portable: bool,
    revision: str,
    build: Optional[dict[str, Any]],
    verify: Optional[dict[str, Any]],
    cached: Optional[dict[str, Any]],
    primary: Optional[dict[str, Any]],
) -> Optional[dict[str, Any]]:
    """The one step the older source screen offers next, chosen from what the project has saved so far."""
    if pending:
        primary = action("Resume saved execution", "resume", dict(plan_id=pending["plan"]["id"], timeout_seconds=0))
    elif not settings.get("original") or not settings.get("target"):
        primary = action("Choose environments", "configure", {})
    elif not frozen:
        latest = baselines[-1] if baselines else None
        if latest and not latest["result"] and not latest.get("review_expired"):
            primary = action("Review original baseline execution", "execution-review", {}, plan=latest["plan"])
        else:
            primary = action(
                "Prepare build and test plan",
                "plan",
                dict(
                    project=view["project"]["id"],
                    revision=reference_revision,
                    platform=settings["original"],
                    options=settings["options"],
                    renew=bool(latest and latest.get("review_expired")),
                ),
            )
    elif not analysis:
        primary = action(
            "Prepare unchanged-target analysis",
            "plan-analysis",
            dict(
                project=view["project"]["id"],
                revision=reference_revision,
                target=settings["target"],
                baseline_plan=frozen["plan"]["id"],
                options=settings["target_options"],
            ),
        )
    elif not analysis["result"]:
        if analysis.get("review_expired"):
            primary = action(
                "Refresh target-analysis review",
                "plan-analysis",
                dict(
                    project=view["project"]["id"],
                    revision=analysis["plan"]["revision_id"],
                    target=settings["target"],
                    baseline_plan=frozen["plan"]["id"],
                    options=settings["target_options"],
                    renew=True,
                ),
            )
        else:
            primary = action("Review target-analysis execution", "execution-review", {}, plan=analysis["plan"])
    elif not analysis.get("analysis", {}).get("completed"):
        primary = action("Inspect execution recovery details", "findings", {})
    elif (
        repair and repair["proposal"] and repair["proposal"]["document"]["response"]["decision"] == "needs_information"
    ):
        primary = action("Answer repair questions", "clarification", {}, repair=repair)
    elif (
        repair
        and repair["proposal"]
        and repair["proposal"]["document"]["response"]["decision"] == "patch"
        and not repair["review"]
    ):
        primary = action("Review exact proposed patch", "patch-review", {}, repair=repair)
    elif (
        repair
        and repair["review"]
        and repair["review"]["document"]["decision"] == "accept"
        and not view.get("source_promotion")
    ):
        primary = action(
            "Create accepted source revision",
            "promote-repair",
            dict(identifier=repair["request"]["id"], approved_hash=repair["proposal"]["document"]["review_sha256"]),
        )
    elif repair and repair["review"] and repair["review"]["document"]["decision"] == "request_changes":
        primary = action(
            "Request revision from saved feedback",
            "request-repair-revision",
            dict(
                identifier=repair["request"]["id"],
                approved_source_hash=repair["request"]["document"]["source_sharing_sha256"],
            ),
            consent=True,
        )
    elif repair and repair["review"] and repair["review"]["document"]["decision"] == "reject":
        primary = None
    elif repair and repair.get("failure") and not repair["proposal"]:
        primary = action("Inspect repair request failure", "findings", {}, section="repair")
    elif repair and not repair["proposal"]:
        primary = action("Check saved repair request", "repair-status", {})
    elif no_patch and not portable:
        primary = action("Read the saved assessment", "findings", {}, section="repair")
    elif not portable and not view.get("source_promotion") and not repair:
        primary = action(
            "Prepare Repair Engineer request",
            "prepare-repair",
            dict(project=view["project"]["id"], revision=revision, analysis_plan=analysis["plan"]["id"]),
        )
    elif not build:
        primary = action(
            "Prepare target build",
            "plan-target-build",
            dict(project=view["project"]["id"], revision=revision, analysis_plan=analysis["plan"]["id"]),
        )
    elif not build["result"]:
        primary = action("Review target build execution", "execution-review", {}, plan=build["plan"])
    elif not build.get("build", {}).get("succeeded"):
        primary = action("Inspect failed build", "findings", {})
    elif not verify:
        primary = action(
            "Prepare frozen-test verification",
            "plan-verification",
            dict(build_plan=cached["association"]["id"] if cached else build["plan"]["id"]),
        )
    elif not verify["result"]:
        primary = action("Review frozen-test execution", "execution-review", {}, plan=verify["plan"])
    elif verify.get("verification", {}).get("verified"):
        primary = action(
            "Download verified source ZIP",
            "prepare-export",
            dict(project=view["project"]["id"], revision=revision, verification_plan=verify["plan"]["id"]),
        )
    else:
        primary = action("Inspect verification differences", "findings", {})
    return primary

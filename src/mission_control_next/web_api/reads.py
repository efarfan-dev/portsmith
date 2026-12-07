"""what a page can ask for: one small function per address.

each is listed with `@page("/api/...")`. `asked` is a model from requests.py; FastAPI fills it
from the address and refuses anything that doesn't fit, so a function here only sees good values.
returns plain data (sent as JSON) or a finished answer (a download, source text).

nothing here changes saved data. that's actions.py.
"""

import hashlib
import json
from pathlib import Path
from typing import Any, Callable

from fastapi import Request, Response

from mission_control_next import application as app
from mission_control_next.web_api import public_data
from mission_control_next.web_api.answers import UNKNOWN_PAGE, answer
from mission_control_next.web_api.requests import (
    Asked,
    BaselineKit,
    ById,
    ByProject,
    ByProjectRevision,
    ByProvider,
    ComparisonStatus,
    CompiledObject,
    Connections,
    Events,
    Evidence,
    Explanations,
    Export,
    MachineDifferences,
    Memory,
    MemorySource,
    ModelRequestContext,
    OpenProject,
    ProviderUsage,
    RunDownload,
    SourceFile,
    SystemInfo,
)
from mission_control_next.frontend import read_asset
import mission_control_next.github.wire as worker_wire
import mission_control_next.project_analysis.hardware as system_info
from mission_control_next.storage import library
from mission_control_next.storage.settings import load as load_settings
from mission_control_next.workflow.guided import portable_baseline
import mission_control_next.ai.shared.events as task_events

Json = Any  # plain data (dicts, lists, text, numbers), sent as JSON
PageFunction = Callable[..., Any]
PAGES: list[tuple[str, PageFunction]] = []  # (address, function), in the order below


def page(address: str) -> Callable[[PageFunction], PageFunction]:
    """list the function below as the answer to GET `address`."""

    def listed(function: PageFunction) -> PageFunction:
        PAGES.append((address, function))
        return function

    return listed


# ----- the app as a whole -----


@page("/api/state")
def state(workspace: Path, asked: Asked, request: Request) -> Json:
    """session token, upload rules and platform choices a page needs to start."""
    return {
        "status": app.status(workspace),
        "session_token": request.app.state.session_token,
        "upload_policy": app.upload_policy(),
        "execution_platforms": worker_wire.PLATFORMS,
        # targets we can analyze and compile for, but have no machine to run tests on.
        "analysis_only_platforms": sorted(set(worker_wire.PLATFORMS) - set(worker_wire.RUNNERS)),
        "platform_notice": "Guided workflows use source-bound baseline, change and optional-test decisions; legacy exact reviews remain preserved.",
        "frontend_available": True,
        "transport": "Portsmith browser and shared API",
    }


@page("/api/events")
def events(workspace: Path, asked: Events) -> Json:
    """running jobs, so the page can show progress for a project."""
    return task_events.active(workspace, asked.project)


@page("/api/settings")
def settings(workspace: Path, asked: Asked) -> Json:
    """saved connection choices, in the shape the browser may show."""
    return {"selections": public_data.settings(load_settings(workspace))}


@page("/api/weather")
def weather_now(workspace: Path, asked: Asked) -> Json:
    """the chat's weather panel. weather.py says exactly what it contacts."""
    from mission_control_next.web_api import weather

    return weather.now(workspace)


@page("/api/system-info")
def system_information(asked: SystemInfo) -> Json:
    """how much memory this computer has, for the system display."""
    return system_info.local_memory(asked.detect == "true")


@page("/api/machine-differences")
def machine_differences(asked: MachineDifferences) -> Json:
    """how the target machine differs from the original, as this computer's Clang says. nothing built."""
    from mission_control_next.llvm_clang import machine_facts

    return machine_facts.differences(asked.original, asked.target)


@page("/api/reviews")
def reviews(workspace: Path, asked: Asked) -> Json:
    """saved decisions still waiting for a person."""
    return app.pending_reviews(workspace)


# ----- sign-ins and models -----


@page("/api/connections")
def connections(workspace: Path, asked: Connections) -> Json:
    """public state of one provider or all of them."""
    selected = load_settings(workspace)
    if asked.provider:
        found = app.connection_check(asked.provider, workspace)
        return public_data.connection(asked.provider, found, selected.get(asked.provider))
    return {
        name: public_data.connection(name, found, selected.get(name))
        for name, found in app.connection_status(workspace).items()
    }


@page("/api/comparison-status")
def comparison_status(workspace: Path, asked: ComparisonStatus) -> Json:
    """is Claude there for a side-by-side check?"""
    value = app.comparison_availability(asked.refresh == "true", workspace)
    value["claude"] = public_data.connection("claude", value["claude"], load_settings(workspace).get("claude"))
    return value


@page("/api/model-options")
def model_options(workspace: Path, asked: ByProvider) -> Json:
    """models in the provider's saved catalog."""
    from mission_control_next.ai.shared import catalog

    return {"models": catalog.read(workspace, asked.provider)}


@page("/api/provider-usage")
def provider_usage(workspace: Path, asked: ProviderUsage) -> Json:
    """saved usage for a provider, and maybe one check."""
    from mission_control_next.workflow.records import run_usage

    return run_usage.read_provider(workspace, asked.provider, asked.journey)


# ----- the project list -----


@page("/api/library")
def project_library(workspace: Path, asked: Asked) -> Json:
    """drafts, saved projects and run history for the Projects page."""
    return library.inventory(workspace)


@page("/api/projects")
def projects(workspace: Path, asked: Asked) -> Json:
    """saved projects, for callers that show drafts apart."""
    drafts = {draft["id"] for draft in library.inventory(workspace)["drafts"]}
    return [project for project in app.project_summaries(workspace) if project["id"] not in drafts]


@page("/api/run-history")
def run_history(workspace: Path, asked: ById) -> Json:
    """the saved result behind one history entry."""
    return library.result(workspace, asked.id)


@page("/api/project-retention")
def project_retention(workspace: Path, asked: ById) -> Json:
    """does the workspace hold a draft or a saved project right now?"""
    return {"state": library.footprint(workspace, asked.id)}


@page("/api/project-history")
def project_history(workspace: Path, asked: ByProject) -> Json:
    """revisions and saved work of one project."""
    return app.project_history(asked.project, workspace)


# ----- one project and its source -----


@page("/api/project")
def project(workspace: Path, asked: OpenProject) -> Json:
    """a revision with the saved evidence that goes with it."""
    return app.open_project(asked.id, asked.revision, workspace)


@page("/api/workspace")
def project_workspace(workspace: Path, asked: ByProjectRevision) -> Json:
    """the older project page: source, evidence, actions, downloads."""
    return app.project_workspace(asked.project, asked.revision, workspace)


@page("/api/source")
def source_file(workspace: Path, asked: SourceFile) -> Response:
    """one saved source file, or its approved English reading."""
    if asked.translation:
        from mission_control_next.ai.shared import english_source

        if asked.revision is None:
            raise ValueError("Supply one revision.")
        text = english_source.read(workspace, asked.translation, asked.id, asked.revision, asked.path)
    else:
        text = app.read_file(asked.id, asked.path, asked.revision, workspace)
    return answer(200, text, "text/plain; charset=utf-8")


@page("/api/export")
def export(workspace: Path, asked: Export) -> Response:
    """the saved source zip, in the approved language asked for."""
    raw = app.read_export(asked.id, workspace)
    if asked.translation:
        from mission_control_next.ai.shared import english_source
        from mission_control_next.workflow.records import journal

        record = journal.get(workspace, asked.id, "source-export")
        if asked.english_revision is None:
            raise ValueError("Supply one english_revision.")
        if record["revision_id"] == asked.english_revision:
            raw = english_source.archive(workspace, raw, asked.translation, record["revision_id"])
            return answer(200, raw, "application/zip", "portsmith-english.zip")
    return answer(200, raw, "application/zip", "portsmith-source.zip")


@page("/api/report")
def report(workspace: Path, asked: ById) -> Response:
    """the saved report as a PDF."""
    return answer(200, app.read_report(asked.id, workspace), "application/pdf", "portsmith-assessment.pdf")


@page("/api/cache")
def cached_build(workspace: Path, asked: ById) -> Response:
    """the saved target build zip picked in the workspace."""
    return answer(200, app.read_build_cache(asked.id, workspace), "application/zip", "portsmith-cached-build.zip")


@page("/api/repair-diff")
def repair_diff(workspace: Path, asked: ById) -> Response:
    """the saved patch as text, for the review page."""
    return answer(200, app.repair_diff(asked.id, workspace), "text/plain; charset=utf-8", "proposed.diff")


@page("/api/evidence")
def evidence(workspace: Path, asked: Evidence) -> Response:
    """one named file from a run's saved evidence."""
    raw = app.read_execution_evidence(asked.plan, asked.member, workspace)
    return answer(200, raw, "application/octet-stream", "execution-evidence.bin")


# ----- project memory and what a model saw -----


@page("/api/memory")
def memory(workspace: Path, asked: Memory) -> Json:
    """a small slice of project history that fits the query."""
    return app.retrieve_memory(asked.project, asked.revision, asked.query, asked.max_items, asked.max_bytes, workspace)


@page("/api/memory-source")
def memory_source(workspace: Path, asked: MemorySource) -> Json:
    """the saved evidence behind a memory citation."""
    return app.memory_source(asked.project, asked.revision, asked.record, workspace)


@page("/api/codex-context")
def model_request_context(workspace: Path, asked: ModelRequestContext) -> Json:
    """the saved context sent with a model request."""
    return app.codex_request_context(asked.project, asked.request, asked.revision, workspace)


@page("/api/explanations")
def explanations(workspace: Path, asked: Explanations) -> Json:
    """earlier answers for a revision or guided check."""
    view = app.open_project(asked.project, asked.revision, workspace)
    if asked.journey:
        from mission_control_next.workflow.guided import journey_explanation

        return journey_explanation.saved_questions(
            workspace, view["project"]["id"], view["revision"]["id"], asked.journey
        )
    from mission_control_next.workflow.records import journal

    return [
        app.open_explanation(record["id"], workspace)
        for record in journal.records(workspace, view["revision"]["id"])
        if record["kind"] == "explanation-request" and not record["document"]["context"].get("journey_id")
    ]


@page("/api/model-operations")
def model_operations(workspace: Path, asked: ByProjectRevision) -> Json:
    """the project's model jobs, for the progress display."""
    from mission_control_next.ai.shared.model_operations import inventory

    return inventory(workspace, asked.project, asked.revision)


# ----- a run (the Workbench) -----


@page("/api/journeys")
def runs(workspace: Path, asked: ByProject) -> Json:
    """every saved guided check of a project."""
    from mission_control_next.workflow.guided import journey

    return [journey.status(workspace, root["id"]) for root in journey.roots(workspace, asked.project)]


@page("/api/journey")
def run(workspace: Path, asked: ById, request: Request) -> Response:
    """the whole state of one run. the page asks every few seconds.

    it's about half a megabyte, so each answer carries a mark of its exact bytes. the page sends
    back the mark it has; nothing changed -> "unchanged", no body.
    """
    from mission_control_next.workflow.guided import journey

    value = journey.status(workspace, asked.id)
    raw = json.dumps(public_data.external(public_data.response(value, workspace)), sort_keys=True).encode()
    mark = '"' + hashlib.sha256(raw).hexdigest()[:32] + '"'
    if request.headers.get("if-none-match") == mark:
        return Response(status_code=304, headers={"ETag": mark})
    reply = answer(200, raw)
    reply.headers["ETag"] = mark
    return reply


@page("/api/journey-translation")
def run_translation(workspace: Path, asked: ById) -> Json:
    """the approved source translation of a check."""
    from mission_control_next.workflow.records import journal
    from mission_control_next.workflow.repairs import revisions

    return revisions.journey_translation(workspace, journal.get(workspace, asked.id, "journey"))


@page("/api/baseline-file")
def baseline_file(workspace: Path, asked: ById) -> Response:
    """the portable observations saved for an original run."""
    from mission_control_next.workflow.guided import journey

    filename, raw = portable_baseline.download(workspace, journey.status(workspace, asked.id))
    return answer(200, raw, "application/json", filename)


@page("/api/baseline-kit")
def baseline_kit(workspace: Path, asked: BaselineKit) -> Response:
    """the capture kit, or the exact source zip, to record an original baseline."""
    from mission_control_next.workflow.guided import journey

    value = journey.status(workspace, asked.id)
    if asked.format not in (None, "source"):
        raise ValueError("Choose the source ZIP or the default capture kit.")
    filename, raw = portable_baseline.kit(workspace, value, source_archive=asked.format == "source")
    return answer(200, raw, "application/zip" if asked.format else "application/octet-stream", filename)


@page("/api/journey-artifact")
def run_download(workspace: Path, asked: RunDownload) -> Response:
    """a saved run download, with the report or source language asked for."""
    from mission_control_next.reports import journey_report

    document, raw = journey_report.read(workspace, asked.id, current_assessment=asked.assessment == "current")
    if asked.translation and document["kind"] == "zip":
        from mission_control_next.ai.shared import english_source

        raw = english_source.archive(workspace, raw, asked.translation, document["revision_id"])
        return answer(200, raw, document["media_type"], "portsmith-english.zip")
    extension = {"zip": "zip", "pdf": "pdf", "logs": "txt"}[document["kind"]]
    return answer(200, raw, document["media_type"], "portsmith." + extension)


@page("/api/journey-object")
def compiled_object(workspace: Path, asked: CompiledObject) -> Response:
    """one object file kept by the target-aware analysis."""
    from mission_control_next.workflow.records import journal

    record = journal.get(workspace, asked.id, "journey-analysis")
    objects = record["document"]["analysis"].get("objects", [])
    if not 0 <= asked.unit < len(objects):
        raise ValueError("Select a retained cross-compiled object.")
    raw = journal.blob(workspace, objects[asked.unit]["sha256"])
    return answer(200, raw, "application/octet-stream", "riscv64-" + str(asked.unit) + ".o")


@page("/api/journey-evidence")
def run_evidence(workspace: Path, asked: ById) -> Response:
    """the checked zip behind a saved run receipt."""
    from mission_control_next.workflow.guided import journey_execution

    document, raw = journey_execution.evidence(workspace, asked.id)
    return answer(200, raw, "application/zip", "execution-" + str(document["run"]["id"]) + ".zip")


# ----- side-by-side comparisons -----


@page("/api/comparisons")
def comparisons(workspace: Path, asked: ByProject) -> Json:
    """saved paired checks of a project."""
    from mission_control_next.workflow.workspace.comparison import sessions

    return sessions(workspace, asked.project)


@page("/api/comparison")
def comparison(workspace: Path, asked: ById) -> Json:
    """both sides of a saved comparison."""
    return app.open_comparison(asked.id, workspace)


# ----- the app's own pages, scripts, styles and images -----


def page_file(asked: Asked, request: Request) -> Json:
    """any other address: a file from frontend/, or "not found". listed last."""
    # the path as asked. `request.url` is rebuilt from parts, and an odd address or Host
    # can shift where its path starts and ends.
    found = read_asset(request.scope["path"])
    return answer(404, UNKNOWN_PAGE) if found is None else answer(200, *found)

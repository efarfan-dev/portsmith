"""What a page can ask Portsmith for: one small function per address.

Each function is listed by `@page("/api/...")`. Its `asked` argument is a model from
api_requests; FastAPI fills it from the address and refuses a request that does not fit, so a
function here only ever sees values that are present and of the right kind. A function returns
either plain data, which is sent as JSON, or a finished answer (a download, source text).

Nothing here changes saved data. Actions that do are in api_actions.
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

Json = Any  # plain data (dicts, lists, text, numbers) that is sent to the page as JSON
PageFunction = Callable[..., Any]
PAGES: list[tuple[str, PageFunction]] = []  # (address, function), in the order they are listed below


def page(address: str) -> Callable[[PageFunction], PageFunction]:
    """List the function below as the answer to GET `address`."""

    def listed(function: PageFunction) -> PageFunction:
        PAGES.append((address, function))
        return function

    return listed


# ----- the app as a whole -----


@page("/api/state")
def state(workspace: Path, asked: Asked, request: Request) -> Json:
    """Give a page the session token, intake rules, and platform choices needed to start."""
    return {
        "status": app.status(workspace),
        "session_token": request.app.state.session_token,
        "upload_policy": app.upload_policy(),
        "execution_platforms": worker_wire.PLATFORMS,
        # Targets Portsmith can analyse and compile for, but has no machine to run the tests on.
        "analysis_only_platforms": sorted(set(worker_wire.PLATFORMS) - set(worker_wire.RUNNERS)),
        "platform_notice": "Guided workflows use source-bound baseline, change and optional-test decisions; legacy exact reviews remain preserved.",
        "frontend_available": True,
        "transport": "Portsmith browser and shared API",
    }


@page("/api/events")
def events(workspace: Path, asked: Events) -> Json:
    """List active operations so the page can show progress for the chosen project."""
    return task_events.active(workspace, asked.project)


@page("/api/settings")
def settings(workspace: Path, asked: Asked) -> Json:
    """Return saved connection choices in the form the browser may display."""
    return {"selections": public_data.settings(load_settings(workspace))}


@page("/api/weather")
def weather_now(workspace: Path, asked: Asked) -> Json:
    """For the chat's weather panel. See weather.py for exactly what this contacts."""
    from mission_control_next.web_api import weather

    return weather.now(workspace)


@page("/api/system-info")
def system_information(asked: SystemInfo) -> Json:
    """Tell the page how much memory this computer has for the system display."""
    return system_info.local_memory(asked.detect == "true")


@page("/api/machine-differences")
def machine_differences(asked: MachineDifferences) -> Json:
    """How the target machine differs from the original, as this computer's Clang states it. Nothing is built."""
    from mission_control_next.llvm_clang import machine_facts

    return machine_facts.differences(asked.original, asked.target)


@page("/api/reviews")
def reviews(workspace: Path, asked: Asked) -> Json:
    """List saved decisions that still need a person to review them."""
    return app.pending_reviews(workspace)


# ----- sign-ins and models -----


@page("/api/connections")
def connections(workspace: Path, asked: Connections) -> Json:
    """Give the connections panel the public state of one provider or all providers."""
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
    """Tell the comparison controls whether Claude is available for a parallel check."""
    value = app.comparison_availability(asked.refresh == "true", workspace)
    value["claude"] = public_data.connection("claude", value["claude"], load_settings(workspace).get("claude"))
    return value


@page("/api/model-options")
def model_options(workspace: Path, asked: ByProvider) -> Json:
    """Give the provider picker the models currently available in its saved catalog."""
    from mission_control_next.ai.shared import catalog

    return {"models": catalog.read(workspace, asked.provider)}


@page("/api/provider-usage")
def provider_usage(workspace: Path, asked: ProviderUsage) -> Json:
    """Return retained usage for the provider and optional check selected in the page."""
    from mission_control_next.workflow.records import run_usage

    return run_usage.read_provider(workspace, asked.provider, asked.journey)


# ----- the project list -----


@page("/api/library")
def project_library(workspace: Path, asked: Asked) -> Json:
    """Give the Projects page its drafts, saved projects, and run history."""
    return library.inventory(workspace)


@page("/api/projects")
def projects(workspace: Path, asked: Asked) -> Json:
    """List saved projects for callers that show drafts separately."""
    drafts = {draft["id"] for draft in library.inventory(workspace)["drafts"]}
    return [project for project in app.project_summaries(workspace) if project["id"] not in drafts]


@page("/api/run-history")
def run_history(workspace: Path, asked: ById) -> Json:
    """Open the retained result behind one entry in the Projects history."""
    return library.result(workspace, asked.id)


@page("/api/project-retention")
def project_retention(workspace: Path, asked: ById) -> Json:
    """Tell the page whether the workspace currently holds a draft or a saved project."""
    return {"state": library.footprint(workspace, asked.id)}


@page("/api/project-history")
def project_history(workspace: Path, asked: ByProject) -> Json:
    """List the source revisions and retained work associated with one project."""
    return app.project_history(asked.project, workspace)


# ----- one project and its source -----


@page("/api/project")
def project(workspace: Path, asked: OpenProject) -> Json:
    """Open the requested source revision with the saved evidence that belongs to it."""
    return app.open_project(asked.id, asked.revision, workspace)


@page("/api/workspace")
def project_workspace(workspace: Path, asked: ByProjectRevision) -> Json:
    """Give the older project page its source, evidence, actions, and available downloads."""
    return app.project_workspace(asked.project, asked.revision, workspace)


@page("/api/source")
def source_file(workspace: Path, asked: SourceFile) -> Response:
    """Serve one retained source file or its approved English reading for the source browser."""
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
    """Deliver the retained source ZIP in the requested approved language."""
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
    """Send the saved assessment as a PDF download."""
    return answer(200, app.read_report(asked.id, workspace), "application/pdf", "portsmith-assessment.pdf")


@page("/api/cache")
def cached_build(workspace: Path, asked: ById) -> Response:
    """Deliver the retained target build archive selected in the workspace."""
    return answer(200, app.read_build_cache(asked.id, workspace), "application/zip", "portsmith-cached-build.zip")


@page("/api/repair-diff")
def repair_diff(workspace: Path, asked: ById) -> Response:
    """Send the retained patch as readable text for the review page."""
    return answer(200, app.repair_diff(asked.id, workspace), "text/plain; charset=utf-8", "proposed.diff")


@page("/api/evidence")
def evidence(workspace: Path, asked: Evidence) -> Response:
    """Deliver one named file from the retained execution evidence."""
    raw = app.read_execution_evidence(asked.plan, asked.member, workspace)
    return answer(200, raw, "application/octet-stream", "execution-evidence.bin")


# ----- project memory and what a model was shown -----


@page("/api/memory")
def memory(workspace: Path, asked: Memory) -> Json:
    """Return a bounded selection of project history relevant to the page's query."""
    return app.retrieve_memory(asked.project, asked.revision, asked.query, asked.max_items, asked.max_bytes, workspace)


@page("/api/memory-source")
def memory_source(workspace: Path, asked: MemorySource) -> Json:
    """Open the saved evidence behind a project memory citation."""
    return app.memory_source(asked.project, asked.revision, asked.record, workspace)


@page("/api/codex-context")
def model_request_context(workspace: Path, asked: ModelRequestContext) -> Json:
    """Show the retained context that went with the selected model request."""
    return app.codex_request_context(asked.project, asked.request, asked.revision, workspace)


@page("/api/explanations")
def explanations(workspace: Path, asked: Explanations) -> Json:
    """List prior answers for the selected project revision or guided check."""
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
    """List the project's model requests so the page can show their progress."""
    from mission_control_next.ai.shared.model_operations import inventory

    return inventory(workspace, asked.project, asked.revision)


# ----- a run (the Workbench) -----


@page("/api/journeys")
def runs(workspace: Path, asked: ByProject) -> Json:
    """Give the Workbench every saved guided check for the chosen project."""
    from mission_control_next.workflow.guided import journey

    return [journey.status(workspace, root["id"]) for root in journey.roots(workspace, asked.project)]


@page("/api/journey")
def run(workspace: Path, asked: ById, request: Request) -> Response:
    """The whole state of one run. The page asks for this every few seconds.

    The answer is about half a megabyte, so each one carries a mark made from its exact bytes.
    When the page sends back the mark of the answer it already holds and nothing differs, the
    reply is "unchanged" with no body.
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
    """Open the approved source translation associated with the selected check."""
    from mission_control_next.workflow.records import journal
    from mission_control_next.workflow.repairs import revisions

    return revisions.journey_translation(workspace, journal.get(workspace, asked.id, "journey"))


@page("/api/baseline-file")
def baseline_file(workspace: Path, asked: ById) -> Response:
    """Deliver the portable observations saved for the selected original run."""
    from mission_control_next.workflow.guided import journey

    filename, raw = portable_baseline.download(workspace, journey.status(workspace, asked.id))
    return answer(200, raw, "application/json", filename)


@page("/api/baseline-kit")
def baseline_kit(workspace: Path, asked: BaselineKit) -> Response:
    """Deliver the capture kit or exact source archive needed to record an original baseline."""
    from mission_control_next.workflow.guided import journey

    value = journey.status(workspace, asked.id)
    if asked.format not in (None, "source"):
        raise ValueError("Choose the source ZIP or the default capture kit.")
    filename, raw = portable_baseline.kit(workspace, value, source_archive=asked.format == "source")
    return answer(200, raw, "application/zip" if asked.format else "application/octet-stream", filename)


@page("/api/journey-artifact")
def run_download(workspace: Path, asked: RunDownload) -> Response:
    """Serve a retained guided-run download with the requested assessment or source-language choice."""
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
    """Deliver one object file retained by target-aware compiler analysis."""
    from mission_control_next.workflow.records import journal

    record = journal.get(workspace, asked.id, "journey-analysis")
    objects = record["document"]["analysis"].get("objects", [])
    if not 0 <= asked.unit < len(objects):
        raise ValueError("Select a retained cross-compiled object.")
    raw = journal.blob(workspace, objects[asked.unit]["sha256"])
    return answer(200, raw, "application/octet-stream", "riscv64-" + str(asked.unit) + ".o")


@page("/api/journey-evidence")
def run_evidence(workspace: Path, asked: ById) -> Response:
    """Deliver the verified archive behind a retained Workbench execution receipt."""
    from mission_control_next.workflow.guided import journey_execution

    document, raw = journey_execution.evidence(workspace, asked.id)
    return answer(200, raw, "application/zip", "execution-" + str(document["run"]["id"]) + ".zip")


# ----- side-by-side comparisons -----


@page("/api/comparisons")
def comparisons(workspace: Path, asked: ByProject) -> Json:
    """List the retained paired checks for the selected project."""
    from mission_control_next.workflow.workspace.comparison import sessions

    return sessions(workspace, asked.project)


@page("/api/comparison")
def comparison(workspace: Path, asked: ById) -> Json:
    """Open both sides of the retained provider comparison for the browser."""
    return app.open_comparison(asked.id, workspace)


# ----- the app's own pages, scripts, styles and images -----


def page_file(asked: Asked, request: Request) -> Json:
    """Any other address: a file from frontend/, or "not found". Listed last by api.create_app."""
    # The path as it was asked for. `request.url` is put together again from the request's parts,
    # and an odd address or Host can move where its path begins and ends.
    found = read_asset(request.scope["path"])
    return answer(404, UNKNOWN_PAGE) if found is None else answer(200, *found)

"""Read-only, branch-scoped context for a question about a retained artifact."""

from typing import Any
from pathlib import Path
import re

from mission_control_next.ai.shared import explanation
from mission_control_next.github.wire import encode
from mission_control_next.storage import project_store, settings
from mission_control_next.storage.identities import identity
from mission_control_next.workflow.records import journal
from mission_control_next.workflow.guided import journey


# Who the Workbench chat is talking to, and the shape of a useful answer. Added to new questions
# only: a saved conversation keeps the wording it was asked with.
FOR_DEVELOPERS = (
    " The reader is a software developer who may not know this project or Portsmith."
    " For a question about the project, start with the answer in one sentence."
    " Then give the cause and the evidence for it by name: the file and line, the function, the compiler flag,"
    " the check and the values that were observed."
    " When two platforms differ, state the concrete difference with both values side by side, for example the size"
    " of a type, whether plain char is signed, byte order, line endings, or a path or API that exists on one only."
    " Say what was actually built or run and what was not."
    " End with the next step in the Workbench when there is one."
    " Use short paragraphs or a short list, no filler and no hedging beyond what the evidence requires,"
    " and explain a Portsmith term the first time you use it."
)


def hunks(diff: str) -> list:
    """Split only at unified diff boundaries; preserve exact hunk bytes."""
    lines = diff.splitlines(keepends=True)
    entries = []
    i = 0
    path = None
    while i < len(lines):
        if lines[i].startswith("--- a/") and i + 1 < len(lines) and lines[i + 1].startswith("+++ b/"):
            path = lines[i + 1][6:].rstrip("\r\n")
            i += 2
            continue
        match = re.match(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", lines[i])
        if not match or path is None:
            i += 1
            continue
        start = i
        old, new = int(match[2] or 1), int(match[4] or 1)
        i += 1
        while i < len(lines) and (old or new or lines[i].startswith("\\ ")):
            prefix = lines[i][:1]
            if prefix in ("-", " "):
                old -= 1
            if prefix in ("+", " "):
                new -= 1
            if prefix not in ("+", "-", " ", "\\") or old < 0 or new < 0:
                raise ValueError("Invalid retained unified diff.")
            i += 1
        if old or new:
            raise ValueError("Incomplete retained unified diff.")
        entries.append(dict(path=path, old_line=int(match[1]), new_line=int(match[3]), text="".join(lines[start:i])))
    return entries


def branch_revisions(root: Any, events: Any) -> Any:
    """Identify the source revisions belonging to a guided check's recorded branch."""
    return {
        root["revision_id"],
        root["document"].get("initial_candidate", root["revision_id"]),
        *(event["document"]["candidate_revision"] for event in events if event["document"].get("candidate_revision")),
    }


def saved_questions(workspace: Path, project: str, revision: Any, identifier: Any) -> Any:
    """List the archived questions and answers belonging to a guided check."""
    root = journal.get(workspace, identifier, "journey")
    events = (r for r in journey.history(workspace, root) if r["kind"] == "journey-state")
    revisions = branch_revisions(root, events)
    if root["document"]["project_id"] != project or revision not in revisions:
        raise ValueError("Open a revision from this project and provider branch.")
    requests = journal.journey_questions(workspace, identifier, revisions)
    return [explanation.reopen(workspace, request["id"]) for request in requests]


def prepare(
    workspace: Any,
    project: Any,
    revision: Any,
    identifier: Any,
    question: Any,
    selection: Any,
    previous: Any = None,
    greeting: Any = None,
) -> Any:
    """Show the saved run evidence that would be sent to answer an owner's question."""
    if not isinstance(question, str) or not 1 <= len(question.strip()) <= 2048:
        raise ValueError("Ask a question of at most 2048 characters.")
    value = journey.status(workspace, identifier)
    if value["project_id"] != project or revision != value["candidate_revision"]:
        raise ValueError("Reopen the selected branch and revision before asking.")
    view = project_store.open_project(workspace, project, revision)
    provider = value["selected_provider"]
    account = settings.load(workspace).get(provider) or {}
    if not account.get("id") or not account.get("active"):
        raise ValueError("Select a connected account for this provider.")
    records = {r["id"]: r for r in journey.history(workspace, value["root"])}
    records.update({r["id"]: r for r in value["executions"]})
    refs = []

    def cite(record: Any) -> None:
        refs.append(
            dict(
                id=record["id"],
                sha256=record["sha256"],
                project_id=project,
                revision_id=record["revision_id"],
                phase="Guided workflow",
                kind=record["kind"],
            )
        )

    cite(value["root"])
    if not isinstance(selection, dict) or set(selection) != {"kind", "record", "index"}:
        raise ValueError("Select one retained hunk, command or workflow stage.")
    record = records.get(selection["record"])
    index = selection["index"]
    if not record or type(index) is not int or index < 0:
        raise ValueError("Selection belongs to a different branch or revision.")
    doc = record["document"]
    kind = selection["kind"]
    if (
        kind == "hunk"
        and record["kind"] == "repair-result"
        and record["id"] == (value["proposal"] or {}).get("record_id")
    ):
        pieces = hunks(doc["diff"])
    elif (
        kind == "proposal"
        and record["kind"] == "repair-result"
        and record["id"] == (value["proposal"] or {}).get("record_id")
    ):
        response = value["proposal"]["response"]
        pieces = [
            dict(
                decision=response["decision"],
                explanation=response.get("explanation"),
                questions=response.get("questions", []),
            )
        ]
    elif kind == "output" and record["kind"] in ("journey-execution-result", "journey-analysis"):
        pieces = doc.get("analysis", doc)["stages"]
    elif kind == "check" and record["kind"] == "journey-plan" and record["id"] == value["plan_record_id"]:
        plan = value["plan"]
        from mission_control_next.baseline_creation.guided_checks import declarations

        declared = declarations(plan)
        pieces = []
        for case in plan.get("baseline_cases", []):
            item = dict(check=case, original=plan["original"], target=value["root"]["document"]["target"])
            if case["id"].startswith("ctest:"):
                item["declaration"] = declared.get(case["name"])
            pieces.append(item)
    elif kind == "stage" and record["kind"] == "journey-state":
        pieces = [dict(stage=doc["stage"], message=doc["message"])]
    else:
        raise ValueError("The selected evidence is unavailable on this branch.")
    if index >= len(pieces):
        raise ValueError("Select an existing hunk or command.")
    cite(record)
    context = dict(
        project_id=project,
        revision_id=revision,
        source_tree_sha256=view["revision"]["tree_sha256"],
        journey_id=identifier,
        provider=provider,
        connection_ref=identity([provider, account["id"]]),
        question=question.strip(),
        source=None,
        evidence_selection=selection,
        selected_evidence=pieces[index],
        references=refs,
        status=value["state"]["message"],
        tested=[],
        prompt_version="guided-explanation-v5",
        instructions=explanation.INSTRUCTIONS
        + " When discussing a change, use the selected file and proposal rationale. Distinguish expected behavior from tests actually recorded."
        + FOR_DEVELOPERS,
        response_schema=explanation.schema(),
    )
    if greeting:
        context["opening_greeting"] = greeting
    if value.get("selected_model"):
        context["model"] = value["selected_model"]
    if value.get("selected_effort"):
        context["reasoning_effort"] = value["selected_effort"]
    if kind == "hunk":
        context["proposal_rationale"] = value["proposal"]["response"].get("explanation")
        for entry in value.get("analyses", []):
            source = entry.get("source_revision", value["root"]["revision_id"])
            if source != revision:
                continue
            matches = [f for f in entry["analysis"]["findings"] if f.get("path") == pieces[index]["path"]]
            if matches:
                cite(records[entry["record_id"]])
                context["compiler_findings"] = matches[:12]
                break
    for run in value["executions"]:
        data = run["document"]
        if run["id"] != record["id"]:
            cite(run)
        context["tested"].append(
            dict(
                record=run["id"],
                label=data["label"],
                source_revision=data.get("source_revision"),
                passed=data["passed"],
                comparison=data.get("comparison"),
                run_id=data["run"]["id"],
                checks_observed=data.get("test_count"),
                suites=data.get("suites", {}),
            )
        )
    if previous:
        prior = explanation.reopen(workspace, previous)
        pc = prior["request"]["document"]["context"]
        if (
            (pc.get("journey_id"), pc["project_id"], pc.get("provider")) != (identifier, project, provider)
            or pc["revision_id"] not in branch_revisions(value["root"], value["events"])
            or not prior["result"]
        ):
            raise ValueError("Follow up on a saved answer from this branch and revision.")
        cite(prior["result"])
        context["previous"] = dict(
            request=previous,
            revision_id=pc["revision_id"],
            question=pc["question"],
            answer=prior["result"]["document"]["reply"],
        )
    if len(encode(context)) > 98304:
        raise ValueError("This selection exceeds the 96 KiB limit. Select a smaller recorded command or hunk.")
    return dict(context=context, source_sharing_sha256=identity(context), model_requested=False)

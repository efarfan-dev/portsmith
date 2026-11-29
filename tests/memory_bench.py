"""Run one saved target failure with and without memory, entirely with self-test stand-ins."""

import json
import tempfile
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from unittest.mock import patch

import standin_github as github
from test_remote_build import TEST_NAMES
from test_whole_check import EXAMPLE, STAND_IN_ACCOUNT, StandInModel, answer, edit, the_real_fix

from mission_control_next import application as app
from mission_control_next.ai.shared import context_memory
from mission_control_next.github import wire
from mission_control_next.storage.identities import identity, sha256
from mission_control_next.storage.project_store import IntegrityError
from mission_control_next.workflow.records import journal
from mission_control_next.workflow.guided import journey, journey_execution
from mission_control_next.workflow.repairs import repair

ACTOR = "Owner · memory bench"
REFUSAL = "Owner said no to this change: do not cast wire_byte directly to signed char."
FOREIGN_REFUSAL = "Owner said no to this change: use the other project's decimal scale."
ORIGINAL_LINE = "const char delta = static_cast<char>(wire_byte);"
ARITHMETIC_LINE = "const int delta = wire_byte < 128 ? wire_byte : wire_byte - 256;"


@dataclass(frozen=True)
class Fixture:
    """Identify the saved projects, revisions, and requests used in the memory comparison."""

    project: str
    revision: str
    refusal: str
    foreign_refusal: str
    run: str
    failure: str
    request: str


def memory_aware_reply(context):
    """Apply the fixture's owner decision only when the request supplies that record."""
    refusal = next(
        (
            item
            for item in context.get("memory", {}).get("items", ())
            if item["project_id"] == context["project_id"]
            and item["record_kind"] == "journey-decision"
            and item["category"] == "repair_decision"
            and item["excerpt"].startswith("original. " + REFUSAL)
        ),
        None,
    )
    if refusal is None:
        return the_real_fix(context)

    change = edit(context, "src/delta.cpp", lambda text: text.replace(ORIGINAL_LINE, ARITHMETIC_LINE))
    change["reason"] = "Decode the two's-complement byte with integer arithmetic."
    reply = answer(context, [change])
    reply["explanation"] = f"Followed owner decision {refusal['record_id']} by decoding with integer arithmetic."
    return reply


def _unexpected_call(*args, **kwargs):
    raise AssertionError("The memory bench allows only in-process stand-ins.")


def create_fixture(workspace: Path) -> Fixture:
    """Save two actual owner decisions and one failing target receipt in an empty scratch workspace."""
    app.initialize(workspace)
    binding = github.connect(workspace)
    client = github.StandInGitHub(workspace, binding, github.tests(TEST_NAMES))

    def remote(workspace, root, value, token):
        return journey_execution.run(workspace, root, value, token=token, github=client)

    def start(project, original):
        return app.start_journey(project, original, "linux-arm64", "", "codex", None, None, workspace)

    def decide(value, decision, *, feedback="", options=None):
        return journey.decide(
            workspace, value["id"], value["decision_hash"], decision, ACTOR, feedback, options, defer=True
        )

    def advance(value, respond=_unexpected_call):
        return journey.advance(workspace, value["id"], provider=StandInModel(respond), remote=remote)

    def record_refusal(project, feedback):
        old = advance(decide(start(project, "unknown"), "baseline_skip"), the_real_fix)
        decided = decide(old, "original", feedback=feedback)
        return next(
            record["id"]
            for record in journey._saved(workspace, decided["root"], "journey-decision")
            if record["document"]["feedback"] == feedback
        )

    project = app.import_submission(EXAMPLE.name, EXAMPLE.read_bytes(), "Memory bench", workspace, draft=True)
    other = app.import_submission(EXAMPLE.name, EXAMPLE.read_bytes(), "Other project", workspace, draft=True)
    project_id, revision = project["project"]["id"], project["revision"]["id"]
    with (
        patch("mission_control_next.ai.codex.connection.codex_binding", return_value=dict(STAND_IN_ACCOUNT)),
        patch("mission_control_next.github.jobs.github_account.github_binding", return_value=(binding, None)),
        patch("mission_control_next.llvm_clang.local_analysis.analyze", return_value={"findings": [], "stages": []}),
        patch("mission_control_next.github.jobs.GitHub.api", side_effect=_unexpected_call),
        patch("mission_control_next.workflow.repairs.repair_delivery.launch", side_effect=_unexpected_call),
        patch.object(journey, "schedule", side_effect=_unexpected_call),
    ):
        refusal = record_refusal(project_id, REFUSAL)
        foreign_refusal = record_refusal(other["project"]["id"], FOREIGN_REFUSAL)

        inspected = advance(decide(start(project_id, "linux-x64"), "baseline_capture", options={"inspect_only": True}))
        ready = decide(inspected, "keep_after_analysis")
        client.script = github.tests(TEST_NAMES, failing=("minus_one",))
        failed = advance(decide(ready, "test", options={"review_failure": True}))
        failure = next(record for record in failed["executions"] if record["document"]["label"] == "Target tests")
        if failure["document"]["passed"] or not failure["document"]["authenticated"]:
            raise AssertionError("The bench needs a saved, authenticated stand-in target failure.")
        proposed = advance(decide(failed, "authorize_provider"), memory_aware_reply)
        request = journey._saved(workspace, proposed["root"], "repair-request")[0]["id"]

    return Fixture(project_id, revision, refusal, foreign_refusal, failed["id"], failure["id"], request)


def _proposal(raw: bytes) -> dict:
    payload = wire.decode(raw)
    reply, _ = StandInModel(memory_aware_reply).propose(payload)
    proposal = repair._proposal(payload["context"], reply)
    return {"decision": reply["decision"], "explanation": reply["explanation"], "diff": proposal["diff"]}


def _byte_changes(full: dict, stripped: dict) -> dict:
    """Count each field's actual contribution, including JSON key and indentation bytes."""
    changed = deepcopy(full)
    sizes = {}
    for name, old, new in (("context.", changed["context"], stripped["context"]), ("", changed, stripped)):
        fields = ("memory", "memory_revision_id", "instructions") if name else ("source_sharing_sha256",)
        for field in fields:
            if old.get(field) == new.get(field):
                continue
            before = len(wire.encode(changed))
            if field in new:
                old[field] = new[field]
            else:
                del old[field]
            sizes[name + field] = before - len(wire.encode(changed))
    if changed != stripped:
        raise IntegrityError("The request variants differ outside memory and the derived sharing digest.")
    return sizes


def compare(workspace: Path, request_id: str) -> dict:
    """Measure a saved request and a memory-free counterfactual without writes or delivery."""
    record = journal.get(workspace, request_id, "repair-request")
    document = record["document"]
    context = document["context"]
    if not context.get("runtime_failure") or not context.get("memory"):
        raise ValueError("The bench needs a saved repair request with a target failure and frozen memory.")
    failure = journal.get(workspace, context["runtime_failure"]["record"], "journey-execution-result")
    if (
        failure["document"]["passed"]
        or not failure["document"]["authenticated"]
        or failure["document"]["label"] != "Target tests"
        or failure["document"]["journey_id"] != document["journey_id"]
        or failure["sha256"] != context["runtime_failure"]["sha256"]
        or failure["document"]["source_revision"] != record["revision_id"]
    ):
        raise IntegrityError("The request must use the saved target failure for its source revision.")

    saved = context_memory.saved_request(workspace, context["project_id"], request_id)
    with_memory = context_memory.request_bytes(document)
    if wire.encode(saved["payload"]) != with_memory or journal.blob(workspace, saved["payload_sha256"]) != with_memory:
        raise IntegrityError("The saved request differs from its preserved payload.")

    # Construct the control from the exact saved context. Remove the memory fields and the
    # instructions appended by attach, then derive the sharing digest for that context alone.
    without_context = context_memory.base(deepcopy(context))
    without_context.pop("memory_revision_id", None)
    control = dict(document, context=without_context, source_sharing_sha256=identity(without_context))
    without_memory = context_memory.request_bytes(control)
    full, stripped = wire.decode(with_memory), wire.decode(without_memory)
    memory = full["context"]["memory"]
    byte_changes = _byte_changes(full, stripped)
    with_proposal, without_proposal = _proposal(with_memory), _proposal(without_memory)
    if journal.get(workspace, request_id, "repair-request") != record:
        raise IntegrityError("The bench must leave the saved request intact.")

    instruction_suffix = context["instructions"][len(without_context["instructions"]) :]
    records = [
        {
            "record_id": item["record_id"],
            "record_kind": item["record_kind"],
            "record_sha256": item["record_sha256"],
            "project_id": item["project_id"],
            "revision_id": item["revision_id"],
            "selector": item["selector"],
            "category": item["category"],
            "excerpt": item["excerpt"],
            "standalone_item_bytes": len(wire.encode(item)),
        }
        for item in memory["items"]
    ]
    return {
        "run_id": document["journey_id"],
        "request_id": request_id,
        "failure_record_id": failure["id"],
        "project_id": context["project_id"],
        "revision_id": record["revision_id"],
        "requests": {
            "with_memory": {"bytes": len(with_memory), "sha256": sha256(with_memory)},
            "without_memory": {"bytes": len(without_memory), "sha256": sha256(without_memory)},
            "bytes_added": len(with_memory) - len(without_memory),
            "bytes_added_by_field": byte_changes,
        },
        "memory": {
            "snapshot_sha256": memory["sha256"],
            "snapshot_bytes": len(wire.encode(memory)),
            "records": records,
            "appended_instructions": instruction_suffix,
        },
        "proposals": {
            "with_memory": with_proposal,
            "without_memory": without_proposal,
            "patches_differ": with_proposal["diff"] != without_proposal["diff"],
        },
    }


def main() -> None:
    """Run the offline memory comparison in a temporary workspace and print the evidence."""
    with tempfile.TemporaryDirectory(prefix="portsmith-memory-bench-") as folder:
        workspace = Path(folder) / "workspace"
        workspace.mkdir()
        fixture = create_fixture(workspace)
        print(json.dumps(compare(workspace, fixture.request), indent=2))


if __name__ == "__main__":
    main()

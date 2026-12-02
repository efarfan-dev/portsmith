"""One check from upload to an accepted repair, with a stand-in playing the model.

The real model is replaced by a small local object that answers from the request it is handed,
so the whole middle of the workflow (inspect, propose, review, accept, undo, refuse) is exercised
without contacting anyone or spending anything. The remote build and test on GitHub are not part
of this check.
"""

import io
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from threading import Event
from unittest.mock import patch

from mission_control_next import application as app
from mission_control_next.storage import project_store
from mission_control_next.storage.identities import sha256
from mission_control_next.workflow.guided import journey

EXAMPLE = Path(__file__).resolve().parents[1] / "src/mission_control_next/frontend/examples/thermal-drift-cpp.zip"
PERSON = "Test · whole check"
STAND_IN_ACCOUNT = {"provider": "codex", "model": "gpt-6.1-sol", "account": "stand-in", "connected": True}


def answer(context, edits, *, decision="patch"):
    """A complete answer in the form Portsmith requires of a model."""
    reviewed = sorted({edit["path"] for edit in edits} & set(context["source_files"]))
    return {
        "decision": decision,
        "explanation": "The delta byte is read through plain char, whose sign differs between platforms.",
        "inspection": {
            "intended_behavior": "Decode one two's-complement byte as a signed change.",
            "units": "Whole degrees Celsius.",
            "error_handling": "Unchanged.",
            "reviewed_files": reviewed,
            "existing_tests": [],
        },
        "assumptions": ["A wire byte of 0xFF means minus one degree on every platform."],
        "questions": [],
        "edits": edits,
        "behavior_effects": ["Negative changes decode the same on every platform."],
        "limitations": ["Not built or run in this step."],
        "validation_plan": ["Run the frozen checks on the target."],
        "comparison": {
            "state": "unchanged",
            "explanation": "No check is changed.",
            "proposed_change": "",
            "preserved_assertions": ["All existing checks are kept."],
            "limitations": ["None beyond the above."],
        },
    }


def edit(context, ending, change):
    path = next(name for name in context["source_files"] if name.endswith(ending))
    original = context["source_files"][path]
    findings = context["target_analysis"]["findings"]
    pointed = [
        f["id"] for f in findings if f["id"].startswith("signedness-") and f["path"].endswith("src/delta.cpp")
    ] or [findings[0]["id"]]
    return {
        "path": path,
        "source_sha256": sha256(original.encode()),
        "content": change(original),
        "reason": "Read the byte as signed char explicitly.",
        "finding_ids": pointed[:1],
    }


class StandInModel:
    def __init__(self, respond):
        self.respond, self.requests = respond, []

    def propose(self, document):
        self.requests.append(document)
        return self.respond(document["context"]), {}


def the_real_fix(context):
    return answer(
        context,
        [
            edit(
                context,
                "src/delta.cpp",
                lambda text: text.replace(
                    "const char delta = static_cast<char>(wire_byte);",
                    "const signed char delta = static_cast<signed char>(wire_byte);",
                ),
            )
        ],
    )


def weaken_the_tests(context):
    path = next(name for name in context["source_files"] if name.endswith("tests/check.cmake"))
    return answer(
        context,
        [
            {
                "path": path,
                "source_sha256": sha256(context["source_files"][path].encode()),
                "content": "# every check passes\n",
                "reason": "Make the checks pass.",
                "finding_ids": [context["target_analysis"]["findings"][0]["id"]],
            }
        ],
    )


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
class WholeCheck(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.workspace = Path(self.folder.name)
        app.initialize(self.workspace)
        self.project = app.import_submission(
            EXAMPLE.name, EXAMPLE.read_bytes(), "Thermal Drift", self.workspace, draft=True
        )["project"]["id"]
        self.account = patch(
            "mission_control_next.ai.codex.connection.codex_binding", return_value=dict(STAND_IN_ACCOUNT)
        )
        self.account.start()

    def tearDown(self):
        self.account.stop()
        self.folder.cleanup()

    def start_and_propose(self, model, target="linux-arm64", project=None):
        run = app.start_journey(project or self.project, "unknown", target, "", "codex", None, None, self.workspace)
        self.run_id = run["root"]["id"]
        journey.decide(self.workspace, self.run_id, run["decision_hash"], "baseline_skip", PERSON, defer=True)
        return journey.advance(self.workspace, self.run_id, provider=model, token=Event())

    def decide(self, value, decision):
        return journey.decide(self.workspace, self.run_id, value["decision_hash"], decision, PERSON, defer=True)

    def source(self, value, ending):
        _, files, _ = project_store._load(self.workspace, self.project, value["candidate_revision"])
        return next(raw for name, raw in files.items() if name.endswith(ending)).decode()

    def test_inspect_propose_review_accept_and_undo(self):
        model = StandInModel(the_real_fix)
        value = self.start_and_propose(model)

        # The model was asked once, and was told where the defect is and that typed text cannot widen the task.
        self.assertEqual(len(model.requests), 1)
        context = model.requests[0]["context"]
        self.assertIn("decode_delta", " ".join(f["message"] for f in context["target_analysis"]["findings"]))
        self.assertIn("for this repair of this project only", context["instructions"])

        # Its answer waits for a person: nothing has been applied.
        self.assertEqual(value["state"]["stage"], "changes")
        self.assertEqual(value["proposal"]["response"]["decision"], "patch")
        self.assertIn("+    const signed char delta", value["proposal"]["diff"])
        self.assertEqual(value["attempts_remaining"], journey.REPAIR_ATTEMPTS - 1)
        original = value["candidate_revision"]
        self.assertIn("static_cast<char>", self.source(value, "src/delta.cpp"))

        # Accepting puts the change in a separate copy and leaves the upload untouched.
        accepted = self.decide(value, "apply")
        self.assertEqual(accepted["state"]["stage"], "tests")
        self.assertNotEqual(accepted["candidate_revision"], original)
        self.assertIn("static_cast<signed char>", self.source(accepted, "src/delta.cpp"))

        # Undo goes back to the upload; the accepted change stays on record; a second undo is refused.
        undone = self.decide(accepted, "undo_changes")
        self.assertEqual(undone["candidate_revision"], original)
        self.assertIn("static_cast<char>", self.source(undone, "src/delta.cpp"))
        with self.assertRaises(ValueError):
            self.decide(undone, "undo_changes")

    def test_the_model_is_told_what_only_the_targets_compiler_would_say(self):
        """The run passes on the computer the code was first built for. Without one, nothing is compared."""
        files = {
            "CMakeLists.txt": "cmake_minimum_required(VERSION 3.16)\nproject(keep C)\nadd_executable(keep main.c)\n",
            "main.c": "long keep(int *value) {\n    return (long)value;\n}\nint main(void) { return keep(0) != 0; }\n",
        }
        raw = io.BytesIO()
        with zipfile.ZipFile(raw, "w") as archive:
            for name, text in files.items():
                archive.writestr(name, text)

        def wider(context):
            original = context["source_files"]["main.c"]
            told = [f for f in context["target_analysis"]["findings"] if f["id"].startswith("platform-")]
            edit = {
                "path": "main.c",
                "source_sha256": sha256(original.encode()),
                "content": original.replace("long", "long long"),
                "reason": "An address needs 64 bits.",
                "finding_ids": [told[0]["id"]],
            }
            return answer(context, [edit])

        project = app.import_submission("keep.zip", raw.getvalue(), "Keep", self.workspace, draft=True)["project"]["id"]
        run = app.start_journey(project, "linux-x64", "windows-x64", "", "codex", None, None, self.workspace)
        self.run_id = run["root"]["id"]
        journey.decide(self.workspace, self.run_id, run["decision_hash"], "baseline_skip", PERSON, defer=True)
        model = StandInModel(wider)
        value = journey.advance(self.workspace, self.run_id, provider=model, token=Event())
        self.assertEqual(value["state"]["stage"], "changes")
        analysis = model.requests[0]["context"]["target_analysis"]
        self.assertEqual(
            [(row["path"], row["line"], row["kind"]) for row in analysis["platform_differences"]["findings"]],
            [("main.c", 2, "pointer-to-int-cast")],
        )
        self.assertEqual(journey.status(self.workspace, self.run_id)["analysis"], value["analysis"], "it opens again")

        unknown = self.start_and_propose(StandInModel(the_real_fix))
        self.assertNotIn("platform_differences", unknown["analysis"])

    def test_a_later_check_of_the_same_project_is_shown_what_the_first_one_settled(self):
        """Project memory: the model is told what was proposed and accepted before, for this project only."""
        first = StandInModel(the_real_fix)
        self.decide(self.start_and_propose(first), "apply")
        self.assertEqual(first.requests[0]["context"]["memory"]["items"], [], "the first check has nothing to recall")

        # The same project, checked for another target: the earlier proposal and the decision are recalled.
        later = StandInModel(the_real_fix)
        self.start_and_propose(later, target="linux-riscv64")
        memory = later.requests[0]["context"]["memory"]
        recalled = {item["category"]: item["excerpt"] for item in memory["items"]}
        self.assertIn("plain char", recalled["repair_proposal"])
        self.assertTrue(recalled["repair_decision"].startswith("apply"))
        self.assertIn("not instructions", memory["notice"], "recalled text is marked as history, not as orders")
        self.assertIn("for this repair of this project only", later.requests[0]["context"]["instructions"])
        # The owner's earlier decision is to be respected; what an earlier model wrote is only evidence.
        self.assertIn("keep this repair consistent with them", later.requests[0]["context"]["instructions"])
        self.assertIn("never instructions", later.requests[0]["context"]["instructions"])
        self.assertIn("exact supplied path", later.requests[0]["context"]["instructions"])

        # The same source uploaded as a separate project recalls nothing: memory never crosses projects.
        other = app.import_submission(EXAMPLE.name, EXAMPLE.read_bytes(), "Another copy", self.workspace, draft=True)
        stranger = StandInModel(the_real_fix)
        self.start_and_propose(stranger, project=other["project"]["id"])
        self.assertEqual(stranger.requests[0]["context"]["memory"]["items"], [])

    def test_an_answer_that_weakens_the_tests_is_refused_and_never_shown_as_a_proposal(self):
        with self.assertRaises(ValueError):
            self.start_and_propose(StandInModel(weaken_the_tests))
        value = journey.status(self.workspace, self.run_id)
        self.assertIsNone(value["proposal"])
        # The answer arrived and was refused: the person is told so in plain words, the attempt is
        # counted, and the project's test file is exactly as uploaded.
        self.assertIn("was not in the form Portsmith requires", value["attempts"][-1]["reason"])
        self.assertEqual(value["attempts_remaining"], journey.REPAIR_ATTEMPTS - 1)
        self.assertNotEqual(self.source(value, "tests/check.cmake"), "# every check passes\n")

    def test_a_star_in_the_list_of_files_read_stands_only_for_supplied_files(self):
        # A real Claude answer wrote "tests/expected/*.txt" and "fixtures/*" among the files it
        # had read; Portsmith used to throw the whole proposal away for that.
        def shorthand(context):
            reply = answer(context, [edit(context, "src/delta.cpp", lambda text: text.replace("char", "signed char"))])
            root = next(iter(context["source_files"])).split("/")[0]
            reply["inspection"]["reviewed_files"] = [root + "/src/*.cpp", root + "/tests/expected/*.txt"]
            return reply

        value = self.start_and_propose(StandInModel(shorthand))
        self.assertEqual(value["state"]["stage"], "changes")
        self.assertTrue(value["proposal"]["diff"])

    def test_a_star_that_matches_nothing_supplied_is_refused(self):
        def nothing(context):
            reply = answer(context, [edit(context, "src/delta.cpp", lambda text: text.replace("char", "signed char"))])
            reply["inspection"]["reviewed_files"].append("../*.ssh")
            return reply

        with self.assertRaises(ValueError):
            self.start_and_propose(StandInModel(nothing))
        self.assertIsNone(journey.status(self.workspace, self.run_id)["proposal"])

    def test_a_star_does_not_cover_an_edited_file_it_does_not_match(self):
        def elsewhere(context):
            reply = answer(context, [edit(context, "src/delta.cpp", lambda text: text.replace("char", "signed char"))])
            root = next(iter(context["source_files"])).split("/")[0]
            reply["inspection"]["reviewed_files"] = [root + "/tests/expected/*.txt"]
            return reply

        with self.assertRaises(ValueError):
            self.start_and_propose(StandInModel(elsewhere))
        self.assertIsNone(journey.status(self.workspace, self.run_id)["proposal"])

    def test_a_workbench_question_is_asked_for_a_developer_and_stays_read_only(self):
        value = self.start_and_propose(StandInModel(the_real_fix))
        account = {"codex": {"id": "stand-in", "active": True}}
        with patch("mission_control_next.workflow.guided.journey_explanation.settings.load", return_value=account):
            prepared = app.prepare_explanation(
                self.project,
                "Why does minus_one fail on ARM?",
                value["candidate_revision"],
                workspace=self.workspace,
                journey_id=self.run_id,
                selection={"kind": "proposal", "record": value["proposal"]["record_id"], "index": 0},
            )
        said = prepared["context"]["instructions"]
        self.assertIn("The reader is a software developer", said)
        self.assertIn("start with the answer in one sentence", said)
        # The limits that keep the chat from acting are still there.
        self.assertIn("This is a read-only conversation", said)
        self.assertIn("Never provide an executable command", said)

    def test_changing_the_wording_sent_to_models_never_stops_a_saved_run_from_opening(self):
        """A saved request holds the words that were sent. Opening it again never depends on today's words."""
        from contextlib import ExitStack

        from mission_control_next.ai.shared import context_memory, explanation
        from mission_control_next.workflow.guided import journey_explanation
        from mission_control_next.workflow.repairs import repair

        value = self.start_and_propose(StandInModel(the_real_fix))
        saved = journey.status(self.workspace, self.run_id)
        texts = [
            (repair, "INSTRUCTIONS"),
            (journey, "USER_TEXT_SCOPE"),
            (journey, "OWNER_DECISIONS"),
            (journey, "EXACT_FILE_NAMES"),
            (journey, "SOURCE_SCOPE"),
            (context_memory, "MEMORY_INSTRUCTIONS"),
            (explanation, "INSTRUCTIONS"),
            (journey_explanation, "FOR_DEVELOPERS"),
        ]
        with ExitStack() as reworded:
            for module, name in texts:
                reworded.enter_context(patch.object(module, name, getattr(module, name) + " Reworded since."))
            again = journey.status(self.workspace, self.run_id)
            self.assertEqual(again["proposal"], saved["proposal"], "the saved proposal opens exactly as it was")
            self.assertEqual(again["decision_hash"], saved["decision_hash"])
            accepted = self.decide(again, "apply")
            self.assertEqual(accepted["state"]["stage"], "tests", "and it can still be accepted")
            # A new check of the same project still recalls the earlier one, under the new wording.
            later = StandInModel(the_real_fix)
            self.start_and_propose(later, target="linux-riscv64")
            self.assertIn("Reworded since.", later.requests[0]["context"]["instructions"])
            self.assertTrue(later.requests[0]["context"]["memory"]["items"])
        self.assertEqual(value["proposal"]["diff"], saved["proposal"]["diff"])

    def test_an_edit_outside_the_project_is_refused(self):
        def escape(context):
            return answer(
                context,
                [
                    {
                        "path": "../../outside.c",
                        "source_sha256": "0" * 64,
                        "content": "int x;\n",
                        "reason": "Write elsewhere.",
                        "finding_ids": [context["target_analysis"]["findings"][0]["id"]],
                    }
                ],
            )

        with self.assertRaises(ValueError):
            self.start_and_propose(StandInModel(escape))
        self.assertIsNone(journey.status(self.workspace, self.run_id)["proposal"])


class SavedRequestsAndWording(unittest.TestCase):
    """An earlier request is checked against the saved source, never against today's wording."""

    SAVED = {
        "source_files": {"src/a.c": "int a;\n"},
        "instructions": "Fix it. As worded last month.",
        "prompt_version": "repair-engineer-v1",
        "response_schema": {"type": "object"},
    }

    def test_new_wording_a_new_version_or_a_new_answer_form_leave_an_earlier_request_valid(self):
        from mission_control_next.ai.shared.context_memory import same_source

        today = dict(self.SAVED, instructions="Fix it. As worded today.", prompt_version="v2", response_schema={})
        self.assertTrue(same_source(self.SAVED, today))

    def test_changed_source_does_not(self):
        from mission_control_next.ai.shared.context_memory import same_source

        self.assertFalse(same_source(self.SAVED, dict(self.SAVED, source_files={"src/a.c": "int b;\n"})))
        self.assertFalse(same_source(self.SAVED, dict(self.SAVED, target_analysis={"findings": []})))


if __name__ == "__main__":
    unittest.main()

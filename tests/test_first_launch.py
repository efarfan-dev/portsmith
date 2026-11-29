"""A new user's first launch, the two bundled examples, and the saved record.

No model and no GitHub are involved in anything here: these are the steps a person takes before
the first check is started.
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

from mission_control_next import application as app
from mission_control_next.storage import library
from mission_control_next.storage.identities import identity
from mission_control_next.storage.project_store import IntegrityError
from mission_control_next.workflow.records import journal

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "src/mission_control_next/frontend/examples"


class FirstLaunch(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.workspace = Path(self.folder.name) / "workspace"
        self.workspace.mkdir()
        app.initialize(self.workspace)

    def tearDown(self):
        self.folder.cleanup()

    def open_example(self, name, title):
        """What "Try an example" does: import the shipped archive under its display name."""
        imported = app.import_submission(name, (EXAMPLES / name).read_bytes(), title, self.workspace, draft=True)
        return imported["project"]["id"]

    def names(self, group):
        return [row["name"] for row in library.inventory(self.workspace)[group]]

    def test_the_project_list_starts_empty(self):
        inventory = library.inventory(self.workspace)
        self.assertEqual([inventory["projects"], inventory["drafts"], inventory["history"]], [[], [], []])

    def test_both_examples_open_as_drafts(self):
        self.open_example("shopping-total.zip", "Shopping Total")
        self.open_example("thermal-drift-cpp.zip", "Thermal Drift")
        self.assertEqual(sorted(self.names("drafts")), ["Shopping Total", "Thermal Drift"])
        self.assertEqual(self.names("projects"), [])

    def test_a_saved_project_is_still_there_when_the_workspace_is_opened_again(self):
        project = self.open_example("shopping-total.zip", "Shopping Total")
        library.save(self.workspace, project)
        # Nothing is held in memory between calls, so reading again is what a restart does.
        self.assertEqual(self.names("projects"), ["Shopping Total"])
        self.assertEqual(self.names("drafts"), [])
        reopened = app.open_project(project, None, self.workspace)
        self.assertEqual(reopened["project"]["name"], "Shopping Total")
        self.assertEqual(len(reopened["inspection"]["files"]), 28)

    def test_starting_a_check_waits_for_a_decision_and_contacts_nobody(self):
        project = self.open_example("thermal-drift-cpp.zip", "Thermal Drift")
        started = app.start_journey(project, "unknown", "linux-arm64", "", "codex", None, None, self.workspace)
        self.assertEqual(started["state"]["stage"], "baseline")
        self.assertFalse(started["active"])
        self.assertEqual(started["attempts"], [])


class BundledExamples(unittest.TestCase):
    def test_exactly_two_examples_ship(self):
        self.assertEqual(
            sorted(path.name for path in EXAMPLES.iterdir()), ["shopping-total.zip", "thermal-drift-cpp.zip"]
        )

    def test_the_shipped_archives_match_the_editable_sources(self):
        sys.path.insert(0, str(ROOT / "examples"))
        try:
            import build_examples
        finally:
            sys.path.pop(0)
        for name in build_examples.EXAMPLES:
            with self.subTest(name):
                self.assertEqual(
                    (EXAMPLES / (name + ".zip")).read_bytes(),
                    build_examples.archive(name),
                    "run python3 examples/build_examples.py after editing an example",
                )


class SavedRecords(unittest.TestCase):
    """Every saved record carries a fingerprint of its content; an altered record must be caught."""

    def row(self, document, text=None):
        return dict(
            id="record",
            revision_id="revision",
            kind="note",
            parent_id=None,
            unique_key=None,
            created_at_utc="",
            document_json=json.dumps(document) if text is None else text,
            document_sha256=identity(document),
        )

    def test_an_untouched_record_is_read(self):
        self.assertEqual(journal._record(self.row({"answer": 19}))["document"], {"answer": 19})

    def test_an_altered_record_is_refused_even_after_the_original_was_read(self):
        journal._record(self.row({"answer": 19}))  # the original passes and is remembered
        with self.assertRaises(IntegrityError):
            journal._record(self.row({"answer": 19}, text=json.dumps({"answer": 275})))


if __name__ == "__main__":
    unittest.main()

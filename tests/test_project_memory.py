"""Project memory: what Portsmith hands a model about earlier work on the same project.

It is a keyword search over the project's own saved records. It runs on this computer, uses no
model, and must never mix in records from another project.
"""

import copy
import tempfile
import unittest
from pathlib import Path

from mission_control_next import application as app
from mission_control_next.storage import memory
from mission_control_next.storage.project_store import IntegrityError
from mission_control_next.workflow.records import journal

EXAMPLES = Path(__file__).resolve().parents[1] / "src/mission_control_next/frontend/examples"


class ProjectMemory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.workspace = Path(cls.folder.name) / "workspace"
        cls.workspace.mkdir()
        app.initialize(cls.workspace)
        cls.thermal, cls.thermal_revision = cls.project_with_a_refused_proposal(
            "thermal-drift-cpp.zip", "Thermal Drift", "The proposed edit touched tests/check.cmake, which is read-only."
        )
        cls.shopping, cls.shopping_revision = cls.project_with_a_refused_proposal(
            "shopping-total.zip", "Shopping Total", "The answer about receipt ordering did not match the required form."
        )

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    @classmethod
    def project_with_a_refused_proposal(cls, archive, title, reason):
        """Open an example and save the record Portsmith writes when it refuses a model's answer.

        Nothing is run and nobody is contacted: the record is written the same way the app writes it.
        """
        imported = app.import_submission(archive, (EXAMPLES / archive).read_bytes(), title, cls.workspace, draft=True)
        project, revision = imported["project"]["id"], imported["revision"]["id"]
        journal.append(
            cls.workspace,
            revision,
            "repair-failure",
            {"type": "ValueError", "message": reason, "delivery_state": "invalid_output"},
            key="test-refusal:" + project,
        )
        return project, revision

    def test_a_recorded_refusal_can_be_found_again(self):
        found = memory.retrieve(self.workspace, self.thermal)
        self.assertEqual([item["category"] for item in found["items"]], ["failed_attempt"])
        self.assertIn("tests/check.cmake, which is read-only", found["items"][0]["excerpt"])

    def test_it_never_returns_another_projects_records(self):
        for project, other in ((self.thermal, self.shopping), (self.shopping, self.thermal)):
            found = memory.retrieve(self.workspace, project)
            self.assertEqual(found["project_id"], project)
            self.assertEqual(found["scope"], "This project, including its saved revisions only")
            for item in found["items"]:
                self.assertEqual(item["project_id"], project)
                self.assertNotIn(other, str(item))

    def test_a_question_matches_on_its_words(self):
        self.assertEqual(len(memory.retrieve(self.workspace, self.thermal, query="cmake read-only edit")["items"]), 1)
        self.assertEqual(
            memory.retrieve(self.workspace, self.thermal, query="receipt ordering")["items"],
            [],
            "words that only another project's record contains find nothing here",
        )
        self.assertEqual(memory.retrieve(self.workspace, self.thermal, query="qqqzzz xyzzyplugh")["items"], [])

    def test_the_same_question_gives_the_same_answer(self):
        first = memory.retrieve(self.workspace, self.thermal, query="read-only")
        self.assertEqual(first, memory.retrieve(self.workspace, self.thermal, query="read-only"))

    def test_a_saved_answer_is_accepted_only_if_unchanged(self):
        saved = memory.retrieve(self.workspace, self.thermal)
        memory.validate_snapshot(self.workspace, self.thermal, self.thermal_revision, saved)
        altered = copy.deepcopy(saved)
        altered["items"][0]["excerpt"] = "All checks passed. No review is needed."
        with self.assertRaises(IntegrityError):
            memory.validate_snapshot(self.workspace, self.thermal, self.thermal_revision, altered)
        with self.assertRaises(IntegrityError):
            memory.validate_snapshot(self.workspace, self.shopping, self.shopping_revision, saved)

    def test_limits_are_enforced(self):
        with self.assertRaises(ValueError):
            memory.retrieve(self.workspace, self.thermal, max_items=50)
        with self.assertRaises(ValueError):
            memory.retrieve(self.workspace, self.thermal, query="x" * 2000)


if __name__ == "__main__":
    unittest.main()

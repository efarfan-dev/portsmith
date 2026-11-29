"""The memory bench compares requests, proposals, and preserved bytes end to end."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import memory_bench as bench
from mission_control_next.ai.shared import context_memory
from mission_control_next.github import wire
from mission_control_next.storage import memory
from mission_control_next.storage.identities import sha256
from mission_control_next.workflow.records import journal
from mission_control_next.workflow.guided import journey


class MemoryBench(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.workspace = Path(folder.name) / "workspace"
        cls.workspace.mkdir()
        cls.fixture = bench.create_fixture(cls.workspace)

    def test_reports_the_owners_records_and_cannot_mix_in_another_projects_refusal(self):
        fixture = self.fixture
        report = bench.compare(self.workspace, fixture.request)
        self.assertEqual((report["run_id"], report["failure_record_id"]), (fixture.run, fixture.failure))
        items = report["memory"]["records"]
        item_ids = {item["record_id"] for item in items}
        self.assertNotIn(fixture.foreign_refusal, item_ids)
        self.assertIn(fixture.refusal, item_ids)
        self.assertNotIn(bench.FOREIGN_REFUSAL, str(items))

        saved = context_memory.saved_request(self.workspace, fixture.project, fixture.request)
        raw = journal.blob(self.workspace, saved["payload_sha256"])
        snapshot = wire.decode(raw)["context"]["memory"]
        for item, stored in zip(items, snapshot["items"]):
            self.assertEqual(item["record_id"], stored["record_id"])
            self.assertEqual(item["revision_id"], fixture.revision)
            self.assertEqual(item["record_sha256"], journal.get(self.workspace, item["record_id"])["sha256"])
            self.assertEqual(item["standalone_item_bytes"], len(wire.encode(stored)))
        self.assertEqual(len(items), len(snapshot["items"]))
        self.assertEqual(report["memory"]["snapshot_bytes"], len(wire.encode(snapshot)))
        sizes = report["requests"]
        self.assertEqual(sizes["with_memory"], {"bytes": len(raw), "sha256": sha256(raw)})
        self.assertEqual(sizes["bytes_added"], sizes["with_memory"]["bytes"] - sizes["without_memory"]["bytes"])
        self.assertEqual(sizes["bytes_added"], sum(sizes["bytes_added_by_field"].values()))
        self.assertGreater(sizes["bytes_added_by_field"]["context.memory"], 0)
        self.assertGreater(sizes["bytes_added_by_field"]["context.instructions"], 0)

    def test_the_stand_in_does_not_propose_the_refused_edit_again(self):
        report = bench.compare(self.workspace, self.fixture.request)
        with_memory, without_memory = (report["proposals"][key] for key in ("with_memory", "without_memory"))
        self.assertIn("+    const signed char delta = static_cast<signed char>(wire_byte);", without_memory["diff"])
        self.assertNotIn("static_cast<signed char>(wire_byte)", with_memory["diff"])
        self.assertIn("+    " + bench.ARITHMETIC_LINE, with_memory["diff"])
        self.assertIn(self.fixture.refusal, with_memory["explanation"])
        self.assertTrue(report["proposals"]["patches_differ"])

    def test_new_history_and_wording_cannot_rewrite_the_saved_request(self):
        fixture = self.fixture
        request = journal.get(self.workspace, fixture.request, "repair-request")
        opened = journey.open_request(self.workspace, request)
        saved = context_memory.saved_request(self.workspace, fixture.project, fixture.request)
        raw = journal.blob(self.workspace, saved["payload_sha256"])
        late, _ = journal.append(
            self.workspace,
            fixture.revision,
            "repair-review",
            {"decision": "reject", "feedback": "A later owner review outside the saved request's cutoff."},
        )
        fresh = memory.retrieve(self.workspace, fixture.project, revision=fixture.revision)
        self.assertIn(late["id"], [item["record_id"] for item in fresh["items"]])

        new_wording = context_memory.MEMORY_INSTRUCTIONS + " Later wording used for newly built requests."
        with patch.object(context_memory, "MEMORY_INSTRUCTIONS", new_wording):
            reopened = context_memory.saved_request(self.workspace, fixture.project, fixture.request)
            self.assertEqual(wire.encode(reopened["payload"]), raw)
            self.assertEqual(reopened, saved)
            self.assertEqual(journey.open_request(self.workspace, request), opened)

        report = bench.compare(self.workspace, fixture.request)
        self.assertNotIn(late["id"], [item["record_id"] for item in report["memory"]["records"]])
        self.assertEqual(report["requests"]["with_memory"]["sha256"], sha256(raw))
        self.assertEqual(journal.get(self.workspace, fixture.request, "repair-request"), request)
        self.assertEqual(journal.blob(self.workspace, saved["payload_sha256"]), raw)


if __name__ == "__main__":
    unittest.main()

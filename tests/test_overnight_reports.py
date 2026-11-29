"""A saved report belongs to the exact assessment from which it was rendered."""

from copy import deepcopy
import unittest

from test_clang_analysis import AnalysisFixture

from mission_control_next import application as app
from mission_control_next.reports import pdf
from mission_control_next.workflow.records import journal


class SavedPdfReport(unittest.TestCase):
    def test_a_valid_pdf_cannot_be_offered_as_the_current_report_after_evidence_changes(self):
        fixture = AnalysisFixture(self.addCleanup)
        fixture.run_on_stand_in(fixture.baseline)
        model = app.project_workspace(fixture.project, workspace=fixture.workspace)
        saved = pdf.generate(fixture.workspace, model)
        identifier = saved["export_id"]
        model["exports"] = [journal.get(fixture.workspace, identifier, "pdf-report")]
        self.assertEqual(pdf.current_report(model), identifier)
        original = pdf.read(fixture.workspace, identifier)
        self.assertTrue(original.startswith(b"%PDF-"))
        self.assertFalse(saved["metadata"]["verified"])

        changed = deepcopy(model)
        changed["next_action"] = "Review newer compiler evidence before continuing."
        self.assertIsNone(pdf.current_report(changed))
        self.assertEqual(pdf.read(fixture.workspace, identifier), original)

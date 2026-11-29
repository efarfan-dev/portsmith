"""Reject provider replies that overstate or exceed the source and evidence selected."""

import unittest

from test_clang_analysis import AnalysisFixture

from mission_control_next.ai.shared import explanation, reading_view, translation
from mission_control_next.storage.identities import source_tree


class SourceBoundReplies(unittest.TestCase):
    def test_explanation_cannot_cite_a_record_outside_its_saved_evidence_selection(self):
        fixture = AnalysisFixture(self.addCleanup)
        baseline = fixture.run_on_stand_in(fixture.baseline)
        prepared = explanation.prepare(fixture.workspace, fixture.project, "What did the original check record?")
        context = prepared["context"]
        reference = baseline["result"]["id"]
        valid = {"answer": "The saved original check passed.", "citations": [reference], "limitations": []}
        self.assertEqual(explanation.validate(context, valid), valid)
        with self.assertRaisesRegex(ValueError, "evidence outside the selected project context"):
            explanation.validate(context, dict(valid, citations=[reference, "f" * 32]))

    def test_reading_annotation_cannot_move_a_real_quote_to_a_different_line(self):
        fixture = AnalysisFixture(self.addCleanup)
        path = "thermal-drift-cpp/src/delta.cpp"
        context = reading_view.prepare(fixture.workspace, fixture.project, paths=[path])["context"]
        lines = context["files"][path].splitlines()
        first = next(i for i, line in enumerate(lines, 1) if line.strip())
        other = next(i for i, line in enumerate(lines, 1) if lines[first - 1] not in line)
        annotation = dict(path=path, line=first, kind="explanation", original=lines[first - 1], english="Saved line.")
        valid = {"overview": "A reading aid.", "annotations": [annotation], "limitations": []}
        self.assertEqual(reading_view._validate(context, valid), valid)
        with self.assertRaisesRegex(ValueError, "quote the exact original line"):
            reading_view._validate(context, dict(valid, annotations=[dict(annotation, line=other)]))

    def test_valid_comment_translation_is_refused_on_a_read_only_path(self):
        path = "main.cpp"
        comment = "// Hola"
        raw = comment + "\nint value = 7;\n"
        context = {
            "source_files": {path: raw},
            "source_manifest": source_tree({path: raw.encode()}, []),
            "comment_catalog": [{"id": "comment", "path": path, "start": 0, "end": len(comment), "original": comment}],
            "symbol_index": {"symbols": []},
            "editable_paths": [path],
        }
        reply = {
            "decision": "patch",
            "explanation": "Translate the greeting.",
            "comments": [{"comment_id": "comment", "english_text": " Hello", "reason": "English greeting"}],
            "renames": [],
            "questions": [],
            "assumptions": [],
            "limitations": ["Comments only."],
        }
        valid = translation._proposal(context, reply)
        self.assertEqual(valid["response"]["edits"][0]["content"], "// Hello\nint value = 7;\n")
        self.assertFalse(valid["source_applied"])
        self.assertFalse(valid["verified"])
        with self.assertRaisesRegex(ValueError, "reference occurs in a read-only file"):
            translation._proposal(dict(context, editable_paths=[]), reply)

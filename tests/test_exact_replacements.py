"""A repair may change a large file with exact replacements instead of sending the whole file back.

Mustache's fix was in a 41 KB header, and mio's in a large file: both answers were refused because a
whole replacement file may be at most 32 KB. Each check on an edit still holds: the file's SHA-256, the
read-only tests, the findings it must cite, the 64 KB diff. A replacement that could mean two places is
refused, never guessed.
"""

import io
from pathlib import Path
import shutil
import tempfile
from threading import Event
import unittest
from unittest.mock import patch
import zipfile

from mission_control_next import application as app
from mission_control_next.storage.identities import sha256
from mission_control_next.workflow.guided import journey
from mission_control_next.workflow.repairs import repair


class TheReplacementsThemselves(unittest.TestCase):
    TEXT = "int a = 1;\nint b = 2;\nint c = 3;\n"

    def test_each_old_text_is_replaced_where_it_is(self):
        pieces = [{"old": "int c = 3;", "new": "long c = 3;"}, {"old": "int a = 1;", "new": "short a = 1;"}]
        self.assertEqual(repair._replaced(self.TEXT, pieces), "short a = 1;\nint b = 2;\nlong c = 3;\n")

    def test_what_could_mean_another_place_or_none_is_refused(self):
        refused = {
            "absent": [{"old": "int d", "new": "x"}],
            "twice": [{"old": "int ", "new": "long "}],
            "within itself": [{"old": "aa", "new": "b"}],
            "overlapping": [{"old": "a = 1;\nint b", "new": "x"}, {"old": "b = 2", "new": "y"}],
            "empty old": [{"old": "", "new": "x"}],
            "other fields": [{"old": "int a", "new": "x", "line": 1}],
            "none": [],
            "too many": [{"old": "int a = 1;", "new": "x"}] * (repair.REPLACEMENTS + 1),
        }
        for label, pieces in refused.items():
            with self.subTest(label):
                text = "aaa\n" if label == "within itself" else self.TEXT
                with self.assertRaises(ValueError):
                    repair._replaced(text, pieces)


LIBRARY = {
    "CMakeLists.txt": b"cmake_minimum_required(VERSION 3.16)\nproject(tally C)\n"
    b"add_library(tally include/tally.h src/tally.c)\ntarget_include_directories(tally PUBLIC include)\n",
    "include/tally.h": b"#pragma once\nint tally_scale(char c);\n",
    "src/tally.c": b'#include "tally.h"\nint tally_scale(char c) { return c / 4; }\n'
    + b"/* a long explanation of the scale */\n" * 1200,
}


def archive(files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as bundle:
        for name, raw in files.items():
            bundle.writestr(name, raw)
    return buffer.getvalue()


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
class ALargeFileChangedByReplacements(unittest.TestCase):
    def setUp(self):
        from test_whole_check import PERSON, STAND_IN_ACCOUNT, StandInModel, answer

        self.PERSON = PERSON
        self.assertGreater(len(LIBRARY["src/tally.c"]), repair.LARGEST_EDIT)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.workspace = Path(folder.name)
        app.initialize(self.workspace)
        account = patch("mission_control_next.ai.codex.connection.codex_binding", return_value=dict(STAND_IN_ACCOUNT))
        account.start()
        self.addCleanup(account.stop)
        view = app.import_submission("tally.zip", archive(LIBRARY), "Tally", self.workspace, draft=True)
        self.project = view["project"]["id"]
        run = app.start_journey(self.project, "unknown", "linux-arm64", "", "codex", None, None, self.workspace)
        self.run_id = run["root"]["id"]
        journey.decide(self.workspace, self.run_id, run["decision_hash"], "baseline_skip", PERSON, defer=True)
        self.answer = answer
        self.StandInModel = StandInModel

    def propose(self, **edit):
        def reply(context):
            original = context["source_files"]["src/tally.c"]
            findings = context["target_analysis"]["findings"]
            base = {
                "path": "src/tally.c",
                "source_sha256": sha256(original.encode()),
                "content": "",
                "replacements": [{"old": "int tally_scale(char c)", "new": "int tally_scale(signed char c)"}],
                "reason": "Read the byte as signed on every system.",
                "finding_ids": [findings[0]["id"]] if findings else [],
            }
            return self.answer(context, [dict(base, **edit)])

        self.model = self.StandInModel(reply)
        return journey.advance(self.workspace, self.run_id, provider=self.model, token=Event())

    def test_the_file_is_offered_and_the_model_is_told_how(self):
        self.propose()
        context = self.model.requests[0]["context"]
        self.assertIn("src/tally.c", context["editable_paths"])
        self.assertIn(
            "Edit them only with replacements, never by giving the whole file: src/tally.c", context["instructions"]
        )
        self.assertIn("replacements", repair.schema()["properties"]["edits"]["items"]["required"])

    def test_the_change_reaches_review_and_is_applied_with_the_rest_of_the_file_intact(self):
        value = self.propose()
        self.assertEqual(value["state"]["stage"], "changes", value["state"].get("message"))
        edit = value["proposal"]["response"]["edits"][0]
        self.assertTrue(edit["content"].startswith('#include "tally.h"\nint tally_scale(signed char c)'))
        self.assertEqual(edit["replacements"][0]["new"], "int tally_scale(signed char c)")
        self.assertIn("+int tally_scale(signed char c)", value["proposal"]["diff"])
        self.assertLess(len(value["proposal"]["diff"]), 1000, "the diff is the line, not the file")
        accepted = journey.decide(self.workspace, self.run_id, value["decision_hash"], "apply", self.PERSON, defer=True)
        from mission_control_next.storage import project_store

        after = project_store._load(self.workspace, self.project, accepted["candidate_revision"])[1]["src/tally.c"]
        self.assertEqual(after, LIBRARY["src/tally.c"].replace(b"(char c) {", b"(signed char c) {"))
        again = journey.status(self.workspace, self.run_id)
        self.assertEqual(again["proposal"]["diff"], value["proposal"]["diff"], "the saved proposal opens again")

    def test_a_replacement_that_breaks_a_rule_never_reaches_review(self):
        cases = {
            "both ways at once": dict(content="int x;\n"),
            "an ambiguous old text": dict(replacements=[{"old": "/* a long explanation", "new": "/*"}]),
            "the wrong original": dict(source_sha256="0" * 64),
            "neither way": dict(replacements=[]),
        }
        for label, edit in cases.items():
            with self.subTest(label):
                self.setUp()
                with self.assertRaises(ValueError):  # IntegrityError is one too
                    self.propose(**edit)
                value = journey.status(self.workspace, self.run_id)
                self.assertIsNone(value["proposal"])
                self.assertIn("was not in the form Portsmith requires", value["attempts"][-1]["reason"])


class TheDiffOfEachKindOfEdit(unittest.TestCase):
    """A whole-file edit is diffed exactly as before, so saved proposals open; replacements, exactly."""

    def test_a_whole_file_edit_is_diffed_as_it_always_was(self):
        import difflib

        old = "".join("line %d\n" % (n % 7) for n in range(900)) + "end\n"
        new = old.replace("end\n", "the end\n")
        before = "".join(
            difflib.unified_diff(old.splitlines(True), new.splitlines(True), "a/f.c", "b/f.c", lineterm="\n")
        )
        self.assertEqual(repair._patch("f.c", old, new), before)

    def test_replacements_are_diffed_line_for_line_like_difflib_where_it_has_no_shortcut(self):
        import difflib

        for old, new in (
            ("a\nb\nc\n", "a\nB\nc\n"),
            ("one\n", "one\ntwo\n"),
            ("x\ny\n", "y\n"),
            ("".join("%d\n" % n for n in range(40)), "".join("%d\n" % n for n in range(40) if n != 20)),
        ):
            with self.subTest(old=old[:12], new=new[:12]):
                expected = "".join(
                    difflib.unified_diff(old.splitlines(True), new.splitlines(True), "a/f.c", "b/f.c", lineterm="\n")
                )
                self.assertEqual(repair._patch("f.c", old, new, exact=True), expected)

    def test_a_line_found_often_does_not_swell_the_diff(self):
        old = LIBRARY["src/tally.c"].decode()
        new = old.replace("(char c) {", "(signed char c) {")
        self.assertGreater(len(repair._patch("src/tally.c", old, new)), 65536, "difflib's shortcut, as it is")
        self.assertLess(len(repair._patch("src/tally.c", old, new, exact=True)), 1000)


if __name__ == "__main__":
    unittest.main()

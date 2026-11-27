"""The build cache may save time, but it must never be mistaken for a fresh build or a test run."""

import tempfile
import unittest
from pathlib import Path

from mission_control_next import application as app

EXAMPLE = Path(__file__).resolve().parents[1] / "src/mission_control_next/frontend/examples/thermal-drift-cpp.zip"


class BuildCache(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.workspace = Path(self.folder.name)
        app.initialize(self.workspace)
        self.project = app.import_submission(
            EXAMPLE.name, EXAMPLE.read_bytes(), "Thermal Drift", self.workspace, draft=True
        )["project"]["id"]

    def tearDown(self):
        self.folder.cleanup()

    def test_nothing_built_means_nothing_cached(self):
        for scope in ("target", "original"):
            with self.subTest(scope):
                answer = app.check_build_cache(self.project, None, scope, self.workspace)
                self.assertFalse(answer["hit"])
                self.assertIn("No eligible completed", answer["reason"])

    def test_a_cache_answer_never_claims_a_fresh_build_or_a_fresh_check(self):
        for scope in ("target", "original"):
            answer = app.check_build_cache(self.project, None, scope, self.workspace)
            self.assertIs(answer["fresh_build"], False)
            self.assertIs(answer["fresh_behavior_check"], False)

    def test_made_up_cache_entries_and_scopes_are_refused(self):
        with self.assertRaises(ValueError):
            app.check_build_cache(self.project, None, "somewhere-else", self.workspace)
        for call in (
            lambda: app.read_build_cache("0" * 32, self.workspace),
            lambda: app.lookup_build_cache("0" * 32, "any-key", self.workspace),
            lambda: app.find_build_cache("0" * 32, self.workspace),
        ):
            with self.assertRaises(ValueError):
                call()


if __name__ == "__main__":
    unittest.main()

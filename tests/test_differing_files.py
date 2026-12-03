"""A project too large to send: the files our comparison of the two computers points at go with the failure.

Thermal Drift's failed test printed only its own output; the line that read a byte as a plain char was in
src/delta.cpp, which the comparison had pointed at. A project too large to send whole is sent the files
its failure names. Now it is also sent the files a finding that says "this reads differently on the two
computers" points at. A finding that is only a guess about the code still never adds a file, and
nothing that was sent before stops being sent. Nothing here is sent anywhere: the model is a stand-in.
"""

import unittest
from unittest.mock import patch

import test_real_projects as real  # the module, so its own tests are not collected here a second time

from mission_control_next.github import wire
from mission_control_next.workflow.guided import journey

SIGNEDNESS = {"id": "signedness-0123456789ab", "path": "p/src/data.c"}
PLATFORM = {"id": "platform-0123456789ab", "path": "p/src/data.c"}
GUESS = {"id": "local-0123456789ab", "path": "p/src/data.c"}
FAILS_IN_A = "src/a.c:3:1: error: x"


class TheFilesAFindingPointsAt(unittest.TestCase):
    """The made-up project of WhichFilesAFailureNames, with one more file nothing names."""

    TEXTS = dict(real.WhichFilesAFailureNames.TEXTS, **{"p/src/other.c": "\n"})
    VIEW = real.WhichFilesAFailureNames.VIEW
    SCOPE = real.WhichFilesAFailureNames.SCOPE

    def choose(self, output=None, findings=(), extras=True):
        failed = output and {"document": {"stages": [{"exit_code": 1, "stdout": "", "stderr": output}]}}
        return journey._files_the_failure_names(self.VIEW, self.TEXTS, self.SCOPE, list(findings), failed, (), extras)

    def test_a_file_a_comparison_points_at_goes_with_what_the_failure_names(self):
        for finding in (SIGNEDNESS, PLATFORM):
            with self.subTest(finding["id"]):
                sent, scope = self.choose(FAILS_IN_A, [finding])
                self.assertEqual(
                    set(sent),
                    {"p/CMakeLists.txt", "p/src/a.c", "p/include/a.h", "p/include/base.h", "p/src/data.c"},
                    "data.c goes, read as it is: the header it includes (b.h) does not",
                )
                self.assertEqual(scope["policy"], "files-the-failure-names-v3")
                self.assertEqual(scope["differ"], ["p/src/data.c"])
                self.assertIs(scope["including"], False)
                self.assertNotIn("p/src/data.c", scope["not_sent"])

    def test_a_finding_that_is_only_a_guess_adds_nothing(self):
        sent, scope = self.choose(FAILS_IN_A, [GUESS])
        self.assertNotIn("p/src/data.c", sent)
        self.assertEqual(scope["policy"], "files-the-failure-names-v1")
        self.assertNotIn("differ", scope)

    def test_the_smaller_request_sent_after_one_that_did_not_fit_adds_nothing(self):
        sent, scope = self.choose(FAILS_IN_A, [SIGNEDNESS], extras=False)
        self.assertNotIn("p/src/data.c", sent)
        self.assertEqual(scope["policy"], "files-the-failure-names-v1")

    def test_a_large_file_is_not_sent_this_way(self):
        large = dict(self.TEXTS, **{"p/src/data.c": "x" * (journey.INCLUDING_BYTES + 1)})
        failed = {"document": {"stages": [{"exit_code": 1, "stdout": "", "stderr": FAILS_IN_A}]}}
        sent, _ = journey._files_the_failure_names(self.VIEW, large, self.SCOPE, [SIGNEDNESS], failed)
        self.assertNotIn("p/src/data.c", sent)

    def test_no_more_than_eight_files_go_this_way(self):
        texts = dict(self.TEXTS, **{"p/src/many_%02d.c" % n: "\n" for n in range(12)})
        findings = [{"id": "platform-%012d" % n, "path": "p/src/many_%02d.c" % n} for n in range(12)]
        failed = {"document": {"stages": [{"exit_code": 1, "stdout": "", "stderr": FAILS_IN_A}]}}
        _, scope = journey._files_the_failure_names(self.VIEW, texts, self.SCOPE, findings, failed)
        self.assertEqual(len(scope["differ"]), journey.DIFFERING_FILES)

    def test_when_they_would_leave_nothing_out_the_request_is_as_it_was(self):
        """Sending them must never turn a request that can send less into one that cannot be made."""
        texts = {name: text for name, text in self.TEXTS.items() if name not in ("p/src/other.c", "p/include/b.h")}
        failed = {"document": {"stages": [{"exit_code": 1, "stdout": "", "stderr": FAILS_IN_A}]}}
        before = journey._files_the_failure_names(self.VIEW, texts, self.SCOPE, [], failed)
        self.assertEqual(set(texts) - set(before[0]), {"p/src/data.c"}, "data.c is the one file left out")
        after = journey._files_the_failure_names(self.VIEW, texts, self.SCOPE, [SIGNEDNESS], failed)
        self.assertEqual(after, before)
        self.assertEqual(after[1]["policy"], "files-the-failure-names-v1")


class AFailureThatNamesOnlyTheTest(unittest.TestCase):
    """The whole request, for the too-large library, when the failed run names only its test file."""

    FILES = real.AProjectTooLargeToSendEvenAsTheFilesABuildReads.FILES

    def setUp(self):
        failed = {
            "id": "f" * 32,
            "sha256": "0" * 64,
            "document": {
                "run": {"id": "46000000212"},
                "comparison": None,
                "stages": [
                    {
                        "name": "check",
                        "argv": ["ctest"],
                        "exit_code": 1,
                        "stdout": "",
                        "stderr": "test/sum_test.c:12:5: error: expected 3",
                    }
                ],
            },
        }
        named = patch.object(journey, "_failed_target_run", return_value=failed)
        named.start()
        self.addCleanup(named.stop)
        real.AskingAModelAboutALibrary.setUp(self)

    def test_the_file_the_comparison_points_at_is_sent_with_the_one_the_failure_names(self):
        context = self.model.requests[0]["context"]
        sent = {name.split("/", 1)[1] for name in context["source_files"]}
        self.assertIn("test/sum_test.c", sent, "the file the failure names")
        self.assertIn("src/tally.c", sent, "the file the comparison points at, which the failure does not name")
        scope = context["source_scope"]
        self.assertEqual(scope["policy"], "files-the-failure-names-v3")
        self.assertEqual([name.split("/", 1)[1] for name in scope["differ"]], ["src/tally.c"])
        self.assertIn(journey.DIFFERS_SCOPE, context["instructions"])
        self.assertIn(journey.NARROW_SCOPE, context["instructions"])
        self.assertLess(len(wire.encode(context)), journey.SCOPED_REQUEST_BYTES)


if __name__ == "__main__":
    unittest.main()

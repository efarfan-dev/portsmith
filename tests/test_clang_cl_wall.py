"""A Windows build that failed because clang-cl read the project's -Wall as every warning says so.

On 2 December 2026 cJSON and argh were built from Linux to Windows. Both pass -Wall to any compiler that
calls itself Clang, and clang-cl, which the build helper uses on Windows, reads -Wall as every warning
there is. cJSON's -Werror stopped its build; argh's finished but printed more than a build log may hold.
Both runs said only "The target failed". The verdict is the same; the run now says why.
"""

import unittest
from pathlib import Path
from unittest.mock import patch

from mission_control_next.workflow.guided import journey

CLANG_CL = r"C:\PROGRA~1\LLVM\bin\clang-cl.exe  /nologo /O2 /W4 -Wall -Wextra -Werror -c -- C:\source\cJSON.c"


def build(text, *, state="failed", reason=None, exit_code=1):
    return dict(name="build", state=state, exit_code=exit_code, reason=reason, stdout=text, stderr="")


def run(*stages):
    return dict(stages=[dict(name="configure", state="passed", exit_code=0)] + list(stages), plan_id="plan")


WERROR = (
    CLANG_CL
    + "\nC:\\source\\cJSON.c(28,9): error: macro name is a reserved identifier [-Werror,-Wreserved-macro-identifier]\n"
)
LONG_LOG = CLANG_CL.replace(" -Werror", "") + "\nwarning: identifier is reserved [-Wreserved-identifier]\n"


class WhenClangClReadsWallAsEverything(unittest.TestCase):
    def test_cjson_and_argh(self):
        self.assertEqual(journey.clang_cl_wall(run(build(WERROR))), "werror")
        self.assertEqual(journey.clang_cl_wall(run(build(LONG_LOG, reason="CLI_OUTPUT_LIMIT", exit_code=0))), "log")

    def test_anything_else_is_not_this(self):
        cases = {
            "clang, not clang-cl": WERROR.replace("clang-cl.exe", "clang.exe"),
            "no -Wall": WERROR.replace(" -Wall", ""),
            "-Wall only inside another flag": WERROR.replace(" -Wall", " -Wall-other"),
            "an error that is not a warning made one": CLANG_CL + "\nerror: use of undeclared identifier 'x'\n",
        }
        for label, text in cases.items():
            with self.subTest(label):
                self.assertIsNone(journey.clang_cl_wall(run(build(text))))
        self.assertIsNone(journey.clang_cl_wall(run(build(WERROR, state="passed", exit_code=0))), "a build that passed")
        self.assertIsNone(journey.clang_cl_wall(run(build(LONG_LOG))), "a long log that was not cut off")
        self.assertIsNone(journey.clang_cl_wall({}))

    def test_the_run_says_why(self):
        record = [{"id": "result", "document": {"plan_id": "plan"}}]
        with patch.object(journey, "_saved", return_value=record):
            words, marked = journey._target_failure_words(Path("."), {"id": "run"}, run(build(WERROR)))
            self.assertIn("reads -Wall as every warning there is", words)
            self.assertIn("Some may still point at a real problem.", words)
            self.assertEqual(marked, {"clang_cl_wall": {"record": "result", "kind": "werror"}})
            words, _ = journey._target_failure_words(
                Path("."), {"id": "run"}, run(build(LONG_LOG, reason="CLI_OUTPUT_LIMIT", exit_code=0))
            )
            self.assertIn("counts as failed although it finished", words)
            self.assertEqual(
                journey._target_failure_words(Path("."), {"id": "run"}, run(build("error: x"))), (None, {})
            )


if __name__ == "__main__":
    unittest.main()

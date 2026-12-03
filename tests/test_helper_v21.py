"""Build helper v21: a project may run its own scripts, and a build that prints a lot runs to its end.

argtable3's build runs its tools/build script. An upload keeps no file modes, so the script was not one
that may run, and the build stopped with Error 126. v21 marks a file that starts with "#!" as one its
owner may run. No compiler or build tool is started here: the helper's own code writes every results
package, and a stand-in step looks at the file the moment the build would run it.

argh's Windows build printed more than a log may hold (clang-cl reads -Wall as every warning), and the
helper stopped it. v21 lets a build or dependency step run to its end and keeps the start and the end of
what it printed, saying how much was left out. A check still stops: what a check prints is compared.
The capture tests start a small Python program of our own; nothing of a project runs.
"""

import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

import standin_github as github
from test_remote_build import a_request, by_name
from test_switches_and_packages import packed

from mission_control_next import application as app
from mission_control_next.baseline_creation import planner
from mission_control_next.github import wire, worker
from mission_control_next.github.artifacts import read_archive

V21 = "native-more-projects-v21"
V19 = "native-larger-projects-v19"
SCRIPT = b"#!/bin/sh\necho kit\n"
NOT_A_SCRIPT = b"echo kit\n"  # a shell command, but nothing says what should run it
BUILD = (
    "cmake_minimum_required(VERSION 3.20)\nproject(kit C)\nadd_library(kit kit.c)\nenable_testing()\n"
    "add_executable(kit-test test.c)\ntarget_link_libraries(kit-test kit)\nadd_test(NAME basics COMMAND kit-test)\n"
)
FILES = {
    "CMakeLists.txt": BUILD.encode(),
    "kit.c": b"int kit(int n) { return n + 1; }\n",
    "test.c": b"int kit(int);\nint main(void) { return kit(0) == 1 ? 0 : 1; }\n",
    "tools/build": SCRIPT,
    "tools/plain.sh": NOT_A_SCRIPT,
    "tools/later": b"\n#!/bin/sh\n",  # "#!" must be the first two bytes
}
POSIX = os.name != "nt"


def may_run(path):
    return bool(path.stat().st_mode & stat.S_IXUSR)


class TheRelease(unittest.TestCase):
    def test_v21_v19_and_v18b_still_run_new_checks(self):
        # v21 was installed on 3 December and ran real checks, so it is kept as it was (v22 came after it).
        self.assertNotEqual(wire.WORKER_RELEASE, V21)
        self.assertIn(V21, worker.ARCHIVES)
        self.assertIn(V19, worker.ARCHIVES)
        # The v20 written beside v19 was never installed, so there is nothing of it to keep.
        self.assertNotIn("native-packages-kept-off-v20", worker.ARCHIVES)
        self.assertEqual(worker.archived_rules(V21).WORKER_RELEASE, V21)


@unittest.skipUnless(POSIX, "Windows has no mode that lets a file run")
class Scripts(unittest.TestCase):
    def test_only_a_file_that_starts_with_hash_bang_may_run(self):
        with github._worker(github.REPOSITORY["full_name"]) as (module, _), tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name, raw in FILES.items():
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_bytes(raw)
            self.assertEqual(module.mark_scripts(root, FILES), ["tools/build"])
            self.assertTrue(may_run(root / "tools/build"))
            for name in ("tools/plain.sh", "tools/later", "kit.c", "CMakeLists.txt"):
                with self.subTest(name):
                    self.assertFalse(may_run(root / name))

    def run_check(self):
        """A real request run by the helper's own code; the build step reports whether the script may run."""
        with tempfile.TemporaryDirectory() as folder:
            workspace = Path(folder)
            view = app.import_submission("kit.zip", packed(FILES), workspace=workspace)
            plan, selected = planner.proposal(
                workspace, view["project"]["id"], platform="linux-x64", target="windows-x64"
            )
        self.assertEqual(plan["missing_configuration"], [])
        seen = {}
        base = github.tests(["basics"])

        def script(argv, step, plan_):
            if step["phase"] == "build" and step["name"].endswith("build"):
                runs = sorted(Path(tempfile.gettempdir()).glob("standin-runner-*/work/source/tools/build"))
                seen["build"] = [may_run(path) for path in runs]
                seen["plain"] = [may_run(path.parent / "plain.sh") for path in runs]
            return base(argv, step, plan_)

        request = a_request(wire, selected, plan["configuration"], plan["checks"], wire.PLATFORMS["linux-x64"])
        archive, _ = github.produce(request, 46000000210, script, {})
        returned = read_archive(archive)
        return seen, wire.decode(returned["comparison.json"]), returned, request

    def test_the_helper_marks_the_script_before_the_build_runs(self):
        seen, report, returned, request = self.run_check()
        self.assertEqual(seen["build"], [True], "exactly one run, and its script may run")
        self.assertEqual(seen["plain"], [False])
        wire.verify_response(request, report, returned)
        self.assertEqual(report["environment"]["worker_release"], wire.WORKER_RELEASE)
        self.assertTrue(by_name(report["response"]["stages"]))


PRINTS = "import sys\nfor n in range(%d): sys.stdout.write('line %%06d %%s\\n' %% (n, 'é' * 40))\nsys.stdout.flush()\n"
LIMIT = 262144


class LongLogs(unittest.TestCase):
    def capture(self, lines, keep_going):
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            process = sys.modules["tools.ci.project_process"]
            return (
                process.capture([sys.executable, "-c", PRINTS % lines], seconds=60, limit=LIMIT, keep_going=keep_going),
                process,
            )

    def test_a_step_that_may_keep_going_runs_to_its_end_and_keeps_both_ends(self):
        result, _ = self.capture(8000, True)  # about 690 KB
        self.assertEqual(result["exit_code"], 0)
        self.assertIsNone(result["reason"])
        kept = result["stdout"]
        self.assertLessEqual(len(kept), LIMIT, "it still fits a log")
        text = kept.decode()  # whole lines and whole characters only
        lines = text.splitlines()
        self.assertTrue(lines[0].startswith("line 000000 "))
        self.assertTrue(lines[-1].startswith("line 007999 "))
        notes = [line for line in lines if line.startswith("[Portsmith left out ")]
        self.assertEqual(len(notes), 1)
        whole = "".join("line %06d %s\n" % (n, "é" * 40) for n in range(8000)).encode()
        left_out = int(notes[0].split()[3])
        self.assertEqual(left_out + len(kept) - len((notes[0] + "\n").encode()), len(whole))
        head, _, tail = text.partition(notes[0] + "\n")
        self.assertTrue(whole.startswith(head.encode()) and whole.endswith(tail.encode()))

    def test_without_it_too_much_output_still_stops_the_command(self):
        result, _ = self.capture(8000, False)
        self.assertEqual(result["reason"], "CLI_OUTPUT_LIMIT")
        self.assertEqual(len(result["stdout"]), LIMIT)

    def test_output_that_fits_is_kept_exactly(self):
        for keep_going in (True, False):
            with self.subTest(keep_going=keep_going):
                result, _ = self.capture(1000, keep_going)
                self.assertIsNone(result["reason"])
                self.assertEqual(
                    result["stdout"], "".join("line %06d %s\n" % (n, "é" * 40) for n in range(1000)).encode()
                )

    def test_only_build_and_dependency_steps_may_keep_going(self):
        with tempfile.TemporaryDirectory() as folder:
            workspace = Path(folder)
            view = app.import_submission("kit.zip", packed(FILES), workspace=workspace)
            plan, selected = planner.proposal(
                workspace, view["project"]["id"], platform="linux-x64", target="windows-x64"
            )
        seen = {}
        base = github.tests(["basics"])

        def script(argv, step, plan_):
            seen.setdefault(step["phase"], set()).add(step["keep_going"])
            return base(argv, step, plan_)

        request = a_request(wire, selected, plan["configuration"], plan["checks"], wire.PLATFORMS["linux-x64"])
        github.produce(request, 46000000211, script, {})
        self.assertEqual(seen["build"], {True})
        for phase, flags in seen.items():
            if phase not in ("build", "dependency"):
                with self.subTest(phase):
                    self.assertEqual(flags, {False})
        self.assertIn("check", seen)


if __name__ == "__main__":
    unittest.main()

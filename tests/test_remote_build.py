"""A whole check, including the build and tests on another machine, with GitHub played by a stand-in.

Portsmith never builds a project on this computer. It sends reviewed commands to GitHub, a runner
there carries them out, and Portsmith downloads the results and verifies them. These tests run
that whole exchange from memory (see standin_github.py): Portsmith's own GitHub code and the real
worker are used unchanged, and only the two outermost calls are replaced, the one that would
reach api.github.com and the one that would start a program.

They show what Portsmith does with a result, good or bad. Whether a real runner builds a real
project is a separate question that only a real remote run answers.
"""

import copy
import importlib.util
import io
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import patch
from zipfile import ZipFile

import standin_github as github
from test_whole_check import EXAMPLE, PERSON, STAND_IN_ACCOUNT, StandInModel, the_real_fix

from mission_control_next import application as app
from mission_control_next.github import artifacts
from mission_control_next.workflow.guided import journey, journey_execution

SOURCE = Path(__file__).resolve().parents[1] / "examples/thermal-drift-cpp/CMakeLists.txt"
TEST_NAMES = re.findall(r"add_test\(NAME ([a-z_0-9]+)", SOURCE.read_text())


def results(value):
    """(label, passed, number of tests) for every remote run a check has recorded."""
    rows = [row.get("document", row) for row in value.get("executions", [])]
    return [(row["label"], row["passed"], row.get("test_count")) for row in rows]


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
@unittest.skipUnless(
    importlib.util.find_spec("reportlab"),
    "a finished check writes a PDF report; needs the app's installed packages: run `python3 install/mission_control.py test`",
)
class RemoteBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """One check taken as far as "the fix is accepted, ready to test on the target".

        Every test below continues from a copy of this point, so the slow first half (baseline,
        inspection, proposal) happens once.
        """
        cls.patches = [
            patch("mission_control_next.ai.codex.connection.codex_binding", return_value=dict(STAND_IN_ACCOUNT)),
            patch(
                "mission_control_next.github.jobs.github_account.github_binding",
                side_effect=lambda workspace, binding: (binding, None),
            ),
        ]
        for one in cls.patches:
            one.start()
        cls.folder = tempfile.TemporaryDirectory()
        cls.ready = Path(cls.folder.name) / "ready"
        cls.ready.mkdir()
        app.initialize(cls.ready)
        binding = github.connect(cls.ready)
        project = app.import_submission(EXAMPLE.name, EXAMPLE.read_bytes(), "Thermal Drift", cls.ready, draft=True)
        started = app.start_journey(
            project["project"]["id"], "linux-x64", "linux-arm64", "", "codex", None, None, cls.ready
        )
        cls.run_id = started["root"]["id"]
        cls.client = github.StandInGitHub(cls.ready, binding, github.tests(TEST_NAMES))
        cls.model = StandInModel(the_real_fix)
        value = journey.decide(cls.ready, cls.run_id, started["decision_hash"], "baseline_capture", PERSON, defer=True)
        cls.after_decision = value["state"]["stage"]
        value = cls.advance(cls.ready, cls.client, cls.model)
        cls.after_baseline = value
        journey.decide(cls.ready, cls.run_id, value["decision_hash"], "apply", PERSON, defer=True)

    @classmethod
    def tearDownClass(cls):
        for one in cls.patches:
            one.stop()
        cls.folder.cleanup()

    @classmethod
    def advance(cls, workspace, client, model):
        def remote(workspace, root, value, token):
            return journey_execution.run(workspace, root, value, token=token, github=client)

        return journey.advance(workspace, cls.run_id, provider=model, token=Event(), remote=remote)

    def continue_from_ready(self, script=None, spoil=None, checksum_matches=True):
        """A private copy of the prepared check, with the target run about to be approved."""
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        workspace = Path(scratch.name) / "workspace"
        shutil.copytree(self.ready, workspace)
        client = github.StandInGitHub(workspace, self.client.binding, script or github.tests(TEST_NAMES))
        for kept in ("runs", "artifacts", "logs_by_run", "requests", "checksums"):
            setattr(client, kept, copy.deepcopy(getattr(self.client, kept)))
        client.dispatches = self.client.dispatches
        client.spoil, client.spoiled_checksum_matches = spoil, checksum_matches
        value = journey.status(workspace, self.run_id)
        journey.decide(workspace, self.run_id, value["decision_hash"], "test", PERSON, defer=True)
        return workspace, client, StandInModel(the_real_fix)

    # ----- the good path -----

    def test_the_baseline_is_built_and_tested_on_the_original_platform(self):
        self.assertEqual(self.after_decision, "baseline_running")
        self.assertEqual(results(self.after_baseline), [("Original baseline", True, len(TEST_NAMES))])
        self.assertEqual(self.after_baseline["state"]["stage"], "changes", "then a fix is proposed for review")
        request = self.client.requests[min(self.client.requests)]
        self.assertEqual((request["phase"], request["capture_plan"]["platform"]["cpu"]), ("original", "x86_64"))

    def test_an_accepted_fix_is_built_and_tested_on_the_target_and_the_check_completes(self):
        workspace, client, model = self.continue_from_ready()
        value = self.advance(workspace, client, model)
        self.assertEqual(value["state"]["stage"], "complete")
        self.assertEqual(
            results(value),
            [("Original baseline", True, len(TEST_NAMES)), ("Target tests", True, len(TEST_NAMES))],
        )
        target = client.requests[max(client.requests)]
        self.assertEqual((target["phase"], target["capture_plan"]["platform"]["cpu"]), ("target-check", "arm64"))
        self.assertEqual(client.dispatches, 2, "one run for the baseline and one for the target")

    def test_a_build_is_never_sent_twice(self):
        workspace, client, model = self.continue_from_ready()
        self.advance(workspace, client, model)
        self.advance(workspace, client, model)
        self.assertEqual(client.dispatches, 2)

    # ----- results that must not count as a pass -----

    def test_a_failing_test_on_the_target_is_recorded_as_failed_and_a_new_fix_is_asked_for(self):
        workspace, client, model = self.continue_from_ready(github.tests(TEST_NAMES, failing=["minus_one"]))
        with self.assertRaises(ValueError):
            # The stand-in model can only repeat its first fix, which Portsmith refuses as no change.
            self.advance(workspace, client, model)
        value = journey.status(workspace, self.run_id)
        self.assertIn(("Target tests", False, len(TEST_NAMES)), results(value))
        self.assertNotEqual(value["state"]["stage"], "complete")
        self.assertEqual(len(model.requests), 1, "the model was asked again after the failure")

    def test_a_failed_baseline_build_stops_the_check(self):
        with tempfile.TemporaryDirectory() as folder:
            workspace = Path(folder)
            app.initialize(workspace)
            binding = github.connect(workspace)
            project = app.import_submission(EXAMPLE.name, EXAMPLE.read_bytes(), "Thermal Drift", workspace, draft=True)
            started = app.start_journey(
                project["project"]["id"], "linux-x64", "linux-arm64", "", "codex", None, None, workspace
            )
            client = github.StandInGitHub(workspace, binding, github.tests(TEST_NAMES, build_fails=True))
            model = StandInModel(the_real_fix)
            run_id = started["root"]["id"]
            journey.decide(workspace, run_id, started["decision_hash"], "baseline_capture", PERSON, defer=True)

            def remote(workspace, root, value, token):
                return journey_execution.run(workspace, root, value, token=token, github=client)

            with self.assertRaises(ValueError) as stopped:
                journey.advance(workspace, run_id, provider=model, token=Event(), remote=remote)
            self.assertIn("did not pass", str(stopped.exception))
            self.assertEqual(results(journey.status(workspace, run_id)), [("Original baseline", False, 0)])
            self.assertEqual(model.requests, [], "no model is asked to fix a project whose baseline never built")

    # ----- results Portsmith must refuse -----

    def refused(self, spoil, saying, checksum_matches=True):
        workspace, client, model = self.continue_from_ready(spoil=spoil, checksum_matches=checksum_matches)
        with self.assertRaises(ValueError) as refusal:
            self.advance(workspace, client, model)
        self.assertIn(saying, str(refusal.exception))
        value = journey.status(workspace, self.run_id)
        self.assertEqual(results(value), [("Original baseline", True, len(TEST_NAMES))], "nothing was recorded")
        self.assertNotEqual(value["state"]["stage"], "complete")
        self.assertEqual(client.dispatches, 2, "and the build is not sent again")

    def test_a_run_that_leaves_no_results_is_not_a_result(self):
        self.refused(lambda archive: None, "without a final worker receipt")

    # ----- a run GitHub never started -----

    BILLING = (
        "The job was not started because recent account payments have failed or your spending limit "
        "needs to be increased."
    )

    def never_started(self, conclusion="failure", jobs=None, notes=None):
        """The target run, as GitHub reports one it gave no machine: no results and an empty log ZIP."""
        workspace, client, model = self.continue_from_ready(spoil=lambda archive: None)
        usual, asked = client.api, []
        stopped = dict(id=71, conclusion="failure", steps=[], runner_name="")
        skipped = dict(id=72, conclusion="skipped", steps=[], runner_name=None)

        def api(route, **options):
            asked.append(route)
            if route.endswith("/attempts/1/jobs?per_page=100"):
                return {"jobs": [stopped, skipped] if jobs is None else jobs}
            if route == "check-runs/71/annotations?per_page=10":
                if notes is ValueError:
                    raise ValueError("not available")
                return [dict(annotation_level="failure", message=self.BILLING)] if notes is None else notes
            if route.endswith("/attempts/1/logs"):
                empty = io.BytesIO()
                ZipFile(empty, "w").close()
                return empty.getvalue()
            answer = usual(route, **options)
            if isinstance(answer, dict) and "workflow_runs" in answer:
                return {"workflow_runs": [dict(run, conclusion=conclusion) for run in answer["workflow_runs"]]}
            return dict(answer, conclusion=conclusion) if re.fullmatch(r"actions/runs/\d+", route) else answer

        client.api = api
        return workspace, client, model, asked

    def stopped_by(self, workspace, client, model):
        with self.assertRaises(ValueError) as stopped:
            self.advance(workspace, client, model)
        value = journey.status(workspace, self.run_id)
        self.assertEqual(results(value), [("Original baseline", True, len(TEST_NAMES))], "nothing was recorded")
        self.assertEqual(client.dispatches, 2, "and the build is not sent again")
        return str(stopped.exception)

    def test_a_build_github_never_started_gives_githubs_reason(self):
        workspace, client, model, asked = self.never_started()
        said = self.stopped_by(workspace, client, model)
        self.assertIn("GitHub did not start this build", said)
        self.assertIn(f"GitHub says: “{self.BILLING}” Checking this run again", said)
        self.assertIn("start a new check", said)
        self.assertFalse([route for route in asked if route.endswith("/logs")], "there is no log to read")

    def test_githubs_words_are_kept_short_and_on_one_line(self):
        long = "First\nsecond\x1b[31m\u202e " + "x" * 900
        workspace, client, model, _ = self.never_started(notes=[dict(annotation_level="failure", message=long)])
        said = self.stopped_by(workspace, client, model)
        self.assertIn("First second", said)
        self.assertTrue(said.isprintable())
        self.assertLess(len(said), 700)

    def test_no_reason_is_made_up(self):
        for notes in ([], [dict(annotation_level="warning", message="Something else")]):
            with self.subTest(notes):
                workspace, client, model, _ = self.never_started(notes=notes)
                self.assertIn("GitHub gave no reason.", self.stopped_by(workspace, client, model))

    def test_a_failed_run_that_did_start_is_not_called_not_started(self):
        ran = dict(id=71, conclusion="failure", steps=[dict(number=1)], runner_name="")
        given = dict(id=71, conclusion="failure", steps=[], runner_name="GitHub Actions 7")
        later = [dict(id=71, conclusion="failure", steps=[], runner_name=""), dict(id=72, steps=[dict(number=1)])]
        for jobs in ([ran], [given], later, []):
            with self.subTest(jobs):
                workspace, client, model, _ = self.never_started(jobs=jobs)
                self.assertIn("without a final worker receipt", self.stopped_by(workspace, client, model))

    def test_when_githubs_reason_cannot_be_read_the_run_is_reported_as_before(self):
        workspace, client, model, _ = self.never_started(notes=ValueError)
        self.assertIn("without a final worker receipt", self.stopped_by(workspace, client, model))

    def test_a_build_cancelled_before_it_started_finishes_cancelling(self):
        workspace, client, model, _ = self.never_started(conclusion="cancelled")
        self.advance(workspace, client, model)
        self.assertEqual(journey.status(workspace, self.run_id)["state"]["stage"], "canceled")

    def test_an_empty_zip_is_not_called_too_large(self):
        def archive(count):
            raw = io.BytesIO()
            with ZipFile(raw, "w") as packed:
                for number in range(count):
                    packed.writestr("f%d" % number, b"")
            return raw.getvalue()

        with self.assertRaisesRegex(artifacts.EmptyArchive, "empty ZIP"):
            artifacts.read_archive(archive(0))
        with self.assertRaisesRegex(ValueError, "entry count exceeds its bound"):
            artifacts.read_archive(archive(artifacts.ENTRIES + 1))
        self.assertEqual(len(artifacts.read_archive(archive(artifacts.ENTRIES))), artifacts.ENTRIES)

    def test_a_results_package_with_an_edited_test_output_is_refused(self):
        def edit(files):
            report = json.loads(files["comparison.json"])
            report["response"]["stages"][-1]["stdout"] += "100% tests passed"
            files["comparison.json"] = json.dumps(report).encode()

        self.refused(lambda archive: github.rewrite(archive, edit), "differs from its reviewed request")

    def test_a_results_package_with_a_swapped_program_is_refused(self):
        def swap(files):
            built = next(name for name in files if name.startswith("retained/build/"))
            files[built] = b"a different program"

        self.refused(lambda archive: github.rewrite(archive, swap), "manifest changed")

    def test_a_download_that_does_not_match_githubs_checksum_is_refused(self):
        def damage(files):
            built = next(name for name in files if name.startswith("retained/build/"))
            files[built] += b"\0"

        self.refused(lambda archive: github.rewrite(archive, damage), "GitHub's digest", checksum_matches=False)


if __name__ == "__main__":
    unittest.main()


class RemoteBuildWithNoModel(unittest.TestCase):
    """A check run with no model at all: built on the original machine, then on the target."""

    def setUp(self):
        self.patches = [
            patch(
                "mission_control_next.github.jobs.github_account.github_binding",
                side_effect=lambda workspace, binding: (binding, None),
            ),
        ]
        for one in self.patches:
            one.start()
            self.addCleanup(one.stop)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.workspace = Path(folder.name)
        app.initialize(self.workspace)
        self.binding = github.connect(self.workspace)
        project = app.import_submission(EXAMPLE.name, EXAMPLE.read_bytes(), "Thermal Drift", self.workspace, draft=True)
        started = app.start_journey(
            project["project"]["id"], "linux-x64", "linux-arm64", "", "codex", None, None, self.workspace
        )
        self.run_id = started["root"]["id"]
        self.decide("baseline_capture", options={"inspect_only": True})

    def decide(self, decision, options=None):
        value = journey.status(self.workspace, self.run_id)
        return journey.decide(
            self.workspace, self.run_id, value["decision_hash"], decision, PERSON, options=options, defer=True
        )

    def advance(self, client):
        def remote(workspace, root, value, token):
            return journey_execution.run(workspace, root, value, token=token, github=client)

        def no_model(*a, **k):
            raise AssertionError("no model may be asked in a check that has none")

        model = StandInModel(no_model)
        value = journey.advance(self.workspace, self.run_id, provider=model, token=Event(), remote=remote)
        self.assertEqual(model.requests, [])
        return value

    def test_a_target_failure_is_said_plainly_when_no_model_is_connected(self):
        passing = github.StandInGitHub(self.workspace, self.binding, github.tests(TEST_NAMES))
        value = self.advance(passing)
        self.assertEqual((value["state"]["stage"], value["state"]["resume_stage"]), ("attention", "provider_selection"))
        self.assertIn("Local inspection finished", value["state"]["message"])
        self.decide("keep_after_analysis")
        self.decide("test")
        failing = github.StandInGitHub(self.workspace, self.binding, github.tests(TEST_NAMES, failing=["minus_one"]))
        for kept in ("runs", "artifacts", "logs_by_run", "requests", "checksums"):
            setattr(failing, kept, copy.deepcopy(getattr(passing, kept)))
        failing.dispatches = passing.dispatches
        value = self.advance(failing)
        self.assertEqual(
            results(value), [("Original baseline", True, len(TEST_NAMES)), ("Target tests", False, len(TEST_NAMES))]
        )
        self.assertEqual((value["state"]["stage"], value["state"]["resume_stage"]), ("attention", "provider_selection"))
        # Until 5 December 2026 this said "The target failed". It now names the test (why_stopped.py).
        self.assertTrue(
            value["state"]["message"].startswith("1 of 6 tests failed on the target: minus_one. "),
            value["state"]["message"],
        )
        self.assertTrue(value["state"]["previous_downloads"], "the failed run's report stays available")


def bigger_than_the_start_message():
    """Thermal Drift with 90 extra headers: about 150 KB in 115 files, six times the old limit."""
    import io
    import zipfile

    buffer = io.BytesIO()
    with zipfile.ZipFile(EXAMPLE) as small, zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as bigger:
        for item in small.infolist():
            bigger.writestr(item, small.read(item))
        for number in range(90):
            text = "// table %d\n" % number + "".join(
                "// row %04d of padding for a project of real size\n" % i for i in range(30)
            )
            bigger.writestr("thermal-drift-cpp/include/tables/table_%02d.hpp" % number, text + "#pragma once\n")
    return buffer.getvalue()


class ProjectsOfRealSize(unittest.TestCase):
    """A project too big for GitHub's start message is uploaded first and fetched by its fingerprint."""

    def setUp(self):
        account = patch(
            "mission_control_next.github.jobs.github_account.github_binding",
            side_effect=lambda workspace, binding: (binding, None),
        )
        account.start()
        self.addCleanup(account.stop)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.workspace = Path(folder.name)
        app.initialize(self.workspace)
        self.binding = github.connect(self.workspace)

    def baseline(self, name, raw):
        project = app.import_submission(name, raw, "Sized project", self.workspace, draft=True)["project"]["id"]
        started = app.start_journey(project, "linux-x64", "linux-arm64", "", "codex", None, None, self.workspace)
        run_id = started["root"]["id"]
        journey.decide(
            self.workspace,
            run_id,
            started["decision_hash"],
            "baseline_capture",
            PERSON,
            options={"inspect_only": True},
            defer=True,
        )
        client = github.StandInGitHub(self.workspace, self.binding, github.tests(TEST_NAMES))

        def remote(workspace, root, value, token):
            return journey_execution.run(workspace, root, value, token=token, github=client)

        value = journey.advance(self.workspace, run_id, provider=StandInModel(None), token=Event(), remote=remote)
        return value, client

    def test_a_small_project_still_travels_in_the_start_message(self):
        value, client = self.baseline(EXAMPLE.name, EXAMPLE.read_bytes())
        self.assertEqual(results(value), [("Original baseline", True, len(TEST_NAMES))])
        self.assertEqual((client.fetches, client.blobs, client.refs), (0, {}, {}), "nothing was uploaded")

    def test_a_project_of_real_size_is_uploaded_built_and_then_removed(self):
        value, client = self.baseline("thermal-drift-bigger.zip", bigger_than_the_start_message())
        self.assertEqual(results(value), [("Original baseline", True, len(TEST_NAMES))])
        request = client.requests[min(client.requests)]
        files = request["capture_plan"]["runner"]["source_files"]
        self.assertGreater(len(files), 64, "more files than the old limit allowed")
        self.assertGreater(sum(len(text) for text in files.values()) * 3 // 4, 100_000, "several times the old 24 KiB")
        self.assertEqual(client.fetches, 1, "the worker fetched the uploaded request")
        self.assertLess(client.messages[0], 1000, "the start message carried only where it is and its fingerprint")
        self.assertEqual(len(client.blobs), 1)
        self.assertEqual(client.refs, {}, "the uploaded copy was removed once the results were collected")

    def uploaded(self, change):
        """A big request as the worker would receive it, with the uploaded file altered by `change`."""
        import base64
        import io
        import json
        import os

        request = {"review_sha256": "0" * 64, "padding": "x" * 100_000}
        packed = github.wire.packed(request)
        carried = github.wire.reference("a" * 40, packed)
        stored = change(packed)

        def github_answers(asked, timeout=None):
            answer = {"encoding": "base64", "size": len(stored), "content": base64.b64encode(stored).decode()}
            return io.BytesIO(json.dumps(answer).encode())

        message = base64.b64encode(github.wire.encode(carried)).decode()
        with github._worker("owner/repo") as (module, folder):
            module.FETCHED = folder / "reviewed-request.bin"
            with patch.dict(os.environ, {"REQUEST_BASE64": message, "GH_TOKEN": "stand-in"}):
                with patch("urllib.request.urlopen", github_answers):
                    return module.reviewed_request(), request

    def test_the_worker_reads_back_exactly_what_was_uploaded(self):
        read, sent = self.uploaded(lambda packed: packed)
        self.assertEqual(read, sent)

    def test_the_worker_refuses_an_uploaded_request_that_was_altered(self):
        for change in (lambda p: p[:-1] + bytes([p[-1] ^ 1]), lambda p: p + b"extra", lambda p: p[:50]):
            with self.assertRaises(ValueError):
                self.uploaded(change)

    def test_the_app_and_the_worker_hold_the_same_limits(self):
        with github._worker("owner/repo") as (module, _):
            worker_side = module.ci
            for name in (
                "LIMITS",
                "SOURCE_FILES",
                "SOURCE_FILE_BYTES",
                "SOURCE_UNITS",
                "SOURCE_UNITS_TEXT",
                "INLINE_REQUEST",
                "REFERENCE_BYTES",
                "REQUEST_BYTES",
                "WORKER_RELEASE",
            ):
                self.assertEqual(getattr(github.wire, name), getattr(worker_side, name), name)

    def test_too_much_source_is_refused_before_anything_is_sent(self):
        too_many = {"src/f%04d.c" % i: b"int x;\n" for i in range(github.wire.SOURCE_FILES + 1)}
        one_too_large = {"src/big.c": b"/" * (github.wire.SOURCE_FILE_BYTES + 1)}
        for files in (too_many, one_too_large):
            with self.assertRaises(ValueError) as refused:
                github.wire.source_files(files)
            self.assertIn("at most 4000 files, 2 MiB a file and 16 MiB in all", str(refused.exception))

    def test_builds_recorded_before_logs_could_be_longer_keep_their_limits(self):
        from mission_control_next.github import worker

        for release in ("native-large-source-v12", "native-library-tests-v13"):
            earlier = worker.bundle("owner/repo", release=release)["backend/app/project_ci.py"].decode()
            self.assertIn("output_bytes=16384", earlier, release)
        self.assertIn(
            (16384, 4 * 1048576),
            [(caps["output_bytes"], caps["source_bytes"]) for caps in github.wire.EARLIER_LIMITS],
        )
        self.assertGreater(github.wire.LIMITS["output_bytes"], 16384)

    def test_builds_recorded_with_the_earlier_worker_keep_their_limits(self):
        from mission_control_next.github import worker

        earlier = worker.bundle("owner/repo", release="native-longer-limits-v11")["backend/app/project_ci.py"].decode()
        self.assertIn("source_bytes=24576", earlier)
        self.assertEqual(github.wire.EARLIER_LIMITS[0]["source_bytes"], 24576)
        self.assertEqual(github.wire.EARLIER_LIMITS[0]["build_seconds"], 180)


# ----- build helper v16: clang-cl for Windows CMake projects, and one pinned CMake everywhere -----

ENABLE_WARNINGS = """function(enable_warnings target)
  if(MSVC)
    target_compile_definitions(${target} PRIVATE _CRT_SECURE_NO_WARNINGS)
    target_compile_options(${target} PRIVATE /W4)
  elseif("${CMAKE_C_COMPILER_ID}" STREQUAL "Clang")
    target_compile_options(${target} PRIVATE -Wall -Wextra -Wpedantic -Werror)
  endif()
endfunction()
"""
# Shaped like cwalk: its own Windows settings sit behind if(MSVC), its Unix ones turn warnings into errors.
LIKE_CWALK = {
    "CMakeLists.txt": b"cmake_minimum_required(VERSION 3.9.2)\nproject(cwalk C)\n"
    b"include(cmake/EnableWarnings.cmake)\nadd_executable(cwalk_demo src/cwalk.c src/demo.c)\n"
    b"enable_warnings(cwalk_demo)\nenable_testing()\nadd_test(NAME demo COMMAND cwalk_demo)\n",
    "cmake/EnableWarnings.cmake": ENABLE_WARNINGS.encode(),
    "src/cwalk.c": b"#include <string.h>\nvoid copy(char *to, const char *from) { strcpy(to, from); }\n",
    "src/demo.c": b"int main(void) { return 0; }\n",
}
LIKE_CPP = {
    "CMakeLists.txt": b"cmake_minimum_required(VERSION 3.20)\nproject(t CXX)\nadd_executable(t src/main.cpp src/lib.cpp)\n",
    "src/main.cpp": b"int main() { return 0; }\n",
    "src/lib.cpp": b"int f() { return 1; }\n",
}
WITH_VCPKG = {
    "CMakeLists.txt": b"cmake_minimum_required(VERSION 3.20)\nproject(greeter CXX)\n"
    b"find_package(fmt CONFIG REQUIRED)\nadd_executable(greeter src/main.cpp)\n",
    "src/main.cpp": b"int main() { return 0; }\n",
    "vcpkg.json": json.dumps({"name": "greeter", "dependencies": ["fmt"], "builtin-baseline": "a" * 40}).encode(),
}
WITH_CONAN = {
    "CMakeLists.txt": WITH_VCPKG["CMakeLists.txt"],
    "src/main.cpp": b"int main() { return 0; }\n",
    "conanfile.txt": b"[requires]\nfmt/10.2.1\n\n[generators]\nCMakeDeps\nCMakeToolchain\n",
}
DIRECT = {"main.c": b"int main(void) { return 0; }\n", "util.c": b"int u(void) { return 0; }\n"}
RUN = [{"name": "run", "command": ["{program}", "--x"], "inputs": {"stdin": "hi"}, "behavior": "runs"}]
SUITE = [{"name": "suite", "command": ["{ctest}"], "inputs": {"stdin": ""}, "behavior": "the project's tests"}]
V15 = "native-build-links-v15"
# The fingerprints build helper v15 was published with (worker_provenance.json before v16).
V15_FINGERPRINTS = {
    "backend/app/project_ci.py": "22191b4ade7924e54d8c45c1914153960765ffb5c1094e8a5989832123ea4b4e",
    "backend/app/project_execution_data.py": "d04fd13af72528a4bb62ab44c480287cade6a571fbb074bb0f69a0494426d43f",
    "backend/app/project_suite.py": "d99907f6631025f82fc1b7f3445749ac86e166ea348820d4970bc36f55de1f0f",
    "backend/app/worker_data.py": "dafbdbe5affdb5cf0a65cdd98a3df558270990a2790e4fb87b4de6e62f1e5c52",
    "tools/ci/project_execution.py": "6b6055be97b83ff2ee3b8a7f1001b629d8ca20f401698e8084f36928c5f270b8",
    ".github/workflows/byteorder-repaired-build.yml": "90a3d3593e68a5587a9a64a3dac33a96946d24b23003f5abede7868381806c1a",
    "tools/ci/project_process.py": "67abfdab31eb04757d107fa3e3c33b1da9e4774a8f845a25f623356fa2a6f1d9",
}


def config_for(files, **changes):
    value = github.wire.inspect(files)["config"]
    value["build"].update(changes.pop("build", {}))
    value.update(changes)
    return value


def fixtures():
    """(label, files, configuration, checks): the kinds of project a plan can hold."""
    import base64

    harness = {
        "name": "h1",
        "files": {"t/h.c": base64.b64encode(b"int main(void) { return 0; }\n").decode()},
        "sources": ["src/cwalk.c"],
        "include_dirs": ["."],
    }
    modes = [
        {"name": "debug", "optimization": "O0", "sanitizers": ["undefined"]},
        {"name": "fast", "optimization": "O2", "sanitizers": []},
    ]
    by_mode = [dict(RUN[0], mode="debug"), dict(RUN[0], name="run2", mode="fast")]
    return [
        ("cmake-c-ctest", LIKE_CWALK, config_for(LIKE_CWALK), SUITE + RUN),
        (
            "cmake-c-harness",
            LIKE_CWALK,
            config_for(
                LIKE_CWALK,
                build={"definitions": ["FOO=1"], "options": ["WALK_TESTS=ON"]},
                test_harnesses=[harness],
            ),
            RUN + [{"name": "h", "command": ["{harness:h1}"], "inputs": {"stdin": ""}, "behavior": "h"}],
        ),
        ("cmake-cpp-modes", LIKE_CPP, config_for(LIKE_CPP, test_harnesses=[], build_modes=modes), by_mode),
        ("cmake-cpp-plain", LIKE_CPP, config_for(LIKE_CPP, sanitizers=[]), RUN),
        ("vcpkg", WITH_VCPKG, config_for(WITH_VCPKG), RUN),
        ("conan", WITH_CONAN, config_for(WITH_CONAN), RUN),
        ("direct", DIRECT, config_for(DIRECT, build={"sources": ["main.c", "util.c"]}), RUN),
    ]


def released(name):
    """The shipped protocol of an archived build helper, loaded the way a saved run is checked."""
    from mission_control_next.github import worker
    from mission_control_next.storage.identities import sha256

    files = worker.bundle(github.REPOSITORY["full_name"], release=name)
    binding = {"repository": dict(github.REPOSITORY), "worker": {"files": {n: sha256(r) for n, r in files.items()}}}
    return worker.protocol(binding)


def a_request(protocol, files, config, checks, platform):
    """An original-platform request as journey_execution makes one, from a given helper's protocol."""
    import time
    from uuid import uuid4

    wire = github.wire
    now, revision = int(time.time()), uuid4().hex
    source = wire.identity(wire.manifest(files))
    plan = dict(
        id=uuid4().hex,
        revision=revision,
        execution_source_revision=revision,
        original_revision=revision,
        source_sha256=source,
        current_source_sha256=source,
        original_source_sha256=source,
        manifest=wire.manifest(files),
        checks=checks,
        platform=platform,
        nonce=uuid4().hex,
        mode="original",
        created_at=now,
        expires_at=now + 900,
    )
    plan["runner"] = protocol.describe(files, checks, platform, plan["nonce"], config)
    return protocol.request(plan, github.WORKER_COMMIT, "original", repository=github.REPOSITORY["full_name"])


def by_name(commands):
    return {step["name"]: step["argv"] for step in commands}


class WindowsBuildsWithClangCl(unittest.TestCase):
    """Build helper v16: a Windows CMake project is configured with clang-cl, so CMake sets MSVC."""

    wire = github.wire

    def test_a_windows_cmake_project_is_configured_with_clang_cl(self):
        for key in ("windows-x64", "windows-arm64"):
            for label, files, config, checks in fixtures()[:4]:
                with self.subTest(platform=key, project=label):
                    platform = self.wire.PLATFORMS[key]
                    commands = self.wire.steps(files, config, checks, platform, "original")
                    configure = next(s["argv"] for s in commands if s["name"].endswith("configure"))
                    self.assertIn("-DCMAKE_C_COMPILER=clang-cl", configure)
                    self.assertIn("-DCMAKE_CXX_COMPILER=clang-cl", configure)
                    flags = [a for a in configure if a.startswith("-DCMAKE_") and "_FLAGS" in a]
                    self.assertTrue(flags and all(a.split("=", 1)[0].endswith("_FLAGS_INIT") for a in flags), flags)
                    words = " ".join(flags).split()
                    # clang-cl reads -Wall as -Weverything; with a project's /WX that would break its build.
                    self.assertNotIn("-Wall", words)
                    self.assertIn("/W4", words)
                    self.assertFalse({"-O0", "-O2"} & set(words), "clang-cl ignores -O0; it takes /Od and /O2")
                    if config.get("build_modes") is None and config["sanitizers"]:
                        self.assertIn("-fsanitize=undefined", words)
                        self.assertIn("-fno-sanitize-recover=all", words)
                    self.assertIn("-DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded", configure)
                    for step in commands:
                        if step["name"].startswith("harness-build-"):
                            self.assertEqual(step["argv"][0], "clang", "a harness is a direct compile, as before")
                    toolchain = self.wire.describe(files, checks, platform, "0" * 32, config)["toolchain"]
                    self.assertEqual(toolchain["driver"], "clang-cl")
                    self.assertIn(["clang-cl", "--version"], toolchain["commands"])

    def test_build_modes_under_clang_cl_use_its_own_optimization_words(self):
        _, files, config, checks = fixtures()[2]
        commands = self.wire.steps(files, config, checks, self.wire.PLATFORMS["windows-x64"], "original")
        named = by_name(commands)
        self.assertTrue(any(a.startswith("-DCMAKE_CXX_FLAGS_INIT=/Od ") for a in named["debug-configure"]))
        self.assertTrue(any(a.startswith("-DCMAKE_CXX_FLAGS_INIT=/O2 ") for a in named["fast-configure"]))

    def test_linux_and_macos_steps_are_exactly_those_of_v15(self):
        earlier = released(V15)
        self.assertEqual(earlier.WORKER_RELEASE, V15)
        for label, files, config, checks in fixtures():
            for key, platform in self.wire.PLATFORMS.items():
                # Projects with vcpkg or Conan, and direct builds, keep clang on Windows too.
                if key.startswith("windows") and label.startswith("cmake-"):
                    continue
                # v15 knows no platform that is built on another's machine: 32-bit Linux came with v31.
                if key in self.wire.BUILT_ON:
                    continue
                for phase in self.wire.PHASES:
                    with self.subTest(project=label, platform=key, phase=phase):
                        self.assertEqual(
                            self.wire.steps(files, config, checks, platform, phase),
                            earlier.steps(files, config, checks, platform, phase),
                        )

    def test_windows_projects_with_vcpkg_or_conan_keep_clang(self):
        for label, files, config, checks in fixtures()[4:6]:
            for key in ("windows-x64", "windows-arm64"):
                with self.subTest(project=label, platform=key):
                    platform = self.wire.PLATFORMS[key]
                    configure = by_name(self.wire.steps(files, config, checks, platform, "original"))["configure"]
                    self.assertIn("-DCMAKE_C_COMPILER=clang", configure)
                    self.assertIn("-DCMAKE_CXX_COMPILER=clang++", configure)
                    self.assertNotIn("-DCMAKE_C_COMPILER=clang-cl", configure)
                    toolchain = self.wire.describe(files, checks, platform, "0" * 32, config)["toolchain"]
                    self.assertEqual(toolchain["driver"], "clang")
                    self.assertNotIn(["clang-cl", "--version"], toolchain["commands"])
        profile = self.wire.conan_profile(self.wire.PLATFORMS["windows-x64"], fixtures()[5][2], 20)
        self.assertIn('{"c":"clang","cpp":"clang++"}', profile, "the Conan profile still names clang")

    def test_the_app_and_the_worker_plan_the_same_commands(self):
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            worker_side = module.ci
            self.assertEqual(worker_side.CMAKE_VERSION, self.wire.CMAKE_VERSION)
            for label, files, config, checks in fixtures():
                for key, platform in self.wire.PLATFORMS.items():
                    for phase in self.wire.PHASES:
                        with self.subTest(project=label, platform=key, phase=phase):
                            ours = planned(self.wire.steps, files, config, checks, platform, phase)
                            # Only a 32-bit build of a project with outside libraries is refused (v31), and
                            # both sides refuse it in the same words.
                            self.assertTrue(
                                isinstance(ours, list) or (key in self.wire.BUILT_ON and label in ("vcpkg", "conan")),
                                ours,
                            )
                            self.assertEqual(ours, planned(worker_side.steps, files, config, checks, platform, phase))
                    if key in self.wire.RUNNERS:
                        self.assertEqual(
                            planned(self.wire.describe, files, checks, platform, "0" * 32, config),
                            planned(worker_side.describe, files, checks, platform, "0" * 32, config),
                        )


def planned(ask, *given):
    """What one side plans, or the words it refuses with."""
    try:
        return ask(*given)
    except ValueError as refused:
        return str(refused)


class OnePinnedCMake(unittest.TestCase):
    wire = github.wire

    def test_every_platform_names_the_pinned_cmake(self):
        self.assertRegex(self.wire.CMAKE_VERSION, r"^3\.31\.\d+$", "CMake 4 refuses projects older than CMake 3.5")
        for label, files, config, checks in fixtures():
            for key in self.wire.RUNNERS:
                with self.subTest(project=label, platform=key):
                    toolchain = self.wire.describe(files, checks, self.wire.PLATFORMS[key], "0" * 32, config)[
                        "toolchain"
                    ]
                    self.assertEqual(toolchain["cmake"], self.wire.CMAKE_VERSION)
                    self.assertIn(["cmake", "--version"], toolchain["commands"])
                    self.assertIn(["ctest", "--version"], toolchain["commands"])

    def test_the_build_helper_installs_that_cmake_on_every_runner_before_the_build(self):
        from mission_control_next.github import worker

        text = worker.bundle(github.REPOSITORY["full_name"])[self.wire.WORKFLOW].decode()
        pin = "cmake==" + self.wire.CMAKE_VERSION + " --hash=sha256:"
        installs = [m.start() for m in re.finditer(r"- name: Install the pinned CMake", text)]
        runs = [m.start() for m in re.finditer(r"project_execution\.py run", text)]
        self.assertEqual(len(installs), 2, "one install for Windows runners, one for the others")
        conditions = re.findall(r"- name: Install the pinned CMake\n +if: (.+)\n", text)
        self.assertEqual(sorted(conditions), ["runner.os != 'Windows'", "runner.os == 'Windows'"], "every runner")
        for start, end in zip(installs, installs[1:] + [min(runs)]):
            self.assertIn(pin, text[start:end], "each install takes the pinned CMake, checked by fingerprint")
            self.assertIn("GITHUB_PATH", text[start:end], "and puts it on PATH")
        self.assertLess(max(installs), min(runs), "CMake is installed before the build")
        self.assertLess(text.index("Configure native Windows SDK and LLVM"), min(installs), "and after the SDK")
        self.assertEqual(text.count(pin), 2)
        self.assertEqual(text.count("--require-hashes"), 2)
        line = text[text.index(pin) :].split("'", 1)[0]
        self.assertEqual(len(re.findall(r"--hash=sha256:[0-9a-f]{64}\b", line)), 6, "one per wheel the runners use")

    def test_the_worker_refuses_a_cmake_other_than_the_pinned_one(self):
        _, files, config, checks = fixtures()[3]
        request = a_request(self.wire, files, config, checks, self.wire.PLATFORMS["linux-x64"])
        real = github._tool_answer

        def unpinned(argv, plan):
            if argv[0] == "cmake":
                return github.Outcome(stdout=b"cmake version 4.1.2\n")
            return real(argv, plan)

        with patch.object(github, "_tool_answer", unpinned), self.assertRaises(ValueError) as refused:
            github.produce(request, 46000000001, github.tests([]), {})
        self.assertIn("pinned CMake", str(refused.exception))


class AWindowsRunThroughTheRealWorker(unittest.TestCase):
    """The real v16 worker carries out a Windows clang-cl request, with GitHub and the tools played."""

    wire = github.wire

    def run_windows(self, files, config, checks):
        import io
        import zipfile

        request = a_request(self.wire, files, config, checks, self.wire.PLATFORMS["windows-x64"])
        archive, _ = github.produce(request, 46000000002, github.tests([]), {})
        with zipfile.ZipFile(io.BytesIO(archive)) as package:
            files_back = {name: package.read(name) for name in package.namelist()}
        report = json.loads(files_back["comparison.json"])
        self.wire.verify_response(request, report, files_back)
        return request, report

    def test_the_worker_builds_with_clang_cl_and_records_the_tools_it_used(self):
        _, files, config, checks = fixtures()[0]
        request, report = self.run_windows(files, config, [RUN[0]])
        stages = by_name(report["response"]["stages"])
        self.assertIn("-DCMAKE_C_COMPILER=clang-cl", stages["configure"])
        environment = report["environment"]
        self.assertEqual(environment["worker_release"], "native-linux-32-bit-v31")
        self.assertEqual((environment["cmake_pin"], environment["driver"]), (self.wire.CMAKE_VERSION, "clang-cl"))
        for tool in ("clang", "clang++", "clang-cl", "cmake", "ctest"):
            self.assertIn(tool, environment["tools"])
        self.assertTrue(environment["tools"]["cmake"]["version"].startswith("cmake version " + self.wire.CMAKE_VERSION))

    def test_a_project_with_vcpkg_on_windows_is_run_with_clang(self):
        _, files, config, _ = fixtures()[4]
        request, report = self.run_windows(files, config, RUN)
        self.assertIn("-DCMAKE_C_COMPILER=clang", by_name(report["response"]["stages"])["configure"])
        environment = report["environment"]
        self.assertEqual((environment["driver"], environment["clang_runtime_libpath"]), ("clang", []))
        self.assertNotIn("clang-cl", environment["tools"])


class SavedRunsFromEarlierHelpers(unittest.TestCase):
    """A request made for an earlier helper keeps its own commands and is checked against that helper's code."""

    wire = github.wire

    def test_the_v15_archive_is_exactly_what_v15_was_published_as(self):
        from mission_control_next.github import worker
        from mission_control_next.storage.identities import sha256

        self.assertEqual(worker.ARCHIVES[V15], "worker_build_links_v15.zip")
        files = worker.bundle("owner/repo", release=V15)
        self.assertIn(b"WORKER_RELEASE = 'native-build-links-v15'", files["backend/app/project_ci.py"])
        rendered = files["backend/app/project_ci.py"].replace(b"owner/repo", b"__EXECUTION_REPOSITORY__")
        self.assertEqual(sha256(rendered), V15_FINGERPRINTS["backend/app/project_ci.py"])
        for name, digest in V15_FINGERPRINTS.items():
            if name != "backend/app/project_ci.py":
                self.assertEqual(sha256(files[name]), digest, name)

    def test_the_recorded_fingerprints_are_those_of_the_current_helper_files(self):
        from mission_control_next.github import worker
        from mission_control_next.storage.identities import sha256

        folder = Path(worker.__file__).parent
        recorded = json.loads((folder / "worker_provenance.json").read_text())
        for name, digest in recorded.items():
            on_disk = self.wire.WORKFLOW if name == "tools/ci/project_execution.workflow.yml" else name
            with self.subTest(name):
                self.assertEqual(sha256((folder / "worker_template" / on_disk).read_bytes()), digest)
        self.assertNotEqual(recorded["backend/app/project_ci.py"], V15_FINGERPRINTS["backend/app/project_ci.py"])

    def test_every_earlier_release_is_still_accepted(self):
        import inspect

        from mission_control_next.github import worker

        allowed = set(re.findall(r'"(native-[a-z0-9-]+-v\d+[a-z]?)"', inspect.getsource(journey_execution.prepare)))
        self.assertIn(V15, allowed)
        for release in worker.ARCHIVES:
            with self.subTest(release):
                protocol = released(release)
                number = int(re.search(r"-v(\d+)[a-z]?$", release)[1])
                if number >= 8:
                    self.assertEqual(protocol.WORKER_RELEASE, release)
                    self.assertIn(release, allowed, "a saved run's helper is still allowed for new checks")
        self.assertEqual(self.wire.WORKER_RELEASE, "native-linux-32-bit-v31")
        self.assertNotIn(self.wire.WORKER_RELEASE, worker.ARCHIVES)

    def test_a_windows_request_made_for_v15_keeps_clang_and_still_verifies(self):
        earlier = released(V15)
        _, files, config, checks = fixtures()[0]
        request = a_request(earlier, files, config, checks, self.wire.PLATFORMS["windows-x64"])
        self.assertNotIn("cmake", request["capture_plan"]["runner"]["toolchain"])
        self.assertEqual(self.wire.validate(request), files, "the current app still reads it")
        commands = self.wire.approved_steps(request)
        self.assertEqual(commands, earlier.approved_steps(request))
        self.assertIn("-DCMAKE_C_COMPILER=clang", by_name(commands)["configure"])

    def test_the_new_helper_does_not_run_a_request_made_for_an_earlier_one(self):
        earlier = released(V15)
        _, files, config, checks = fixtures()[3]
        request = a_request(earlier, files, config, checks, self.wire.PLATFORMS["linux-x64"])
        with self.assertRaises(ValueError) as refused:
            github.produce(request, 46000000003, github.tests([]), {})
        self.assertIn("earlier build helper", str(refused.exception))

    def test_a_request_cannot_claim_the_earlier_form_with_a_new_toolchain_mixed_in(self):
        _, files, config, checks = fixtures()[0]
        request = a_request(self.wire, files, config, checks, self.wire.PLATFORMS["windows-x64"])
        forged = copy.deepcopy(request)
        forged["capture_plan"]["runner"]["toolchain"]["driver"] = "clang"
        with self.assertRaises(ValueError):
            self.wire.validate(forged)


class TheLlvmEvidenceStepUnderClangCl(unittest.TestCase):
    """The worker replays CMake's compile commands to write LLVM IR; clang-cl needs its own words."""

    def ir_command(self, argv):
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            return module.ir_command(argv, "C:\\mission-control-project\\ir\\unit-0.ll")

    def test_a_clang_cl_command_writes_ir_and_keeps_the_projects_own_options(self):
        argv = [
            "C:\\PROGRA~1\\LLVM\\bin\\clang-cl.exe",
            "/nologo",
            "-DFOO",
            "/DWIN32",
            "-MT",
            "/O2",
            "/FoCMakeFiles\\cwalk.dir\\src\\cwalk.c.obj",
            "/FdCMakeFiles\\cwalk.dir\\",
            "/FS",
            "-c",
            "--",
            "C:\\mission-control-project\\source\\src\\cwalk.c",
        ]
        command = self.ir_command(argv)
        self.assertEqual(
            command,
            [
                argv[0],
                "/nologo",
                "-DFOO",
                "/DWIN32",
                "-MT",
                "/O2",
                "/clang:-S",
                "/clang:-emit-llvm",
                "/Od",
                "/Z7",
                "/clang:-o",
                "/clang:C:\\mission-control-project\\ir\\unit-0.ll",
                "--",
                "C:\\mission-control-project\\source\\src\\cwalk.c",
            ],
        )

    def test_a_clang_command_is_changed_as_before(self):
        argv = ["/usr/bin/clang", "-DFOO", "-O3", "-MD", "-MT", "x.o", "-MF", "x.d", "-o", "x.o", "-c", "a.c"]
        self.assertEqual(
            self.ir_command(argv),
            ["/usr/bin/clang", "-DFOO", "-O3", "a.c", "-S", "-emit-llvm", "-O0", "-g", "-o"]
            + ["C:\\mission-control-project\\ir\\unit-0.ll"],
        )

    def test_a_compiler_that_is_not_clang_is_refused(self):
        for name in ("C:\\VS\\bin\\cl.exe", "/usr/bin/gcc", "clang-cl-evil.exe"):
            with self.subTest(name), self.assertRaises(ValueError):
                self.ir_command([name, "-c", "a.c"])

    def test_a_compiler_written_by_its_windows_short_name_is_recognised_by_the_file_itself(self):
        """Helper v17. With the pinned CMake, a real Windows build of a vcpkg project wrote the
        compiler as C:\\PROGRA~1\\LLVM\\bin\\CLANG_~1.EXE ('+' cannot appear in a short name), and
        helper v16, which went by the name, stopped the build. The file is now compared instead."""
        short = "C:\\PROGRA~1\\LLVM\\bin\\CLANG_~1.EXE"
        real = {
            "clang++": "C:/Program Files/LLVM/bin/clang++.exe",
            "clang-cl": "C:/Program Files/LLVM/bin/clang-cl.exe",
        }
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            with (
                patch.object(module.shutil, "which", side_effect=real.get),
                patch.object(module.os.path, "samefile", side_effect=lambda a, b: (a, b) == (real["clang++"], short)),
            ):
                self.assertEqual(module.clang_driver(short), "clang++")
                command = module.ir_command([short, "-O2", "-o", "main.obj", "-c", "main.cpp"], "unit-0.ll")
                self.assertEqual(
                    command, [short, "-O2", "main.cpp", "-S", "-emit-llvm", "-O0", "-g", "-o", "unit-0.ll"]
                )
                with self.assertRaises(ValueError):
                    module.ir_command(["C:\\PROGRA~1\\Other\\CLANG_~1.EXE", "-c", "main.cpp"], "unit-0.ll")
            # A short name that is the clang-cl driver gets clang-cl's own rewrite.
            with (
                patch.object(module.shutil, "which", side_effect=real.get),
                patch.object(module.os.path, "samefile", side_effect=lambda a, b: a == real["clang-cl"]),
            ):
                self.assertEqual(module.clang_driver("C:\\X\\CLANG-~1.EXE"), "clang-cl")
                self.assertIn(
                    "/clang:-emit-llvm", module.ir_command(["C:\\X\\CLANG-~1.EXE", "/c", "--", "a.c"], "u.ll")
                )
            # A file that cannot be examined is not Clang; the name still decides when it says so.
            with (
                patch.object(module.shutil, "which", side_effect=real.get),
                patch.object(module.os.path, "samefile", side_effect=OSError("no such file")),
            ):
                self.assertIsNone(module.clang_driver(short))
                self.assertEqual(module.clang_driver("/usr/bin/clang++-18"), "clang++")
            # Only a name of the short form is settled by the file. Elsewhere a file called gcc can be
            # the very same file as clang (it is on a Mac), and it must still be refused.
            with (
                patch.object(module.shutil, "which", side_effect=real.get),
                patch.object(module.os.path, "samefile", return_value=True),
            ):
                for other in ("/usr/bin/gcc", "C:\\VS\\bin\\cl.exe", "C:\\X\\compiler.exe", "C:\\X\\TOOLONGNAME~1.EXE"):
                    with self.subTest(other):
                        self.assertIsNone(module.clang_driver(other))

    def test_only_this_runners_runtime_folder_is_put_on_the_linker_path(self):
        with tempfile.TemporaryDirectory() as folder, github._worker(github.REPOSITORY["full_name"]) as (module, _):
            resource = Path(folder) / "clang" / "20"
            for name in ("windows", "x86_64-pc-windows-msvc", "aarch64-pc-windows-msvc"):
                (resource / "lib" / name).mkdir(parents=True)

            def answer(argv, env, stdin="", seconds=180):
                self.assertEqual(argv, ["clang", "-print-resource-dir"])
                return dict(exit_code=0, reason=None, stdout=(str(resource) + "\n").encode(), stderr=b"")

            module.invoke = answer
            found = module.clang_runtime_libpath({}, "x86_64-pc-windows-msvc")
        self.assertEqual(found, [str(resource / "lib/x86_64-pc-windows-msvc"), str(resource / "lib/windows")])

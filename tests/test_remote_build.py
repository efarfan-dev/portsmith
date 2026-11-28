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
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import patch

import standin_github as github
from test_whole_check import EXAMPLE, PERSON, STAND_IN_ACCOUNT, StandInModel, the_real_fix

from mission_control_next import application as app
from mission_control_next.workflow import journey, journey_execution

SOURCE = Path(__file__).resolve().parents[1] / "examples/thermal-drift-cpp/CMakeLists.txt"
TEST_NAMES = re.findall(r"add_test\(NAME ([a-z_0-9]+)", SOURCE.read_text())


def results(value):
    """(label, passed, number of tests) for every remote run a check has recorded."""
    rows = [row.get("document", row) for row in value.get("executions", [])]
    return [(row["label"], row["passed"], row.get("test_count")) for row in rows]


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
@unittest.skipUnless(
    importlib.util.find_spec("reportlab"),
    "a finished check writes a PDF report; needs the app's installed packages: run `python3 mission_control.py test`",
)
class RemoteBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """One check taken as far as "the fix is accepted, ready to test on the target".

        Every test below continues from a copy of this point, so the slow first half (baseline,
        inspection, proposal) happens once.
        """
        cls.patches = [
            patch("mission_control_next.codex.connection.codex_binding", return_value=dict(STAND_IN_ACCOUNT)),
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
        self.assertIn("The target failed", value["state"]["message"])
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
            self.assertIn("at most 2000", str(refused.exception))

    def test_builds_recorded_before_logs_could_be_longer_keep_their_limits(self):
        from mission_control_next.github import worker

        for release in ("native-large-source-v12", "native-library-tests-v13"):
            earlier = worker.bundle("owner/repo", release=release)["backend/app/project_ci.py"].decode()
            self.assertIn("output_bytes=16384", earlier, release)
        self.assertEqual(github.wire.EARLIER_LIMITS[-1]["output_bytes"], 16384)
        self.assertEqual(github.wire.EARLIER_LIMITS[-1]["source_bytes"], 4 * 1048576)
        self.assertGreater(github.wire.LIMITS["output_bytes"], 16384)

    def test_builds_recorded_with_the_earlier_worker_keep_their_limits(self):
        from mission_control_next.github import worker

        earlier = worker.bundle("owner/repo", release="native-longer-limits-v11")["backend/app/project_ci.py"].decode()
        self.assertIn("source_bytes=24576", earlier)
        self.assertEqual(github.wire.EARLIER_LIMITS[0]["source_bytes"], 24576)
        self.assertEqual(github.wire.EARLIER_LIMITS[0]["build_seconds"], 180)

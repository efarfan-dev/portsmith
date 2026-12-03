"""Build helper v19: larger projects, up to 25 of a library's own tests, and v18b still working.

No compiler or build tool is started. The helper's own code writes every results package.
"""

from copy import deepcopy
import io
from pathlib import Path
import random
import tempfile
from threading import Event
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import standin_github as github
from test_remote_build import a_request, released

from mission_control_next import application
from mission_control_next.baseline_creation import guided_checks
from mission_control_next.github import artifacts, wire, worker
from mission_control_next.github.artifacts import read_archive
from mission_control_next.llvm_clang import diagnostics
from mission_control_next.storage import settings
from mission_control_next.storage.identities import sha256
from mission_control_next.workflow.guided import journey, journey_execution, portable_baseline
from mission_control_next.workflow.records import journal

MB = 1048576
V18B = "native-runtime-evidence-v18b"
PLATFORM = wire.PLATFORMS["linux-x64"]
ROOT = b"cmake_minimum_required(VERSION 3.20)\nproject(example CXX)\nenable_testing()\nadd_subdirectory(test)\n"
MAIN = b"int main() { return 0; }\n"
TEN, ELEVEN = ["t%02d" % i for i in range(1, 11)], ["t%02d" % i for i in range(1, 12)]


def library(count):
    """A library whose own test program is run by `count` tests."""
    declared = "".join("add_test(NAME t%02d COMMAND tests t%02d)\n" % (i, i) for i in range(1, count + 1))
    return {
        "CMakeLists.txt": ROOT,
        "test/CMakeLists.txt": b"add_executable(tests main.cpp)\n" + declared.encode(),
        "test/main.cpp": MAIN,
    }


def suite(names):
    return [dict(name="project-tests", command=["{ctest}", *names], inputs={"stdin": ""}, behavior="Run the tests.")]


def packed(files):
    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as bundle:
        for name, raw in files.items():
            bundle.writestr(name, raw)
    return buffer.getvalue()


def resealed(request):
    request["capture_plan_sha256"] = wire.identity(request["capture_plan"])
    request["review_sha256"] = wire.identity({k: v for k, v in request.items() if k != "review_sha256"})
    return request


class Limits(unittest.TestCase):
    def test_both_sides_have_the_same_limits(self):
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            for name in (
                "WORKER_RELEASE",
                "LIMITS",
                "SOURCE_FILES",
                "SOURCE_FILE_BYTES",
                "REFERENCE_BYTES",
                "REQUEST_BYTES",
                "_UP_TO_V17",
                "_V18",
            ):
                self.assertEqual(getattr(module.ci, name), getattr(wire, name), name)
        self.assertEqual((wire.SOURCE_FILES, wire.SOURCE_FILE_BYTES), (4000, 2 * MB))
        self.assertEqual((wire.LIMITS["source_bytes"], wire.LIMITS["tests"]), (16 * MB, 25))
        self.assertEqual(wire._V18, released(V18B).LIMITS)

    def test_the_app_reads_everything_the_helper_may_keep(self):
        self.assertGreaterEqual(artifacts.ZIP_BYTES, wire.LIMITS["artifact_bytes"])
        self.assertGreaterEqual(artifacts.MEMBER_BYTES, wire.LIMITS["artifact_bytes"])
        self.assertGreaterEqual(artifacts.EXPANDED_BYTES, wire.LIMITS["artifact_bytes"])
        self.assertGreaterEqual(artifacts.ENTRIES, wire.LIMITS["artifact_files"])

    def test_each_source_limit_is_exact_on_both_sides(self):
        small = {"f%04d.c" % i: b"int x;\n" for i in range(4000)}
        quarter = b"/" * (2 * MB)
        full = {"f%d.c" % i: quarter for i in range(8)}
        fits = (small, {"a.c": quarter}, full)
        too_much = (
            dict(small, one_more=b""),
            {"a.c": quarter + b"/"},
            dict(full, one_more=b"/"),
        )
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            for side in (wire, module.ci):
                for files in fits:
                    self.assertEqual(side.source_files(files), files)
                for files in too_much:
                    with self.assertRaisesRegex(ValueError, "at most 4000 files, 2 MiB a file and 16 MiB in all"):
                        side.source_files(files)

    def test_25_chosen_tests_are_the_most_on_both_sides(self):
        names = ["t%02d" % i for i in range(1, 27)]
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            for side in (wire, module.ci):
                self.assertTrue(side.normalize(suite(names[:25])))
                with self.assertRaisesRegex(ValueError, "up to 25"):
                    side.normalize(suite(names))

    def test_the_largest_project_goes_there_and_back(self):
        """4,000 files and 16 MiB that cannot be packed smaller, which is the hardest case."""
        noise = random.Random(19)
        files = library(1)
        share = (16 * MB - sum(map(len, files.values()))) // (4000 - len(files))
        files.update({"data/d%04d.bin" % i: noise.randbytes(share) for i in range(4000 - len(files))})
        self.assertEqual(len(files), 4000)
        self.assertGreater(sum(map(len, files.values())), 15.9 * MB)
        config = wire.inspect(library(1))["config"]
        config["build"].update(target="tests", executable="test/tests")
        request = a_request(wire, files, config, suite(["t01"]), PLATFORM)
        self.assertGreater(len(wire.encode(request)), 16 * MB, "more than the earlier limit for a request")
        self.assertGreater(len(wire.packed(request)), 8 * MB, "more than the earlier limit for an upload")
        self.assertFalse(wire.fits_the_dispatch_message(request))

        raw, log = github.produce(request, 46000000019, github.tests(["t01"]), {})
        evidence = read_archive(raw)
        report = wire.decode(evidence["comparison.json"])
        self.assertNotIn("evidence_failure", report["response"])
        self.assertGreater(len(evidence), 2048, "more than the earlier limit for a result's files")
        self.assertGreater(sum(map(len, evidence.values())), 32 * MB, "more than the earlier limit for a result")
        self.assertLessEqual(sum(map(len, evidence.values())), wire.LIMITS["artifact_bytes"])
        self.assertTrue(wire.verify_response(request, report, evidence))
        self.assertIn("PROJECT_EVIDENCE " + report["record_sha256"], log)


class TheHelperBefore(unittest.TestCase):
    """v18b has smaller limits and the same commands."""

    def setUp(self):
        self.older = released(V18B)
        self.files = library(10)
        self.config = wire.inspect(self.files)["config"]
        self.config["build"].update(target="tests", executable="test/tests")
        self.request = a_request(self.older, self.files, self.config, suite(TEN), PLATFORM)

    def test_the_saved_copy_is_the_one_that_was_published(self):
        files = worker.bundle("owner/repo", release=V18B)
        rendered = files["backend/app/project_ci.py"].replace(b"owner/repo", b"__EXECUTION_REPOSITORY__")
        self.assertEqual(sha256(rendered), "339cb56ae4b6837259a946379e3a299927add3c5b2f7e0f27081e66b2ee4ee93")
        self.assertEqual(
            sha256(files["tools/ci/project_execution.py"]),
            "eb3966cc476ba1ee0baf4b66af86209022845903f821915bca50ccc665b9d65b",
        )
        self.assertEqual(self.older.WORKER_RELEASE, V18B)

    def test_its_requests_keep_its_limits_and_todays_commands(self):
        limits = self.request["capture_plan"]["runner"]["limits"]
        self.assertEqual((limits["source_bytes"], limits["include_dirs"]), (4 * MB, 20))
        self.assertNotIn("tests", limits)
        self.assertEqual(wire.validate(self.request), self.files)
        self.assertEqual(wire.approved_steps(self.request), self.older.approved_steps(self.request))

    def test_it_is_not_read_with_the_rules_from_before_v18(self):
        """Those allowed 16 include folders. v18b allows 20, and both sides must still read such a request."""
        files = dict(self.files, **{"inc%02d/a.h" % i: b"\n" for i in range(18)})
        config = deepcopy(self.config)
        config["build"]["include_dirs"] = ["inc%02d" % i for i in range(18)]
        request = a_request(self.older, files, config, suite(TEN), PLATFORM)
        self.assertEqual(wire.validate(request), files)
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            self.assertEqual(module.ci.validate(request), files)
            self.assertEqual(module.ci.approved_steps(request), self.older.approved_steps(request))

    def test_the_new_helper_reads_its_results_but_does_not_run_its_requests(self):
        bundle = worker.bundle
        with patch.object(worker, "bundle", side_effect=lambda name: bundle(name, release=V18B)):
            raw, _ = github.produce(self.request, 46000000018, github.tests(TEN), {})
        evidence = read_archive(raw)
        report = wire.decode(evidence["comparison.json"])
        self.assertEqual(report["environment"]["worker_release"], V18B)
        self.assertTrue(wire.verify_response(self.request, report, evidence))
        self.assertTrue(self.older.verify_response(self.request, report, evidence))
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            self.assertTrue(module.ci.verify_response(self.request, report, evidence))
            with self.assertRaisesRegex(ValueError, "earlier build helper"):
                module.ci.validate(self.request, historical=False)

    def test_made_up_limits_are_refused(self):
        for limits in (dict(wire._V18, tests=25), dict(wire.LIMITS, tests=26), {}):
            request = deepcopy(self.request)
            request["capture_plan"]["runner"]["limits"] = limits
            with self.assertRaisesRegex(ValueError, "configuration or platform changed"):
                wire.validate(resealed(request))

    def test_its_own_smaller_limits_stop_what_it_cannot_run(self):
        with self.assertRaisesRegex(ValueError, "at most 2000 files"):
            self.older.source_files({"f%04d.c" % i: b"int x;\n" for i in range(2001)})
        with self.assertRaisesRegex(ValueError, "up to ten"):
            self.older.normalize(suite(ELEVEN))

    def test_a_saved_summary_is_read_with_its_own_limit(self):
        self.assertEqual(diagnostics.most_contexts(self.request["capture_plan"]), 2000)
        self.assertEqual(diagnostics.most_contexts({"runner": {}}), 2000)
        newer = a_request(wire, self.files, self.config, suite(TEN), PLATFORM)
        self.assertEqual(diagnostics.most_contexts(newer["capture_plan"]), 4000)


class HowManyTests(unittest.TestCase):
    """Only a new check of a library's own tests may have more than ten, and only with v19."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.workspace = Path(folder.name)
        application.initialize(self.workspace)

    def connect(self, release=None):
        binding = github.connect(self.workspace)
        if release:
            files = worker.bundle(github.REPOSITORY["full_name"], release=release)
            binding["worker"]["files"] = {name: sha256(raw) for name, raw in files.items()}
            settings.save(self.workspace, dict(settings.load(self.workspace), github=binding))
        return binding

    def start(self, count, **files):
        view = application.import_submission(
            "library.zip", packed({**library(count), **files}), "Library", self.workspace, draft=True
        )
        project = view["project"]["id"]
        return application.start_journey(project, "linux-x64", "linux-arm64", "", "codex", None, None, self.workspace)

    def names(self, value):
        return [case["name"] for case in value["plan"]["baseline_cases"]]

    def decide(self, value, decision, **options):
        return journey.decide(
            self.workspace, value["id"], value["decision_hash"], decision, "owner", options=options, defer=True
        )

    def test_with_v19_a_new_library_check_has_up_to_25_tests(self):
        self.connect()
        value = self.start(30)
        self.assertTrue(value["plan"]["own_tests_only"])
        self.assertEqual(self.names(value), ["t%02d" % i for i in range(1, 26)])
        self.assertFalse(value["execution_scope"]["needs_check_worker"])
        with self.assertRaisesRegex(ValueError, "up to 25 checks"):
            self.decide(value, "baseline_generate")
        value = self.decide(value, "baseline_delete", id="ctest:t01")
        self.assertEqual(len(self.names(value)), 24)
        value = self.decide(value, "baseline_generate")
        self.assertEqual(len(self.names(value)), 25)

    def test_with_v18b_a_new_check_has_ten_and_needs_no_update(self):
        self.connect(V18B)
        value = self.start(30)
        self.assertNotIn("check_limit", value["plan"])
        self.assertEqual(self.names(value), TEN)
        self.assertFalse(value["execution_scope"]["needs_check_worker"], "v18b runs ten chosen tests")
        with self.assertRaisesRegex(ValueError, "up to ten checks"):
            self.decide(value, "baseline_generate")

    def test_more_than_ten_chosen_tests_ask_for_the_new_helper(self):
        self.connect()
        value = self.start(30)
        self.connect(V18B)
        value = journey.status(self.workspace, value["id"])
        self.assertTrue(value["execution_scope"]["needs_check_worker"])
        with self.assertRaisesRegex(ValueError, "too old for this check"):
            self.decide(value, "baseline_capture")

    def test_a_package_behind_a_switch_that_is_off_asks_for_the_new_helper(self):
        """v18b stops at a required package, even one that is not needed. The app says so before any build."""
        guarded = b'option(DOCS "Documents" OFF)\nif(DOCS)\nfind_package(Doxygen REQUIRED)\nendif()\n'
        build = {"CMakeLists.txt": ROOT + guarded}
        self.connect(V18B)
        value = self.start(2, **build)
        self.assertEqual(value["plan"]["missing_configuration"], [])
        self.assertEqual(value["plan"]["packages_kept_off"], {"Doxygen": "DOCS"})
        self.assertTrue(value["execution_scope"]["needs_check_worker"])
        with self.assertRaisesRegex(ValueError, "too old for this check"):
            self.decide(value, "baseline_capture")
        self.connect()
        self.assertFalse(journey.status(self.workspace, value["id"])["execution_scope"]["needs_check_worker"])
        self.connect(V18B)
        self.assertFalse(self.start(2)["execution_scope"].get("needs_check_worker"), "nothing else changes")

    def test_v18b_itself_refuses_such_a_project(self):
        """Why the app has to ask first: this is the helper people have today."""
        guarded = b'option(DOCS "Documents" OFF)\nif(DOCS)\nfind_package(Doxygen REQUIRED)\nendif()\n'
        self.connect()
        value = self.start(2, **{"CMakeLists.txt": ROOT + guarded})
        files = {**library(2), "CMakeLists.txt": ROOT + guarded}
        bundle = worker.bundle
        with patch.object(worker, "bundle", side_effect=lambda name: bundle(name, release=V18B)):
            with github._worker(github.REPOSITORY["full_name"]) as (module, _):
                with self.assertRaisesRegex(ValueError, "cannot be silently skipped"):
                    module.ci.configuration(files, value["plan"]["configuration"])

    def test_a_helper_older_than_v18b_still_has_to_be_updated(self):
        self.connect("native-optional-packages-v18")
        self.assertTrue(self.start(30)["execution_scope"]["needs_check_worker"])

    def test_a_plan_saved_before_this_keeps_ten(self):
        self.connect()
        value = self.start(30)
        saved = deepcopy(value["plan"])
        for key in ("check_limit", "check_policy"):
            saved.pop(key)
        files = library(30)
        guided_checks.select(saved, ["ctest:t%02d" % i for i in range(1, 31)])
        again = guided_checks.prepare(saved, files)
        self.assertNotIn("check_limit", again)
        self.assertEqual([case["name"] for case in again["baseline_cases"]], TEN)
        with self.assertRaisesRegex(ValueError, "up to ten checks"):
            guided_checks.prepare(again, files, "baseline_generate")

    def test_plans_that_cannot_use_more_are_left_alone(self):
        self.connect()
        self.assertNotIn("check_limit", self.start(10)["plan"])
        program = dict(checks=[], inspection=dict(tests=dict(declarations=[])), check_limit=25)
        self.assertEqual(guided_checks.most(program), 10)

    def test_a_kit_for_another_computer_stays_at_ten(self):
        self.connect()
        value = self.start(12)
        self.assertEqual(len(self.names(value)), 12)
        with self.assertRaisesRegex(ValueError, "up to ten checks, and this baseline has 12"):
            portable_baseline.kit(self.workspace, value)
        for name in ("t11", "t12"):
            value = self.decide(value, "baseline_delete", id="ctest:" + name)
        self.assertTrue(portable_baseline.kit(self.workspace, value))

    def test_all_25_tests_are_run_compared_and_saved(self):
        binding = self.connect()
        value = self.start(30)
        names = self.names(value)
        self.decide(value, "baseline_capture", inspect_only=True)
        client = github.StandInGitHub(self.workspace, binding, github.tests(names))

        def run(workspace, root, current, token):
            return journey_execution.run(workspace, root, current, token=token, github=client)

        with (
            patch.object(github.GitHub, "release", client.release),
            patch(
                "mission_control_next.github.jobs.github_account.github_binding",
                side_effect=lambda workspace, saved: (saved, None),
            ),
        ):
            journey.advance(self.workspace, value["id"], remote=run, token=Event())
        self.assertEqual(client.dispatches, 1)
        document = journey.status(self.workspace, value["id"])["executions"][-1]["document"]
        self.assertTrue(document["authenticated"])
        self.assertTrue(document["passed"], document.get("message"))
        self.assertEqual(
            (
                document["suites"]["project-tests"]["names"]
                if "project-tests" in document["suites"]
                else next(iter(document["suites"].values()))["names"]
            ),
            names,
        )
        request = next(iter(client.requests.values()))
        self.assertEqual(request["capture_plan"]["runner"]["limits"], wire.LIMITS)
        saved = journal.records(self.workspace, value["root"]["revision_id"])
        self.assertTrue(any(record["kind"] == "journey-execution-result" for record in saved))


if __name__ == "__main__":
    unittest.main()

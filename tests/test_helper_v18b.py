"""Exercise runtime placement, retained build evidence, and failure receipts without a runner."""

from io import BytesIO
import json
from pathlib import Path
import tempfile
from threading import Event
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import standin_github as github
from test_remote_build import a_request

from mission_control_next import application
from mission_control_next.baseline_creation import planner
from mission_control_next.github import wire, worker
from mission_control_next.github.artifacts import read_archive
from mission_control_next.workflow.guided import journey, journey_execution

PLATFORM = wire.PLATFORMS["linux-x64"]
V18 = "native-optional-packages-v18"
BASE = b"cmake_minimum_required(VERSION 3.20)\nproject(example CXX)\nenable_testing()\n"
MAIN = b"int main() { return 0; }\n"
TEST = b"add_executable(tests main.cpp)\nadd_test(NAME test-suite COMMAND tests)\n"


def archive(files):
    buffer = BytesIO()
    with ZipFile(buffer, "w") as bundle:
        for name, raw in files.items():
            bundle.writestr(name, raw)
    return buffer.getvalue()


def project(root=b"", target=b""):
    return {
        "CMakeLists.txt": BASE + root + b"add_subdirectory(test)\n",
        "test/CMakeLists.txt": TEST + target,
        "test/main.cpp": MAIN,
    }


def scripted(names, *, executables=None, writes=None):
    play = github.tests(names)

    def play_with_artifacts(argv, step, plan):
        outcome = play(argv, step, plan)
        if step["name"] == "build":
            outcome.executables = executables
            outcome.writes = writes or {}
        if step["phase"] == "inventory" and executables is not None:
            tests = json.loads(outcome.stdout)
            for test, executable in zip(tests["tests"], executables):
                test["command"] = [plan["runner"]["workspace"] + "/build/" + executable]
            outcome.stdout = json.dumps(tests).encode()
        return outcome

    return play_with_artifacts


class RuntimeAndEvidence(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.workspace = Path(folder.name)
        application.initialize(self.workspace)
        self.binding = github.connect(self.workspace)

    def saved(self, files):
        view = application.import_submission("library.zip", archive(files), "Library", self.workspace, draft=True)
        return view["project"]["id"]

    def plan(self, files, **options):
        return planner.proposal(self.workspace, self.saved(files), platform="linux-x64", options=options)

    def test_target_output_directory_puts_the_runner_at_the_build_root(self):
        files = project(
            b'set(CMAKE_RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/elsewhere")\n',
            b'set_target_properties(tests PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${PROJECT_BINARY_DIR}")\n',
        )
        plan, selected = self.plan(files)
        self.assertEqual(plan["missing_configuration"], [])
        self.assertEqual(plan["configuration"]["build"]["executable"], "tests")
        request = a_request(wire, selected, plan["configuration"], plan["checks"], PLATFORM)
        raw, _ = github.produce(request, 46000000018, scripted(["test-suite"], executables=["tests"]), {})
        evidence = read_archive(raw)
        report = wire.decode(evidence["comparison.json"])
        wire.verify_response(request, report, evidence)
        self.assertIn("retained/build/tests", evidence)
        self.assertNotIn("retained/build/test/tests", evidence)
        self.assertNotIn("evidence_failure", report["response"])
        self.assertEqual(report["response"]["stages"][-1]["state"], "passed")

    def test_global_and_release_directories_are_resolved_in_the_right_scope(self):
        plan, _ = self.plan(project(b'set(CMAKE_RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")\n'))
        self.assertEqual(plan["configuration"]["build"]["executable"], "bin/tests")
        plan, _ = self.plan(
            project(
                b"set(CMAKE_RUNTIME_OUTPUT_DIRECTORY bin)\n",
                b'set_property(TARGET tests PROPERTY RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_CURRENT_BINARY_DIR}/run")\n',
            )
        )
        self.assertEqual(plan["configuration"]["build"]["executable"], "test/run/tests")
        plan, _ = self.plan(project(b"set(CMAKE_RUNTIME_OUTPUT_DIRECTORY bin)\n"))
        self.assertEqual(plan["configuration"]["build"]["executable"], "test/bin/tests")

    def test_an_unresolved_output_directory_is_a_question_until_the_owner_names_it(self):
        for directory in ("${EXTERNAL_OUTPUT}/bin", "$<IF:$<CONFIG:Release>,release,debug>", "/another-tree"):
            with self.subTest(directory=directory):
                files = project(
                    target=f'set_property(TARGET tests PROPERTY RUNTIME_OUTPUT_DIRECTORY "{directory}")\n'.encode()
                )
                plan, _ = self.plan(files)
                self.assertEqual(plan["state"], "Configuration required")
                self.assertEqual(plan["test_questions"][0]["id"], "cmake-runtime-output")
                self.assertIn("Where does CMake write the tests executable", plan["missing_configuration"][0])
                self.assertNotIn("executable", plan["configuration"]["build"])
                self.assertEqual(plan["commands"], [])
                resolved, _ = self.plan(files, build={"target": "tests", "executable": "reviewed/tests"})
                self.assertEqual(resolved["configuration"]["build"]["executable"], "reviewed/tests")
                self.assertEqual(resolved["test_questions"], [])
                self.assertEqual(resolved["missing_configuration"], [])

    def test_object_and_cmake_work_beyond_the_bound_are_omitted_with_reasons(self):
        extra = ("second", "third", "fourth")
        files = project(
            target=b"".join(
                f"add_executable({name} main.cpp)\nadd_test(NAME {name} COMMAND {name})\n".encode() for name in extra
            )
        )
        plan, selected = self.plan(files)
        request = a_request(wire, selected, plan["configuration"], plan["checks"], PLATFORM)
        bulk = b"x" * (wire.LIMITS["artifact_bytes"] + 1)
        writes = {
            "build/test/CMakeFiles/tests.dir/main.cpp.o": bulk,
            "build/test/standalone.obj": bulk,
            "build/CMakeCache.txt": b"scratch",
            "build/test/CTestTestfile.cmake": b"# suite definition",
            "build/test/fixture.data": b"input for the test",
            "build/compile_commands.json": b"[]",
        }
        paths = ["test/tests", *["test/" + name for name in extra]]
        raw, _ = github.produce(
            request, 46000000019, scripted(["test-suite", *extra], executables=paths, writes=writes), {}
        )
        evidence = read_archive(raw)
        report = wire.decode(evidence["comparison.json"])
        wire.verify_response(request, report, evidence)
        self.assertNotIn("evidence_failure", report["response"])
        self.assertEqual(report["response"]["stages"][-1]["state"], "passed")
        self.assertEqual(
            report["build_files_left_out"],
            [
                {"path": "build/CMakeCache.txt", "reason": "build system bookkeeping"},
                {"path": "build/test/CMakeFiles", "reason": "CMake or CTest working files"},
                {"path": "build/test/standalone.obj", "reason": "intermediate compiler or linker output"},
            ],
        )
        for path in paths + ["test/CTestTestfile.cmake", "compile_commands.json", "test/fixture.data"]:
            self.assertIn("retained/build/" + path, evidence)
        self.assertNotIn("retained/build/test/CMakeFiles/tests.dir/main.cpp.o", evidence)
        self.assertNotIn("retained/build/test/standalone.obj", evidence)

    def guided_failure(self, script, message, kind):
        project_id = self.saved(project())
        started = application.start_journey(
            project_id, "linux-x64", "linux-arm64", "", "codex", None, None, self.workspace
        )
        run_id = started["root"]["id"]
        journey.decide(
            self.workspace,
            run_id,
            started["decision_hash"],
            "baseline_capture",
            "owner",
            options={"inspect_only": True},
            defer=True,
        )
        client = github.StandInGitHub(self.workspace, self.binding, script)

        def run(workspace, root, value, token):
            return journey_execution.run(workspace, root, value, token=token, github=client)

        with (
            patch.object(github.GitHub, "release", client.release),
            patch(
                "mission_control_next.github.jobs.github_account.github_binding",
                side_effect=lambda workspace, binding: (binding, None),
            ),
        ):
            with self.assertRaises(ValueError) as stopped:
                journey.advance(self.workspace, run_id, remote=run, token=Event())
        self.assertEqual(str(stopped.exception), message)
        self.assertEqual(client.dispatches, 1)
        run = next(iter(client.runs))
        evidence = read_archive(client.artifacts[run])
        report = wire.decode(evidence["comparison.json"])
        wire.verify_response(client.requests[run], report, evidence)
        self.assertIn("PROJECT_EVIDENCE " + report["record_sha256"], client.logs_by_run[run])
        self.assertEqual(report["response"]["evidence_failure"]["kind"], kind)
        self.assertTrue(report["response"]["cleanup_confirmed"])
        self.assertEqual(report["retained_files"], [])
        saved = journey.status(self.workspace, run_id)["executions"][-1]["document"]
        self.assertEqual(saved["evidence_failure"]["message"], message)
        self.assertTrue(saved["authenticated"])
        self.assertFalse(saved["passed"])
        return report

    def test_a_missing_test_program_has_an_authenticated_failure_receipt(self):
        report = self.guided_failure(
            scripted(["test-suite"], executables=[]),
            "The expected executable is missing from build/test/tests.",
            "missing_executable",
        )
        self.assertEqual([step["name"] for step in report["response"]["stages"]], ["configure", "build"])

    def test_oversized_kept_evidence_has_an_authenticated_failure_receipt(self):
        # Since v22 a build file the app does not need is left out and named instead (test_helper_v22), so the
        # file that is too large is one a run must keep: the compile records the app reads.
        report = self.guided_failure(
            scripted(
                ["test-suite"],
                writes={"build/compile_commands.json": b"x" * (wire.LIMITS["artifact_bytes"] + 1)},
            ),
            "Evidence at retained/build/compile_commands.json exceeds the reviewed storage bound.",
            "storage_bound",
        )
        self.assertEqual(report["response"]["stages"][-1]["state"], "passed")
        self.assertTrue(report["response"]["stages"][-1]["ctest_junit"])

    def test_an_archived_v18_receipt_is_verified_with_its_own_rules(self):
        bundle = worker.bundle
        repository = github.REPOSITORY["full_name"]
        old_files = bundle(repository, release=V18)
        binding = dict(self.binding, worker={"files": {name: wire.sha(raw) for name, raw in old_files.items()}})
        older = worker.protocol(binding)
        self.assertEqual(older.WORKER_RELEASE, V18)
        # Its limits were the newest ones until v19 raised them. They must still be known, and be its own.
        self.assertIn(older.LIMITS, wire.EARLIER_LIMITS)
        self.assertEqual((older.LIMITS["source_bytes"], older.LIMITS["artifact_bytes"]), (4 * 1048576, 32 * 1048576))
        files = project()
        plan, selected = self.plan(files)
        request = a_request(older, selected, plan["configuration"], plan["checks"], PLATFORM)
        with patch.object(worker, "bundle", side_effect=lambda name: bundle(name, release=V18)):
            raw, _ = github.produce(request, 46000000020, scripted(["test-suite"]), {})
        saved = read_archive(raw)
        record = wire.decode(saved["comparison.json"])
        self.assertEqual(record["environment"]["worker_release"], V18)
        worker.protocol(binding).verify_response(request, record, saved)
        wire.verify_response(request, record, saved)

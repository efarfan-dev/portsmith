"""Build helper v23: what a passing test prints is kept up to 64 KiB, so that it can be compared.

CTest keeps 1,024 bytes of what a passing test prints, and what it cuts off is never compared. On 3 December
that was what 16 of fmt's 23 tests printed, and 5 of cJSON's 22: a difference past the first kilobyte of any
of them could not have been seen. v23 tells CTest to keep 64 KiB, and lets the record of one test run hold up
to 2 MiB where it held 256 KiB.

v22 was installed and ran real checks, so it is archived as it was. It still runs every check, and nobody has
to update for one. The commands a plan shows, and every saved plan and request, are as they were unless a
helper from v23 on is the one connected.

No compiler or build tool is started: the helper's own code writes every results package, and stand-in steps
leave the files a real build would.
"""

import importlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape

import standin_github as github
from test_helper_v19 import PLATFORM, library, suite
from test_helper_v20 import TWENTY_FIVE, built
from test_remote_build import a_request, by_name, released
from test_switches_and_packages import packed

from mission_control_next import application
from mission_control_next.baseline_creation import observations
from mission_control_next.github import wire, worker
from mission_control_next.github.artifacts import read_archive
from mission_control_next.reports import outcomes
from mission_control_next.storage import settings
from mission_control_next.storage.identities import sha256
from mission_control_next.workflow.guided import journey

V23 = "native-whole-test-output-v23"
V22 = "native-results-that-fit-v22"
KEPT = ["--test-output-size-passed", "65536"]
# v22's files as installed in the build repository on 3 December (commit b2fd2c4f), before the repository's
# name was written into the first one. On 4 December we read all seven from the repository and compared.
# v23 as it is in pull request 7 (efarfan-dev/portsmith). It was archived when v24 was written.
WRITTEN_V23 = {
    "backend/app/project_ci.py": "0be7d54bebca034b7f1648f64b697202e2efae12a4afc642da95f37a8901d51e",
    "backend/app/project_execution_data.py": "d04fd13af72528a4bb62ab44c480287cade6a571fbb074bb0f69a0494426d43f",
    "backend/app/project_suite.py": "448f79ec93f6f6a49481d097dcbe0ba8ba9f672e777b89fe2e7d9658b5b19438",
    "backend/app/worker_data.py": "dafbdbe5affdb5cf0a65cdd98a3df558270990a2790e4fb87b4de6e62f1e5c52",
    "tools/ci/project_execution.py": "9f1397961c570b31ea2342206b28a29631cb1e7b9484581c44268b8372e7e50d",
    ".github/workflows/byteorder-repaired-build.yml": "3c628a8c1eed027b46aa5b137eb7c3a2274e4ed7a13070d288fc14a3d91bc42d",
    "tools/ci/project_process.py": "12dfbd9703d668d9be8e621b5ac5cd06273f8110d8aae9f32fd9da18d5eff70e",
}
INSTALLED_V22 = {
    "backend/app/project_ci.py": "492ff72611b9adab98a22bd2bfeee7f2a731523646aec77a807adf947ad67c19",
    "backend/app/project_execution_data.py": "d04fd13af72528a4bb62ab44c480287cade6a571fbb074bb0f69a0494426d43f",
    "backend/app/project_suite.py": "d99907f6631025f82fc1b7f3445749ac86e166ea348820d4970bc36f55de1f0f",
    "backend/app/worker_data.py": "dafbdbe5affdb5cf0a65cdd98a3df558270990a2790e4fb87b4de6e62f1e5c52",
    "tools/ci/project_execution.py": "c9a8e795c707df7c731f22f2953affec843c48872e192e15e0a6de5ce50f4f4e",
    ".github/workflows/byteorder-repaired-build.yml": "3c628a8c1eed027b46aa5b137eb7c3a2274e4ed7a13070d288fc14a3d91bc42d",
    "tools/ci/project_process.py": "12dfbd9703d668d9be8e621b5ac5cd06273f8110d8aae9f32fd9da18d5eff70e",
}


def printing(names, text):
    """Every test passes and prints `text(name)`, as CTest records it when it keeps the whole of it."""
    passing = github.tests(names)

    def script(argv, step, plan):
        outcome = passing(argv, step, plan)
        if getattr(outcome, "junit", None):
            for name in names:
                mark = 'name="%s" status="run">' % name
                if mark in outcome.junit:
                    outcome.junit = outcome.junit.replace(
                        mark, mark + "<system-out>" + escape(text(name)) + "</system-out>"
                    )
        return outcome

    return script


def produced(request, run_id, script, release=None):
    if release is None:
        raw, _ = github.produce(request, run_id, script, {})
    else:
        bundle = worker.bundle
        with patch.object(worker, "bundle", side_effect=lambda name: bundle(name, release=release)):
            raw, _ = github.produce(request, run_id, script, {})
    returned = read_archive(raw)
    return wire.decode(returned["comparison.json"]), returned


def check_step(report, name="project-tests"):
    return next(s for s in report["response"]["stages"] if s["name"] == name)


class TheRelease(unittest.TestCase):
    def test_v23_and_v22_are_kept_exactly_as_they_were(self):
        """When this was written v23 was the newest helper. v24 came after it, so v23 is an archive too."""
        for release, kept in ((V23, WRITTEN_V23), (V22, INSTALLED_V22)):
            with self.subTest(release):
                files = worker.bundle("owner/repo", release=release)
                files["backend/app/project_ci.py"] = files["backend/app/project_ci.py"].replace(
                    b"owner/repo", b"__EXECUTION_REPOSITORY__"
                )
                self.assertEqual({name: sha256(raw) for name, raw in files.items()}, kept)
                self.assertEqual(released(release).WORKER_RELEASE, release)
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            self.assertEqual(module.ci.WORKER_RELEASE, wire.WORKER_RELEASE)

    def test_two_limits_are_new_and_the_helper_has_the_same_ones_as_the_app(self):
        before, with_v23 = released(V22).LIMITS, released(V23).LIMITS
        self.assertEqual({k: v for k, v in with_v23.items() if k in before}, before, "no limit of v22 changed")
        self.assertEqual(
            {k: v for k, v in with_v23.items() if k not in before},
            dict(passed_output_bytes=65536, junit_bytes=2 * 1048576),
        )
        self.assertEqual({k: v for k, v in wire.LIMITS.items() if k in with_v23}, with_v23, "nor since")
        self.assertIn(before, wire.EARLIER_LIMITS, "a request made for v19 to v22 is still known")
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            self.assertEqual(module.ci.LIMITS, wire.LIMITS)
        self.assertEqual(outcomes.JUNIT_BYTES, wire.JUNIT_BYTES)
        self.assertEqual(wire.JUNIT_BYTES, wire.LIMITS["junit_bytes"])
        # Twenty-five tests that each print all a passing test may keep still fit in one record.
        self.assertLess(wire.LIMITS["tests"] * wire.LIMITS["passed_output_bytes"], wire.LIMITS["junit_bytes"])


class TheHelpersReader(unittest.TestCase):
    """The helper stops a record that is too large before reading it. Its reader keeps a bound of its own."""

    RECORD = (
        '<testsuite tests="1" failures="0"><testcase name="t" status="run">'
        "<system-out>%s</system-out></testcase></testsuite>"
    )

    def test_it_reads_what_v23_keeps_and_refuses_more(self):
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            read = importlib.import_module("backend.app.project_suite").suite_result
            self.assertTrue(read(self.RECORD % ("x" * 300000), ["t"], wire.JUNIT_BYTES)["passed"])
            with self.assertRaisesRegex(Exception, "Unexpected CTest XML content"):
                read(self.RECORD % ("x" * wire.JUNIT_BYTES), ["t"], wire.JUNIT_BYTES)

    def test_asked_for_no_limit_it_keeps_the_one_it_always_had(self):
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            read = importlib.import_module("backend.app.project_suite").suite_result
            self.assertTrue(read(self.RECORD % ("x" * 200000), ["t"])["passed"])
            with self.assertRaisesRegex(Exception, "Unexpected CTest XML content"):
                read(self.RECORD % ("x" * 300000), ["t"])


class TheTestCommand(unittest.TestCase):
    def setUp(self):
        self.files = library(3)
        self.config, self.checks = built(self.files), suite(["t01", "t02", "t03"])

    def test_v23_asks_ctest_to_keep_more_and_the_record_stays_the_last_argument(self):
        request = a_request(wire, self.files, self.config, self.checks, PLATFORM)
        argv = by_name(wire.approved_steps(request))["project-tests"]
        at = argv.index("--test-output-size-passed")
        self.assertEqual(argv[at : at + 2], KEPT)
        self.assertEqual(argv[-2], "--output-junit", "the helper reads the record named by the last argument")
        self.assertTrue(argv[-1].endswith("project-tests-junit.xml"))
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            self.assertEqual(module.ci.approved_steps(request), wire.approved_steps(request), "both sides agree")

    def test_a_plan_shows_the_commands_it_always_did(self):
        """Nothing says a v23 helper will run it, so no plan, saved or new, reads differently."""
        commands = wire.steps(self.files, self.config, self.checks, PLATFORM, "original")
        self.assertNotIn("--test-output-size-passed", by_name(commands)["project-tests"])
        self.assertEqual(commands, released(V22).steps(self.files, self.config, self.checks, PLATFORM, "original"))
        kept = wire.steps(self.files, self.config, self.checks, PLATFORM, "original", whole_output=True)
        without = [dict(step, argv=[a for a in step["argv"] if a not in KEPT]) for step in kept]
        self.assertEqual(without, commands, "one argument and its value are the only difference")

    def test_a_request_made_for_v22_is_read_as_before(self):
        older = released(V22)
        request = a_request(older, self.files, self.config, self.checks, PLATFORM)
        self.assertEqual(request["capture_plan"]["runner"]["limits"], older.LIMITS)
        self.assertEqual(wire.validate(request), self.files)
        self.assertEqual(wire.approved_steps(request), older.approved_steps(request))
        self.assertNotIn("--test-output-size-passed", by_name(wire.approved_steps(request))["project-tests"])

    def test_v23_does_not_run_a_request_made_for_v22(self):
        request = a_request(released(V22), self.files, self.config, self.checks, PLATFORM)
        with self.assertRaises(ValueError) as refused:
            github.produce(request, 46000000401, github.tests(["t01", "t02", "t03"]), {})
        self.assertIn("earlier build helper", str(refused.exception))

    def test_a_request_cannot_claim_v22s_limits_and_v23s_command(self):
        """The limits a request carries decide its command; nobody can ask for one with the other."""
        request = a_request(wire, self.files, self.config, self.checks, PLATFORM)
        mixed = dict(request["capture_plan"]["runner"], limits=released(V22).LIMITS)
        plan = dict(request["capture_plan"], runner=mixed)
        changed = dict(request, capture_plan=plan, capture_plan_sha256=wire.identity(plan))
        changed["review_sha256"] = wire.identity({k: v for k, v in changed.items() if k != "review_sha256"})
        self.assertNotIn("--test-output-size-passed", by_name(wire.approved_steps(changed))["project-tests"])


class WhatAPassingTestPrints(unittest.TestCase):
    """A whole run through the helper's own code, with tests that print more than CTest used to keep."""

    def setUp(self):
        self.files = library(25)
        self.config, self.checks = built(self.files), suite(TWENTY_FIVE)

    def long_output(self, changed=None):
        """Each test prints 40,000 bytes; `changed` names one whose output differs near its end."""

        def text(name):
            body = ("%s line of output\n" % name) * (40000 // len("%s line of output\n" % name))
            return body + ("the answer is 275\n" if name == changed else "the answer is 19\n")

        return text

    def test_v23_keeps_a_megabyte_of_what_tests_print_and_both_sides_accept_it(self):
        request = a_request(wire, self.files, self.config, self.checks, PLATFORM)
        report, returned = produced(request, 46000000402, printing(TWENTY_FIVE, self.long_output()))
        self.assertNotIn("evidence_failure", report["response"])
        self.assertTrue(wire.verify_response(request, report, returned))
        record = check_step(report)["ctest_junit"]
        self.assertGreater(len(record.encode()), 1000000)
        self.assertLessEqual(len(record.encode()), wire.JUNIT_BYTES)
        self.assertEqual(report["environment"]["worker_release"], wire.WORKER_RELEASE)

    def test_v22_stopped_at_the_same_run(self):
        request = a_request(released(V22), self.files, self.config, self.checks, PLATFORM)
        report, _ = produced(request, 46000000403, printing(TWENTY_FIVE, self.long_output()), release=V22)
        self.assertEqual(report["response"]["evidence_failure"]["kind"], "storage_bound")

    def test_a_record_larger_than_v23_keeps_still_stops_the_run(self):
        request = a_request(wire, self.files, self.config, self.checks, PLATFORM)
        huge = lambda name: "x" * 100000  # noqa: E731
        report, _ = produced(request, 46000000404, printing(TWENTY_FIVE, huge))
        self.assertEqual(report["response"]["evidence_failure"]["kind"], "storage_bound")

    def test_a_difference_near_the_end_of_a_long_output_is_found(self):
        """The reason for this release: past the first kilobyte, nothing was compared."""
        request = a_request(wire, self.files, self.config, self.checks, PLATFORM)
        original, _ = produced(request, 46000000405, printing(TWENTY_FIVE, self.long_output()))
        target, _ = produced(request, 46000000406, printing(TWENTY_FIVE, self.long_output(changed="t07")))
        rules, partly = outcomes.OUTPUT_RULES, set()
        left = outcomes.case_outputs(original["response"]["stages"], rules, partly)
        right = outcomes.case_outputs(target["response"]["stages"], rules, partly)
        self.assertEqual(set(left), set(TWENTY_FIVE), "every test's output was read from a record over 256 KiB")
        proof = outcomes.compare_outputs(left, right, TWENTY_FIVE, partly, rules=rules)
        self.assertEqual(proof["different"], ["t07"])
        self.assertEqual(proof["missing"], [])
        self.assertNotIn("not_kept", proof)
        self.assertTrue(left["t07"][0].endswith("the answer is 19\n"))
        self.assertTrue(right["t07"][0].endswith("the answer is 275\n"))

    def test_a_sanitizer_report_is_still_found_in_a_long_record(self):
        message = "src/kit.c:12:3: runtime error: load of value 72, which is not a valid value for type 'bool'"
        text = self.long_output()
        request = a_request(wire, self.files, self.config, self.checks, PLATFORM)
        report, _ = produced(
            request, 46000000407, printing(TWENTY_FIVE, lambda name: text(name) + (message if name == "t03" else ""))
        )
        texts = "\n".join(observations._texts(check_step(report)))
        self.assertIn(message, texts)


def stop_unexpected(*args, **kwargs):
    raise AssertionError("This check uses only in-process stand-ins.")


class AWholeCheckWithLongOutput(unittest.TestCase):
    """From the plan to the compared result: the original machine, then the target, each through the helper's
    own code, with every test printing 60,000 bytes. Both records pass 256 KiB, where v22 stopped."""

    LONG = 60000

    def run_check(self, changed=None):
        from test_remote_build import TEST_NAMES
        from test_whole_check import EXAMPLE, PERSON
        from mission_control_next.workflow.guided import journey_execution

        passing = github.tests(TEST_NAMES)
        line = "one line of what a test prints\n"
        body = line * (self.LONG // len(line))

        def script(argv, step, plan):
            outcome = passing(argv, step, plan)
            if getattr(outcome, "junit", None):
                target = plan["platform"]["cpu"] == "arm64"
                for name in TEST_NAMES:
                    end = "the answer is 275\n" if target and name == changed else "the answer is 19\n"
                    mark = 'name="%s" status="run">' % name
                    self.assertIn(mark, outcome.junit)
                    outcome.junit = outcome.junit.replace(
                        mark, mark + "<system-out>" + escape(body + end) + "</system-out>"
                    )
            return outcome

        with tempfile.TemporaryDirectory() as folder:
            workspace = Path(folder)
            application.initialize(workspace)
            binding = github.connect(workspace)
            client = github.StandInGitHub(workspace, binding, script)
            project = application.import_submission(EXAMPLE.name, EXAMPLE.read_bytes(), "Long", workspace, draft=True)
            value = application.start_journey(
                project["project"]["id"], "linux-x64", "linux-arm64", "", "codex", None, None, workspace
            )
            run_id = value["id"]

            def decide(value, decision, **options):
                return journey.decide(
                    workspace, run_id, value["decision_hash"], decision, PERSON, options=options, defer=True
                )

            def remote(workspace, root, value, token):
                return journey_execution.run(workspace, root, value, token=token, github=client)

            with (
                patch("mission_control_next.github.jobs.github_account.github_binding", return_value=(binding, None)),
                patch(
                    "mission_control_next.llvm_clang.local_analysis.analyze",
                    return_value={"findings": [], "stages": []},
                ),
                patch("mission_control_next.github.jobs.GitHub.api", side_effect=stop_unexpected),
                patch("mission_control_next.workflow.repairs.repair_delivery.launch", side_effect=stop_unexpected),
                patch.object(journey, "schedule", side_effect=stop_unexpected),
            ):
                decide(value, "baseline_capture", inspect_only=True)
                value = journey.advance(workspace, run_id, remote=remote)
                value = decide(value, "keep_after_analysis")
                decide(value, "test", review_failure=True)
                value = journey.advance(workspace, run_id, remote=remote)
            runs = {r["document"]["label"]: r["document"] for r in value["executions"]}
            return TEST_NAMES, runs["Original baseline"], runs["Target tests"]

    def records(self, result):
        return [s["ctest_junit"] for s in result["stages"] if s.get("ctest_junit")]

    def test_the_same_long_output_on_both_machines_matches_and_all_of_it_was_compared(self):
        names, original, target = self.run_check()
        self.assertTrue(original["passed"])
        for result in (original, target):
            self.assertGreater(len(self.records(result)[0].encode()), 262144, "more than v22 kept")
            self.assertEqual(result["environment"]["worker_release"], wire.WORKER_RELEASE)
        self.assertTrue(target["passed"], "the helper and the app both read a record v22 could not keep")
        self.assertTrue(target["matched"])
        proof = target["output_comparison"]
        self.assertEqual((proof["different"], proof["missing"]), ([], []))
        self.assertNotIn("not_kept", proof, "nothing was left uncompared")

    def test_a_difference_in_the_last_line_of_60000_bytes_fails_the_check_and_names_the_test(self):
        names, original, target = self.run_check(changed=names_last())
        self.assertTrue(original["passed"])
        self.assertFalse(target["passed"])
        self.assertEqual(target["output_comparison"]["different"], [names_last()])
        self.assertNotIn("not_kept", target["output_comparison"])


def names_last():
    from test_remote_build import TEST_NAMES

    return TEST_NAMES[-1]


class WhoHasToUpdate(unittest.TestCase):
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

    def start(self):
        # Thirty tests, so the plan names the 25 it runs: a helper is asked for by what a plan names.
        view = application.import_submission("library.zip", packed(library(30)), "Library", self.workspace, draft=True)
        return application.start_journey(
            view["project"]["id"], "linux-x64", "linux-arm64", "", "codex", None, None, self.workspace
        )

    def shown(self, value):
        commands = by_name(value["execution_scope"]["commands"])
        return next(argv for name, argv in commands.items() if "--output-junit" in argv)

    def test_nobody_has_to_update_from_v22(self):
        for release in (None, V22, "native-more-projects-v21", "native-larger-projects-v19"):
            with self.subTest(release or V23):
                self.connect(release)
                value = self.start()
                self.assertTrue(any(c["command"][0] == "{ctest}" for c in value["plan"]["checks"]))
                self.assertFalse(value["execution_scope"]["needs_check_worker"])

    def test_the_commands_shown_are_the_ones_the_connected_helper_runs(self):
        self.connect()
        with_v23 = self.start()
        self.assertEqual(self.shown(with_v23)[-4:-2], KEPT)
        saved = next(step["argv"] for step in with_v23["plan"]["commands"] if "--output-junit" in step["argv"])
        self.assertNotIn("--test-output-size-passed", saved, "the plan keeps the commands it was saved with")

        self.connect(V22)
        with_v22 = journey.status(self.workspace, with_v23["id"])
        self.assertNotIn("--test-output-size-passed", self.shown(with_v22))
        self.assertEqual(with_v22["execution_scope"]["commands"], with_v22["plan"]["commands"])

    def test_with_no_helper_connected_the_commands_are_the_plans_own(self):
        value = self.start()
        self.assertEqual(value["execution_scope"]["commands"], value["plan"]["commands"])
        self.assertNotIn("--test-output-size-passed", self.shown(value))


class TheOlderPage(unittest.TestCase):
    """The older project page makes its own plan and request, for the newest helper only."""

    def test_its_plan_shows_the_command_its_request_runs_and_the_run_is_recorded(self):
        from test_clang_analysis import AnalysisFixture

        fixture = AnalysisFixture(self.addCleanup)
        plan = fixture.baseline["document"]
        self.assertEqual(plan["commands"], wire.approved_steps(plan["request"]))
        tests = [step["argv"] for step in plan["commands"] if "--output-junit" in step["argv"]]
        self.assertTrue(tests)
        for argv in tests:
            self.assertEqual(argv[-4:-2], KEPT)
        saved = fixture.run_on_stand_in(fixture.baseline)
        self.assertTrue(saved["result"]["document"]["frozen"], "the run was accepted as this plan's result")


if __name__ == "__main__":
    unittest.main()

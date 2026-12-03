"""Unchanged-source analysis and diagnostic projections, using evidence instead of builds."""

from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import standin_github as github
from test_remote_build import TEST_NAMES
from test_whole_check import EXAMPLE

from mission_control_next import application as app
from mission_control_next.baseline_creation import planner
from mission_control_next.github import wire
from mission_control_next.llvm_clang import analysis, diagnostics
from mission_control_next.storage.identities import sha256
from mission_control_next.storage.project_store import IntegrityError
from mission_control_next.workflow.runs import execution


class AnalysisFixture:
    def __init__(self, add_cleanup):
        folder = tempfile.TemporaryDirectory()
        add_cleanup(folder.cleanup)
        self.workspace = Path(folder.name)
        for substitute in (
            patch(
                "mission_control_next.github.jobs.github_account.github_binding",
                side_effect=lambda workspace, binding: (binding, None),
            ),
            patch("mission_control_next.github.jobs.GitHub.api", side_effect=AssertionError("use stand-in GitHub")),
        ):
            substitute.start()
            add_cleanup(substitute.stop)
        app.initialize(self.workspace)
        binding = github.connect(self.workspace)
        self.client = github.StandInGitHub(self.workspace, binding, github.tests(TEST_NAMES))
        self.project = app.import_submission(
            EXAMPLE.name, EXAMPLE.read_bytes(), "Clang evidence", self.workspace, draft=True
        )["project"]["id"]
        self.baseline = planner.prepare(self.workspace, self.project, platform="linux-x64")
        self.revision = self.baseline["revision_id"]

    def prepare(self, **options):
        return analysis.prepare(self.workspace, self.project, target="linux-arm64", **options)

    def run_on_stand_in(self, plan):
        return execution.execute(
            self.workspace, plan["id"], plan["document"]["review_sha256"], actor="Self-test", github=self.client
        )


class AnalysisPlanning(unittest.TestCase):
    def setUp(self):
        self.fixture = AnalysisFixture(self.addCleanup)

    def test_a_failed_baseline_cannot_seed_analysis(self):
        fixture = self.fixture
        fixture.client.script = github.tests(TEST_NAMES, failing=[TEST_NAMES[0]])
        saved = fixture.run_on_stand_in(fixture.baseline)
        self.assertFalse(saved["result"]["document"]["frozen"])
        answer = fixture.prepare(baseline_plan=fixture.baseline["id"])
        self.assertEqual(answer.get("state"), "Original baseline required")
        self.assertEqual(analysis.project_analyses(fixture.workspace, fixture.revision), [])
        self.assertEqual(fixture.client.dispatches, 1)

    def test_reopening_refuses_a_baseline_with_a_nonfrozen_result(self):
        fixture = self.fixture
        baseline = fixture.run_on_stand_in(fixture.baseline)
        plan = fixture.prepare()
        self.assertEqual(analysis.validate_baseline_binding(fixture.workspace, plan), baseline)

        # Keep the result and all its evidence so only the frozen flag can trigger refusal.
        nonfrozen = deepcopy(baseline)
        nonfrozen["result"]["document"]["frozen"] = False
        with patch.object(execution, "reopen", return_value=nonfrozen) as reopen:
            with self.assertRaisesRegex(IntegrityError, "requires its preserved successful original baseline"):
                analysis.validate_baseline_binding(fixture.workspace, plan)
        reopen.assert_called_once_with(fixture.workspace, fixture.baseline["id"])

    def test_target_options_cannot_replace_the_frozen_checks_or_sources(self):
        fixture = self.fixture
        fixture.run_on_stand_in(fixture.baseline)
        for options in ({"checks": []}, {"source_mapping": {}}, {"build": []}):
            with self.subTest(options=options), self.assertRaisesRegex(ValueError, "Target .*options"):
                fixture.prepare(options=options)
        self.assertEqual(analysis.project_analyses(fixture.workspace, fixture.revision), [])

    def test_a_repository_name_does_not_override_saved_repository_and_owner_ids(self):
        fixture = self.fixture
        fixture.run_on_stand_in(fixture.baseline)
        for field in ("repository name", "repository id", "owner id"):
            with self.subTest(field=field):
                selected = deepcopy(fixture.client.binding)
                repository = selected["repository"]
                if field == "repository name":
                    repository["full_name"] += "-other"
                elif field == "repository id":
                    repository["id"] += 1
                else:
                    repository["owner"]["id"] += 1
                with patch.object(analysis.repository, "execution_binding", return_value=selected):
                    with self.assertRaisesRegex(ValueError, "differs from the frozen baseline"):
                        fixture.prepare()
        self.assertEqual(analysis.project_analyses(fixture.workspace, fixture.revision), [])
        self.assertEqual(fixture.client.dispatches, 1)

    def test_reopening_checks_the_exact_baseline_evidence_and_frozen_inputs(self):
        fixture = self.fixture
        baseline = fixture.run_on_stand_in(fixture.baseline)
        plan = fixture.prepare()
        self.assertEqual(analysis.validate_baseline_binding(fixture.workspace, plan), baseline)
        for field in ("artifact_sha256", "report_sha256"):
            with self.subTest(field=field):
                changed = deepcopy(plan)
                request = changed["document"]["request"]
                capture = request["capture_plan"]
                capture["baseline_reference"][field] = "a" * 64
                changed["document"]["request"] = wire.request(
                    capture, request["source_revision"], "target-analysis", repository=request["repository"]
                )
                with self.assertRaisesRegex(IntegrityError, "exact baseline/source/input/repository binding"):
                    analysis.validate_baseline_binding(fixture.workspace, changed)
        changed_repository = deepcopy(plan)
        request = changed_repository["document"]["request"]
        changed_repository["document"]["request"] = wire.request(
            request["capture_plan"], request["source_revision"], "target-analysis", repository="other-owner/builds"
        )
        with self.assertRaisesRegex(IntegrityError, "exact baseline/source/input/repository binding"):
            analysis.validate_baseline_binding(fixture.workspace, changed_repository)
        for field, substitute in (("checks", []), ("baseline_result_id", "different"), ("source_tree_sha256", "0")):
            with self.subTest(field=field):
                changed = deepcopy(plan)
                changed["document"][field] = substitute
                with self.assertRaisesRegex(IntegrityError, "exact baseline/source/input/repository binding"):
                    analysis.validate_baseline_binding(fixture.workspace, changed)

    def test_offline_reopen_only_reuses_the_exact_saved_plan(self):
        fixture = self.fixture
        fixture.run_on_stand_in(fixture.baseline)
        plan = fixture.prepare()
        with patch.object(analysis.repository, "execution_binding", return_value=None):
            self.assertEqual(fixture.prepare(), plan)
            for change in ({"renew": True}, {"options": {"sanitizers": []}}):
                with self.subTest(change=change):
                    self.assertEqual(fixture.prepare(**change).get("state"), "Execution connection required")
        saved = analysis.project_analyses(fixture.workspace, fixture.revision)
        self.assertEqual([row["plan"]["id"] for row in saved], [plan["id"]])
        self.assertIsNone(saved[0]["claim"])
        self.assertEqual(fixture.client.dispatches, 1)

    def test_a_completed_source_failure_cannot_be_replaced_by_renewal(self):
        fixture = self.fixture
        baseline = fixture.run_on_stand_in(fixture.baseline)
        plan = fixture.prepare()

        def target_failure(argv, step, capture):
            if step["name"] == "build":
                return github.Outcome(exit_code=1, stderr=b"src/delta.cpp:7:4: error: unsupported on target\n")
            return github.Outcome()

        fixture.client.script = target_failure
        saved = fixture.run_on_stand_in(plan)
        self.assertEqual(saved["analysis"]["outcome"], "source_compilation_failure")
        self.assertTrue(saved["analysis"]["completed"])
        self.assertEqual(fixture.prepare(renew=True), plan)
        self.assertEqual(execution.reopen(fixture.workspace, fixture.baseline["id"])["result"], baseline["result"])
        self.assertEqual(fixture.client.dispatches, 2)


class CompilerEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture = AnalysisFixture(cls.addClassCleanup)
        fixture.run_on_stand_in(fixture.baseline)
        cls.plan = fixture.prepare()["document"]
        cls.root = cls.plan["request"]["capture_plan"]["runner"]["workspace"]

    def stage(self, name, *, stdout="", stderr="", exit_code=0, reason=None, child_reaped=True):
        step = next(step for step in self.plan["commands"] if step["name"] == name)
        return dict(
            step,
            stdout=stdout,
            stderr=stderr,
            stdout_sha256=sha256(stdout.encode()),
            stderr_sha256=sha256(stderr.encode()),
            exit_code=exit_code,
            reason=reason,
            child_reaped=child_reaped,
        )

    def summarize(self, stages, files=None, *, version=2, cleanup=True):
        report = {
            "response": {"stages": stages, "cleanup_confirmed": cleanup, "platform": self.plan["platform"]},
            "ci": {},
            "environment": {},
            "dependencies": {},
        }
        return diagnostics.summarize(self.plan, report, files or {}, projection_version=version)

    def test_a_source_warning_does_not_turn_a_linker_failure_into_a_compile_failure(self):
        path = self.root + "/source/src/delta.cpp"
        warning = path + ":7:4: warning: conversion changes sign"
        linker = "ld.lld: error: undefined symbol: read_delta"
        stage = self.stage("build", stderr=f"building\n{warning}\n{linker}\n", exit_code=1)
        summary = self.summarize([self.stage("configure"), stage])
        self.assertEqual(summary["outcome"], "linker_failure")
        self.assertFalse(summary["compilation"]["succeeded"])
        source, unresolved = summary["findings"]
        self.assertEqual(source["raw"], warning)
        self.assertEqual(
            source["location"],
            {
                "raw_path": path,
                "execution_path": "src/delta.cpp",
                "original_path": "thermal-drift-cpp/src/delta.cpp",
                "generated_harness": False,
                "line": 7,
                "column": 4,
            },
        )
        self.assertEqual(
            source["evidence"],
            {
                "member": "streams/1-stderr",
                "line": 2,
                "nested_line": None,
                "scope": "process",
                "stage": "build",
                "stream_sha256": sha256(stage["stderr"].encode()),
            },
        )
        self.assertEqual((unresolved["category"], unresolved["location"]), ("linker", None))
        self.assertEqual(summary["coverage"]["unexecuted_operations"], [self.plan["commands"][2]])

    def test_build_output_cannot_hide_an_unreaped_process_or_missing_cleanup(self):
        configure = self.stage("configure")
        for cleanup, reaped in ((True, False), (False, True)):
            with self.subTest(cleanup=cleanup, reaped=reaped):
                build = self.stage("build", stdout="Built target thermal_drift", child_reaped=reaped)
                summary = self.summarize([configure, build], cleanup=cleanup)
                self.assertFalse(summary["completed"])
                self.assertEqual(summary["outcome"], "execution_resource_or_cleanup_failure")
                self.assertEqual(summary["compilation"]["succeeded"], reaped)

    def test_each_helpers_compile_database_is_read_up_to_its_own_size(self):
        """A saved summary is made again when its run is opened, so an earlier run must keep its limit."""
        member, newest = "retained/build/compile_commands.json", self.plan
        earlier = deepcopy(newest)
        request = earlier["request"]
        request["capture_plan"]["runner"]["limits"] = wire._V18
        request["capture_plan_sha256"] = wire.identity(request["capture_plan"])
        request["review_sha256"] = wire.identity({k: v for k, v in request.items() if k != "review_sha256"})
        stages = [self.stage("configure"), self.stage("build")]
        for plan, mebibytes in ((earlier, 1), (newest, 4)):
            for over in (0, 1):
                with self.subTest(limit=mebibytes, over=over), patch.object(type(self), "plan", plan):
                    files = {member: b" " * (mebibytes * 1048576 + over)}
                    found = self.summarize(stages, files)["compile_commands"]["unexamined_databases"]
                    self.assertEqual([issue["member"] for issue in found], [member])
                    said = "Compile database exceeds the %d MiB parsing limit." % mebibytes
                    (self.assertIn if over else self.assertNotIn)(said, found[0]["reason"])

    def test_a_bad_compile_database_contributes_no_rows_and_a_database_is_not_a_build_log(self):
        good = "retained/build/compile_commands.json"
        bad = "retained/build/other/compile_commands.json"
        large = "retained/build/large/compile_commands.json"
        source = self.root + "/source/"
        delta = {"directory": source, "file": source + "src/delta.cpp", "arguments": ["clang++", "-c", "src/delta.cpp"]}
        calibration = dict(delta, file=source + "src/calibration.cpp")
        unseen = dict(delta, file=source + "src/main.cpp")
        files = {
            good: json.dumps([delta, unseen]).encode(),
            bad: json.dumps([calibration, dict(delta, arguments=["clang++", "-o"])]).encode(),
            large: b" " * (4 * 1048576 + 1),
        }
        build = self.stage(
            "build",
            stdout=f"planning\nclang++ -c {delta['file']}\nBuilt target thermal_drift\nBuilt target thermal_drift\n",
        )
        summary = self.summarize([self.stage("configure"), build], files)
        database = summary["compile_commands"]
        self.assertEqual(database["state"], "Partially available")
        self.assertEqual(
            [(issue["member"], issue["sha256"]) for issue in database["unexamined_databases"]],
            [(bad, sha256(files[bad])), (large, sha256(files[large]))],
        )
        self.assertIn("4 MiB", database["unexamined_databases"][1]["reason"])
        self.assertEqual(
            [(row["source"]["execution_path"], row["build_stream_lines"]) for row in database["contexts"]],
            [("src/delta.cpp", [2]), ("src/main.cpp", [])],
        )
        self.assertEqual(summary["coverage"]["build_invocations_observed_for"], ["src/delta.cpp"])
        self.assertEqual(summary["coverage"]["compile_context_only"], ["src/main.cpp"])
        self.assertIn("src/calibration.cpp", summary["coverage"]["production_units_without_observed_build_invocation"])
        self.assertEqual(summary["compilation"]["completed_targets_from_logs"], ["thermal_drift"])
        self.assertIn("check_output", summary["coverage"]["declared_targets_without_completion_marker"])

    def replay(self, raw):
        stem = "ir/delta.ll"
        return (
            "retained/" + stem,
            {
                "argv": ["clang++", "-emit-llvm", "src/delta.cpp", "-o", self.root + "/" + stem],
                "cwd": self.root + "/source",
                "exit_code": 1,
                "stderr": "compiling\nsrc/delta.cpp:5:3: error: replay stopped\n",
                "llvm_sha256": sha256(raw),
            },
        )

    def test_replay_stdout_keeps_the_legacy_projection_and_current_nested_line_evidence(self):
        raw = b"; partial stand-in IR\n"
        member, record = self.replay(raw)
        noise = "src/delta.cpp:99: error: unexpected helper output"
        replay_json = json.dumps(record, indent=2)
        stage = self.stage("llvm-evidence", stdout=replay_json + "\n" + noise, exit_code=1)
        stages = [self.stage("configure"), self.stage("build"), stage]
        files = {member: raw}
        old = self.summarize(stages, files, version=1)
        new = self.summarize(stages, files)
        self.assertNotIn("projection_version", old)
        self.assertEqual(new["projection_version"], 2)
        json_stderr = next(line for line in replay_json.splitlines() if line.lstrip().startswith('"stderr"'))
        self.assertEqual(
            [row["raw"] for row in old["findings"]], [json_stderr, noise, "src/delta.cpp:5:3: error: replay stopped"]
        )
        self.assertEqual(len(new["findings"]), 1)
        (finding,) = new["findings"]
        self.assertEqual(finding["id"], old["findings"][2]["id"])
        self.assertEqual(finding["location"]["original_path"], "thermal-drift-cpp/src/delta.cpp")
        self.assertEqual(
            finding["evidence"],
            {
                "member": "streams/2-stdout",
                "line": None,
                "nested_line": 2,
                "scope": "IR replay record stderr",
                "stage": "llvm-evidence",
                "stream_sha256": sha256(stage["stdout"].encode()),
            },
        )
        self.assertEqual(new["outcome"], "ir_generation_failure")
        self.assertTrue(new["compilation"]["succeeded"])
        self.assertEqual(new["llvm_ir"]["available_count"], 0)
        self.assertIn("src/delta.cpp", new["llvm_ir"]["requested_sources_without_ir"])

    def test_ir_with_missing_or_different_bytes_is_refused_even_if_the_command_succeeded(self):
        raw = b"; expected stand-in IR\n"
        member, record = self.replay(raw)
        commands = {"retained/ir/commands.json": json.dumps([dict(record, exit_code=0)]).encode()}
        stages = [self.stage("configure"), self.stage("build"), self.stage("llvm-evidence")]
        valid = self.summarize(stages, dict(commands, **{member: raw}))
        self.assertEqual(valid["llvm_ir"]["available_count"], 1)
        for files in (commands, dict(commands, **{member: b"; different IR\n"})):
            with self.subTest(files=list(files)), self.assertRaisesRegex(IntegrityError, "IR bytes differ"):
                self.summarize(stages, files)

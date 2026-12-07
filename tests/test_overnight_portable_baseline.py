"""a portable capture is complete data for one exact source and check plan."""

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import standin_github as github

from mission_control_next.baseline_creation import capture_kit, portable_format
from mission_control_next.github import wire
from mission_control_next.storage.identities import sha256
from mission_control_next.workflow.guided import portable_baseline


class PortableCapture(unittest.TestCase):
    def test_correctly_sealed_baseline_for_a_different_build_configuration_is_refused(self):
        check = {"name": "check", "command": ["{program}"], "inputs": {"stdin": ""}}
        value = {
            "plan": {"original": "linux-x64", "checks": [check], "configuration": {"build": {"system": "direct"}}},
            "root": {"document": {"source_tree_sha256": "c" * 64}},
        }
        document = dict(
            portable_baseline.binding(value),
            revision="a" * 32,
            origin={"kind": "original-machine"},
            observations=[{"name": "check", "stdout": "result\n", "stderr": "", "exit_code": 0}],
        )
        self.assertEqual(portable_baseline.validate(value, json.dumps(portable_format.seal(document))), document)
        different = dict(document, configuration_sha256="d" * 64)
        with self.assertRaisesRegex(ValueError, "build configuration differs"):
            portable_baseline.validate(value, json.dumps(portable_format.seal(different)))

    def test_two_truncated_ctest_outputs_cannot_count_as_matching_observations(self):
        root = "/stand-in"
        checks = [{"name": "suite", "command": ["{ctest}"]}]
        inventory = {
            "name": "suite-inventory",
            "phase": "inventory",
            "exit_code": 0,
            "stdout": json.dumps({"tests": [{"name": "runs", "command": [root + "/build/demo"]}]}),
        }

        def observations(output):
            stage = dict(
                name="suite",
                exit_code=0,
                child_reaped=True,
                ctest_junit='<testsuite tests="1"><testcase name="runs" status="run">'
                "<system-out>" + output + "</system-out></testcase></testsuite>",
            )
            return portable_format.observations([inventory, stage], checks, root, None, "demo")

        complete = observations("reported result")
        self.assertEqual(complete[0]["suite"][0]["command"], ["{program}"])
        self.assertTrue(portable_format.compare_rows(complete, complete)["matched"])

        truncated = observations("Output has been truncated")
        answer = portable_format.compare_rows(truncated, truncated)
        self.assertFalse(answer["matched"])
        self.assertEqual(
            answer["checks"][0],
            {"name": "runs", "matched": False, "output_available": False, "inventory_matched": True},
        )

    def test_capture_rejects_source_changed_by_a_stand_in_check(self):
        with tempfile.TemporaryDirectory() as directory:
            kit = Path(directory)
            root = kit / "capture"
            source = root / "source" / "main.c"
            source.parent.mkdir(parents=True)
            source.write_bytes(b"reviewed source")
            platform = dict(wire.PLATFORMS["linux-x64"])
            old_root = "/reviewed/workspace"
            argument = old_root + "/literal-input"
            plan = {
                "baseline": {
                    "platform": platform,
                    "checks": [{"name": "observe", "command": ["{program}", argument]}],
                },
                "files": {"main.c": sha256(source.read_bytes())},
                "configuration": {
                    "dependencies": {"manager": "none"},
                    "sanitizers": [],
                    "build": {"executable": "demo"},
                },
                "commands": [
                    {"name": "observe", "phase": "check", "argv": [old_root + "/build/demo", argument], "stdin": ""}
                ],
                "worker_root": old_root,
                "limits": {"check": 15},
                "output_limit": 8192,
                "program_is_test": False,
            }

            def stand_in(*args, **kwargs):
                source.write_bytes(b"changed by the stand-in")
                return dict(exit_code=0, reason=None, child_reaped=True, stdout=b"observed", stderr=b"")

            with (
                github._worker(github.REPOSITORY["full_name"]),
                patch.dict(sys.modules, portable_format=portable_format),
            ):
                with patch.object(capture_kit, "host_platform", return_value=platform):
                    with patch("tools.ci.project_execution.environment", return_value={"GITHUB_TOKEN": "stand-in"}):
                        with patch("tools.ci.project_process.capture", side_effect=stand_in) as invoke:
                            with self.assertRaisesRegex(ValueError, "changed the original source"):
                                capture_kit.capture(kit, root, plan)
            invoke.assert_called_once_with(
                [root.as_posix() + "/build/demo", argument],
                data=b"",
                seconds=15,
                limit=8192,
                env={},
                cwd=kit,
            )

"""Release 18 plans and verifies inside the stand-in runner."""

from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import standin_github as github
from test_remote_build import RUN, a_request, by_name, released

from mission_control_next import application
from mission_control_next.baseline_creation import planner
from mission_control_next.github import wire, worker
from mission_control_next.github.artifacts import read_archive

V17 = "native-compiler-short-names-v17"
PLATFORM = wire.PLATFORMS["linux-x64"]
REFUSED = "Declared dependencies cannot be silently skipped"


def project(packages="", headers=0, **extra):
    return {
        "CMakeLists.txt": (
            "cmake_minimum_required(VERSION 3.20)\nproject(example CXX)\n"
            + packages
            + "\nadd_executable(example main.cpp)\nenable_testing()\nadd_test(NAME run COMMAND example)\n"
        ).encode(),
        "main.cpp": b"int main() { return 0; }\n",
        **{f"include/{n}/header.h": b"#pragma once\n" for n in range(1, headers + 1)},
        **extra,
    }


class HelperV18(unittest.TestCase):
    def plan(self, files, **options):
        raw = BytesIO()
        with ZipFile(raw, "w") as bundle:
            for name, contents in files.items():
                bundle.writestr(name, contents)
        with tempfile.TemporaryDirectory() as folder:
            workspace = Path(folder)
            view = application.import_submission("release-check.zip", raw.getvalue(), workspace=workspace)
            return planner.proposal(workspace, view["project"]["id"], platform="linux-x64", options=options)

    def test_optional_packages_are_named_once_and_the_worker_configures_without_them(self):
        files = project(
            """
# find_package(CommentOnly REQUIRED)
#[=[find_package(BlockComment REQUIRED)]=]
set(message "find_package(QuotedText REQUIRED)")
find_package(Threads REQUIRED)
find_package(example REQUIRED)
find_package(Foo QUIET) # REQUIRED only appears here as a comment
find_package([=[ZLIB]=]
    # REQUIRED, if this comment were code
    QUIET OPTIONAL_COMPONENTS support)
""",
            **{"cmake/more.cmake": b"find_package(Foo)\n"},
        )
        plan, selected = self.plan(files)
        expected = [
            "Optional CMake package Foo is not fetched. The project is built without it.",
            "Optional CMake package ZLIB is not fetched. The project is built without it.",
        ]
        self.assertEqual(plan["missing_configuration"], [])
        self.assertEqual(plan["notes"], expected)
        self.assertTrue(all(note in plan["warnings"] for note in expected))
        wanted = ["-DCMAKE_DISABLE_FIND_PACKAGE_Foo=TRUE", "-DCMAKE_DISABLE_FIND_PACKAGE_ZLIB=TRUE"]
        self.assertEqual(
            [item for item in by_name(plan["commands"])["configure"] if "DISABLE_FIND_PACKAGE" in item], wanted
        )
        config = plan["configuration"]
        request = a_request(wire, selected, config, plan["checks"], PLATFORM)
        archive, _ = github.produce(request, 46000000001, github.tests(["run"]), {})
        returned = read_archive(archive)
        report = wire.decode(returned["comparison.json"])
        wire.verify_response(request, report, returned)
        recorded = report["response"]["stages"]
        # Since helper v24 each check is run a second time, after all of them. The plan's own commands come
        # first, as they always did.
        first = [step["name"] for step in recorded if step["phase"] != "repeat"]
        self.assertEqual(first, [step["name"] for step in plan["commands"]])
        self.assertEqual([step["name"] for step in recorded[len(first) :]], ["existing_ctest_suite-again"])
        configure = by_name(recorded)["configure"]
        self.assertEqual([item for item in configure if "DISABLE_FIND_PACKAGE" in item], wanted)
        self.assertNotIn("dependency", {step["phase"] for step in recorded})

    def test_a_required_call_wins_over_a_quiet_call_even_in_a_long_declaration(self):
        files = project(
            "find_package(Foo QUIET)",
            **{"cmake/needs.cmake": ('find_package("Foo" COMPONENTS ' + "extra " * 40 + ' "REQUIRED")').encode()},
        )
        plan, selected = self.plan(files)
        self.assertTrue(any(REFUSED in message for message in plan["missing_configuration"]))
        self.assertEqual(plan["commands"], [])
        with github._worker(github.REPOSITORY["full_name"]) as (runner, _):
            for protocol in (wire, runner.ci):
                with self.subTest(side=protocol.__name__), self.assertRaisesRegex(ValueError, REFUSED):
                    protocol.configuration(selected, plan["configuration"])

    def test_neither_manager_manifest_can_be_bypassed_by_selecting_none(self):
        cases = {
            "vcpkg.json": (b'{"name":"example","builtin-baseline":"' + b"a" * 40 + b'"}', ""),
            "conanfile.txt": (b"[requires]\nfmt/10.2.1\n[generators]\nCMakeDeps\n", ""),
            "cmake/nested/conanfile.txt": (b"[requires]\nfmt/10.2.1\n", "find_package(Foo)"),
        }
        no_manager = dict(manager="none", manifest=None, tool_version=None)
        with github._worker(github.REPOSITORY["full_name"]) as (runner, _):
            for name, (raw, packages) in cases.items():
                with self.subTest(manifest=name):
                    plan, selected = self.plan(project(packages, **{name: raw}), dependencies=no_manager)
                    self.assertTrue(any(REFUSED in message for message in plan["missing_configuration"]))
                    self.assertEqual(plan["commands"], [])
                    for protocol in (wire, runner.ci):
                        with self.subTest(side=protocol.__name__), self.assertRaisesRegex(ValueError, REFUSED):
                            protocol.configuration(selected, plan["configuration"])

    def test_cglm_size_include_list_is_admitted_and_twenty_remains_the_limit(self):
        plan, selected = self.plan(project(headers=17))
        self.assertEqual(plan["missing_configuration"], [])
        self.assertEqual(len(plan["configuration"]["build"]["include_dirs"]), 18)
        request = a_request(wire, selected, plan["configuration"], plan["checks"], PLATFORM)
        archive, _ = github.produce(request, 46000000002, github.tests(["run"]), {})
        returned = read_archive(archive)
        wire.verify_response(request, wire.decode(returned["comparison.json"]), returned)
        with github._worker(github.REPOSITORY["full_name"]) as (runner, _):
            for protocol in (wire, runner.ci):
                with self.subTest(side=protocol.__name__):
                    at_limit = project(headers=19)
                    config = protocol.inspect(at_limit)["config"]
                    self.assertEqual(len(config["build"]["include_dirs"]), 20)
                    protocol.configuration(at_limit, config)
                    over = project(headers=20)
                    with self.assertRaisesRegex(ValueError, "Too many include directories"):
                        protocol.configuration(over, protocol.inspect(over)["config"])

    def test_the_v17_runner_request_and_evidence_keep_their_own_limits_and_commands(self):
        older = released(V17)
        bundle = worker.bundle

        def old_bundle(repository):
            return bundle(repository, release=V17)

        files = project(headers=15)
        request = a_request(older, files, older.inspect(files)["config"], RUN, PLATFORM)
        self.assertIn(older.LIMITS, wire.EARLIER_LIMITS)
        self.assertNotIn("include_dirs", older.LIMITS)
        self.assertEqual(wire.validate(request), files)
        self.assertEqual(wire.approved_steps(request), older.approved_steps(request))
        with patch.object(github.worker, "bundle", side_effect=old_bundle):
            archive, _ = github.produce(request, 46000000003, github.tests([]), {})
        retained = read_archive(archive)
        report = wire.decode(retained["comparison.json"])
        self.assertEqual(report["environment"]["worker_release"], V17)
        wire.verify_response(request, report, retained)
        older.verify_response(request, report, retained)

        oversized = project(headers=17)
        changed = a_request(wire, oversized, wire.inspect(oversized)["config"], RUN, PLATFORM)
        changed["capture_plan"]["runner"]["limits"] = older.LIMITS
        changed["capture_plan_sha256"] = wire.identity(changed["capture_plan"])
        changed["review_sha256"] = wire.identity({k: v for k, v in changed.items() if k != "review_sha256"})
        with self.assertRaisesRegex(ValueError, "Too many include directories"):
            wire.validate(changed)

        with github._worker(github.REPOSITORY["full_name"]) as (runner, _):
            runner.ci.verify_response(request, report, retained)
            self.assertEqual(runner.ci.approved_steps(request), older.approved_steps(request))
            with self.assertRaisesRegex(ValueError, "earlier build helper"):
                runner.ci.validate(request, historical=False)
            with self.assertRaisesRegex(ValueError, "Too many include directories"):
                runner.ci.validate(changed)

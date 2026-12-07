"""build helper v31: a project can be built and tested for 32-bit x86 Linux.

code that keeps a pointer in an `int`, or counts on `long` being 64 bits, works on every 64-bit
machine and breaks on a 32-bit one. until v31 no check could run there: every machine Portsmith knew
was 64-bit.

GitHub has no 32-bit machine. its 64-bit x86 Linux machine runs a 32-bit program as is, and Ubuntu's
Clang there has the 32-bit sanitizer library. what that machine lacks is the 32-bit C and C++
libraries, which two commands the plan shows install from Ubuntu's own packages. so "Linux x86
32-bit" is a platform that's built, and tested, on another platform's machine.

these self-tests hold v31 to that and try to get more past it: a project with outside libraries,
valgrind beside a 32-bit build, a helper before v31, a machine that isn't the 64-bit x86 Linux one, an
install that fails, and a build that made a 64-bit program after all.

runs are played by the stand-in GitHub (standin_github.py), which runs the helper's own code;
nothing's built, nothing's installed, nobody's asked.
"""

import importlib.util
import io
import json
import pathlib
import re
import shutil
import tempfile
import unittest
import zipfile
from unittest.mock import patch

import standin_github as github
import test_accept_difference as accept
import test_build_folder as folder
import test_helper_v24 as v24
import test_helper_v28 as v28
import test_platform_differences as analysis
from test_helper_v26 import plain
from test_remote_build import RUN, SUITE, a_request, fixtures, released
from test_whole_check import PERSON

from mission_control_next.github import wire, worker
from mission_control_next.llvm_clang import machine_facts, platform_differences, stand_in_headers
from mission_control_next.reports import outcomes
from mission_control_next.workflow.guided import journey

V31 = "native-linux-32-bit-v31"
V30 = "native-linux-tools-v30"
X86 = "linux-x86"
LINUX, ARM, WINDOWS, MAC, NARROW = (
    wire.PLATFORMS[key] for key in ("linux-x64", "linux-arm64", "windows-x64", "macos-arm64", X86)
)
LIST = ["sudo", "apt-get", "update"]
INSTALL = ["sudo", "apt-get", "install", "-y", "--no-install-recommends", "gcc-multilib", "g++-multilib"]
TARGET = "--target=i686-linux-gnu"
# v31's files as installed in the build repo on 6 Dec 2026, archived when v32 was written.
INSTALLED_V31 = {
    ".github/workflows/byteorder-repaired-build.yml": "3c628a8c1eed027b46aa5b137eb7c3a2274e4ed7a13070d288fc14a3d91bc42d",
    "backend/app/project_ci.py": "0d7058850ef91fbb11d090a7d48c5f000c1c16b9f2305023a03eb0625634b5d4",
    "backend/app/project_execution_data.py": "d04fd13af72528a4bb62ab44c480287cade6a571fbb074bb0f69a0494426d43f",
    "backend/app/project_suite.py": "448f79ec93f6f6a49481d097dcbe0ba8ba9f672e777b89fe2e7d9658b5b19438",
    "backend/app/worker_data.py": "dafbdbe5affdb5cf0a65cdd98a3df558270990a2790e4fb87b4de6e62f1e5c52",
    "tools/ci/project_execution.py": "80a038998d5a0a3585eccf5b0e4d138ea538c7dfb7dbfcf393cc196ced3549d2",
    "tools/ci/project_process.py": "12dfbd9703d668d9be8e621b5ac5cd06273f8110d8aae9f32fd9da18d5eff70e",
}
CLANG = shutil.which("clang")


def by_name(commands):
    return {step["name"]: step["argv"] for step in commands}


def as_64_bit(commands):
    """the commands of a 32-bit build with the two things that make it one taken back out."""
    kept = [dict(step) for step in commands if "32-bit-libraries" not in step["name"]]
    for step in kept:
        step["argv"] = [word.replace("i686-linux-gnu", "x86_64-linux-gnu") for word in step["argv"]]
        if re.fullmatch(r"(?:\w+-)?llvm-\d+", step["name"]):
            # LLVM's form of a file of a project without CMake: the 64-bit machine's command names no target.
            step["argv"].remove("--target=x86_64-linux-gnu")
    return kept


class TheRelease(unittest.TestCase):
    def test_v31_and_v30_are_archives_and_v31_is_kept_exactly_as_it_was_installed(self):
        """when this was written v31 was the newest helper. v32 came after, so v31 is an archive too."""
        from mission_control_next.storage.identities import sha256

        self.assertIn(V31, worker.ARCHIVES)
        self.assertIn(V30, worker.ARCHIVES)
        self.assertEqual(released(V31).WORKER_RELEASE, V31)
        self.assertEqual(released(V30).WORKER_RELEASE, V30)
        files = worker.bundle("owner/repo", release=V31)
        files["backend/app/project_ci.py"] = files["backend/app/project_ci.py"].replace(
            b"owner/repo", b"__EXECUTION_REPOSITORY__"
        )
        self.assertEqual({name: sha256(raw) for name, raw in files.items()}, INSTALLED_V31)
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            self.assertEqual(module.ci.WORKER_RELEASE, wire.WORKER_RELEASE)

    def test_one_limit_was_new_and_the_helper_has_the_same_tables_as_the_app(self):
        before, with_v31 = released(V30).LIMITS, released(V31).LIMITS
        self.assertEqual({k: v for k, v in with_v31.items() if k in before}, before, "no limit of v30 changed")
        self.assertEqual({k: v for k, v in with_v31.items() if k not in before}, dict(linux_32_bit=1))
        self.assertEqual({k: v for k, v in wire.LIMITS.items() if k in with_v31}, with_v31, "nor since")
        self.assertIn(before, wire.EARLIER_LIMITS, "a request made for v30 is still known")
        self.assertIn(with_v31, wire.EARLIER_LIMITS, "and one made for v31")
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            for table in ("LIMITS", "PLATFORMS", "RUNNERS", "TRIPLES", "BUILT_ON"):
                self.assertEqual(getattr(module.ci, table), getattr(wire, table), table)
            self.assertEqual([list(argv) for argv in module.ci.LINUX_32_BIT], [LIST, INSTALL])
        self.assertEqual([list(argv) for argv in wire.LINUX_32_BIT], [LIST, INSTALL])

    def test_one_platform_is_new_and_every_other_is_as_it_was(self):
        before = released(V30)
        self.assertEqual(set(wire.PLATFORMS) - set(before.PLATFORMS), {X86})
        for table in ("PLATFORMS", "RUNNERS", "TRIPLES"):
            now = getattr(wire, table)
            self.assertEqual({k: v for k, v in now.items() if k != X86}, getattr(before, table), table)
        self.assertEqual(NARROW, {"os": "linux", "cpu": "i686"})
        self.assertEqual(wire.TRIPLES[X86], "i686-linux-gnu")

    def test_no_command_changed_on_any_platform_there_was(self):
        before = released(V30)
        for label, files, config, checks in fixtures():
            for key, platform in before.PLATFORMS.items():
                for phase in wire.PHASES:
                    with self.subTest(project=label, platform=key, phase=phase):
                        self.assertEqual(
                            wire.steps(files, config, checks, platform, phase),
                            before.steps(files, config, checks, platform, phase),
                        )

    def test_a_request_made_for_v30_still_reads_and_the_new_helper_does_not_run_it(self):
        files, config = plain()
        request = a_request(released(V30), files, config, SUITE + RUN, LINUX)
        self.assertEqual(wire.validate(request), files)
        self.assertEqual(wire.approved_steps(request), released(V30).approved_steps(request))
        with self.assertRaisesRegex(ValueError, "earlier build helper|changed"):
            github.produce(request, 46000000031, github.tests([]), {})

    def test_two_files_of_the_helper_changed(self):
        old, new = worker.bundle("owner/repo", release=V30), worker.bundle("owner/repo")
        self.assertEqual(sorted(old), sorted(new))
        self.assertEqual(
            sorted(name for name in new if new[name] != old[name]),
            ["backend/app/project_ci.py", "tools/ci/project_execution.py"],
        )

    def test_v30_cannot_be_asked_for_it(self):
        files, config = plain()
        with self.assertRaisesRegex(ValueError, "supported operating system and CPU pair"):
            a_request(released(V30), files, config, SUITE + RUN, NARROW)

    def test_a_request_with_an_earlier_helpers_limits_cannot_be_for_it(self):
        files, config = plain()
        self.assertEqual(wire.validate(a_request(wire, files, config, SUITE + RUN, NARROW)), files)
        with patch.object(wire, "LIMITS", dict(released(V30).LIMITS)):
            usual = a_request(wire, files, config, SUITE + RUN, LINUX)
            with self.assertRaisesRegex(ValueError, "32-bit Linux, which its build helper cannot build"):
                a_request(wire, files, config, SUITE + RUN, NARROW)
        self.assertEqual(wire.validate(usual), files, "for another platform, such a request reads")


class TheMachineItIsBuiltOn(unittest.TestCase):
    def test_it_is_built_on_the_64_bit_linux_machine_and_every_other_platform_on_its_own(self):
        self.assertEqual(wire.BUILT_ON, {X86: "linux-x64"})
        self.assertEqual(wire.built_on(NARROW), LINUX)
        self.assertEqual(wire.RUNNERS[X86], wire.RUNNERS["linux-x64"])
        for key, platform in wire.PLATFORMS.items():
            if key != X86:
                self.assertEqual(wire.built_on(platform), platform, key)
        with self.assertRaises(ValueError):
            wire.built_on({"os": "linux", "cpu": "i386"})

    def test_a_run_is_described_for_that_machine_and_keeps_its_own_platform(self):
        files, config = plain()
        described = wire.describe(files, SUITE + RUN, NARROW, "0" * 32, config)
        self.assertEqual((described["runner"], described["platform"]), ("ubuntu-24.04", NARROW))
        self.assertEqual(described["workspace"], wire.execution_root(LINUX))
        self.assertEqual(described["toolchain"], wire.toolchain(config, LINUX), "the same Clang and CMake")


class TheCommands(unittest.TestCase):
    """what a 32-bit build gets sent, by the app's rules and the helper's."""

    def test_the_two_install_commands_come_first_and_every_other_is_the_64_bit_one_with_the_32_bit_target(self):
        for label, files, config, checks in fixtures():
            if label in ("vcpkg", "conan"):
                continue
            for phase in wire.PHASES:
                with self.subTest(project=label, phase=phase):
                    narrow = wire.steps(files, config, checks, NARROW, phase)
                    usual = wire.steps(files, config, checks, LINUX, phase)
                    if phase == "target-verify":
                        self.assertEqual(narrow, usual, "nothing is built in this phase, so nothing is installed")
                        continue
                    # a project built in several of our modes has the mode before each name.
                    mode = narrow[0]["name"][: -len("32-bit-libraries-list")]
                    self.assertIn(mode, ("", "debug-", "fast-"))
                    self.assertEqual(
                        [(s["name"], s["argv"], s["phase"]) for s in narrow[:2]],
                        [
                            (mode + "32-bit-libraries-list", LIST, "dependency"),
                            (mode + "32-bit-libraries", INSTALL, "dependency"),
                        ],
                    )
                    self.assertEqual(as_64_bit(narrow), usual)
                    self.assertFalse([s for s in usual if "32-bit" in s["name"]])

    def test_every_compile_is_told_the_32_bit_target(self):
        for label, files, config, checks in fixtures():
            if label in ("vcpkg", "conan"):
                continue
            for phase in ("original", "target-check", "target-build", "target-analysis"):
                with self.subTest(project=label, phase=phase):
                    for step in wire.steps(files, config, checks, NARROW, phase):
                        argv = step["argv"]
                        if argv[0] in ("clang", "clang++"):
                            self.assertIn(TARGET, argv, step["name"])
                        if argv[0] == "cmake" and "-S" in argv:
                            flags = [a for a in argv if a.startswith(("-DCMAKE_C_FLAGS=", "-DCMAKE_CXX_FLAGS="))]
                            self.assertEqual(len(flags), 2, step["name"])
                            self.assertTrue(all(TARGET in a.split("=", 1)[1].split() for a in flags), flags)

    def test_the_64_bit_machine_keeps_the_commands_it_had_for_llvms_form(self):
        """only a platform built on another's machine names its target there: nothing else changed."""
        label, files, config, checks = next(f for f in fixtures() if f[2]["build"]["system"] == "direct")
        usual = [
            s for s in wire.steps(files, config, checks, LINUX, "target-analysis") if s["name"].startswith("llvm-")
        ]
        narrow = [
            s for s in wire.steps(files, config, checks, NARROW, "target-analysis") if s["name"].startswith("llvm-")
        ]
        self.assertTrue(usual and narrow, label)
        self.assertFalse(any(a.startswith("--target") for s in usual for a in s["argv"]))
        self.assertTrue(all(TARGET in s["argv"] for s in narrow))

    def test_a_project_with_outside_libraries_is_refused_by_both_sides(self):
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            for label, files, config, checks in fixtures():
                if label not in ("vcpkg", "conan"):
                    continue
                for side in (wire, module.ci):
                    with self.subTest(project=label, side=side.__name__):
                        with self.assertRaisesRegex(ValueError, "outside libraries cannot be built for 32-bit Linux"):
                            side.steps(files, config, checks, NARROW, "original")
                        self.assertTrue(side.steps(files, config, checks, LINUX, "original"))

    def test_valgrind_is_not_installed_beside_it_by_either_side(self):
        files, config = plain()
        asked = json.loads(json.dumps(config))
        asked["build"]["tools"] = ["valgrind"]
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            for side in (wire, module.ci):
                with self.subTest(side=side.__name__):
                    with self.assertRaisesRegex(ValueError, "valgrind is not installed beside a 32-bit build"):
                        side.steps(files, asked, SUITE + RUN, NARROW, "original")
                    self.assertTrue(side.steps(files, asked, SUITE + RUN, LINUX, "original"))

    def test_the_helper_makes_the_same_commands_as_the_app(self):
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            for label, files, config, checks in fixtures():
                if label in ("vcpkg", "conan"):
                    continue
                for phase in wire.PHASES:
                    with self.subTest(project=label, phase=phase):
                        self.assertEqual(
                            module.ci.steps(files, config, checks, NARROW, phase),
                            wire.steps(files, config, checks, NARROW, phase),
                        )

    def test_the_question_whether_valgrind_can_be_installed_is_no_for_a_32_bit_machine(self):
        plan = dict(original="linux-x64", configuration=dict(build=dict(system="cmake")))
        lacking = dict(program="valgrind")
        with tempfile.TemporaryDirectory() as scratch:
            workspace = pathlib.Path(scratch)
            ask = journey._valgrind_can_be_installed
            self.assertTrue(ask(workspace, dict(document=dict(target="linux-arm64")), plan, lacking))
            self.assertFalse(ask(workspace, dict(document=dict(target=X86)), plan, lacking))
            self.assertFalse(ask(workspace, dict(document=dict(target="linux-x64")), dict(plan, original=X86), lacking))


class ThroughTheHelpersOwnCode(unittest.TestCase):
    """the real v31 helper runs a request, with GitHub and every program played."""

    def carried_out(self, platform=NARROW, install=0, program=None, machine=None):
        """(the steps that ran, in order; the run's report, or the words the helper refused with).

        `install` = how the install command ends, `program` = what the build leaves as its program, and
        `machine` = what the build machine says it is, when not the 64-bit x86 one.
        """
        files, config = plain()
        request = a_request(wire, files, config, [RUN[0]], platform)
        ran = []
        passing = github.tests([])

        def script(argv, step, plan):
            ran.append((step["name"], argv))
            if step["name"] == "32-bit-libraries" and install:
                return github.Outcome(exit_code=install, stderr=b"E: Unable to locate package gcc-multilib\n")
            outcome = passing(argv, step, plan) or github.Outcome()
            if program is not None and step["phase"] == "build" and step["name"].endswith("build"):
                outcome.writes = {"build/" + config["build"]["executable"]: program}
            return outcome

        machines = dict(github.MACHINES, **({"i686": machine} if machine else {}))
        with patch.object(github, "MACHINES", machines):
            try:
                archive, _ = github.produce(request, 46000000031, script, {})
            except ValueError as refused:
                return ran, str(refused)
        with zipfile.ZipFile(io.BytesIO(archive)) as package:
            report = json.loads(package.read("comparison.json"))
        return ran, report

    def test_the_stand_in_machine_says_what_the_real_one_does(self):
        """GitHub's machine for a 32-bit build is the 64-bit x86 Linux one, and says so."""
        self.assertEqual(github.MACHINES["i686"], github.MACHINES["x86_64"])

    def test_the_libraries_are_installed_before_anything_is_configured_and_the_run_is_the_32_bit_platforms(self):
        ran, report = self.carried_out()
        self.assertEqual(ran[:2], [("32-bit-libraries-list", LIST), ("32-bit-libraries", INSTALL)])
        self.assertIn("configure", [name for name, _ in ran[2:]])
        self.assertTrue(all(stage["state"] == "passed" for stage in report["response"]["stages"]))
        self.assertEqual(report["response"]["platform"], NARROW)
        self.assertEqual(report["environment"]["worker_release"], wire.WORKER_RELEASE)

    def test_nothing_is_installed_for_a_64_bit_build(self):
        ran, report = self.carried_out(LINUX)
        self.assertFalse([name for name, argv in ran if name.startswith("32-bit") or argv[:1] == ["sudo"]])
        self.assertEqual(report["response"]["platform"], LINUX)

    def test_an_install_that_fails_stops_the_run_before_the_build(self):
        ran, report = self.carried_out(install=100)
        self.assertEqual([name for name, _ in ran], ["32-bit-libraries-list", "32-bit-libraries"], "nothing ran after")
        last = report["response"]["stages"][-1]
        self.assertEqual((last["name"], last["state"], last["exit_code"]), ("32-bit-libraries", "failed", 100))
        self.assertIn("Unable to locate package gcc-multilib", last["stderr"])

    def test_another_machine_than_the_64_bit_x86_one_is_refused(self):
        for machine in ("aarch64", "i686", "riscv64"):
            with self.subTest(machine):
                ran, refused = self.carried_out(machine=machine)
                self.assertEqual(ran, [], "nothing was run")
                self.assertIn("Actual runner differs", refused)

    def test_a_64_bit_machine_is_still_refused_a_run_meant_for_another(self):
        files, config = plain()
        request = a_request(wire, files, config, [RUN[0]], ARM)
        with patch.object(github, "MACHINES", dict(github.MACHINES, arm64="x86_64")):
            with self.assertRaisesRegex(ValueError, "Actual runner differs"):
                github.produce(request, 46000000031, github.tests([]), {})

    def test_a_64_bit_program_stops_the_run_before_any_test(self):
        """the compiler was told the platform. if it still made a 64-bit program, nothing's tested: a 64-bit
        result would be reported as a 32-bit one.
        """
        ran, report = self.carried_out(program=b"\x7fELF\x02\x01\x01" + bytes(57))
        self.assertNotIn("check", [step_phase(name) for name, _ in ran])
        text = json.dumps(report)
        self.assertIn("A program built for 32-bit Linux is a 64-bit program", text)

    def test_a_32_bit_program_is_tested(self):
        ran, report = self.carried_out(program=b"\x7fELF\x01\x01\x01" + bytes(45))
        self.assertTrue(all(stage["state"] == "passed" for stage in report["response"]["stages"]))
        self.assertNotIn("64-bit program", json.dumps(report))

    def test_a_64_bit_build_may_make_a_64_bit_program(self):
        ran, report = self.carried_out(LINUX, program=b"\x7fELF\x02\x01\x01" + bytes(57))
        self.assertTrue(all(stage["state"] == "passed" for stage in report["response"]["stages"]))


def step_phase(name):
    return "check" if name.startswith(("check", "suite")) else "other"


class WhoHasToUpdate(unittest.TestCase):
    setUp = v24.WhoHasToUpdate.setUp
    connect = v24.WhoHasToUpdate.connect

    def start(self, original="linux-x64", target="linux-arm64"):
        from mission_control_next import application

        view = application.import_submission(
            "library.zip", v24.packed(v24.library(30)), "Library", self.workspace, draft=True
        )
        return application.start_journey(
            view["project"]["id"], original, target, "", "codex", None, None, self.workspace
        )

    def test_nobody_has_to_update_from_v30_for_a_check_between_64_bit_machines(self):
        for release in (None, V30):
            with self.subTest(release or V31):
                self.connect(release)
                value = self.start()
                self.assertTrue(any(c["command"][0] == "{ctest}" for c in value["plan"]["checks"]))
                self.assertFalse(value["execution_scope"]["needs_check_worker"])
                self.assertNotIn("helper_cannot", value["execution_scope"])

    def test_a_check_to_or_from_32_bit_linux_needs_v31(self):
        for original, target in (("linux-x64", X86), (X86, "linux-x64")):
            with self.subTest(original=original, target=target):
                self.connect(V30)
                value = self.start(original, target)
                self.assertTrue(value["execution_scope"]["needs_check_worker"])
                self.assertEqual(value["execution_scope"]["helper_cannot"], "build for 32-bit Linux")
                with self.assertRaisesRegex(ValueError, "too old for this check"):
                    journey.decide(
                        self.workspace,
                        value["id"],
                        value["decision_hash"],
                        "baseline_capture",
                        PERSON,
                        options={"inspect_only": True},
                        defer=True,
                    )

    def test_a_check_is_sent_to_a_v30_helper_with_that_helpers_own_limits(self):
        from mission_control_next import application
        from mission_control_next.storage import settings
        from mission_control_next.workflow.guided import journey_execution

        with tempfile.TemporaryDirectory() as scratch:
            self.workspace = pathlib.Path(scratch)
            application.initialize(self.workspace)
            self.connect(V30)
            binding = settings.load(self.workspace)["github"]
            value = self.start()
            with patch("mission_control_next.github.jobs.github_account.github_binding", return_value=(binding, None)):
                journey.decide(
                    self.workspace,
                    value["id"],
                    value["decision_hash"],
                    "baseline_capture",
                    PERSON,
                    options={"inspect_only": True},
                    defer=True,
                )
                value = journey.status(self.workspace, value["id"])
                root = journey.journal.get(self.workspace, value["id"], "journey")
                plan = journey_execution.prepare(self.workspace, root, value)["document"]
            self.assertEqual(plan["limits"], released(V30).LIMITS)
            self.assertNotIn("linux_32_bit", plan["limits"])

    def test_with_v31_such_a_check_needs_no_update_and_shows_the_install_commands(self):
        self.connect(None)
        value = self.start("linux-x64", X86)
        self.assertFalse(value["execution_scope"]["needs_check_worker"])
        self.assertNotIn("helper_cannot", value["execution_scope"])
        value = self.start(X86, "linux-x64")
        self.assertFalse(value["execution_scope"]["needs_check_worker"])
        shown = [step["argv"] for step in value["execution_scope"]["commands"]]
        self.assertEqual(shown[:2], [LIST, INSTALL], "the original is the 32-bit one, and its plan shows them")


class WhatAPersonMeetsAtTheStart(unittest.TestCase):
    setUp = v24.WhoHasToUpdate.setUp

    def started(self, files, original, target):
        from mission_control_next import application

        view = application.import_submission("p.zip", v24.packed(files), "Project", self.workspace, draft=True)
        runs = lambda: [  # noqa: E731
            r for r in journey.journal.records(self.workspace, view["revision"]["id"]) if r["kind"] == "journey"
        ]
        try:
            value = application.start_journey(
                view["project"]["id"], original, target, "", "codex", None, None, self.workspace
            )
        except ValueError as refused:
            return str(refused), runs()
        return value, runs()

    def test_the_plan_says_where_a_32_bit_check_is_built(self):
        for original, target in (("linux-x64", X86), (X86, "linux-x64"), (X86, "windows-x64")):
            with self.subTest(original=original, target=target):
                self.setUp()
                value, runs = self.started(v24.library(3), original, target)
                self.assertEqual(value["plan"]["notes"].count(journey.NARROW_NOTE), 1)
                self.assertEqual(len(runs), 1)
                self.assertIn(journey.NARROW_NOTE, json.dumps(value["events"]), "the run's own history says it too")

    def test_a_check_between_64_bit_machines_has_no_such_note(self):
        value, _ = self.started(v24.library(3), "linux-x64", "linux-arm64")
        self.assertNotIn(journey.NARROW_NOTE, value["plan"].get("notes", []))

    def test_a_project_with_outside_libraries_is_refused_in_words_and_leaves_no_check_behind(self):
        from test_remote_build import WITH_CONAN, WITH_VCPKG

        for label, files in (("conan", WITH_CONAN), ("vcpkg", WITH_VCPKG)):
            for original, target in (("linux-x64", X86), (X86, "linux-x64")):
                with self.subTest(project=label, original=original, target=target):
                    self.setUp()
                    refused, runs = self.started(files, original, target)
                    self.assertIsInstance(refused, str, "the check was started")
                    self.assertIn("outside libraries cannot be checked to or from 32-bit Linux", refused)
                    self.assertEqual(runs, [])
            self.setUp()
            value, runs = self.started(files, "linux-x64", "linux-arm64")
            self.assertEqual(len(runs), 1, "between 64-bit machines the same project is checked: " + label)

    def test_the_original_named_later_gets_the_note_or_the_refusal(self):
        from test_remote_build import WITH_CONAN

        value, _ = self.started(v24.library(3), "unknown", "linux-x64")
        self.assertNotIn(journey.NARROW_NOTE, value["plan"].get("notes", []))
        value = journey.decide(
            self.workspace, value["id"], value["decision_hash"], "baseline_platform", PERSON, options={"original": X86}
        )
        self.assertEqual(value["plan"]["notes"].count(journey.NARROW_NOTE), 1)
        # a plan that already has the note keeps one: here the target is the 32-bit machine from the start.
        self.setUp()
        value, _ = self.started(v24.library(3), "unknown", X86)
        self.assertEqual(value["plan"]["notes"].count(journey.NARROW_NOTE), 1)
        value = journey.decide(
            self.workspace,
            value["id"],
            value["decision_hash"],
            "baseline_platform",
            PERSON,
            options={"original": "linux-x64"},
        )
        self.assertEqual(value["plan"]["notes"].count(journey.NARROW_NOTE), 1)
        self.setUp()
        value, _ = self.started(WITH_CONAN, "unknown", "linux-x64")
        with self.assertRaisesRegex(ValueError, "outside libraries cannot be checked to or from 32-bit Linux"):
            journey.decide(
                self.workspace,
                value["id"],
                value["decision_hash"],
                "baseline_platform",
                PERSON,
                options={"original": X86},
            )


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
@unittest.skipUnless(
    importlib.util.find_spec("reportlab"),
    "a finished check writes a PDF report; needs the app's installed packages: run `python3 mission_control.py test`",
)
class ALibraryCheckedTo32BitLinux(unittest.TestCase):
    """Linux x64 to 32-bit Linux with the stand-in machines, up to the result a person reads."""

    setUp = accept.AcceptingADifference.setUp
    start = accept.AcceptingADifference.start
    status = accept.AcceptingADifference.status
    decide = accept.AcceptingADifference.decide
    advance = accept.AcceptingADifference.advance
    target = accept.AcceptingADifference.target
    reports = v28.ATestStartedByTheCMakeWeInstall.reports

    def check(self, script=folder.prints_the_same, target=X86):
        value = self.start(target, script)
        while value["state"]["stage"] not in ("complete", "attention"):
            value = self.advance()
        return value

    def test_the_check_matches_and_the_target_was_built_as_a_32_bit_one_on_the_64_bit_machine(self):
        done = self.check()
        self.assertEqual(done["state"]["stage"], "complete")
        self.assertTrue(self.target(done)["document"]["matched"])
        self.assertTrue(done["recorded_outcome"]["matched"])
        original, target = self.reports()
        plan = target["request"]["capture_plan"]
        self.assertEqual((plan["platform"], plan["runner"]["runner"]), (NARROW, "ubuntu-24.04"))
        self.assertEqual(target["response"]["platform"], NARROW)
        sent = wire.approved_steps(target["request"])
        self.assertEqual([step["argv"] for step in sent[:2]], [LIST, INSTALL])
        self.assertTrue(any(TARGET in word.split() for step in sent for word in step["argv"]))
        self.assertEqual(original["request"]["capture_plan"]["platform"], LINUX)
        self.assertFalse([s for s in wire.approved_steps(original["request"]) if s["argv"][:1] == ["sudo"]])

    def test_a_test_that_fails_only_there_stops_the_check_and_is_named(self):
        def fails_on_32_bit(argv, step, plan):
            if plan["platform"] == NARROW:
                return github.tests(accept.TEST_NAMES, failing=accept.TEST_NAMES[:1])(argv, step, plan)
            return folder.prints_the_same(argv, step, plan)

        value = self.check(fails_on_32_bit)
        self.assertEqual(value["state"]["stage"], "attention")
        self.assertFalse(self.target(value)["document"]["passed"])
        self.assertIn(accept.TEST_NAMES[0], json.dumps(self.target(value)["document"]))

    def test_the_result_names_the_platform_as_a_person_reads_it(self):
        done = self.check()
        self.assertEqual(outcomes.platform_name(done["root"]["document"]["target"]), "Linux x86 32-bit")

    def test_nothing_changes_for_a_check_between_64_bit_linux_machines(self):
        done = self.check(target="linux-arm64")
        self.assertEqual(done["state"]["stage"], "complete")
        _, target = self.reports()
        self.assertFalse([s for s in wire.approved_steps(target["request"]) if s["argv"][:1] == ["sudo"]])
        self.assertEqual(target["response"]["platform"], ARM)


def as_before(original, target):
    """the types that vary, as the app worked them out before there was a 32-bit platform."""

    def long_double(computer):
        return 8 if computer["os"] == "windows" or (computer["os"], computer["cpu"]) == ("macos", "arm64") else 16

    kinds = [r"(?!)"]
    if (original["os"] == "windows") != (target["os"] == "windows"):
        kinds += [r"(?<!long )\blong\b(?! (?:long|double))", r"\bwchar_t\b"]
    if long_double(original) != long_double(target):
        kinds.append(r"\blong double\b")
    return "|".join(kinds)


class WhatTheAppKnowsAboutIt(unittest.TestCase):
    """the before-build reading, and the names a person sees."""

    def test_between_the_machines_there_were_the_same_types_vary_as_before(self):
        for a, first in wire.PLATFORMS.items():
            for b, second in wire.PLATFORMS.items():
                if X86 in (a, b):
                    continue
                with self.subTest(original=a, target=b):
                    self.assertEqual(platform_differences.varying(first, second).pattern, as_before(first, second))

    def test_which_types_vary_between_64_bit_linux_and_32_bit_linux(self):
        varies = platform_differences.varying(LINUX, NARROW)
        for written in (
            "long",
            "unsigned long",
            "size_t",
            "ssize_t",
            "ptrdiff_t",
            "intptr_t",
            "uintptr_t",
            "long double",
        ):
            self.assertTrue(varies.search("'" + written + "'"), written)
        for written in (
            "int",
            "long long",
            "unsigned long long",
            "wchar_t",
            "double",
            "short",
            "resize_t",
            "size_type",
        ):
            self.assertFalse(varies.search("'" + written + "'"), written)

    def test_which_types_vary_between_windows_and_32_bit_linux(self):
        varies = platform_differences.varying(WINDOWS, NARROW)
        for written in ("size_t", "wchar_t", "long double", "uintptr_t"):
            self.assertTrue(varies.search("'" + written + "'"), written)
        for written in ("long", "unsigned long", "int", "long long"):
            self.assertFalse(varies.search("'" + written + "'"), written)

    def test_how_many_bytes_each_takes(self):
        size = platform_differences._bytes
        self.assertEqual(
            [size(kind, NARROW) for kind in ("long", "wchar_t", "long double", "size_t", "intptr_t")], [4, 4, 12, 4, 4]
        )
        self.assertEqual(
            [size(kind, LINUX) for kind in ("long", "wchar_t", "long double", "size_t", "intptr_t")], [8, 4, 16, 8, 8]
        )
        self.assertEqual(
            [size(kind, WINDOWS) for kind in ("long", "wchar_t", "long double", "size_t", "intptr_t")], [4, 2, 8, 8, 8]
        )
        self.assertEqual([size(kind, MAC) for kind in ("long", "wchar_t", "long double", "size_t")], [8, 4, 8, 8])

    @unittest.skipUnless(CLANG, "needs the clang compiler")
    def test_the_sizes_the_app_holds_are_the_ones_clang_reports_for_every_platform(self):
        """our own table of sizes against what the compiler says about each platform."""
        names = {"long": "long", "wchar_t": "wchar_t", "long double": "long_double", "size_t": "size_t"}
        for key, platform in wire.PLATFORMS.items():
            answer = machine_facts.facts(key)
            if not answer["available"]:
                continue
            for kind, fact in names.items():
                with self.subTest(platform=key, kind=kind):
                    self.assertEqual(platform_differences._bytes(kind, platform), answer["values"][fact])
            self.assertEqual(platform_differences._pointer(platform), answer["values"]["pointer"], key)
            self.assertEqual(
                platform_differences.plain_char(platform) == "signed", answer["values"]["char_signed"], key
            )

    def test_a_value_cut_short_counts_only_where_the_type_got_smaller(self):
        said = platform_differences.Said
        cut = said(
            "a.c", 3, 0, "shorten-64-to-32", "implicit conversion loses integer precision: 'long long' to 'long'"
        )
        into_size = said(
            "a.c", 3, 0, "shorten-64-to-32", "implicit conversion loses integer precision: 'uint64_t' to 'size_t'"
        )
        into_int = said("a.c", 3, 0, "shorten-64-to-32", "implicit conversion loses integer precision: 'long' to 'int'")
        about = platform_differences.about_the_move
        self.assertTrue(about(cut, LINUX, NARROW, False))
        self.assertTrue(about(into_size, LINUX, NARROW, False))
        self.assertTrue(about(into_size, WINDOWS, NARROW, False))
        self.assertFalse(about(into_int, LINUX, NARROW, False), "an int is 32 bits on both")
        self.assertFalse(about(cut, NARROW, LINUX, False), "long grew: what fitted still fits")
        self.assertFalse(about(cut, WINDOWS, NARROW, False), "long has 32 bits on both")
        self.assertTrue(about(cut, LINUX, WINDOWS, False), "as before")
        self.assertFalse(about(cut, WINDOWS, LINUX, False), "as before")

    def test_the_stand_in_headers_are_32_bit_linuxs(self):
        narrow, usual = stand_in_headers.standard("linux", "i686"), stand_in_headers.standard("linux", "x86_64")
        self.assertIn("typedef int ssize_t;", narrow["sys/types.h"])
        self.assertIn("typedef long ssize_t;", usual["sys/types.h"])
        self.assertEqual(usual, stand_in_headers.standard("linux"), "every other processor has what it had")
        self.assertEqual(
            {n: t for n, t in narrow.items() if n != "sys/types.h"},
            {n: t for n, t in usual.items() if n != "sys/types.h"},
        )
        chosen = stand_in_headers.stand_ins(["sys/types.h"], "linux", "i686")
        self.assertIn("typedef int ssize_t;", chosen["sys/types.h"], "the ones a reading is given, too")
        self.assertIn(
            "typedef long ssize_t;", stand_in_headers.stand_ins(["sys/types.h"], "linux", "arm64")["sys/types.h"]
        )
        self.assertFalse(stand_in_headers.missing_on("immintrin.h", "linux", "i686"), "an x86 header is there")
        self.assertTrue(stand_in_headers.missing_on("arm_neon.h", "linux", "i686"))
        self.assertTrue(stand_in_headers.missing_on("immintrin.h", "linux", "arm64"), "as before")
        self.assertTrue(stand_in_headers.missing_on("windows.h", "linux", "i686"))

    def test_the_names_a_person_reads(self):
        self.assertEqual(machine_facts.name(X86), "32-bit x86 Linux")
        self.assertEqual(outcomes.platform_name(X86), "Linux x86 32-bit")
        self.assertEqual(machine_facts.name("linux-x64"), "Linux x64")
        self.assertEqual(machine_facts.name("linux-arm64"), "ARM64 Linux")

    @unittest.skipUnless(CLANG, "needs the clang compiler")
    def test_clang_says_what_32_bit_linux_is(self):
        values = machine_facts.facts(X86)["values"]
        self.assertEqual(
            [values[k] for k in ("int", "long", "pointer", "size_t", "long_long", "long_double", "wchar_t")],
            [4, 4, 4, 4, 8, 12, 4],
        )
        self.assertTrue(values["char_signed"])
        self.assertEqual(values["byte_order"], "little")


MISTAKES = r"""#include <stdio.h>
#include <stddef.h>
#include <stdint.h>
long long total(void);
void show(size_t n) { printf("%lu\n", n); }
long stamp(void) { long long big = total(); long t = big; return t; }
size_t count(void) { uint64_t all = (uint64_t)total(); size_t n = all; return n; }
long milliseconds(void) { long ms = 1700000000L * 1000; return ms; }
unsigned long mask(void) { return 1UL << 40; }
struct saved { long when; void *next; size_t size; };
void keep(FILE *f, struct saved *s) { fwrite(s, sizeof *s, 1, f); }
int main(void) { show(count()); return (int)(stamp() + milliseconds() + (long)mask()); }
"""
FOUND = [
    ("a.c", 5, "format"),
    ("a.c", 6, "shorten-64-to-32"),
    ("a.c", 7, "shorten-64-to-32"),
    ("a.c", 8, "integer-overflow"),
    ("a.c", 9, "shift-count-overflow"),
    ("a.c", 10, "layout"),
]


@unittest.skipUnless(CLANG, "needs the clang compiler")
class WhatTheBeforeBuildCheckSaysOfIt(unittest.TestCase):
    """six mistakes that work on every 64-bit Linux and not on a 32-bit one, read before anything's built."""

    def test_each_is_found_from_64_bit_linux_and_none_between_two_64_bit_linux_machines(self):
        self.assertEqual(analysis.found(analysis.read({"a.c": MISTAKES}, "linux-x64", X86)), FOUND)
        self.assertEqual(analysis.found(analysis.read({"a.c": MISTAKES}, "linux-x64", "linux-arm64")), [])

    def test_the_words_name_the_sizes(self):
        rows = analysis.read({"a.c": MISTAKES}, "linux-x64", X86)["platform_differences"]["findings"]
        layout = next(row for row in rows if row["kind"] == "layout")
        self.assertIn("24 bytes on linux-x64 and 12 on linux-x86", layout["message"])
        overflow = next(row for row in rows if row["kind"] == "integer-overflow")
        self.assertIn("with type 'long'", overflow["message"])

    def test_the_other_way_only_what_was_saved_differs(self):
        """from 32 bits to 64 nothing gets smaller: only what one machine saved can't be read by the other."""
        self.assertEqual(analysis.found(analysis.read({"a.c": MISTAKES}, X86, "linux-x64")), [("a.c", 10, "layout")])

    def test_from_windows_long_is_already_32_bits(self):
        found = analysis.found(analysis.read({"a.c": MISTAKES}, "windows-x64", X86))
        self.assertEqual(found, [("a.c", 7, "shorten-64-to-32"), ("a.c", 10, "layout")])

    def test_a_ssize_t_printed_as_a_long_is_found_through_the_systems_own_header(self):
        code = '#include <sys/types.h>\n#include <stdio.h>\nvoid show(ssize_t n) { printf("%ld\\n", n); }\n'
        self.assertEqual(analysis.found(analysis.read({"a.c": code}, "linux-x64", X86)), [("a.c", 3, "format")])
        self.assertEqual(analysis.found(analysis.read({"a.c": code}, "linux-x64", "linux-arm64")), [])

    def test_code_with_no_such_mistake_says_nothing(self):
        fine = MISTAKES.replace('"%lu\\n"', '"%zu\\n"').replace("long t = big", "long long t = big")
        fine = fine.replace("long stamp", "long long stamp").replace("size_t n = all", "uint64_t n = all")
        fine = fine.replace("size_t count", "uint64_t count").replace("void show(size_t n)", "void show(uint64_t n)")
        fine = fine.replace('"%zu\\n", n', '"%llu\\n", (unsigned long long)n')
        fine = fine.replace(
            "long milliseconds(void) { long ms = 1700000000L * 1000",
            "long long milliseconds(void) { long long ms = 1700000000LL * 1000",
        )
        fine = fine.replace(
            "unsigned long mask(void) { return 1UL << 40", "uint64_t mask(void) { return UINT64_C(1) << 40"
        )
        fine = fine.replace(
            "struct saved { long when; void *next; size_t size; }",
            "struct saved { int64_t when; int64_t next; uint64_t size; }",
        )
        fine = fine.replace("(long)mask()", "(long long)mask()")
        self.assertEqual(analysis.found(analysis.read({"a.c": fine}, "linux-x64", X86)), [])


if __name__ == "__main__":
    unittest.main()

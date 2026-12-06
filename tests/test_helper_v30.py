"""Build helper v30: valgrind can be put on the Linux build machines, when a person chooses that for a check.

xml.c runs two of its six tests under valgrind. GitHub's Linux machines do not have valgrind. On 5 December
2026 CTest could not start those two tests, the other four passed, and the check stopped at its original run:

    2 of 6 tests did not run on the original: xml-test-c-valgrind, xml-test-cpp-valgrind. CTest could not
    find the program "valgrind".

A person can go on without such tests (test_tests_the_original_lacks). Where both machines are Linux there is
now a second choice: have valgrind installed on the build machines for this check, so that the tests run. It
is installed from Ubuntu's own packages by two commands the plan shows, and the result says so.

These self-tests hold v30 to that and try to get more past it: another tool, a machine that is not Linux, a
project that is not built with CMake, a helper before v30, a check whose missing program is not valgrind, a
choice with a reason or options, and an install that fails.

The runs are played by the stand-in GitHub (standin_github.py), which runs the helper's own code; nothing
is built, nothing is installed and nobody is asked.
"""

import copy
import importlib.util
import io
import json
import pathlib
import shutil
import tempfile
import unittest
import zipfile
from unittest.mock import patch

import standin_github as github
import test_helper_v24 as v24
import test_tests_the_original_lacks as lacks
from test_helper_v26 import plain
from test_remote_build import RUN, SUITE, a_request, released
from test_whole_check import PERSON

from mission_control_next.github import wire, worker
from mission_control_next.workflow.guided import journey

V30 = "native-linux-tools-v30"
V29 = "native-mac-folder-one-place-v29"
LINUX, ARM, WINDOWS, MAC = (wire.PLATFORMS[key] for key in ("linux-x64", "linux-arm64", "windows-x64", "macos-arm64"))
TESTS = lacks.TESTS
LIST = ["sudo", "apt-get", "update"]
INSTALL = ["sudo", "apt-get", "install", "-y", "--no-install-recommends", "valgrind"]
NOTE = (
    "valgrind is installed on the build machines for this check, at the person's choice, from Ubuntu's own "
    "packages, so that 2 of the project's tests can run: t04, t05."
)
OR_INSTALL = " Or have valgrind installed on the build machines for this check; the result will say so too."


def with_tools(config, value=("valgrind",)):
    chosen = copy.deepcopy(config)
    chosen["build"]["tools"] = list(value) if isinstance(value, tuple) else value
    return chosen


# The files of v30 as they were installed in the build repository on 6 December 2026 (commit 2bb60f69).
INSTALLED_V30 = {
    ".github/workflows/byteorder-repaired-build.yml": "3c628a8c1eed027b46aa5b137eb7c3a2274e4ed7a13070d288fc14a3d91bc42d",
    "backend/app/project_ci.py": "a2c0a1a22904394147ff270354bf9b31b4d75251a5f1439326ffa441f7422a79",
    "backend/app/project_execution_data.py": "d04fd13af72528a4bb62ab44c480287cade6a571fbb074bb0f69a0494426d43f",
    "backend/app/project_suite.py": "448f79ec93f6f6a49481d097dcbe0ba8ba9f672e777b89fe2e7d9658b5b19438",
    "backend/app/worker_data.py": "dafbdbe5affdb5cf0a65cdd98a3df558270990a2790e4fb87b4de6e62f1e5c52",
    "tools/ci/project_execution.py": "4b7efb9efe144b349ed3403ab1edfe283626cd1721f4e48a3f1d40db6adcf7a7",
    "tools/ci/project_process.py": "12dfbd9703d668d9be8e621b5ac5cd06273f8110d8aae9f32fd9da18d5eff70e",
}


class TheRelease(unittest.TestCase):
    def test_v30_and_v29_are_archives_and_v30_is_kept_exactly_as_it_was_installed(self):
        """When this was written v30 was the newest helper. v31 came after it, so v30 is an archive too."""
        from mission_control_next.storage.identities import sha256

        self.assertIn(V30, worker.ARCHIVES)
        self.assertIn(V29, worker.ARCHIVES)
        self.assertEqual(released(V30).WORKER_RELEASE, V30)
        self.assertEqual(released(V29).WORKER_RELEASE, V29)
        files = worker.bundle("owner/repo", release=V30)
        files["backend/app/project_ci.py"] = files["backend/app/project_ci.py"].replace(
            b"owner/repo", b"__EXECUTION_REPOSITORY__"
        )
        self.assertEqual({name: sha256(raw) for name, raw in files.items()}, INSTALLED_V30)
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            self.assertEqual(module.ci.WORKER_RELEASE, wire.WORKER_RELEASE)

    def test_one_limit_was_new_and_the_helper_has_the_same_ones_as_the_app(self):
        before, with_v30 = released(V29).LIMITS, released(V30).LIMITS
        self.assertEqual({k: v for k, v in with_v30.items() if k in before}, before, "no limit of v29 changed")
        self.assertEqual({k: v for k, v in with_v30.items() if k not in before}, dict(linux_tools=1))
        self.assertEqual({k: v for k, v in wire.LIMITS.items() if k in with_v30}, with_v30, "nor since")
        self.assertIn(before, wire.EARLIER_LIMITS, "a request made for v29 is still known")
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            self.assertEqual(module.ci.LIMITS, wire.LIMITS)
            self.assertEqual(module.ci.LINUX_TOOLS, wire.LINUX_TOOLS)

    def test_a_request_made_for_v29_still_reads_and_the_new_helper_does_not_run_it(self):
        files, config = plain()
        request = a_request(released(V29), files, config, SUITE + RUN, LINUX)
        self.assertEqual(wire.validate(request), files)
        self.assertEqual(wire.approved_steps(request), released(V29).approved_steps(request))
        with self.assertRaisesRegex(ValueError, "earlier build helper|changed"):
            github.produce(request, 46000000030, github.tests([]), {})

    def test_one_file_of_the_helper_changed(self):
        old, new = worker.bundle("owner/repo", release=V29), worker.bundle("owner/repo", release=V30)
        self.assertEqual(sorted(old), sorted(new))
        self.assertEqual(sorted(name for name in new if new[name] != old[name]), ["backend/app/project_ci.py"])


class WhoHasToUpdate(unittest.TestCase):
    setUp = v24.WhoHasToUpdate.setUp
    connect = v24.WhoHasToUpdate.connect
    start = v24.WhoHasToUpdate.start

    def test_nobody_has_to_update_from_v29(self):
        for release in (None, V29):
            with self.subTest(release or V30):
                self.connect(release)
                value = self.start()
                self.assertTrue(any(c["command"][0] == "{ctest}" for c in value["plan"]["checks"]))
                self.assertFalse(value["execution_scope"]["needs_check_worker"])

    def test_a_check_is_sent_to_a_v29_helper_with_that_helpers_own_limits(self):
        from mission_control_next import application
        from mission_control_next.storage import settings
        from mission_control_next.workflow.guided import journey_execution

        with tempfile.TemporaryDirectory() as scratch:
            self.workspace = pathlib.Path(scratch)
            application.initialize(self.workspace)
            self.connect(V29)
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
            self.assertEqual(plan["limits"], released(V29).LIMITS)
            self.assertNotIn("linux_tools", plan["limits"])


class TheSetting(unittest.TestCase):
    """What a plan may ask for, and the commands it then has, by the app's rules and by the helper's."""

    def names(self, request):
        return [step["name"] for step in wire.approved_steps(request)]

    def test_only_valgrind_and_only_for_a_cmake_project(self):
        files, config = plain()
        refused = "Only valgrind can be put on a Linux build machine"
        for wrong in (
            "valgrind",
            ("gdb",),
            ("valgrind", "gdb"),
            ("valgrind", "valgrind"),
            (),
            True,
            None,
            {"valgrind": 1},
        ):
            with self.subTest(wrong=wrong), self.assertRaisesRegex(ValueError, refused):
                a_request(wire, files, with_tools(config, wrong), SUITE + RUN, LINUX)
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            with self.assertRaisesRegex(ValueError, refused):
                module.ci.configuration(files, with_tools(config, ("gdb",)))
            module.ci.configuration(files, with_tools(config))
        direct = with_tools(config)
        direct["build"]["system"] = "direct"
        with self.assertRaisesRegex(ValueError, refused + "|direct|CMake"):
            wire.configuration(files, direct)

    def test_the_two_commands_come_first_on_a_linux_machine(self):
        files, config = plain()
        for platform in (LINUX, ARM):
            with self.subTest(platform["cpu"]):
                chosen = wire.approved_steps(a_request(wire, files, with_tools(config), SUITE + RUN, platform))
                usual = wire.approved_steps(a_request(wire, files, config, SUITE + RUN, platform))
                self.assertEqual(
                    [(s["name"], s["argv"], s["phase"]) for s in chosen[:2]],
                    [("tool-valgrind-list", LIST, "dependency"), ("tool-valgrind", INSTALL, "dependency")],
                )
                self.assertEqual(chosen[2:], usual, "every other command is as it was")

    def test_they_come_before_the_projects_own_libraries_are_fetched_and_in_every_kind_of_cmake_project(self):
        from test_remote_build import fixtures

        seen = 0
        for label, files, config, checks in fixtures():
            if config["build"]["system"] != "cmake":
                continue
            seen += 1
            with self.subTest(label):
                chosen = wire.approved_steps(a_request(wire, files, with_tools(config), checks, LINUX))
                usual = wire.approved_steps(a_request(wire, files, config, checks, LINUX))
                # A project built in several of our modes is built once for each, and each build begins so.
                tools = [s for s in chosen if "tool-valgrind" in s["name"]]
                self.assertEqual(
                    [s["argv"] for s in tools], [LIST, INSTALL] * max(1, len(config.get("build_modes", [])))
                )
                self.assertEqual(chosen[:2], tools[:2], "before anything else")
                self.assertEqual([s for s in chosen if "tool-valgrind" not in s["name"]], usual)
        self.assertGreaterEqual(seen, 5)

    def test_a_machine_that_is_not_linux_gets_no_such_command(self):
        files, config = plain()
        for platform in (WINDOWS, MAC):
            with self.subTest(platform["os"]):
                chosen = wire.approved_steps(a_request(wire, files, with_tools(config), SUITE + RUN, platform))
                usual = wire.approved_steps(a_request(wire, files, config, SUITE + RUN, platform))
                self.assertEqual(chosen, usual)

    def test_without_the_choice_no_command_changes_on_any_system(self):
        files, config = plain()
        for key in ("linux-x64", "linux-arm64", "windows-x64", "macos-arm64"):
            with self.subTest(key):
                request = a_request(wire, files, config, SUITE + RUN, wire.PLATFORMS[key])
                self.assertFalse([name for name in self.names(request) if name.startswith("tool-")])
                before = a_request(released(V29), files, config, SUITE + RUN, wire.PLATFORMS[key])
                self.assertEqual(
                    [s["argv"] for s in wire.approved_steps(request)], [s["argv"] for s in wire.approved_steps(before)]
                )

    def test_the_helper_makes_the_same_commands_as_the_app(self):
        files, config = plain()
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            for platform in (LINUX, ARM, WINDOWS, MAC):
                for phase in ("original", "target-check"):
                    with self.subTest(platform=platform, phase=phase):
                        mine = wire.steps(files, with_tools(config), SUITE + RUN, platform, phase)
                        theirs = module.ci.steps(files, with_tools(config), SUITE + RUN, platform, phase)
                        self.assertEqual(theirs, mine)

    def test_v29_cannot_be_asked_for_it(self):
        files, config = plain()
        with self.assertRaisesRegex(ValueError, "Unknown build configuration fields"):
            a_request(released(V29), files, with_tools(config), SUITE + RUN, LINUX)

    def test_a_request_with_an_earlier_helpers_limits_cannot_ask_for_it(self):
        files, config = plain()
        self.assertEqual(wire.validate(a_request(wire, files, with_tools(config), SUITE + RUN, LINUX)), files)
        with patch.object(wire, "LIMITS", dict(released(V29).LIMITS)):
            usual = a_request(wire, files, config, SUITE + RUN, LINUX)
            with self.assertRaisesRegex(ValueError, "which its build helper cannot install"):
                a_request(wire, files, with_tools(config), SUITE + RUN, LINUX)
        self.assertEqual(wire.validate(usual), files, "without the choice, such a request reads")


class ThroughTheHelpersOwnCode(unittest.TestCase):
    """The real v30 helper carries out a request, with GitHub and every program played."""

    def carried_out(self, config, platform=LINUX, install=0):
        """(the steps that ran, in order; the run's report). `install` is how the install command ends."""
        files, _ = plain()
        request = a_request(wire, files, config, [RUN[0]], platform)
        ran = []
        passing = github.tests([])

        def script(argv, step, plan):
            ran.append((step["name"], argv))
            if step["name"] == "tool-valgrind" and install:
                return github.Outcome(exit_code=install, stderr=b"E: Unable to locate package valgrind\n")
            return passing(argv, step, plan) or github.Outcome()

        archive, _ = github.produce(request, 46000000030, script, {})
        with zipfile.ZipFile(io.BytesIO(archive)) as package:
            back = {name: package.read(name) for name in package.namelist()}
        report = json.loads(back["comparison.json"])
        wire.verify_response(request, report, back)
        return ran, report

    def test_valgrind_is_installed_before_anything_is_configured(self):
        _, config = plain()
        ran, report = self.carried_out(with_tools(config))
        self.assertEqual(ran[:2], [("tool-valgrind-list", LIST), ("tool-valgrind", INSTALL)])
        self.assertIn("configure", [name for name, _ in ran[2:]])
        self.assertTrue(all(stage["state"] == "passed" for stage in report["response"]["stages"]))
        self.assertEqual(report["environment"]["worker_release"], wire.WORKER_RELEASE)

    def test_nothing_is_installed_without_the_choice_or_on_another_system(self):
        _, config = plain()
        ran, _ = self.carried_out(config)
        self.assertFalse([name for name, _ in ran if name.startswith("tool-")])
        ran, _ = self.carried_out(with_tools(config), WINDOWS)
        self.assertFalse([name for name, argv in ran if name.startswith("tool-") or argv[:1] == ["sudo"]])

    def test_an_install_that_fails_stops_the_run_before_the_build(self):
        _, config = plain()
        ran, report = self.carried_out(with_tools(config), install=100)
        self.assertEqual([name for name, _ in ran], ["tool-valgrind-list", "tool-valgrind"], "nothing ran after it")
        last = report["response"]["stages"][-1]
        self.assertEqual((last["name"], last["state"], last["exit_code"]), ("tool-valgrind", "failed", 100))
        self.assertIn("Unable to locate package valgrind", last["stderr"])


def under_valgrind(programs=None):
    """As xml.c: two of the project's tests are started with valgrind. A Linux machine starts them once the
    plan has valgrind installed there; no other machine ever does."""
    programs = {"t04": "valgrind", "t05": "valgrind"} if programs is None else programs
    every = lacks.machines(TESTS)

    def script(argv, step, plan):
        outcome = every(argv, step, plan)
        installed = plan["platform"]["os"] == "linux" and "valgrind" in plan["runner"]["config"]["build"].get(
            "tools", []
        )
        if getattr(outcome, "junit", None) and not installed:
            for name, program in programs.items():
                ran = '<testcase name="%s" classname="%s" status="run"></testcase>' % (name, name)
                if ran in outcome.junit:
                    outcome.junit = outcome.junit.replace(ran, lacks.NOT_STARTED % (name, name, program))
                    outcome.stdout = (
                        b"Could not find executable " + program.encode() + b"\nLooked in the following places:\n"
                    )
                    outcome.exit_code = 8
        return outcome

    return script


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
@unittest.skipUnless(
    importlib.util.find_spec("reportlab"),
    "a finished check writes a PDF report; needs the app's installed packages: run `python3 mission_control.py test`",
)
class InstallingValgrindForACheck(unittest.TestCase):
    """A library checked through its own tests from Linux x64 to Linux ARM64, on the stand-in machines."""

    TARGET = "linux-arm64"
    status = lacks.GoingOnWithoutThem.status
    decide = lacks.GoingOnWithoutThem.decide
    settle = lacks.GoingOnWithoutThem.settle
    records = lacks.GoingOnWithoutThem.records
    setUp = lacks.GoingOnWithoutThem.setUp
    named = lacks.GoingOnWithoutThem.named
    original = lacks.GoingOnWithoutThem.original
    to_the_end = lacks.GoingOnWithoutThem.to_the_end

    def sent(self):
        """(phase, the tools asked for, the first command) of every run sent to the stand-in GitHub."""
        runs = []
        for _, request in sorted(self.client.requests.items()):
            plan = request["capture_plan"]
            first = wire.approved_steps(request)[0]["argv"]
            runs.append((request["phase"], plan["runner"]["config"]["build"].get("tools"), first[:2]))
        return runs

    def test_the_check_stops_and_offers_both_choices(self):
        value = self.settle(under_valgrind())
        self.assertEqual((value["state"]["stage"], value["state"]["resume_stage"]), ("attention", "baseline_running"))
        self.assertEqual(
            value["state"]["message"], lacks.NEEDS_VALGRIND + lacks.CHOICE.format(them="them") + OR_INSTALL
        )
        self.assertEqual(
            value["tests_not_there"],
            dict(record=self.original(value)["id"], tests=["t04", "t05"], program="valgrind", install="valgrind"),
        )
        self.assertNotIn("tools_installed", value)

    def test_installing_it_runs_the_original_again_with_every_test(self):
        self.settle(under_valgrind())
        value = self.decide("baseline_with_valgrind")
        self.assertEqual(self.named(value), TESTS, "no test is left out")
        self.assertEqual(value["plan"]["configuration"]["build"]["tools"], ["valgrind"])
        self.assertIn(NOTE, value["plan"]["notes"])
        shown = [(step["name"], step["argv"]) for step in value["execution_scope"]["commands"][:2]]
        self.assertEqual(shown, [("tool-valgrind-list", LIST), ("tool-valgrind", INSTALL)], "the plan shows them")
        self.assertEqual(value["state"]["stage"], "baseline_running", "the original is run again, by that one choice")
        self.assertEqual(value["tools_installed"]["tools"], ["valgrind"])
        self.assertEqual(value["tools_installed"]["actor"], PERSON)
        value = self.settle()
        self.assertTrue(self.original(value)["document"]["passed"])
        self.assertEqual(self.original(value)["document"]["suites"]["existing_ctest_suite"]["names"], TESTS)
        self.assertEqual(self.sent(), [("original", None, ["cmake", "-S"]), ("original", ["valgrind"], LIST[:2])])

    def test_the_check_finishes_and_its_result_says_valgrind_was_installed(self):
        self.settle(under_valgrind())
        self.decide("baseline_with_valgrind")
        done = self.to_the_end()
        self.assertEqual(done["state"]["stage"], "complete")
        self.assertEqual(self.sent()[-1], ("target-check", ["valgrind"], LIST[:2]), "the target machine gets it too")
        outcome = done["recorded_outcome"]
        self.assertIn(NOTE, outcome["detail"])
        self.assertEqual(outcome["tools_installed"], dict(tools=["valgrind"], chosen_by=PERSON))
        self.assertNotIn("tests_left_out", outcome)
        self.assertEqual(self.status()["recorded_outcome"], outcome, "read again, it says the same")
        target = next(r for r in reversed(done["executions"]) if r["document"]["label"] == "Target tests")
        self.assertEqual(target["document"]["suites"]["existing_ctest_suite"]["names"], TESTS)

    def test_going_on_without_them_is_still_the_other_choice(self):
        self.settle(under_valgrind())
        value = self.decide("baseline_without_missing_tests")
        self.assertEqual(self.named(value), TESTS[:3])
        self.assertNotIn("tools", value["plan"]["configuration"]["build"])
        self.assertNotIn("tools_installed", value)

    def test_it_takes_no_reason_and_no_options(self):
        self.settle(under_valgrind())
        value = self.status()
        for more in (dict(feedback="because"), dict(options={"tools": ["gdb"]}), dict(options={"tool": "valgrind"})):
            with self.subTest(more), self.assertRaisesRegex(ValueError, "valgrind can be installed only"):
                journey.decide(
                    self.workspace,
                    self.run_id,
                    value["decision_hash"],
                    "baseline_with_valgrind",
                    PERSON,
                    defer=True,
                    **more,
                )
        self.assertNotIn("tools", self.status()["plan"]["configuration"]["build"])

    def test_not_offered_when_the_program_is_another(self):
        value = self.settle(under_valgrind({"t04": "gdb", "t05": "gdb"}))
        self.assertEqual(value["tests_not_there"]["program"], "gdb")
        self.assertNotIn("install", value["tests_not_there"])
        self.assertNotIn("valgrind installed", value["state"]["message"])
        with self.assertRaisesRegex(ValueError, "valgrind can be installed only"):
            self.decide("baseline_with_valgrind")

    def test_not_offered_with_a_helper_before_v30(self):
        with patch.object(journey, "connected_limits", return_value=dict(released(V29).LIMITS)):
            value = self.settle(under_valgrind())
            self.assertNotIn("install", value["tests_not_there"])
            self.assertEqual(value["state"]["message"], lacks.NEEDS_VALGRIND + lacks.CHOICE.format(them="them"))
            with self.assertRaisesRegex(ValueError, "valgrind can be installed only"):
                self.decide("baseline_with_valgrind")

    def test_not_offered_a_second_time_once_the_plan_asks_for_it(self):
        """If the tests still cannot start with valgrind installed, installing it again is no way forward."""
        self.settle(under_valgrind())
        self.decide("baseline_with_valgrind")
        never = lacks.needs({"t04": "valgrind", "t05": "valgrind"})
        value = self.settle(never)
        self.assertEqual(value["state"]["stage"], "attention")
        self.assertEqual(value["tests_not_there"]["tests"], ["t04", "t05"])
        self.assertNotIn("install", value["tests_not_there"])
        with self.assertRaisesRegex(ValueError, "valgrind can be installed only"):
            self.decide("baseline_with_valgrind")


class NotBetweenLinuxAndAnotherSystem(unittest.TestCase):
    """Where the target is Windows, the tests could never run there: only going on without them is offered."""

    status = lacks.GoingOnWithoutThem.status
    decide = lacks.GoingOnWithoutThem.decide
    settle = lacks.GoingOnWithoutThem.settle
    records = lacks.GoingOnWithoutThem.records
    setUp = lacks.GoingOnWithoutThem.setUp
    original = lacks.GoingOnWithoutThem.original

    @unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
    def test_to_windows_only_going_on_without_them_is_offered(self):
        value = self.settle(under_valgrind())
        self.assertEqual(value["tests_not_there"]["program"], "valgrind")
        self.assertNotIn("install", value["tests_not_there"])
        self.assertEqual(value["state"]["message"], lacks.NEEDS_VALGRIND + lacks.CHOICE.format(them="them"))
        with self.assertRaisesRegex(ValueError, "valgrind can be installed only"):
            self.decide("baseline_with_valgrind")


class WhenItCanBeInstalled(unittest.TestCase):
    """The one question by itself, with a plan and a check made by hand."""

    LACKING = dict(record="r1", tests=["t04", "t05"], program="valgrind")

    def can(self, lacking=None, original="linux-x64", target="linux-arm64", build=None, limits=None):
        plan = dict(original=original, configuration=dict(build=dict(system="cmake") if build is None else build))
        root = {"id": "run", "document": {"target": target}}
        connected = dict(wire.LIMITS) if limits is None else limits
        with (
            patch.object(journey, "connected_limits", return_value=connected),
            patch.object(journey.settings, "load", return_value={}),
        ):
            return journey._valgrind_can_be_installed(
                pathlib.Path("."), root, plan, self.LACKING if lacking is None else lacking
            )

    def test_between_two_linux_machines_for_a_cmake_project_with_a_helper_that_can(self):
        self.assertTrue(self.can())
        self.assertTrue(self.can(original="linux-arm64", target="linux-x64"))

    def test_and_in_no_other_case(self):
        for label, given in {
            "another program": dict(lacking=dict(self.LACKING, program="gdb")),
            "no program, the tests are not there at all": dict(lacking=dict(record="r1", tests=["t05"])),
            "nothing recorded": dict(lacking={}),
            "what is recorded is not a record": dict(lacking=["valgrind"]),
            "a Windows target": dict(target="windows-x64"),
            "a Mac target": dict(target="macos-arm64"),
            "a Mac original": dict(original="macos-arm64"),
            "an original that is not a machine we know": dict(original="plan9"),
            "no target": dict(target=None),
            "a project not built with CMake": dict(build=dict(system="direct")),
            "a plan that already asks for it": dict(build=dict(system="cmake", tools=["valgrind"])),
            "a helper before v30": dict(limits=dict(released(V29).LIMITS)),
        }.items():
            with self.subTest(label):
                self.assertFalse(self.can(**given))

    def test_the_words(self):
        self.assertEqual(journey.valgrind_note(["t04", "t05"]), NOTE)


if __name__ == "__main__":
    unittest.main()

"""Build helper v25: a Windows build that Clang's warnings stopped can be made with Microsoft's own compiler.

The Clang used on Windows, clang-cl, calls itself Clang. A project that adds -Wall for Clang then gets every
warning there is. On 2 and 3 December 2026 that stopped cJSON's build (-Werror) and flooded argh's, and
cwalk met a warning its Windows users never see. The people who build those projects on Windows use
Microsoft's compiler.

With v25 a person can ask for the Windows build to be made again with that compiler. These self-tests hold
the choice to what it is: one more compiler for a plain CMake project on Windows, chosen by a person after
such a stop, with no sanitizer, said plainly. They try to get it used anywhere else: on another system, for
a project with a harness or a package manager, by an earlier helper, for a build that failed for a real
reason, in a check that stopped before the choice existed.

The machines are the stand-in GitHub (standin_github.py), which runs the helper's own code with tools that
are played. Nothing is built, no real compiler is started, and nobody is asked.
"""

import copy
import importlib.util
import io
import json
import shutil
import unittest
import zipfile
from unittest.mock import patch

import standin_github as github
import test_accept_difference as accept
import test_helper_v24 as v24
from test_remote_build import RUN, SUITE, a_request, by_name, fixtures, released
from test_sanitizer_choice import TEST_NAMES
from test_whole_check import StandInModel

from mission_control_next.baseline_creation import observations
from mission_control_next.github import wire, worker
from mission_control_next.storage.identities import sha256
from mission_control_next.workflow.guided import journey

V25 = "native-microsoft-compiler-v25"
V24 = "native-tests-run-twice-v24"
# v25 as it was installed on the build repository on 4 December 2026. It was archived when v26 was written.
INSTALLED_V25 = {
    ".github/workflows/byteorder-repaired-build.yml": "3c628a8c1eed027b46aa5b137eb7c3a2274e4ed7a13070d288fc14a3d91bc42d",
    "backend/app/project_ci.py": "9880d8537d07e57011f1834cc17a388ff91e14510716663c2c3ae4daf3b72b47",
    "backend/app/project_execution_data.py": "d04fd13af72528a4bb62ab44c480287cade6a571fbb074bb0f69a0494426d43f",
    "backend/app/project_suite.py": "448f79ec93f6f6a49481d097dcbe0ba8ba9f672e777b89fe2e7d9658b5b19438",
    "backend/app/worker_data.py": "dafbdbe5affdb5cf0a65cdd98a3df558270990a2790e4fb87b4de6e62f1e5c52",
    "tools/ci/project_execution.py": "5d572b7ca536f3489f8ccdf61cf657011d002be7e5df09b5c475c14e85fac168",
    "tools/ci/project_process.py": "12dfbd9703d668d9be8e621b5ac5cd06273f8110d8aae9f32fd9da18d5eff70e",
}
WINDOWS, WINDOWS_ARM, LINUX = (wire.PLATFORMS[key] for key in ("windows-x64", "windows-arm64", "linux-x64"))


def with_msvc(config, **build):
    chosen = copy.deepcopy(config)
    chosen["build"].update({"compiler": "msvc", **build})
    return chosen


def plain():
    """A CMake project in C with a CTest suite and nothing of ours added: the kind cJSON and cwalk are."""
    _, files, config, _ = fixtures()[0]
    return files, config


class TheRelease(unittest.TestCase):
    def test_v25_and_v24_are_archives_and_v25_is_kept_exactly_as_it_was_installed(self):
        """When this was written v25 was the newest helper. v26 came after it, so v25 is an archive too."""
        self.assertIn(V25, worker.ARCHIVES)
        self.assertIn(V24, worker.ARCHIVES)
        self.assertEqual(released(V25).WORKER_RELEASE, V25)
        files = worker.bundle("owner/repo", release=V25)
        files["backend/app/project_ci.py"] = files["backend/app/project_ci.py"].replace(
            b"owner/repo", b"__EXECUTION_REPOSITORY__"
        )
        self.assertEqual({name: sha256(raw) for name, raw in files.items()}, INSTALLED_V25)
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            self.assertEqual(module.ci.WORKER_RELEASE, wire.WORKER_RELEASE)

    def test_one_limit_was_new_and_the_helper_has_the_same_ones_as_the_app(self):
        before, with_v25 = released(V24).LIMITS, released(V25).LIMITS
        self.assertEqual({k: v for k, v in with_v25.items() if k in before}, before, "no limit of v24 changed")
        self.assertEqual({k: v for k, v in with_v25.items() if k not in before}, dict(windows_compilers=2))
        self.assertEqual({k: v for k, v in wire.LIMITS.items() if k in with_v25}, with_v25, "nor since")
        self.assertIn(before, wire.EARLIER_LIMITS, "a request made for v24 is still known")
        self.assertIn(with_v25, wire.EARLIER_LIMITS, "and one made for v25")
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            self.assertEqual(module.ci.LIMITS, wire.LIMITS)

    def test_a_request_made_for_v24_still_reads_and_the_new_helper_does_not_run_it(self):
        files, config = plain()
        request = a_request(released(V24), files, config, SUITE + RUN, LINUX)
        self.assertEqual(wire.validate(request), files)
        self.assertEqual(wire.approved_steps(request), released(V24).approved_steps(request))
        with self.assertRaisesRegex(ValueError, "earlier build helper|changed"):
            github.produce(request, 46000000025, github.tests([]), {})

    def test_v24_cannot_be_asked_for_microsofts_compiler(self):
        files, config = plain()
        with self.assertRaisesRegex(ValueError, "Unknown build configuration fields"):
            a_request(released(V24), files, with_msvc(config), SUITE + RUN, WINDOWS)


class TheCommands(unittest.TestCase):
    def request(self, config, platform=WINDOWS, checks=None):
        files, _ = plain()
        return a_request(wire, files, config, checks or (SUITE + RUN), platform)

    def test_without_the_choice_a_windows_build_is_clang_cl_as_before(self):
        _, config = plain()
        request = self.request(config)
        self.assertEqual(request["capture_plan"]["runner"]["toolchain"]["driver"], "clang-cl")
        before = a_request(released(V24), plain()[0], config, SUITE + RUN, WINDOWS)
        self.assertEqual(wire.approved_steps(request), released(V24).approved_steps(before))

    def test_with_the_choice_a_windows_build_is_configured_with_cl(self):
        _, config = plain()
        for platform in (WINDOWS, WINDOWS_ARM):
            with self.subTest(platform["cpu"]):
                request = self.request(with_msvc(config), platform)
                toolchain = request["capture_plan"]["runner"]["toolchain"]
                self.assertEqual(toolchain["driver"], "cl")
                self.assertEqual(toolchain["sanitizers"], [], "it has no undefined-behaviour sanitizer")
                self.assertEqual(toolchain["commands"][-1], ["cl"])
                self.assertIn("Microsoft's C/C++ compiler", toolchain["policy"])
                self.assertIn("No sanitizer and no LLVM output", toolchain["policy"])
                configure = by_name(wire.approved_steps(request))["configure"]
                self.assertIn("-DCMAKE_C_COMPILER=cl", configure)
                self.assertIn("-DCMAKE_CXX_COMPILER=cl", configure)
                self.assertIn("Ninja", configure)
                self.assertIn("-DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded", configure)
                text = " ".join(configure)
                for clangs in ("clang", "-fsanitize", "--target=", "/W4", "-Wall", "-fno-color-diagnostics"):
                    self.assertNotIn(clangs, text)

    def test_only_the_reviewed_definitions_are_handed_to_it(self):
        _, config = plain()
        self.assertFalse(config["build"]["definitions"])
        bare = " ".join(by_name(wire.approved_steps(self.request(with_msvc(config))))["configure"])
        self.assertNotIn("FLAGS_INIT", bare, "with no definition it is given nothing of ours")
        defined = by_name(wire.approved_steps(self.request(with_msvc(config, definitions=["A=1", "B"]))))["configure"]
        self.assertIn("-DCMAKE_C_FLAGS_INIT=-DA=1 -DB", defined)
        self.assertIn("-DCMAKE_CXX_FLAGS_INIT=-DA=1 -DB", defined)

    def test_no_llvm_is_written_for_such_a_build(self):
        _, config = plain()
        files, _ = plain()

        def target_steps(config):
            request = a_request(wire, files, config, SUITE + RUN, WINDOWS)
            runner = request["capture_plan"]["runner"]
            return [
                s["name"]
                for s in wire.steps(files, runner["config"], SUITE + RUN, WINDOWS, "target-check", whole_output=True)
            ]

        self.assertIn("llvm-evidence", target_steps(config), "a clang-cl build still writes it")
        self.assertNotIn("llvm-evidence", target_steps(with_msvc(config)))
        self.assertEqual(
            [n for n in target_steps(config) if n != "llvm-evidence"], target_steps(with_msvc(config)), "nothing else"
        )

    def test_on_any_other_system_the_choice_changes_nothing(self):
        _, config = plain()
        for key in ("linux-x64", "linux-arm64", "macos-arm64"):
            with self.subTest(key):
                chosen, usual = self.request(with_msvc(config), wire.PLATFORMS[key]), self.request(
                    config, wire.PLATFORMS[key]
                )
                self.assertEqual(wire.approved_steps(chosen), wire.approved_steps(usual))
                self.assertEqual(
                    chosen["capture_plan"]["runner"]["toolchain"], usual["capture_plan"]["runner"]["toolchain"]
                )

    def test_the_helper_and_the_app_give_the_same_commands(self):
        _, config = plain()
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            for chosen in (with_msvc(config), with_msvc(config, definitions=["A=1"])):
                for platform in (WINDOWS, WINDOWS_ARM, LINUX):
                    request = self.request(chosen, platform)
                    self.assertEqual(module.ci.approved_steps(request), wire.approved_steps(request))
                    self.assertEqual(
                        module.ci.toolchain(chosen, platform), request["capture_plan"]["runner"]["toolchain"]
                    )

    def test_it_can_be_chosen_only_for_a_plain_cmake_project(self):
        refused = "Microsoft's compiler can be chosen only for a CMake project"
        cases = {label: (files, config, checks) for label, files, config, checks in fixtures()}
        for label in ("cmake-c-harness", "cmake-cpp-modes", "vcpkg", "conan"):
            files, config, checks = cases[label]
            with self.subTest(label), self.assertRaisesRegex(ValueError, refused):
                a_request(wire, files, with_msvc(config), checks, WINDOWS)
        files, config = plain()
        for wrong in ("MSVC", "cl", "gcc", "clang-cl", "", True, None, ["msvc"]):
            with self.subTest(wrong=wrong), self.assertRaisesRegex(ValueError, refused):
                a_request(wire, files, with_msvc(config, compiler=wrong), SUITE + RUN, WINDOWS)
        with self.subTest("the helper refuses the same"), github._worker(github.REPOSITORY["full_name"]) as (module, _):
            with self.assertRaisesRegex(ValueError, refused):
                module.ci.configuration(files, with_msvc(config, compiler="gcc"))
            harness = cases["cmake-c-harness"]
            with self.assertRaisesRegex(ValueError, refused):
                module.ci.configuration(harness[0], with_msvc(harness[1]))

    def test_a_request_with_an_earlier_helpers_limits_cannot_name_it(self):
        """Made whole, as a request is, but with v24's limits: v24 has no such compiler to run it with."""
        _, config = plain()
        self.assertEqual(wire.validate(self.request(with_msvc(config))), plain()[0])
        with patch.object(wire, "LIMITS", dict(released(V24).LIMITS)):
            usual = self.request(config)
            with self.assertRaisesRegex(ValueError, "names Microsoft's compiler, which its build helper does not"):
                self.request(with_msvc(config))
        self.assertEqual(usual["capture_plan"]["runner"]["limits"], released(V24).LIMITS)
        self.assertEqual(wire.validate(usual), plain()[0], "without the choice, such a request reads")


class ThroughTheHelpersOwnCode(unittest.TestCase):
    """The real v25 helper carries out a Windows request, with GitHub and the tools played."""

    def run_windows(self, config):
        files, _ = plain()
        request = a_request(wire, files, config, [RUN[0]], WINDOWS)
        archive, _ = github.produce(request, 46000000025, github.tests([]), {})
        with zipfile.ZipFile(io.BytesIO(archive)) as package:
            back = {name: package.read(name) for name in package.namelist()}
        report = json.loads(back["comparison.json"])
        wire.verify_response(request, report, back)
        return request, report

    def test_it_builds_with_cl_and_records_what_cl_said_of_itself(self):
        _, config = plain()
        request, report = self.run_windows(with_msvc(config))
        environment = report["environment"]
        self.assertEqual((environment["worker_release"], environment["driver"]), (wire.WORKER_RELEASE, "cl"))
        self.assertIn("-DCMAKE_C_COMPILER=cl", by_name(report["response"]["stages"])["configure"])
        self.assertTrue(environment["tools"]["cl"]["version"].startswith("Microsoft (R) C/C++ Optimizing Compiler"))
        self.assertEqual(environment["clang_runtime_libpath"], [], "Clang's runtime is not put on the linker's path")
        self.assertTrue(all(s["state"] == "passed" for s in report["response"]["stages"]))
        self.assertEqual(
            observations.summarize(request, report)["sanitizers"],
            {"configured": [], "state": "Not available with Microsoft's compiler"},
        )

    def test_a_clang_cl_run_says_of_its_sanitizer_what_it_always_did(self):
        _, config = plain()
        request, report = self.run_windows(config)
        self.assertEqual(report["environment"]["driver"], "clang-cl")
        self.assertNotIn("cl", report["environment"]["tools"])
        self.assertEqual(
            observations.summarize(request, report)["sanitizers"],
            {"configured": ["undefined"], "state": "Completed without reported diagnostics"},
        )

    def test_no_other_compiler_stands_in_when_cl_does_not_name_itself(self):
        _, config = plain()
        for banner in (b"", b"clang version 20.1.0\n", b"cl: not found\n"):
            with self.subTest(banner), patch.object(github, "CL_BANNER", banner):
                with self.assertRaisesRegex(ValueError, "did not name itself"):
                    self.run_windows(with_msvc(config))


class WhoHasToUpdate(unittest.TestCase):
    setUp = v24.WhoHasToUpdate.setUp
    connect = v24.WhoHasToUpdate.connect
    start = v24.WhoHasToUpdate.start
    second_runs = v24.WhoHasToUpdate.second_runs

    def test_nobody_has_to_update_from_v24(self):
        for release in (None, V24):
            with self.subTest(release or V25):
                self.connect(release)
                value = self.start()
                self.assertTrue(any(c["command"][0] == "{ctest}" for c in value["plan"]["checks"]))
                self.assertFalse(value["execution_scope"]["needs_check_worker"])
                self.assertTrue(self.second_runs(value), "v24 runs the original's checks twice, as v25 does")


CLANG_CL = r"C:\PROGRA~1\LLVM\bin\clang-cl.exe  /nologo /O2 /W4 -Wall -Wextra -Werror -c -- C:\source\a.c"
WERROR = CLANG_CL + "\nC:\\source\\a.c(28,9): error: macro name is reserved [-Werror,-Wreserved-macro-identifier]\n"
_PASSING = github.tests(TEST_NAMES)


def PASSING(argv, step, plan):
    """Every test passes and prints the same on every machine."""
    outcome = _PASSING(argv, step, plan)
    if getattr(outcome, "junit", None):
        outcome.junit = outcome.junit.replace('status="run">', 'status="run"><system-out>ok\n</system-out>')
    return outcome


def driver(plan):
    return plan["runner"]["toolchain"].get("driver")


def stopped_by_clangs_warnings(argv, step, plan):
    """Every test passes everywhere. On Windows the clang-cl build stops as cJSON's did; a cl build goes through."""
    if step["name"] == "build" and driver(plan) == "clang-cl":
        return github.Outcome(exit_code=1, stdout=WERROR.encode())
    return PASSING(argv, step, plan)


def a_real_error(argv, step, plan):
    if step["name"] == "build" and plan["platform"]["os"] == "windows":
        return github.Outcome(exit_code=1, stdout=(CLANG_CL + "\nerror: use of undeclared identifier 'x'\n").encode())
    return PASSING(argv, step, plan)


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
@unittest.skipUnless(
    importlib.util.find_spec("reportlab"),
    "a finished check writes a PDF report; needs the app's installed packages: run `python3 mission_control.py test`",
)
class AWholeCheck(unittest.TestCase):
    """From Linux x64 to Windows x64 with the stand-in machines, to the result a person reads."""

    setUp = accept.AcceptingADifference.setUp
    start = accept.AcceptingADifference.start
    status = accept.AcceptingADifference.status
    decide = accept.AcceptingADifference.decide
    advance = accept.AcceptingADifference.advance
    target = accept.AcceptingADifference.target

    def stopped(self, **more):
        return self.start("windows-x64", stopped_by_clangs_warnings, **more)

    def refuses(self, value):
        self.assertNotIn("microsoft_compiler", value)
        with self.assertRaisesRegex(ValueError, "Only a Windows build that Clang's reading"):
            self.decide("build_with_microsoft_compiler")
        self.assertEqual(self.status()["state"], value["state"], "nothing changed")

    def test_the_check_stops_says_why_and_offers_microsofts_compiler(self):
        value = self.stopped()
        state = value["state"]
        self.assertEqual((state["stage"], state["resume_stage"]), ("attention", "provider_selection"))
        self.assertIn("reads -Wall as every warning there is", state["message"])
        self.assertTrue(state["message"].endswith(journey.MSVC_OR_CONNECT), state["message"])
        failed = self.target(value)
        self.assertEqual(failed["document"]["environment"]["driver"], "clang-cl")
        self.assertEqual(state["microsoft_compiler"], dict(record=failed["id"], kind="werror"))
        self.assertEqual(value["microsoft_compiler"], dict(record=failed["id"], kind="werror"))

    def test_choosing_it_builds_the_target_again_with_cl_and_the_check_finishes(self):
        value = self.stopped()
        first = self.target(value)
        originals = [r["id"] for r in value["executions"] if r["document"]["label"] == "Original baseline"]
        chosen = self.decide("build_with_microsoft_compiler")
        self.assertEqual(chosen["state"]["stage"], "tests")
        self.assertEqual(chosen["state"]["message"], journey.MSVC_CHOSEN)
        self.assertEqual(chosen["plan"]["configuration"]["build"]["compiler"], "msvc")
        self.assertIn(journey.MSVC_NOTE, chosen["plan"]["notes"])
        self.assertNotIn("microsoft_compiler", chosen, "nothing is left to choose")
        self.assertNotIn("retained_failure", chosen["execution_scope"], "the next run is not the failed one again")
        root = journey.journal.get(self.workspace, self.run_id, "journey")
        # Chosen, and not yet built: the run Clang's warnings stopped is not said to be Microsoft's.
        records = journey.journal.records(self.workspace, root["revision_id"])
        said = {"recorded_outcome": {"detail": "as it was"}}
        journey._say_which_compiler_built_windows(said, first, records)
        self.assertEqual(said, {"recorded_outcome": {"detail": "as it was"}})
        wall = value["state"]["microsoft_compiler"]
        self.assertEqual(journey._microsoft_compiler_can_build(self.workspace, root, chosen["plan"], wall), {})
        self.assertTrue(journey._microsoft_compiler_can_build(self.workspace, root, value["plan"], wall))
        shown = by_name(chosen["execution_scope"]["commands"])["configure"]
        self.assertIn("-DCMAKE_C_COMPILER=cl", shown, "the commands shown before the run are the ones it will run")

        self.decide("test")
        value = self.advance()
        while value["state"]["stage"] not in ("complete", "attention"):
            value = self.advance()
        self.assertEqual(value["state"]["stage"], "complete")
        second = self.target(value)
        self.assertNotEqual(second["id"], first["id"])
        self.assertTrue(second["document"]["passed"])
        self.assertEqual(second["document"]["environment"]["driver"], "cl")
        self.assertEqual(second["document"]["sanitizers"]["state"], "Not available with Microsoft's compiler")
        self.assertEqual(
            [r["id"] for r in value["executions"] if r["document"]["label"] == "Original baseline"],
            originals,
            "the original was not built again",
        )
        outcome = value["recorded_outcome"]
        self.assertTrue(outcome["matched"], outcome)
        self.assertEqual(outcome["heading"], "All %d checks matched on Windows x64" % len(TEST_NAMES))
        said = journey.MSVC_RESULT.format(actor=accept.PERSON)
        self.assertIn(said, outcome["detail"])
        self.assertEqual(outcome["compiler"], dict(windows="msvc", chosen_by=accept.PERSON))

    def test_a_check_that_was_never_stopped_says_nothing_of_a_compiler(self):
        value = self.start("linux-arm64", PASSING)
        while value["state"]["stage"] not in ("complete", "attention"):
            value = self.advance()
        self.assertEqual(value["state"]["stage"], "complete")
        self.assertNotIn("compiler", value["recorded_outcome"])
        self.assertNotIn("Microsoft", value["recorded_outcome"]["detail"])
        self.assertNotIn("compiler", value["plan"]["configuration"]["build"])

    def test_a_failed_run_of_unchanged_source_is_still_not_repeated(self):
        """Only another compiler, chosen after the failure, makes the next run a new one."""
        value = self.start("windows-x64", a_real_error)
        self.assertEqual(self.decide("keep_after_analysis")["state"]["stage"], "tests")
        self.assertTrue(self.status()["execution_scope"]["retained_failure"])
        with self.assertRaisesRegex(ValueError, "already has a retained failed run"):
            self.decide("test")
        self.assertEqual(len(self.status()["executions"]), len(value["executions"]), "no run was added")

    def test_with_a_model_chosen_the_model_is_not_asked_to_repair_such_a_stop(self):
        model = StandInModel(accept.no_change)
        value = self.stopped(model=model)
        self.assertEqual(len(model.requests), 1, "asked once, before the target run, and not again after it")
        self.assertEqual(value["state"]["stage"], "attention")
        self.assertTrue(value["state"]["message"].endswith(journey.MSVC_OR_CHANGE), value["state"]["message"])
        self.assertTrue(value["microsoft_compiler"])
        self.assertEqual(self.decide("build_with_microsoft_compiler")["state"]["stage"], "tests")

    def test_a_build_that_failed_for_a_real_reason_is_not_offered_it(self):
        value = self.start("windows-x64", a_real_error)
        self.assertEqual(value["state"]["stage"], "attention")
        self.assertNotIn("microsoft_compiler", value["state"])
        self.refuses(value)

    def test_it_is_chosen_as_it_is_offered_and_nothing_goes_with_it(self):
        value = self.stopped()
        for feedback, options in (("please", {}), ("", {"compiler": "gcc"}), ("", {"record": "another"})):
            with self.subTest(feedback=feedback, options=options), self.assertRaisesRegex(ValueError, "Only a Windows"):
                self.decide("build_with_microsoft_compiler", feedback, **options)
        self.assertEqual(self.status()["state"], value["state"])

    def test_a_helper_without_that_compiler_is_not_asked_for_it(self):
        """With v24 connected the check stops as it always did, and offers nothing it cannot do."""
        with patch.object(journey, "connected_limits", return_value=dict(released(V24).LIMITS)):
            value = self.stopped()
            self.assertTrue(value["state"]["message"].endswith(accept.CONNECT_OR_KEEP), value["state"]["message"])
            self.assertNotIn("microsoft_compiler", value["state"])
            self.refuses(value)

    def test_a_check_that_stopped_before_this_reads_as_it_did(self):
        """Saved before the choice existed: the same stop, the same words, and no offer now."""
        with patch.object(journey, "_microsoft_compiler_can_build", return_value={}):
            older = self.stopped()
        self.assertTrue(older["state"]["message"].endswith(accept.CONNECT_OR_KEEP), older["state"]["message"])
        self.assertIn("reads -Wall as every warning there is", older["state"]["message"])
        self.assertNotIn("microsoft_compiler", older["state"])
        self.refuses(older)
        # The same check made now is offered it, so this self-test can fail.
        self.assertTrue(self.stopped()["microsoft_compiler"])

    def test_a_reviewed_failure_saved_before_this_reads_as_it_did(self):
        """Such a state keeps which run Clang's warnings stopped. That alone is not an offer."""
        with patch.object(journey, "_microsoft_compiler_can_build", return_value={}):
            older = self.stopped(review=True)
        self.assertEqual(older["state"]["stage"], "attention")
        self.assertTrue(older["state"]["message"].endswith(accept.REVIEW), older["state"]["message"])
        self.assertEqual(older["state"]["clang_cl_wall"]["kind"], "werror")
        self.assertNotIn("microsoft_compiler", older["state"])
        self.refuses(older)
        now = self.stopped(review=True)
        self.assertTrue(now["state"]["message"].endswith(accept.REVIEW), "the words are about the review")
        self.assertEqual(now["microsoft_compiler"]["kind"], "werror")

    def test_an_offer_that_no_longer_holds_is_withdrawn(self):
        """The state says it was offered. It is still worked out again from the run and the helper now."""
        value = self.stopped()
        self.assertTrue(value["microsoft_compiler"])
        with patch.object(journey, "connected_limits", return_value=dict(released(V24).LIMITS)):
            self.assertNotIn("microsoft_compiler", self.status())
            with self.assertRaisesRegex(ValueError, "Only a Windows"):
                self.decide("build_with_microsoft_compiler")
        root = journey.journal.get(self.workspace, self.run_id, "journey")
        shared = dict(root, document=dict(root["document"], comparison_parent="first-run"))
        args = (value["state"], value["executions"], value["candidate_revision"], value["plan"])
        self.assertIsNone(journey._microsoft_compiler_offer(self.workspace, shared, *args))
        self.assertIsNotNone(journey._microsoft_compiler_offer(self.workspace, root, *args))
        # Nor does a record count that is not this run's, or not the way this run stopped, or not a record.
        recorded = value["state"]["microsoft_compiler"]
        for wrong in (dict(recorded, record="another-run"), dict(recorded, kind="log"), True, "yes"):
            with self.subTest(wrong=wrong):
                state = dict(value["state"], microsoft_compiler=wrong)
                self.assertIsNone(journey._microsoft_compiler_offer(self.workspace, root, state, *args[1:]))


if __name__ == "__main__":
    unittest.main()

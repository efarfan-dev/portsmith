"""Build helper v26: Windows checks that could not find the build's own library can be run with it on their path.

On Linux a build writes into each program where its libraries are. On Windows nothing does. On 4 December 2026
cJSON was built on Windows with Microsoft's compiler and three of its 22 tests could not start (exit code
0xC0000135): they use a DLL of cJSON's own that the build had put in another folder.

With v26 a person can ask for the Windows checks to be run again with the build's own library folders on
their path. These self-tests hold the choice to that: only folders of the build, only for checks, only on
Windows, only after such a stop, chosen by a person, and said in the result. They try to get it used
anywhere else: on another system, for the build's own steps, by an earlier helper, for a run that failed for
a real reason, in a check that stopped before the choice existed.

The machines are the stand-in GitHub (standin_github.py), which runs the helper's own code. Nothing is
built and nobody is asked.
"""

import copy
import importlib.util
import io
import json
import os
import shutil
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import standin_github as github
import test_accept_difference as accept
import test_helper_v24 as v24
import test_helper_v25 as v25
import test_missing_library as missing
from test_remote_build import RUN, SUITE, a_request, fixtures, released
from test_sanitizer_choice import TEST_NAMES
from test_whole_check import StandInModel

from mission_control_next.github import wire, worker
from mission_control_next.workflow.guided import journey

V26 = "native-windows-library-path-v26"
V25 = "native-microsoft-compiler-v25"
WINDOWS, LINUX = wire.PLATFORMS["windows-x64"], wire.PLATFORMS["linux-x64"]


def with_libraries(config, value="build"):
    chosen = copy.deepcopy(config)
    chosen["build"]["library_path"] = value
    return chosen


def plain():
    _, files, config, _ = fixtures()[0]
    return files, config


# The files of v26 as they were installed in the build repository on 5 December 2026 (commit 9d0c4e5d).
INSTALLED_V26 = {
    ".github/workflows/byteorder-repaired-build.yml": "3c628a8c1eed027b46aa5b137eb7c3a2274e4ed7a13070d288fc14a3d91bc42d",
    "backend/app/project_ci.py": "9caa1add7196f2e1dab2d817c44948648b630506477f109d7e381afbbaceefa2",
    "backend/app/project_execution_data.py": "d04fd13af72528a4bb62ab44c480287cade6a571fbb074bb0f69a0494426d43f",
    "backend/app/project_suite.py": "448f79ec93f6f6a49481d097dcbe0ba8ba9f672e777b89fe2e7d9658b5b19438",
    "backend/app/worker_data.py": "dafbdbe5affdb5cf0a65cdd98a3df558270990a2790e4fb87b4de6e62f1e5c52",
    "tools/ci/project_execution.py": "e71178f534ec98143a74897c8b80213c454283ec0c036dbe3eea37a21c193470",
    "tools/ci/project_process.py": "12dfbd9703d668d9be8e621b5ac5cd06273f8110d8aae9f32fd9da18d5eff70e",
}


class TheRelease(unittest.TestCase):
    def test_v26_and_v25_are_archives_and_v26_is_kept_exactly_as_it_was_installed(self):
        """When this was written v26 was the newest helper. v27 came after it, so v26 is an archive too."""
        from mission_control_next.storage.identities import sha256

        self.assertIn(V26, worker.ARCHIVES)
        self.assertIn(V25, worker.ARCHIVES)
        self.assertEqual(released(V26).WORKER_RELEASE, V26)
        files = worker.bundle("owner/repo", release=V26)
        files["backend/app/project_ci.py"] = files["backend/app/project_ci.py"].replace(
            b"owner/repo", b"__EXECUTION_REPOSITORY__"
        )
        self.assertEqual({name: sha256(raw) for name, raw in files.items()}, INSTALLED_V26)
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            self.assertEqual(module.ci.WORKER_RELEASE, wire.WORKER_RELEASE)

    def test_one_limit_was_new_and_the_helper_has_the_same_ones_as_the_app(self):
        before, with_v26 = released(V25).LIMITS, released(V26).LIMITS
        self.assertEqual({k: v for k, v in with_v26.items() if k in before}, before, "no limit of v25 changed")
        self.assertEqual({k: v for k, v in with_v26.items() if k not in before}, dict(windows_library_folders=32))
        self.assertEqual({k: v for k, v in wire.LIMITS.items() if k in with_v26}, with_v26, "nor since")
        self.assertIn(before, wire.EARLIER_LIMITS, "a request made for v25 is still known")
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            self.assertEqual(module.ci.LIMITS, wire.LIMITS)

    def test_a_request_made_for_v25_still_reads_and_the_new_helper_does_not_run_it(self):
        files, config = plain()
        request = a_request(released(V25), files, config, SUITE + RUN, LINUX)
        self.assertEqual(wire.validate(request), files)
        self.assertEqual(wire.approved_steps(request), released(V25).approved_steps(request))
        with self.assertRaisesRegex(ValueError, "earlier build helper|changed"):
            github.produce(request, 46000000026, github.tests([]), {})

    def test_v25_cannot_be_asked_for_it(self):
        files, config = plain()
        with self.assertRaisesRegex(ValueError, "Unknown build configuration fields"):
            a_request(released(V25), files, with_libraries(config), SUITE + RUN, WINDOWS)

    def test_a_request_with_an_earlier_helpers_limits_cannot_ask_for_it(self):
        files, config = plain()
        self.assertEqual(wire.validate(a_request(wire, files, with_libraries(config), SUITE + RUN, WINDOWS)), files)
        with patch.object(wire, "LIMITS", dict(released(V25).LIMITS)):
            usual = a_request(wire, files, config, SUITE + RUN, WINDOWS)
            with self.assertRaisesRegex(ValueError, "which its build helper cannot do"):
                a_request(wire, files, with_libraries(config), SUITE + RUN, WINDOWS)
        self.assertEqual(wire.validate(usual), files, "without the choice, such a request reads")

    def test_only_the_builds_own_folders_can_be_named(self):
        files, config = plain()
        refused = "Only the build's own library folders"
        for wrong in ("source", "..", "/", "C:/Windows/System32", "build/..", "", True, None, ["build"]):
            with self.subTest(wrong=wrong), self.assertRaisesRegex(ValueError, refused):
                a_request(wire, files, with_libraries(config, wrong), SUITE + RUN, WINDOWS)
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            with self.assertRaisesRegex(ValueError, refused):
                module.ci.configuration(files, with_libraries(config, "source"))
            module.ci.configuration(files, with_libraries(config))

    def test_the_choice_changes_no_command_on_any_system(self):
        files, config = plain()
        for key in ("windows-x64", "windows-arm64", "linux-x64", "macos-arm64"):
            with self.subTest(key):
                chosen = a_request(wire, files, with_libraries(config), SUITE + RUN, wire.PLATFORMS[key])
                usual = a_request(wire, files, config, SUITE + RUN, wire.PLATFORMS[key])
                self.assertEqual(wire.approved_steps(chosen), wire.approved_steps(usual))
                self.assertEqual(
                    chosen["capture_plan"]["runner"]["toolchain"], usual["capture_plan"]["runner"]["toolchain"]
                )


class WhoHasToUpdate(unittest.TestCase):
    setUp = v24.WhoHasToUpdate.setUp
    connect = v24.WhoHasToUpdate.connect
    start = v24.WhoHasToUpdate.start

    def test_nobody_has_to_update_from_v25(self):
        for release in (None, V25):
            with self.subTest(release or V26):
                self.connect(release)
                self.assertFalse(self.start()["execution_scope"]["needs_check_worker"])


def folder_names(path):
    """The last two names of each folder on a path the stand-in was given, the scratch folder left out."""
    return ["/".join(Path(part).parts[-2:]) for part in path.split(os.pathsep) if part]


class ThroughTheHelpersOwnCode(unittest.TestCase):
    """The real v26 helper carries out a request, with GitHub and the tools played."""

    LIBRARIES = {
        "build/cjson.dll": b"stand-in library",
        "build/upper/CJSON_UTILS.DLL": b"stand-in library",
        "build/utils/first.dll": b"stand-in library",
        "build/utils/second.dll": b"stand-in library",
        "build/tests/notes.txt": b"not a library",
        "build/deep/er/third.dll": b"stand-in library",
    }

    def carried_out(self, config, platform=WINDOWS, libraries=None):
        """(the path each step was given, by step name; the environment the run recorded)"""
        files, _ = plain()
        request = a_request(wire, files, config, [RUN[0]], platform)
        paths = {}
        passing = github.tests([])
        libraries = self.LIBRARIES if libraries is None else libraries

        def script(argv, step, plan):
            paths[step["name"]] = step["path"]
            outcome = passing(argv, step, plan) or github.Outcome()
            if step["name"] == "build":
                outcome.writes = dict(libraries)
            return outcome

        archive, _ = github.produce(request, 46000000026, script, {})
        with zipfile.ZipFile(io.BytesIO(archive)) as package:
            back = {name: package.read(name) for name in package.namelist()}
        report = json.loads(back["comparison.json"])
        wire.verify_response(request, report, back)
        return paths, report["environment"]

    def test_a_windows_check_gets_the_builds_library_folders_first_and_the_build_does_not(self):
        _, config = plain()
        usual, _ = self.carried_out(config)
        paths, environment = self.carried_out(with_libraries(config))
        self.assertEqual(environment["build_library_path"], ["build", "build/deep/er", "build/upper", "build/utils"])
        for name in ("run", "run-again"):
            with self.subTest(name):
                self.assertEqual(folder_names(paths[name])[:4], ["work/build", "deep/er", "build/upper", "build/utils"])
                self.assertTrue(paths[name].endswith(os.pathsep + usual[name]), "the path it had comes after")
        for name in ("configure", "build"):
            with self.subTest(name):
                self.assertEqual(paths[name], usual[name], "the build's own steps are run as before")

    def test_without_the_choice_every_step_is_run_as_before(self):
        _, config = plain()
        paths, environment = self.carried_out(config)
        self.assertIsNone(environment["build_library_path"])
        self.assertEqual(len(set(paths.values())), 1, "one path for every step")
        self.assertNotIn("utils", " ".join(folder_names(paths["run"])))

    def test_on_another_system_the_choice_does_nothing(self):
        _, config = plain()
        usual, _ = self.carried_out(config, LINUX)
        paths, environment = self.carried_out(with_libraries(config), LINUX)
        self.assertIsNone(environment["build_library_path"])
        self.assertEqual(paths, usual)

    def test_a_build_with_no_library_of_its_own_changes_nothing_and_says_so(self):
        _, config = plain()
        usual, _ = self.carried_out(config, libraries={})
        paths, environment = self.carried_out(with_libraries(config), libraries={"build/notes.txt": b"x"})
        self.assertEqual(environment["build_library_path"], [])
        self.assertEqual(paths, usual)

    def test_no_more_folders_than_the_limit(self):
        _, config = plain()
        many = {"build/d%02d/a.dll" % n: b"x" for n in range(40)}
        paths, environment = self.carried_out(with_libraries(config), libraries=many)
        self.assertEqual(environment["build_library_path"], ["build/d%02d" % n for n in range(32)])
        self.assertEqual(len(folder_names(paths["run"])) - len(folder_names(paths["build"])), 32)


CAN_START = "lib"
PASSING = v25.PASSING


def needs_the_builds_library(argv, step, plan):
    """Every test passes on the original. On the target the build puts a library in build/lib, and two test
    programs cannot start unless that folder is on their path."""
    outcome = PASSING(argv, step, plan)
    if not missing.on_the_target(plan):
        return outcome
    if step["name"] == "build":
        outcome = outcome or github.Outcome()
        outcome.writes = {"build/%s/project.dll" % CAN_START: b"stand-in library"}
    found = CAN_START in [Path(part).name for part in step.get("path", "").split(os.pathsep)]
    if getattr(outcome, "junit", None) and not found:
        for name in missing.LOST:
            passed = '<testcase name="%s" classname="%s" status="run"><system-out>ok\n</system-out></testcase>' % (
                name,
                name,
            )
            assert passed in outcome.junit, outcome.junit[:300]
            outcome.junit = outcome.junit.replace(passed, missing.case(name, missing.NOT_FOUND))
        outcome.exit_code = 8
    return outcome


def as_cjson_did(argv, step, plan):
    """Clang's warnings stop the Windows build; built with Microsoft's compiler, two tests cannot find a library."""
    if step["name"] == "build" and v25.driver(plan) == "clang-cl":
        return github.Outcome(exit_code=1, stdout=v25.WERROR.encode())
    return needs_the_builds_library(argv, step, plan)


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
        return self.start("windows-x64", needs_the_builds_library, **more)

    def finish(self):
        self.decide("test")
        value = self.advance()
        while value["state"]["stage"] not in ("complete", "attention"):
            value = self.advance()
        return value

    def refuses(self, value):
        self.assertNotIn("build_libraries", value)
        with self.assertRaisesRegex(ValueError, "Only a Windows run whose checks could not start"):
            self.decide("run_with_build_libraries")
        self.assertEqual(self.status()["state"], value["state"], "nothing changed")

    def test_the_check_stops_says_why_and_offers_the_builds_libraries(self):
        value = self.stopped()
        state = value["state"]
        self.assertEqual((state["stage"], state["resume_stage"]), ("attention", "provider_selection"))
        self.assertTrue(state["message"].startswith("2 checks could not start on the target: "), state["message"])
        self.assertTrue(state["message"].endswith(journey.LIBRARIES_OR_CONNECT), state["message"])
        failed = self.target(value)
        offered = dict(record=failed["id"], checks=missing.LOST)
        self.assertEqual(state["build_libraries"], offered)
        self.assertEqual(value["build_libraries"], offered)
        self.assertIsNone(failed["document"]["environment"]["build_library_path"], "that run had no such path")

    def test_choosing_it_runs_the_target_again_and_the_check_finishes(self):
        value = self.stopped()
        first = self.target(value)
        originals = [r["id"] for r in value["executions"] if r["document"]["label"] == "Original baseline"]
        chosen = self.decide("run_with_build_libraries")
        self.assertEqual((chosen["state"]["stage"], chosen["state"]["message"]), ("tests", journey.LIBRARIES_CHOSEN))
        self.assertEqual(chosen["plan"]["configuration"]["build"]["library_path"], "build")
        self.assertIn(journey.LIBRARIES_NOTE, chosen["plan"]["notes"])
        self.assertNotIn("build_libraries", chosen, "nothing is left to choose")
        self.assertNotIn("retained_failure", chosen["execution_scope"], "the next run is not the failed one again")
        root = journey.journal.get(self.workspace, self.run_id, "journey")
        mark = value["state"]["build_libraries"]
        self.assertEqual(journey._build_libraries_can_help(self.workspace, root, chosen["plan"], mark), {})
        self.assertTrue(journey._build_libraries_can_help(self.workspace, root, value["plan"], mark))
        # Chosen and not yet run: the run that could not start is not said to have had the path.
        records = journey.journal.records(self.workspace, root["revision_id"])
        said = {"recorded_outcome": {"detail": "as it was"}}
        journey._say_where_windows_found_libraries(said, first, records)
        self.assertEqual(said, {"recorded_outcome": {"detail": "as it was"}})

        value = self.finish()
        self.assertEqual(value["state"]["stage"], "complete")
        second = self.target(value)
        self.assertNotEqual(second["id"], first["id"])
        self.assertTrue(second["document"]["passed"])
        self.assertEqual(second["document"]["environment"]["build_library_path"], ["build/" + CAN_START])
        self.assertEqual(
            [r["id"] for r in value["executions"] if r["document"]["label"] == "Original baseline"],
            originals,
            "the original was not run again",
        )
        outcome = value["recorded_outcome"]
        self.assertTrue(outcome["matched"], outcome)
        self.assertEqual(outcome["heading"], "All %d checks matched on Windows x64" % len(TEST_NAMES))
        said = journey.LIBRARIES_RESULT.format(folders="build/" + CAN_START, actor=accept.PERSON, count="2 checks")
        self.assertIn(said, outcome["detail"])
        self.assertEqual(outcome["library_path"], dict(folders=["build/" + CAN_START], chosen_by=accept.PERSON))

    def test_what_cjson_met_both_choices_one_after_the_other(self):
        """Clang's warnings stop the build; Microsoft's compiler builds it; two tests cannot find a library;
        with the build's folders on their path every test passes. Three target runs, and two choices."""
        value = self.start("windows-x64", as_cjson_did)
        self.assertTrue(value["microsoft_compiler"])
        self.assertNotIn("build_libraries", value)
        self.decide("build_with_microsoft_compiler")
        value = self.finish()
        self.assertEqual(value["state"]["stage"], "attention")
        self.assertTrue(value["build_libraries"])
        self.assertNotIn("microsoft_compiler", value, "it is already Microsoft's compiler")
        self.assertEqual(self.target(value)["document"]["environment"]["driver"], "cl")
        chosen = self.decide("run_with_build_libraries")
        build = chosen["plan"]["configuration"]["build"]
        self.assertEqual((build["compiler"], build["library_path"]), ("msvc", "build"))
        value = self.finish()
        self.assertEqual(value["state"]["stage"], "complete")
        outcome = value["recorded_outcome"]
        self.assertTrue(outcome["matched"], outcome)
        self.assertIn("made with Microsoft's compiler", outcome["detail"])
        self.assertIn("ran with the build's own library folders on their path", outcome["detail"])
        targets = [r for r in value["executions"] if r["document"]["label"] == "Target tests"]
        self.assertEqual(len(targets), 3)

    def test_a_check_that_never_stopped_says_nothing_of_a_path(self):
        value = self.start("linux-arm64", PASSING)
        while value["state"]["stage"] not in ("complete", "attention"):
            value = self.advance()
        self.assertEqual(value["state"]["stage"], "complete")
        self.assertNotIn("library_path", value["recorded_outcome"])
        self.assertNotIn("library folders", value["recorded_outcome"]["detail"])
        self.assertNotIn("library_path", value["plan"]["configuration"]["build"])

    def test_with_a_model_chosen_the_model_is_not_asked_to_repair_such_a_stop(self):
        model = StandInModel(accept.no_change)
        value = self.stopped(model=model)
        self.assertEqual(len(model.requests), 1, "asked once, before the target run, and not again after it")
        self.assertEqual(value["state"]["stage"], "attention")
        self.assertTrue(value["state"]["message"].endswith(journey.LIBRARIES_OR_CHANGE), value["state"]["message"])
        self.assertEqual(self.decide("run_with_build_libraries")["state"]["stage"], "tests")

    def test_a_person_who_reviews_the_failure_is_offered_it_too(self):
        value = self.stopped(review=True)
        self.assertTrue(value["state"]["message"].endswith(accept.REVIEW), "the words are about the review")
        self.assertEqual(value["build_libraries"]["checks"], missing.LOST)

    def test_a_run_that_failed_for_more_than_this_is_not_offered_it(self):
        value = self.start("windows-x64", missing.a_real_failure_too)
        self.assertEqual(value["state"]["stage"], "attention")
        self.assertNotIn("build_libraries", value["state"])
        self.refuses(value)

    def test_it_is_chosen_as_it_is_offered_and_nothing_goes_with_it(self):
        value = self.stopped()
        for feedback, options in (("please", {}), ("", {"folder": "C:/Windows"}), ("", {"record": "another"})):
            with self.subTest(feedback=feedback, options=options), self.assertRaisesRegex(ValueError, "Only a Windows"):
                self.decide("run_with_build_libraries", feedback, **options)
        self.assertEqual(self.status()["state"], value["state"])

    def test_a_check_that_stopped_before_this_reads_as_it_did(self):
        with patch.object(journey, "_build_libraries_can_help", return_value={}):
            older = self.stopped()
        self.assertTrue(older["state"]["message"].endswith(accept.CONNECT_OR_KEEP), older["state"]["message"])
        self.assertNotIn("build_libraries", older["state"])
        self.refuses(older)
        with patch.object(journey, "_build_libraries_can_help", return_value={}):
            reviewed = self.stopped(review=True)
        self.assertEqual(reviewed["state"]["missing_library"]["checks"], missing.LOST, "it keeps which checks")
        self.assertNotIn("build_libraries", reviewed["state"])
        self.refuses(reviewed)
        self.assertTrue(self.stopped()["build_libraries"], "the same check made now is offered it")

    def test_an_offer_that_no_longer_holds_is_withdrawn(self):
        value = self.stopped()
        self.assertTrue(value["build_libraries"])
        with patch.object(journey, "connected_limits", return_value=dict(released(V25).LIMITS)):
            self.assertNotIn("build_libraries", self.status())
            with self.assertRaisesRegex(ValueError, "Only a Windows"):
                self.decide("run_with_build_libraries")
        root = journey.journal.get(self.workspace, self.run_id, "journey")
        shared = dict(root, document=dict(root["document"], comparison_parent="first-run"))
        args = (value["state"], value["executions"], value["candidate_revision"], value["plan"])
        self.assertIsNone(journey._build_libraries_offer(self.workspace, shared, *args))
        self.assertIsNotNone(journey._build_libraries_offer(self.workspace, root, *args))
        recorded = value["state"]["build_libraries"]
        for wrong in (dict(recorded, record="another-run"), dict(recorded, checks=["other"]), True, "yes"):
            with self.subTest(wrong=wrong):
                state = dict(value["state"], build_libraries=wrong)
                self.assertIsNone(journey._build_libraries_offer(self.workspace, root, state, *args[1:]))


if __name__ == "__main__":
    unittest.main()

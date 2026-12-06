"""Build helper v29: on a Mac the helper's folder is one folder by either of its two names.

On 5 December 2026 we checked a library to a Mac for the first time: libhydrogen, from Linux x64 to macOS
ARM64, with helper v28. It built there, its one test passed and printed what it printed on Linux, and the
check stopped:

    Every test passed on the target and printed the same as on the original, but the two machines do not
    list the same tests. 1 of 1 tests are started by a different command; hydrogen-tests by "{program}" on
    the original and "/tmp/mission-control-project/build/hydrogen-tests" on the target.

On a Mac the helper works in /private/tmp/mission-control-project. /tmp is a link to /private/tmp on every
Mac, and CMake and CTest name the folder by the link. So the Mac's list of tests named our own folder by a
name we did not read as ours, and no library with CTest tests could finish a check to a Mac.

These self-tests hold v29 to that one thing and try to get more past it: a folder whose name only begins
like ours, a folder elsewhere that ends like ours, the same words on Linux, a helper before v29.

The runs are played by the stand-in GitHub (standin_github.py), which runs the helper's own code; nothing
is built and nobody is asked.
"""

import importlib.util
import json
import pathlib
import shutil
import tempfile
import unittest
from unittest.mock import patch

import standin_github as github
import test_accept_difference as accept
import test_build_folder as folder
import test_helper_v24 as v24
import test_helper_v28 as v28
from test_remote_build import RUN, SUITE, a_request, fixtures, released
from test_sanitizer_choice import TEST_NAMES

from mission_control_next.github import wire, worker
from mission_control_next.workflow.guided import journey
from mission_control_next.workflow.runs import verification

V29 = "native-mac-folder-one-place-v29"
V28 = "native-cmake-one-place-v28"
LINUX, WINDOWS, MAC = (wire.PLATFORMS[key] for key in ("linux-x64", "windows-x64", "macos-arm64"))
FULL = "/private/tmp/mission-control-project"
SHORT = "/tmp/mission-control-project"


# The files of v29 as they were installed in the build repository on 5 December 2026 (commit ac1e3ced).
INSTALLED_V29 = {
    ".github/workflows/byteorder-repaired-build.yml": "3c628a8c1eed027b46aa5b137eb7c3a2274e4ed7a13070d288fc14a3d91bc42d",
    "backend/app/project_ci.py": "6da1a392fce3347f80bfc565903d5ec3ef50def4db42c855eb184e5d80dc580a",
    "backend/app/project_execution_data.py": "d04fd13af72528a4bb62ab44c480287cade6a571fbb074bb0f69a0494426d43f",
    "backend/app/project_suite.py": "448f79ec93f6f6a49481d097dcbe0ba8ba9f672e777b89fe2e7d9658b5b19438",
    "backend/app/worker_data.py": "dafbdbe5affdb5cf0a65cdd98a3df558270990a2790e4fb87b4de6e62f1e5c52",
    "tools/ci/project_execution.py": "4b7efb9efe144b349ed3403ab1edfe283626cd1721f4e48a3f1d40db6adcf7a7",
    "tools/ci/project_process.py": "12dfbd9703d668d9be8e621b5ac5cd06273f8110d8aae9f32fd9da18d5eff70e",
}


class TheRelease(unittest.TestCase):
    def test_v29_and_v28_are_archives_and_v29_is_kept_exactly_as_it_was_installed(self):
        """When this was written v29 was the newest helper. v30 came after it, so v29 is an archive too."""
        from mission_control_next.storage.identities import sha256

        self.assertIn(V29, worker.ARCHIVES)
        self.assertIn(V28, worker.ARCHIVES)
        self.assertEqual(released(V29).WORKER_RELEASE, V29)
        files = worker.bundle("owner/repo", release=V29)
        files["backend/app/project_ci.py"] = files["backend/app/project_ci.py"].replace(
            b"owner/repo", b"__EXECUTION_REPOSITORY__"
        )
        self.assertEqual({name: sha256(raw) for name, raw in files.items()}, INSTALLED_V29)
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            self.assertEqual(module.ci.WORKER_RELEASE, wire.WORKER_RELEASE)

    def test_one_limit_was_new_and_the_helper_has_the_same_ones_as_the_app(self):
        before, with_v29 = released(V28).LIMITS, released(V29).LIMITS
        self.assertEqual({k: v for k, v in with_v29.items() if k in before}, before, "no limit of v28 changed")
        self.assertEqual({k: v for k, v in with_v29.items() if k not in before}, dict(mac_folder_names=2))
        self.assertEqual({k: v for k, v in wire.LIMITS.items() if k in with_v29}, with_v29, "nor since")
        self.assertIn(before, wire.EARLIER_LIMITS, "a request made for v28 is still known")
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            self.assertEqual(module.ci.LIMITS, wire.LIMITS)

    def test_no_command_changed_and_a_request_made_for_v28_still_reads(self):
        _, files, config, _ = fixtures()[0]
        for platform in (LINUX, WINDOWS, MAC):
            with self.subTest(platform["os"]):
                request = a_request(released(V28), files, config, SUITE + RUN, platform)
                self.assertEqual(wire.validate(request), files)
                self.assertEqual(wire.approved_steps(request), released(V28).approved_steps(request))
                newer = a_request(wire, files, config, SUITE + RUN, platform)
                self.assertEqual(
                    [s["argv"] for s in wire.approved_steps(newer)], [s["argv"] for s in wire.approved_steps(request)]
                )

    def test_the_new_helper_does_not_run_a_request_made_for_v28(self):
        """Each helper runs the requests made for it. A workspace keeps the helper it connected."""
        _, files, config, _ = fixtures()[0]
        request = a_request(released(V28), files, config, SUITE + RUN, LINUX)
        with self.assertRaisesRegex(ValueError, "earlier build helper|changed"):
            github.produce(request, 46000000029, github.tests([]), {})

    def test_one_file_of_the_helper_changed(self):
        old, new = worker.bundle("owner/repo", release=V28), worker.bundle("owner/repo", release=V29)
        self.assertEqual(sorted(old), sorted(new))
        self.assertEqual(sorted(name for name in new if new[name] != old[name]), ["backend/app/project_ci.py"])

    def test_the_folder_is_where_it_was_on_every_system(self):
        self.assertEqual(wire.execution_root(MAC), FULL)
        self.assertEqual(wire.execution_root(LINUX), SHORT)
        self.assertEqual(wire.execution_root(WINDOWS), "C:/mission-control-project")


class WhoHasToUpdate(unittest.TestCase):
    setUp = v24.WhoHasToUpdate.setUp
    connect = v24.WhoHasToUpdate.connect
    start = v24.WhoHasToUpdate.start

    def test_nobody_has_to_update_from_v28(self):
        for release in (None, V28):
            with self.subTest(release or V29):
                self.connect(release)
                value = self.start()
                self.assertTrue(any(c["command"][0] == "{ctest}" for c in value["plan"]["checks"]))
                self.assertFalse(value["execution_scope"]["needs_check_worker"])

    def test_a_check_is_sent_to_a_v28_helper_with_that_helpers_own_limits(self):
        from test_whole_check import PERSON

        from mission_control_next import application
        from mission_control_next.storage import settings
        from mission_control_next.workflow.guided import journey_execution

        with tempfile.TemporaryDirectory() as scratch:
            self.workspace = pathlib.Path(scratch)
            application.initialize(self.workspace)
            self.connect(V28)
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
            self.assertEqual(plan["limits"], released(V28).LIMITS)
            self.assertNotIn("mac_folder_names", plan["limits"])


def a_report(workspace, platform=MAC):
    return {"request": {"capture_plan": {"platform": dict(platform), "runner": {"workspace": workspace}}}}


class TheFoldersTwoNames(unittest.TestCase):
    """The two small readers the comparison uses, asked of the app's code and of the helper's copy."""

    def test_only_a_mac_has_the_other_name(self):
        for who, rules in v28.both_rules():
            self.assertEqual(rules.mac_short_folder(a_report(FULL)), SHORT, who)
            for label, report in {
                "Linux": a_report(SHORT, LINUX),
                "Linux, were its folder under /private": a_report(FULL, LINUX),
                "Windows": a_report("C:/mission-control-project", WINDOWS),
                "a Mac whose folder is elsewhere": a_report("/Users/runner/mission-control-project"),
                "a Mac whose folder is already the short one": a_report(SHORT),
                "a Mac whose folder is under /private/var": a_report("/private/var/mission-control-project"),
                "a folder that is not text": a_report(None),
            }.items():
                with self.subTest(who=who, label=label):
                    self.assertIsNone(rules.mac_short_folder(report))

    def test_the_short_name_is_read_as_the_full_one(self):
        for who, rules in v28.both_rules():
            for text, read in {
                SHORT: FULL,
                SHORT + "/build/hydrogen-tests": FULL + "/build/hydrogen-tests",
                "-DPROGRAM=" + SHORT + "/build/t": "-DPROGRAM=" + FULL + "/build/t",
                "/usr/bin:" + SHORT + "/build": "/usr/bin:" + FULL + "/build",
                SHORT + "/a;" + SHORT + "/b": FULL + "/a;" + FULL + "/b",
                '"' + SHORT + '/a b"': '"' + FULL + '/a b"',
                "cd " + SHORT + " && run": "cd " + FULL + " && run",
            }.items():
                with self.subTest(who=who, text=text):
                    self.assertEqual(rules.by_its_full_name(text, FULL, SHORT), read)

    def test_every_other_folder_is_left_as_it_is_written(self):
        for who, rules in v28.both_rules():
            for text in (
                FULL,
                FULL + "/build/t",
                "-DPROGRAM=" + FULL + "/build/t",
                "/var" + SHORT,
                "/var" + SHORT + "/build",
                "/var/" + SHORT + "/build",
                "/" + SHORT,
                SHORT + "2",
                SHORT + "2/build",
                SHORT + ".bak",
                SHORT + "-old/build",
                SHORT + "_old",
                "x" + SHORT,
                "." + SHORT,
                "-" + SHORT,
                "/TMP/Mission-Control-Project/build",
                "/tmp/mission-control",
                "tmp/mission-control-project",
                "",
            ):
                with self.subTest(who=who, text=text):
                    self.assertEqual(rules.by_its_full_name(text, FULL, SHORT), text)
            for text in (None, 7, ["x"], {"a": 1}):
                with self.subTest(who=who, text=text):
                    self.assertIs(rules.by_its_full_name(text, FULL, SHORT), text)
            self.assertEqual(
                rules.by_its_full_name(SHORT + "/a", FULL, None), SHORT + "/a", "no other name, no reading"
            )

    def test_what_is_written_in_its_place_is_the_folder_and_nothing_else(self):
        """The folder's own name is put there as it is, whatever characters it holds."""
        for who, rules in v28.both_rules():
            self.assertEqual(
                rules.by_its_full_name("/tmp/p/x", "/private/tmp/\\1\\g<0>", "/tmp/p"), "/private/tmp/\\1\\g<0>/x", who
            )


def listed(mac_root=SHORT, *, program_first=False, script=folder.prints_the_same):
    """Every test passes and prints the same on both machines, and CTest lists each test's own program with
    its full name. On the Mac it names the helper's folder `mac_root`: by the link, as CMake does there.

    With `program_first`, as libhydrogen: the first test is the program the plan itself builds and runs.
    """

    def played(argv, step, plan):
        if step["phase"] == "inventory":
            root = plan["runner"]["workspace"]
            if plan["platform"]["os"] == "macos":
                root = mac_root
            built = plan["runner"]["config"]["build"]["executable"]
            tests = [
                dict(
                    name=name,
                    command=[root + "/build/" + (built if program_first and not at else "tests/" + name)],
                    properties=[dict(name="WORKING_DIRECTORY", value=root + "/build")],
                )
                for at, name in enumerate(TEST_NAMES)
            ]
            return github.Outcome(stdout=json.dumps({"kind": "ctestInfo", "tests": tests}).encode())
        outcome = script(argv, step, plan)
        if step["phase"] == "build" and step["name"].endswith("build"):
            outcome.executables = [plan["runner"]["config"]["build"]["executable"], *("tests/" + n for n in TEST_NAMES)]
        return outcome

    return played


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
@unittest.skipUnless(
    importlib.util.find_spec("reportlab"),
    "a finished check writes a PDF report; needs the app's installed packages: run `python3 mission_control.py test`",
)
class ALibraryCheckedToAMac(unittest.TestCase):
    """From Linux x64 to macOS ARM64 with the stand-in machines, to the result a person reads."""

    setUp = accept.AcceptingADifference.setUp
    start = accept.AcceptingADifference.start
    status = accept.AcceptingADifference.status
    decide = accept.AcceptingADifference.decide
    advance = accept.AcceptingADifference.advance
    target = accept.AcceptingADifference.target
    reports = v28.ATestStartedByTheCMakeWeInstall.reports
    compared = v28.ATestStartedByTheCMakeWeInstall.compared

    def check(self, script, target="macos-arm64"):
        value = self.start(target, script)
        while value["state"]["stage"] not in ("complete", "attention"):
            value = self.advance()
        return value

    def commands(self, value, side):
        row = self.target(value)["document"]["comparison"]["checks"][0]
        return [test["command"][0] for test in row[side]["inventory"]]

    def test_the_stand_in_mac_works_where_a_real_one_does(self):
        self.check(listed())
        _, target = self.reports()
        self.assertEqual(target["request"]["capture_plan"]["runner"]["workspace"], FULL)
        self.assertEqual(target["request"]["capture_plan"]["platform"]["os"], "macos")

    def test_as_libhydrogen_the_check_matches(self):
        done = self.check(listed(program_first=True))
        self.assertEqual(done["state"]["stage"], "complete")
        target = self.target(done)["document"]
        self.assertTrue(target["passed"])
        self.assertTrue(target["matched"])
        self.assertTrue(done["recorded_outcome"]["matched"])
        self.assertEqual(self.commands(done, "expected"), self.commands(done, "actual"))
        self.assertEqual(self.commands(done, "actual")[0], "{program}")
        self.assertEqual(self.commands(done, "actual")[1], "{workspace}/build/tests/" + TEST_NAMES[1])
        row = target["comparison"]["checks"][0]
        self.assertEqual(row["actual"]["inventory"][0]["properties"][0]["value"], "{workspace}/build")
        self.assertIn(verification.MAC_FOLDER, target["comparison"]["policy"])

    def test_the_report_keeps_what_ctest_wrote(self):
        """Nothing is rewritten in what a run recorded: the name is read at comparison only."""
        self.check(listed())
        _, target = self.reports()
        stage = next(s for s in target["response"]["stages"] if s["name"].endswith("-inventory"))
        self.assertTrue(json.loads(stage["stdout"])["tests"][0]["command"][0].startswith(SHORT + "/build/"))

    def test_a_mac_that_names_the_folder_in_full_matches_as_well(self):
        done = self.check(listed(FULL))
        self.assertEqual(done["state"]["stage"], "complete")
        self.assertTrue(self.target(done)["document"]["matched"])

    def test_another_folder_on_the_mac_is_still_a_difference(self):
        for other in (SHORT + "2", "/var" + SHORT, "/Users/runner/project"):
            with self.subTest(other):
                self.setUp()
                value = self.check(listed(other))
                self.assertEqual(value["state"]["stage"], "attention")
                self.assertFalse(self.target(value)["document"]["matched"])
                self.assertTrue(self.commands(value, "actual")[0].startswith(other + "/build/"))
                self.assertIn("do not list the same tests", value["state"]["message"])

    def test_many_shapes_of_one_run_compared_by_the_app_and_by_the_helper(self):
        self.check(listed())
        original, target = self.reports()
        self.assertTrue(self.compared(original, target)["matched"], "as the run was")
        build = SHORT + "/build/tests/" + TEST_NAMES[0]
        same = {
            "the full name": v28.relisted(target, build.replace(SHORT, FULL)),
        }
        for label, right in same.items():
            with self.subTest(label):
                self.assertTrue(self.compared(original, right)["matched"])
        different = {
            "a folder that begins like ours": v28.relisted(target, build.replace(SHORT, SHORT + "2")),
            "a folder elsewhere that ends like ours": v28.relisted(target, "/var" + build),
            "another program in our folder": v28.relisted(target, build + "2"),
            "the source folder": v28.relisted(target, build.replace("/build/", "/source/")),
            "other capitals": v28.relisted(target, build.replace("/tmp/", "/TMP/")),
        }
        for label, right in different.items():
            with self.subTest(label):
                row = self.compared(original, right)["checks"][0]
                self.assertEqual(row["fields"], {"inventory": False, "passed": True})

    def test_a_helper_before_v29_compares_as_it_did(self):
        """A request made for v28 has v28's limits. Its comparison is the one v28 made: the first real check
        to a Mac, as it stopped."""
        self.check(listed(program_first=True))
        original, target = self.reports()
        before = self.compared(original, target, limits=released(V28).LIMITS)
        self.assertFalse(before["matched"])
        row = before["checks"][0]
        self.assertEqual(row["fields"], {"inventory": False, "passed": True})
        self.assertEqual(row["expected"]["inventory"][0]["command"], ["{program}"])
        self.assertTrue(row["actual"]["inventory"][0]["command"][0].startswith(SHORT + "/build/"))
        self.assertNotIn("Mac", before["policy"])
        self.assertTrue(before["policy"].endswith(verification.CMAKE_ONE_PLACE))

    def test_nothing_changes_between_linux_and_windows(self):
        """/tmp/mission-control-project is Linux's own folder, by its only name, and Windows has none like it."""
        done = self.check(folder.prints_the_same, "windows-x64")
        self.assertEqual(done["state"]["stage"], "complete")
        original, target = self.reports()
        now = self.compared(original, target)
        with_v28 = self.compared(original, target, limits=released(V28).LIMITS)
        self.assertEqual(now["checks"], with_v28["checks"])
        self.assertEqual(now["matched"], with_v28["matched"])


if __name__ == "__main__":
    unittest.main()

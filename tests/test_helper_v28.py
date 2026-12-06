"""Build helper v28: the CMake the helper installs is one place, and a step may print bytes that are not UTF-8.

On 5 December 2026 we checked 16 real libraries from Linux x64 to Windows x64 with helper v26. cxxopts built,
all six of its tests passed on Windows and printed what they printed on Linux, and the check still stopped.
Two of the six are started by CMake itself:

    cmake -DPROGRAM=<build>/test/options_test_noexceptions -P <source>/test/check_no_exceptions.cmake

CTest lists the full name of that CMake. It is the one the build helper installs, and it is in another folder
on each system:

    /home/runner/work/_temp/portsmith-cmake/lib/python3.12/site-packages/cmake/data/bin/cmake
    D:/a/_temp/portsmith-cmake/Lib/site-packages/cmake/data/bin/cmake.exe

That folder is ours, as the build folder is. v28 reads our CMake as one place. The program handed to it is one
of the project's own test programs, with the .exe Windows adds; a person may accept that as before.

The same day a step that printed a byte that was not UTF-8 would have stopped the helper with a Python error.
v28 keeps such a byte as its number, and holds text that then reads the same to what was really printed.

These self-tests hold v28 to those things and try to get more past it: another CMake, ours on one machine
only, a name that only begins like ours, an .exe on an argument that is not a built program, a report that
does not say where its CMake is, a helper before v28, and a byte against its own number written out.

The runs are played by the stand-in GitHub (standin_github.py), which runs the helper's own code; nothing
is built and nobody is asked.
"""

import contextlib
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
import test_accept_difference as accept
import test_accepted_before_the_run as ahead
import test_build_folder as folder
import test_helper_v24 as v24
import test_program_suffix as suffix
from test_remote_build import RUN, SUITE, a_request, fixtures, released
from test_sanitizer_choice import TEST_NAMES

from mission_control_next.github import wire, worker
from mission_control_next.reports import outcomes
from mission_control_next.workflow.guided import journey
from mission_control_next.workflow.runs import verification

V28 = "native-cmake-one-place-v28"
V27 = "native-results-as-written-v27"
LINUX, WINDOWS = wire.PLATFORMS["linux-x64"], wire.PLATFORMS["windows-x64"]
# Where the build helper's CMake was on the real machines of 5 December 2026, as CTest listed it there.
ON_LINUX = "/home/runner/work/_temp/portsmith-cmake/lib/python3.12/site-packages/cmake/data/bin/"
ON_WINDOWS = "D:/a/_temp/portsmith-cmake/Lib/site-packages/cmake/data/bin/"
# And as each run's report named it: on Windows with the other slash and the suffix in capitals.
REPORTED_ON_WINDOWS = "D:\\a\\_temp\\portsmith-cmake\\Lib\\site-packages\\cmake\\data\\bin\\"
OURS = (ON_LINUX + "cmake", ON_WINDOWS + "cmake.exe")
ELSEWHERE = ("/usr/bin/cmake", "C:/Program Files/CMake/bin/cmake.exe")
ONLY_THE_EXE = "Only the .exe on test programs differs on Windows x64 · accepted"


def where(name, plan):
    """Where a stand-in runner has the helper's CMake, as that system's own `which` writes it."""
    if name not in ("cmake", "ctest"):
        return shutil.which(name)
    return REPORTED_ON_WINDOWS + name + ".EXE" if plan["platform"]["os"] == "windows" else ON_LINUX + name


def nowhere(name, plan):
    return None if name in ("cmake", "ctest") else shutil.which(name)


def started_by(linux, windows, *, exe=False, found=where):
    """Every test passes and prints the same on both machines. CTest lists the first test as started by
    `linux` on Linux and by `windows` on Windows, with a script of the project's own.

    With `exe`, as cxxopts: that test is handed its program in an argument, and the other tests are their own
    programs, each with .exe on Windows. Without it CTest lists the other tests by name only.
    """

    def played(argv, step, plan):
        if step["phase"] == "inventory":
            on_windows = plan["platform"]["os"] == "windows"
            root = plan["runner"]["workspace"]
            end = ".exe" if exe and on_windows else ""
            first, *rest = TEST_NAMES
            program = ["-DPROGRAM=" + root + "/build/tests/" + first + end] if exe else []
            script = root + "/source/tests/check.cmake"
            tests = [dict(name=first, command=[windows if on_windows else linux, *program, "-P", script])]
            tests += [
                dict(name=name, command=[root + "/build/tests/" + name + end]) if exe else dict(name=name)
                for name in rest
            ]
            return github.Outcome(stdout=json.dumps({"kind": "ctestInfo", "tests": tests}).encode())
        outcome = folder.prints_the_same(argv, step, plan)
        if step["phase"] == "build" and step["name"].endswith("build"):
            outcome.executables = [
                plan["runner"]["config"]["build"]["executable"],
                *("tests/" + name for name in TEST_NAMES),
            ]
        return outcome

    played.found = found
    return played


NEEDS = (
    unittest.skipUnless(shutil.which("clang"), "needs the clang compiler"),
    unittest.skipUnless(
        importlib.util.find_spec("reportlab"),
        "a finished check writes a PDF report; needs the app's installed packages: run `python3 mission_control.py test`",
    ),
)


def whole_check(cls):
    for need in NEEDS:
        cls = need(cls)
    return cls


# The files of v28 as they were installed in the build repository on 5 December 2026 (commit b14f4704).
INSTALLED_V28 = {
    ".github/workflows/byteorder-repaired-build.yml": "3c628a8c1eed027b46aa5b137eb7c3a2274e4ed7a13070d288fc14a3d91bc42d",
    "backend/app/project_ci.py": "b358d34c480ddab1a0224b876ed61443df1888d0cf9d789b1750b32a1e83759c",
    "backend/app/project_execution_data.py": "d04fd13af72528a4bb62ab44c480287cade6a571fbb074bb0f69a0494426d43f",
    "backend/app/project_suite.py": "448f79ec93f6f6a49481d097dcbe0ba8ba9f672e777b89fe2e7d9658b5b19438",
    "backend/app/worker_data.py": "dafbdbe5affdb5cf0a65cdd98a3df558270990a2790e4fb87b4de6e62f1e5c52",
    "tools/ci/project_execution.py": "4b7efb9efe144b349ed3403ab1edfe283626cd1721f4e48a3f1d40db6adcf7a7",
    "tools/ci/project_process.py": "12dfbd9703d668d9be8e621b5ac5cd06273f8110d8aae9f32fd9da18d5eff70e",
}


class TheRelease(unittest.TestCase):
    def test_v28_and_v27_are_archives_and_v28_is_kept_exactly_as_it_was_installed(self):
        """When this was written v28 was the newest helper. v29 came after it, so v28 is an archive too."""
        from mission_control_next.storage.identities import sha256

        self.assertIn(V28, worker.ARCHIVES)
        self.assertIn(V27, worker.ARCHIVES)
        self.assertEqual(released(V28).WORKER_RELEASE, V28)
        files = worker.bundle("owner/repo", release=V28)
        files["backend/app/project_ci.py"] = files["backend/app/project_ci.py"].replace(
            b"owner/repo", b"__EXECUTION_REPOSITORY__"
        )
        self.assertEqual({name: sha256(raw) for name, raw in files.items()}, INSTALLED_V28)
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            self.assertEqual(module.ci.WORKER_RELEASE, wire.WORKER_RELEASE)

    def test_one_limit_was_new_and_the_helper_has_the_same_ones_as_the_app(self):
        before, with_v28 = released(V27).LIMITS, released(V28).LIMITS
        self.assertEqual({k: v for k, v in with_v28.items() if k in before}, before, "no limit of v27 changed")
        self.assertEqual({k: v for k, v in with_v28.items() if k not in before}, dict(helper_cmake_places=1))
        self.assertEqual({k: v for k, v in wire.LIMITS.items() if k in with_v28}, with_v28, "nor since")
        self.assertIn(before, wire.EARLIER_LIMITS, "a request made for v26 or v27 is still known")
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            self.assertEqual(module.ci.LIMITS, wire.LIMITS)

    def test_no_command_changed_and_a_request_made_for_v27_still_reads(self):
        _, files, config, _ = fixtures()[0]
        for platform in (LINUX, WINDOWS):
            with self.subTest(platform["os"]):
                request = a_request(released(V27), files, config, SUITE + RUN, platform)
                self.assertEqual(wire.validate(request), files)
                self.assertEqual(wire.approved_steps(request), released(V27).approved_steps(request))
                newer = a_request(wire, files, config, SUITE + RUN, platform)
                self.assertEqual(
                    [s["argv"] for s in wire.approved_steps(newer)], [s["argv"] for s in wire.approved_steps(request)]
                )

    def test_the_new_helper_does_not_run_a_request_made_for_v27(self):
        """Each helper runs the requests made for it. A workspace keeps the helper it connected."""
        _, files, config, _ = fixtures()[0]
        request = a_request(released(V27), files, config, SUITE + RUN, LINUX)
        with self.assertRaisesRegex(ValueError, "earlier build helper|changed"):
            github.produce(request, 46000000028, github.tests([]), {})

    def test_two_files_of_the_helper_changed(self):
        old, new = worker.bundle("owner/repo", release=V27), worker.bundle("owner/repo", release=V28)
        self.assertEqual(sorted(old), sorted(new))
        changed = sorted(name for name in new if new[name] != old[name])
        self.assertEqual(changed, ["backend/app/project_ci.py", "tools/ci/project_execution.py"])


class WhoHasToUpdate(unittest.TestCase):
    setUp = v24.WhoHasToUpdate.setUp
    connect = v24.WhoHasToUpdate.connect
    start = v24.WhoHasToUpdate.start

    def test_nobody_has_to_update_from_v27(self):
        for release in (None, V27):
            with self.subTest(release or V28):
                self.connect(release)
                self.assertFalse(self.start()["execution_scope"]["needs_check_worker"])

    def test_a_check_is_sent_to_a_v27_helper_with_that_helpers_own_limits(self):
        """So its two lists of tests are compared as v27 compares them, with each machine's CMake in full."""
        from test_whole_check import PERSON

        from mission_control_next import application
        from mission_control_next.storage import settings
        from mission_control_next.workflow.guided import journey_execution

        for release in (V27, "native-windows-library-path-v26"):
            with self.subTest(release), tempfile.TemporaryDirectory() as scratch:
                self.workspace = pathlib.Path(scratch)
                application.initialize(self.workspace)
                self.connect(release)
                binding = settings.load(self.workspace)["github"]
                value = self.start()
                with patch(
                    "mission_control_next.github.jobs.github_account.github_binding", return_value=(binding, None)
                ):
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
                self.assertEqual(plan["limits"], released(release).LIMITS)
                self.assertNotIn("helper_cmake_places", plan["limits"])


def both_rules():
    """The app's own rules and the helper's copy of them, which must read every word alike."""
    with github._worker(github.REPOSITORY["full_name"]) as (module, _):
        yield "the app", wire
        yield "the helper", module.ci


def a_report(path, system="linux"):
    return {
        "environment": {"tools": {"cmake": {"path": path, "version": "cmake version 3.31.10"}}},
        "request": {"capture_plan": {"platform": {"os": system, "cpu": "x86_64"}}},
    }


class WhichWordsAreOurCMake(unittest.TestCase):
    """The two small readers every comparison uses, in the app and in the helper."""

    def test_on_linux_only_the_exact_name_in_our_folder(self):
        for who, rules in both_rules():
            place = rules.helper_cmake_place(a_report(ON_LINUX + "cmake"))
            self.assertEqual(place, (ON_LINUX[:-1], False), who)
            for tool in ("cmake", "ctest", "cpack"):
                self.assertEqual(rules.helper_tool(ON_LINUX + tool, place), "{helper-" + tool + "}", who)
            for word in (
                "/usr/bin/cmake",
                "cmake",
                ON_LINUX[:-1],
                ON_LINUX,
                ON_LINUX + "cmake2",
                ON_LINUX + "cmake.exe",
                ON_LINUX + "ccmake",
                ON_LINUX + "sub/cmake",
                ON_LINUX.replace("/bin/", "/bin2/") + "cmake",
                ON_LINUX.upper() + "cmake",
                ON_LINUX + "CMAKE",
                ON_LINUX.replace("/", "\\") + "cmake",
                "x" + ON_LINUX + "cmake",
                "-DCMAKE=" + ON_LINUX + "cmake",
                ON_LINUX + "cmake -E echo",
                ON_LINUX + "cmake\n",
                "",
            ):
                with self.subTest(who=who, word=word):
                    self.assertIsNone(rules.helper_tool(word, place))

    def test_on_windows_either_slash_and_either_capitals_are_the_same_file(self):
        for who, rules in both_rules():
            place = rules.helper_cmake_place(a_report(REPORTED_ON_WINDOWS + "cmake.EXE", "windows"))
            self.assertEqual(place, (ON_WINDOWS[:-1].lower(), True), who)
            for word in (
                ON_WINDOWS + "cmake.exe",
                REPORTED_ON_WINDOWS + "cmake.EXE",
                ON_WINDOWS.upper() + "CMAKE.EXE",
                ON_WINDOWS.lower() + "cmake.exe",
            ):
                with self.subTest(who=who, word=word):
                    self.assertEqual(rules.helper_tool(word, place), "{helper-cmake}")
            self.assertEqual(rules.helper_tool(ON_WINDOWS + "ctest.exe", place), "{helper-ctest}", who)
            for word in (
                "C:/Program Files/CMake/bin/cmake.exe",
                ON_WINDOWS + "cmake",
                ON_WINDOWS + "cmake.exe.bak",
                ON_WINDOWS + "cmake.com",
                ON_WINDOWS.replace("D:", "C:") + "cmake.exe",
                ON_WINDOWS.replace("/bin/", "/bin2/") + "cmake.exe",
                ON_WINDOWS[2:] + "cmake.exe",
                "-DCMAKE=" + ON_WINDOWS + "cmake.exe",
            ):
                with self.subTest(who=who, word=word):
                    self.assertIsNone(rules.helper_tool(word, place))

    def test_a_report_that_does_not_name_its_cmake_has_no_such_place(self):
        for who, rules in both_rules():
            for label, report in {
                "no path": a_report(None),
                "a number": a_report(7),
                "a bare name": a_report("cmake"),
                "another tool": a_report(ON_LINUX + "ctest"),
                "a Windows name on Linux": a_report(REPORTED_ON_WINDOWS + "cmake.EXE"),
                "a Linux name on Windows": a_report(ON_LINUX + "cmake", "windows"),
                "no tools": dict(a_report(None), environment={}),
                "tools that are a list": dict(a_report(None), environment={"tools": ["cmake"]}),
                "a tool that is only its name": dict(
                    a_report(None), environment={"tools": {"cmake": ON_LINUX + "cmake"}}
                ),
                "no environment": {"request": a_report(None)["request"]},
            }.items():
                with self.subTest(who=who, label=label):
                    place = rules.helper_cmake_place(report)
                    self.assertIsNone(place)
                    self.assertIsNone(rules.helper_tool(ON_LINUX + "cmake", place))

    def test_only_a_whole_word_is_read(self):
        for who, rules in both_rules():
            place = rules.helper_cmake_place(a_report(ON_LINUX + "cmake"))
            for word in (None, 7, ["x"], {"a": 1}, b"bytes"):
                with self.subTest(who=who, word=word):
                    self.assertIsNone(rules.helper_tool(word, place))


def relisted(report, word, at=0, argument=0):
    """`report` with one word of one listed test's command changed, as if CTest had listed it so."""
    report = copy.deepcopy(report)
    stage = next(s for s in report["response"]["stages"] if s["name"].endswith("-inventory"))
    listing = json.loads(stage["stdout"])
    listing["tests"][at]["command"][argument] = word
    stage["stdout"] = json.dumps(listing)
    return report


@whole_check
class ATestStartedByTheCMakeWeInstall(unittest.TestCase):
    """From Linux x64 to Windows x64 with the stand-in machines, to the result a person reads."""

    setUp = accept.AcceptingADifference.setUp
    status = accept.AcceptingADifference.status
    decide = accept.AcceptingADifference.decide
    advance = accept.AcceptingADifference.advance
    target = accept.AcceptingADifference.target
    begin = ahead.SaidWhenTheRunWasApproved.begin
    finish = ahead.SaidWhenTheRunWasApproved.finish

    def first_command(self, value, side):
        row = self.target(value)["document"]["comparison"]["checks"][0]
        return row[side]["inventory"][0]["command"]

    def reports(self):
        """The original's report and the target's, as the stand-in machines made them."""
        made = []
        for _, raw in sorted(self.client.artifacts.items()):
            with zipfile.ZipFile(io.BytesIO(raw)) as package:
                made.append(json.loads(package.read("comparison.json")))
        original = next(r for r in made if r["request"]["phase"] == "original")
        return original, next(r for r in reversed(made) if r["request"]["phase"] == "target-check")

    def compared(self, original, target, limits=None):
        """The suite's row as the app compares the two reports, which the helper must compare alike."""
        request = copy.deepcopy(target["request"])
        if limits is not None:
            request["capture_plan"]["runner"]["limits"] = dict(limits)
        target = dict(target, request=request)
        mine = verification.compare(request, target, original)
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            self.assertEqual(module.ci.compare_original(request, target, original), mine)
        return mine

    def test_it_is_one_place_and_the_check_matches(self):
        done = self.finish(self.begin(started_by(*OURS)))
        self.assertEqual(done["state"]["stage"], "complete")
        target = self.target(done)["document"]
        self.assertTrue(target["passed"])
        self.assertTrue(target["matched"])
        self.assertTrue(done["recorded_outcome"]["matched"])
        self.assertNotIn("accepted_difference", done)
        for side in ("expected", "actual"):
            self.assertEqual(self.first_command(done, side)[0], "{helper-cmake}")
        self.assertEqual(self.first_command(done, "expected"), self.first_command(done, "actual"))
        self.assertIn(verification.CMAKE_ONE_PLACE, target["comparison"]["policy"])

    def test_the_report_keeps_the_real_name_of_each_machines_cmake(self):
        """Nothing is rewritten in what a run recorded: the place is read at comparison only."""
        self.finish(self.begin(started_by(*OURS)))
        original, target = self.reports()
        self.assertEqual(original["environment"]["tools"]["cmake"]["path"], ON_LINUX + "cmake")
        self.assertEqual(target["environment"]["tools"]["cmake"]["path"], REPORTED_ON_WINDOWS + "cmake.EXE")
        for report, word in ((original, OURS[0]), (target, OURS[1])):
            stage = next(s for s in report["response"]["stages"] if s["name"].endswith("-inventory"))
            self.assertEqual(json.loads(stage["stdout"])["tests"][0]["command"][0], word)

    def test_as_cxxopts_it_finishes_when_the_exe_was_accepted_as_the_run_was_approved(self):
        done = self.finish(self.begin(started_by(*OURS, exe=True), ahead=["program_suffix"]))
        self.assertEqual(done["state"]["stage"], "complete")
        self.assertEqual(done["state"]["outcome"], ONLY_THE_EXE)
        self.assertFalse(done["recorded_outcome"]["matched"], "it is never said to have matched")
        self.assertFalse(self.target(done)["document"]["matched"])
        self.assertEqual(done["accepted_difference"]["kind"], "program_suffix")
        self.assertEqual(
            self.first_command(done, "actual")[:2],
            ["{helper-cmake}", "-DPROGRAM={workspace}/build/tests/%s.exe" % TEST_NAMES[0]],
        )

    @unittest.skipUnless(shutil.which("node"), "runs the page's own code; needs node")
    def test_as_cxxopts_the_page_says_why_each_test_counts_as_different(self):
        """The first real run of this (cxxopts, 5 December 2026) finished, and the page showed the two tests
        that CMake starts as "Different" and no more: it read the .exe only on a command's first word."""
        done = self.finish(self.begin(started_by(*OURS, exe=True), ahead=["program_suffix"]))
        rows = folder.rows(done)
        self.assertEqual(sorted(rows), sorted(TEST_NAMES))
        for name, row in rows.items():
            with self.subTest(name):
                self.assertEqual((row["status"], row["words"]), ("different", "Only the .exe differs"))

    @unittest.skipUnless(shutil.which("node"), "runs the page's own code; needs node")
    def test_and_the_page_says_it_of_nothing_else(self):
        done = self.finish(self.begin(started_by(*OURS, exe=True), ahead=["program_suffix"]))
        first = TEST_NAMES[0]
        for label, (linux, windows) in {
            "a word": ("a", "a.exe"),
            "a file of the source": ("{workspace}/source/a", "{workspace}/source/a.exe"),
            "after a second equals sign": ("-Da=b={workspace}/build/a", "-Da=b={workspace}/build/a.exe"),
            "nothing but the suffix": ("{workspace}/build/", "{workspace}/build/.exe"),
            "another program": ("{workspace}/build/a", "{workspace}/build/b.exe"),
        }.items():
            with self.subTest(label):
                changed = copy.deepcopy(done)
                row = self.target(changed)["document"]["comparison"]["checks"][0]
                row["expected"]["inventory"][0]["command"][1] = linux
                row["actual"]["inventory"][0]["command"][1] = windows
                shown = folder.rows(changed)[first]
                self.assertEqual((shown["status"], shown["words"]), ("different", None))

    def test_as_cxxopts_with_nothing_accepted_it_stops_and_offers_the_exe(self):
        value = self.finish(self.begin(started_by(*OURS, exe=True)))
        self.assertEqual(value["state"]["stage"], "attention")
        self.assertIn("differs only in the .exe that Windows adds", value["state"]["message"])
        offered = value["acceptable_difference"]
        self.assertEqual((offered["kind"], offered["checks"]), ("program_suffix", ["existing_ctest_suite"]))

    def test_another_cmake_is_still_a_difference(self):
        """A CMake the project found for itself is part of how its tests are started."""
        value = self.finish(self.begin(started_by(*ELSEWHERE), ahead=["program_suffix", "line_endings"]))
        self.assertEqual(value["state"]["stage"], "attention")
        self.assertNotIn("acceptable_difference", value)
        self.assertNotIn("accepted_difference", value)
        self.assertIn("do not list the same tests", value["state"]["message"])
        self.assertEqual(self.first_command(value, "actual")[0], ELSEWHERE[1])

    def test_ours_on_one_machine_and_another_on_the_other_is_a_difference(self):
        value = self.finish(self.begin(started_by(ELSEWHERE[0], OURS[1]), ahead=["program_suffix"]))
        self.assertEqual(value["state"]["stage"], "attention")
        self.assertNotIn("acceptable_difference", value)
        self.assertEqual(
            (self.first_command(value, "expected")[0], self.first_command(value, "actual")[0]),
            (ELSEWHERE[0], "{helper-cmake}"),
        )

    def test_where_a_report_does_not_name_its_cmake_nothing_is_read_past(self):
        value = self.finish(self.begin(started_by(*OURS, found=nowhere)))
        self.assertEqual(value["state"]["stage"], "attention")
        self.assertEqual((self.first_command(value, "expected")[0], self.first_command(value, "actual")[0]), OURS)

    def test_every_other_word_is_compared_as_before(self):
        """Many shapes of one finished run, compared again by the app and by the helper's own code."""
        self.finish(self.begin(started_by(*OURS)))
        original, target = self.reports()
        self.assertTrue(self.compared(original, target)["matched"], "as the run was")
        cases = {
            "another tool of ours on the target": (original, relisted(target, ON_WINDOWS + "ctest.exe")),
            "a folder beside ours": (original, relisted(target, ON_WINDOWS.replace("/bin/", "/bin2/") + "cmake.exe")),
            "a name that begins like ours": (original, relisted(target, ON_WINDOWS + "cmake.exe.bak")),
            "ours without its suffix on Windows": (original, relisted(target, ON_WINDOWS + "cmake")),
            "another drive": (original, relisted(target, ON_WINDOWS.replace("D:", "C:") + "cmake.exe")),
            "other capitals on Linux": (relisted(original, ON_LINUX.upper() + "cmake"), target),
            "the other slash on Linux": (relisted(original, ON_LINUX.replace("/", "\\") + "cmake"), target),
            "the project's CMake on the original": (relisted(original, ELSEWHERE[0]), target),
            "another script": (original, relisted(target, "C:/mission-control-project/source/tests/other.cmake", 0, 2)),
            "another argument": (original, relisted(target, "-E", 0, 1)),
            "our CMake inside an argument": (
                relisted(original, "-DCMAKE=" + OURS[0], 0, 1),
                relisted(target, "-DCMAKE=" + OURS[1], 0, 1),
            ),
        }
        for label, (left, right) in cases.items():
            with self.subTest(label):
                row = self.compared(left, right)["checks"][0]
                self.assertEqual(row["fields"], {"inventory": False, "passed": True})
        same = {
            "other capitals and the other slash on Windows": relisted(
                target, REPORTED_ON_WINDOWS.upper() + "CMAKE.EXE"
            ),
        }
        for label, right in same.items():
            with self.subTest(label):
                self.assertTrue(self.compared(original, right)["matched"])
        both = self.compared(relisted(original, ON_LINUX + "ctest"), relisted(target, ON_WINDOWS + "ctest.exe"))
        self.assertTrue(both["matched"], "CTest from our folder on both machines is one place too")
        self.assertEqual(both["checks"][0]["actual"]["inventory"][0]["command"][0], "{helper-ctest}")

    def test_a_helper_before_v28_compares_as_it_did(self):
        """A request made for v27 has v27's limits. Its comparison is the one v27 made, word for word."""
        self.finish(self.begin(started_by(*OURS)))
        original, target = self.reports()
        before = self.compared(original, target, limits=released(V27).LIMITS)
        self.assertFalse(before["matched"])
        row = before["checks"][0]
        self.assertEqual(row["fields"], {"inventory": False, "passed": True})
        self.assertEqual(
            (row["expected"]["inventory"][0]["command"][0], row["actual"]["inventory"][0]["command"][0]), OURS
        )
        self.assertNotIn("CMake", before["policy"])
        self.assertTrue(before["policy"].endswith("on its own second run is set aside."))

    def test_a_run_that_differs_is_still_refused_when_its_own_comparison_says_otherwise(self):
        """The app does not take the helper's word: it compares again, and the two must agree."""
        self.finish(self.begin(started_by(*OURS)))
        original, target = self.reports()
        claimed = self.compared(original, target)
        changed = relisted(target, ELSEWHERE[1])
        self.assertNotEqual(verification.compare(changed["request"], changed, original), claimed)


class AnExeOnAProgramNamedInAnArgument(unittest.TestCase):
    """Which runs differ only in the .exe on the project's own test programs (the app's reading of a run)."""

    BUILT = "{workspace}/build/test/options_test"

    def check(self, linux, windows):
        expected = [dict(suffix.entry("x", "{helper-cmake}"), command=["{helper-cmake}", *linux])]
        actual = [dict(suffix.entry("x", "{helper-cmake}"), command=["{helper-cmake}", *windows])]
        run = suffix.run(
            dict(
                suffix.suite(expected, actual),
                expected=dict(inventory=expected, names=["x"], passed=True),
                actual=dict(inventory=actual, names=["x"], passed=True),
            )
        )
        return journey.program_suffix_checks(run)

    def test_a_built_program_handed_to_a_test_is_one_of_the_projects_own(self):
        for label, (linux, windows) in {
            "as cxxopts": (
                ["-DPROGRAM=" + self.BUILT, "-P", "s.cmake"],
                ["-DPROGRAM=" + self.BUILT + ".exe", "-P", "s.cmake"],
            ),
            "the whole argument": ([self.BUILT], [self.BUILT + ".exe"]),
            "two of them": (
                [self.BUILT, "--with=" + self.BUILT + "2"],
                [self.BUILT + ".exe", "--with=" + self.BUILT + "2.exe"],
            ),
        }.items():
            with self.subTest(label):
                self.assertEqual(self.check(linux, windows), ["existing_ctest_suite"])
                self.assertEqual(self.check(windows, linux), ["existing_ctest_suite"])

    def test_any_other_exe_in_an_argument_is_still_a_difference(self):
        for label, (linux, windows) in {
            "a word": (["a"], ["a.exe"]),
            "a file of the source": (["{workspace}/source/tools/a"], ["{workspace}/source/tools/a.exe"]),
            "a folder beside the build": (["{workspace}/build2/a"], ["{workspace}/build2/a.exe"]),
            "a file elsewhere": (["/usr/bin/a"], ["/usr/bin/a.exe"]),
            "the build folder inside a longer name": (["x{workspace}/build/a"], ["x{workspace}/build/a.exe"]),
            "the build folder inside a longer value": (["-D=x{workspace}/build/a"], ["-D=x{workspace}/build/a.exe"]),
            "the build folder named second": (["/usr/bin:{workspace}/build/a"], ["/usr/bin:{workspace}/build/a.exe"]),
            "after a second equals sign": (["-Da=b={workspace}/build/a"], ["-Da=b={workspace}/build/a.exe"]),
            "nothing but the suffix": (["{workspace}/build/"], ["{workspace}/build/.exe"]),
            "another program": ([self.BUILT], [self.BUILT + "2.exe"]),
            "the suffix in capitals": ([self.BUILT], [self.BUILT + ".EXE"]),
            "the suffix twice": ([self.BUILT], [self.BUILT + ".exe.exe"]),
            "the suffix in the middle": ([self.BUILT + " x"], [self.BUILT + ".exe x"]),
            "one argument more": ([self.BUILT], [self.BUILT + ".exe", "x"]),
        }.items():
            with self.subTest(label):
                self.assertEqual(self.check(linux, windows), [])

    def test_the_first_word_is_read_as_it_always_was(self):
        """The program a test starts need not be in the build folder for its .exe to be read past: that was
        so before, and a check that stopped for it was offered it."""
        for linux, windows in (("tool", "tool.exe"), ("/opt/tools/run", "/opt/tools/run.exe")):
            with self.subTest(linux):
                expected, actual = [suffix.entry("x", linux)], [suffix.entry("x", windows)]
                names = dict(names=["x"], passed=True)
                check = dict(
                    suffix.suite(expected, actual),
                    expected=dict(names, inventory=expected),
                    actual=dict(names, inventory=actual),
                )
                self.assertEqual(journey.program_suffix_checks(suffix.run(check)), ["existing_ctest_suite"])

    def test_what_libyaml_showed_reads_as_it_did(self):
        self.assertEqual(
            journey.program_suffix_checks(suffix.run(suffix.suite(suffix.LINUX, suffix.WINDOWS))),
            ["existing_ctest_suite"],
        )


def program_prints(original, target, again=None):
    """CTest's tests pass and print the same on both machines; the program's own check prints these bytes on
    Linux and on Windows.
    `again` is what Linux prints the second time it is run (the same, unless given)."""
    plain = folder.prints_the_same

    def script(argv, step, plan):
        if step["phase"] in ("check", "repeat") and step["name"].startswith("input_"):
            if plan["platform"]["os"] == "windows":
                return github.Outcome(stdout=target)
            return github.Outcome(stdout=again if again is not None and step["phase"] == "repeat" else original)
        return plain(argv, step, plan)

    return script


LATIN = b"caf\xe9 \x81\xff\n"


@whole_check
class AStepThatPrintsBytesThatAreNotUtf8(unittest.TestCase):
    """From Linux x64 to Windows x64 on the stand-in machines, with the helper's own reading of each step."""

    setUp = accept.AcceptingADifference.setUp
    status = accept.AcceptingADifference.status
    decide = accept.AcceptingADifference.decide
    advance = accept.AcceptingADifference.advance
    target = accept.AcceptingADifference.target
    begin = ahead.SaidWhenTheRunWasApproved.begin
    finish = ahead.SaidWhenTheRunWasApproved.finish
    reports = ATestStartedByTheCMakeWeInstall.reports

    def printed(self, value, label="Target tests"):
        run = next(r for r in reversed(value["executions"]) if r["document"]["label"] == label)
        return next(s for s in run["document"]["stages"] if s["name"] == "input_1")

    def test_the_run_has_a_result_and_the_bytes_are_kept(self):
        done = self.finish(self.begin(program_prints(LATIN, LATIN), input_check=True))
        self.assertEqual(done["state"]["stage"], "complete")
        self.assertTrue(done["recorded_outcome"]["matched"])
        stage = self.printed(done)
        self.assertEqual(stage["stdout"], "caf\\xe9 \\x81\\xff\n")
        self.assertEqual(stage["stdout_sha256"], wire.sha(LATIN), "the fingerprint is of what was printed")
        for raw in self.client.artifacts.values():
            with zipfile.ZipFile(io.BytesIO(raw)) as package:
                report = json.loads(package.read("comparison.json"))
                at = next(i for i, s in enumerate(report["response"]["stages"]) if s["name"] == "input_1")
                self.assertEqual(package.read("streams/%d-stdout" % at), LATIN)

    def test_two_different_bytes_are_a_difference(self):
        value = self.finish(self.begin(program_prints(LATIN, LATIN.replace(b"\x81", b"\x82")), input_check=True))
        self.assertEqual(value["state"]["stage"], "attention")
        self.assertFalse(self.target(value)["document"]["matched"])
        self.assertNotIn("acceptable_difference", value)
        self.assertEqual(self.printed(value)["stdout"], "caf\\xe9 \\x82\\xff\n")

    def test_a_byte_and_its_number_written_out_are_a_difference(self):
        """`\\x81` kept for a byte reads the same as those four characters. What was printed is not the same."""
        value = self.finish(self.begin(program_prints(b"a\x81\n", b"a\\x81\n"), input_check=True))
        self.assertEqual(self.printed(value)["stdout"], self.printed(value, "Original baseline")["stdout"])
        self.assertEqual(value["state"]["stage"], "attention")
        row = self.target(value)["document"]["comparison"]["checks"]
        row = next(r for r in row if r["name"] == "input_1")
        self.assertEqual(row["fields"], {"stdout": False, "stderr": True, "exit_code": True})
        self.assertNotIn("acceptable_difference", value)
        self.assertTrue(
            value["state"]["message"].startswith(
                "input_1 printed text that reads the same on both machines, but not the same bytes. At least one"
                " machine printed bytes that are not UTF-8; they are shown as their numbers, such as \\x81."
            ),
            value["state"]["message"],
        )

    def test_those_words_are_for_that_case_only(self):
        from mission_control_next.workflow.guided import why_stopped

        def row(expected, actual, fields, **more):
            base = dict(stdout="a\\x81\n", stderr="", exit_code=0)
            return dict(
                name="input_1",
                matched=False,
                fields=dict(dict(stdout=False, stderr=True, exit_code=True), **fields),
                expected=dict(base, **expected),
                actual=dict(dict(base, child_reaped=True, reason=None), **actual),
                **more,
            )

        def said(*rows):
            return why_stopped.same_text_other_bytes(dict(comparison=dict(checks=list(rows), matched=False)))

        self.assertIn("input_1 printed text that reads the same", said(row({}, {}, {})))
        self.assertIn("input_1 printed", said(row({}, {}, dict(stdout=True, stderr=False))))
        suite = dict(name="existing_ctest_suite", matched=False, fields=dict(inventory=False, passed=True))
        for label, rows in {
            "the text differs": [row({}, dict(stdout="b\n"), {})],
            "the error text differs": [row({}, dict(stderr="x"), {})],
            "it ended another way": [row({}, dict(exit_code=1), dict(exit_code=False))],
            "it was stopped": [row({}, dict(reason="TIMEOUT"), {})],
            "it was not seen to end": [row({}, dict(child_reaped=False), {})],
            "nothing is marked as different": [row({}, {}, dict(stdout=True))],
            "a suite differs too": [row({}, {}, {}), suite],
            "every check matched": [dict(row({}, {}, {}), matched=True)],
            "no check at all": [],
        }.items():
            with self.subTest(label):
                self.assertIsNone(said(*rows))

    def test_whichever_machine_printed_the_byte(self):
        value = self.finish(self.begin(program_prints(b"a\\x81\n", b"a\x81\n"), input_check=True))
        self.assertEqual(self.printed(value)["stdout"], self.printed(value, "Original baseline")["stdout"])
        self.assertEqual(value["state"]["stage"], "attention")
        self.assertFalse(self.target(value)["document"]["matched"])

    def test_a_record_with_no_fingerprint_is_compared_by_its_text_as_before(self):
        """Nothing we know of saved one. If one was, it reads as it did, and is not held to what it lacks."""
        self.finish(self.begin(program_prints(b"hello\n", b"hello\n"), input_check=True))
        original, target = self.reports()
        for changed in (original, target):
            for stage in changed["response"]["stages"]:
                stage.pop("stdout_sha256", None)
            mine = verification.compare(target["request"], target, original)
            with github._worker(github.REPOSITORY["full_name"]) as (module, _):
                self.assertEqual(module.ci.compare_original(target["request"], target, original), mine)
            self.assertTrue(next(r for r in mine["checks"] if r["name"] == "input_1")["matched"])

    def test_the_helper_and_the_app_compare_such_output_alike(self):
        self.finish(self.begin(program_prints(b"a\x81\n", b"a\\x81\n"), input_check=True))
        original, target = self.reports()
        mine = verification.compare(target["request"], target, original)
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            self.assertEqual(module.ci.compare_original(target["request"], target, original), mine)
        self.assertEqual(mine, target["comparison"])
        self.assertFalse(mine["matched"])

    def test_text_that_is_utf8_reads_as_it_always_did(self):
        text = "naïve — Ёж 日本\r\n"
        done = self.finish(self.begin(program_prints(text.encode(), text.encode()), input_check=True))
        self.assertEqual(done["state"]["stage"], "complete")
        self.assertEqual(self.printed(done)["stdout"], text)

    def test_line_endings_are_still_all_that_differ_where_they_are(self):
        value = self.finish(self.begin(program_prints(b"hello\n", b"hello\r\n"), input_check=True))
        self.assertEqual(value["acceptable_difference"]["kind"], "line_endings")


V8, V7 = "a-kept-byte-is-not-a-number-v8", "our-build-folder-is-one-place-v7"


def numbers(first, second, rules=V8):
    return outcomes.numbers_only((first, "", 0), (second, "", 0), rules)


class AKeptByteIsNotANumber(unittest.TestCase):
    """Comparison rules v8. A byte that is not UTF-8 is kept as `\\x81`; its two digits are not a number."""

    def test_results_were_made_under_v8_and_the_newest_rules_still_hold_it(self):
        """When this was written v8 was the newest. v9 came after it and keeps everything v8 does."""
        self.assertEqual(outcomes.OUTPUT_RULES, "valgrinds-own-lines-are-not-compared-v9")
        for first, second in (("caf\\x81\n", "caf\\x82\n"), ("took 5 ms caf\\xe9\n", "took 7 ms caf\\xe9\n")):
            self.assertEqual(numbers(first, second, outcomes.OUTPUT_RULES), numbers(first, second))

    def test_two_different_bytes_are_not_a_difference_in_numbers(self):
        for first, second in (
            ("caf\\x81\n", "caf\\x82\n"),
            ("\\xe9\n", "\\xe8\n"),
            ("\\x00\n", "\\x09\n"),
            ("\\x81\\x82\n", "\\x81\\x83\n"),
            ("took 5 ms \\x81\n", "took 5 ms \\x91\n"),
            ("took 5 ms \\x81\n", "took 7 ms \\x82\n"),
            ("\\x815\n", "\\x825\n"),
        ):
            with self.subTest(first=first):
                self.assertEqual(numbers(first, second), [])
                self.assertNotEqual(numbers(first, second, V7), [], "under v7 it was one")

    def test_a_number_beside_a_kept_byte_is_still_a_number(self):
        for first, second in (
            ("took 5 ms caf\\xe9\n", "took 7 ms caf\\xe9\n"),
            ("\\x815\n", "\\x816\n"),
            ("\\xe9 1.5\n", "\\xe9 2.25\n"),
            ("5\\x81\n", "6\\x81\n"),
            ("\\xff12\n", "\\xff34\n"),
        ):
            with self.subTest(first=first):
                self.assertEqual(numbers(first, second), [[first.rstrip(), second.rstrip()]])
                self.assertEqual(numbers(first, second), numbers(first, second, V7))

    def test_with_no_such_byte_v8_is_v7_word_for_word(self):
        cases = (
            {"queue": ("5 ns/iter\n", "9 ns/iter\n")},
            {"seed": ("seed 12345\nok\n", "seed 999\nok\n")},
            {"a": ("x\n", "x\n"), "b": ("x\n", "y\n")},
            {"x": ("0x81\n", "0x82\n")},
            {"path": ("C:\\x\\81\n", "C:\\x\\82\n")},
            {"endings": ("x\n", "x\r\n")},
            {"folder": (folder.ON_LINUX, folder.ON_WINDOWS)},
        )
        for pairs in cases:
            with self.subTest(list(pairs)):
                before = folder.compared(pairs, by_ctest=set(pairs))
                self.assertEqual(folder.compared(pairs, rules=V8, by_ctest=set(pairs)), before | {"rules": V8})

    def test_a_result_made_under_an_earlier_rule_reads_as_it_was_made(self):
        pair = {"t": ("caf\\x81\n", "caf\\x82\n")}
        for rules in ("numbers-only-differences-shown-v4", "what-changes-by-itself-is-set-aside-v5", V7):
            with self.subTest(rules):
                self.assertEqual(folder.compared(pair, rules=rules)["numbers_only"], {"t": [["caf\\x81", "caf\\x82"]]})
        self.assertNotIn("numbers_only", folder.compared(pair, rules=V8))
        self.assertEqual(folder.compared(pair, rules=V8)["different"], ["t"])


class TheLlvmStepKeepsWhatACompilerPrints(unittest.TestCase):
    """The step that compiles each file again records what the compiler printed, whatever its bytes."""

    def test_a_compiler_that_prints_in_another_encoding_does_not_stop_the_helper(self):
        with github._worker(github.REPOSITORY["full_name"]) as (module, _), tempfile.TemporaryDirectory() as scratch:
            root = pathlib.Path(scratch)
            for name in ("source", "build", "ir"):
                (root / name).mkdir()
            source = root / "source" / "a.cpp"
            item = dict(directory=str(root / "build"), file=str(source), output="a.o")
            item["arguments"] = ["clang++", "-c", str(source)]
            (root / "build" / "a.o").write_bytes(b"object")
            (root / "build" / "compile_commands.json").write_bytes(wire.encode([item]))

            def capture(command, **options):
                out = next(a for a in command if a.endswith(".ll")).replace("/clang:", "")
                pathlib.Path(out).write_bytes(b"; llvm\n")
                return dict(
                    exit_code=0, reason=None, stdout=b"", stderr=b"a.cpp(3): Warnung f\xfcr \x81\n", child_reaped=True
                )

            printed = io.StringIO()
            with patch.object(module, "capture", capture), patch.object(module, "environment", lambda root: {}):
                with contextlib.redirect_stdout(printed):
                    code = module.emit_ir(root)
            self.assertEqual(code, 0)
            records = wire.decode((root / "ir" / "commands.json").read_bytes())
            self.assertEqual(records[0]["stderr"], "a.cpp(3): Warnung f\\xfcr \\x81\n")


if __name__ == "__main__":
    unittest.main()

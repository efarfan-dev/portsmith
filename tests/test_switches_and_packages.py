"""What base64, SPSCQueue and utf8.h showed: switches that are off, the packages behind them, and tests that are not there.

A project may ask for an outside package only when one of its own switches is on. When that switch is
off, and stays off, the package is not needed. The app and the helper have to agree on when that is,
so every case here is tried on both. Nothing is built: build files are read as data.
"""

import io
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

import standin_github as github
from test_remote_build import a_request, by_name

from mission_control_next import application as app
from mission_control_next.baseline_creation import cmake_reading, planner, real_projects
from mission_control_next.github import wire
from mission_control_next.github.artifacts import read_archive

HEAD = "cmake_minimum_required(VERSION 3.20)\nproject(kit C)\n"
SWITCH = 'option(KIT_DOCS "Build the documents" OFF)\n'
ASKS = "if(KIT_DOCS)\n  find_package(Doxygen REQUIRED)\nendif()\n"
REFUSED = "Declared dependencies cannot be silently skipped"


def packed(files, folder="kit-main"):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, raw in files.items():
            archive.writestr(folder + "/" + name, raw)
    return buffer.getvalue()


class Planned(unittest.TestCase):
    """A library planned from its files. Nothing is sent anywhere."""

    def plan(self, build, original="linux-x64", target="windows-x64", **more):
        files = {
            "CMakeLists.txt": build.encode(),
            "kit.c": b"int kit(int n) { return n + 1; }\n",
            "test.c": b"int kit(int);\nint main(void) { return kit(0) == 1 ? 0 : 1; }\n",
            **{name.replace("__", "/"): raw for name, raw in more.pop("files", {}).items()},
        }
        with tempfile.TemporaryDirectory() as folder:
            workspace = Path(folder)
            view = app.import_submission("kit.zip", packed(files), workspace=workspace)
            return planner.proposal(workspace, view["project"]["id"], platform=original, target=target, **more)


class ThePackageBehindASwitch(unittest.TestCase):
    """The app and the helper give the same answer to the same build files."""

    def read(self, *texts, options=(), earlier=False):
        names = ["CMakeLists.txt", "cmake/more.cmake", "docs/CMakeLists.txt"]
        files = {name: text.encode() for name, text in zip(names, texts)}
        with github._worker(github.REPOSITORY["full_name"]) as (runner, _):
            answers = [side._cmake_packages(files, earlier=earlier, options=options) for side in (wire, runner.ci)]
        self.assertEqual(answers[0], answers[1], "the app and the helper disagree")
        return answers[0]

    def assertKeptOff(self, *texts, switch="KIT_DOCS", **options):
        _, outside, required, kept_off = self.read(*texts, **options)
        self.assertEqual([package["name"] for package in outside], ["Doxygen"], "it is still named")
        self.assertFalse(required)
        self.assertEqual(kept_off, {"Doxygen": switch})

    def assertNeeded(self, *texts, **options):
        self.assertTrue(self.read(*texts, **options)[2])

    def test_a_switch_that_is_off_keeps_its_package_off(self):
        self.assertKeptOff(HEAD + SWITCH + ASKS)
        self.assertKeptOff(HEAD + 'option(KIT_DOCS "Build the documents")\n' + ASKS)
        self.assertKeptOff(HEAD + SWITCH.replace("OFF", "No") + ASKS.upper().replace("DOXYGEN", "Doxygen"))
        self.assertKeptOff(HEAD + SWITCH, ASKS)  # asked for in another file
        self.assertKeptOff(HEAD, "", SWITCH + ASKS)
        self.assertKeptOff(HEAD + SWITCH + ASKS, options=["KIT_DOCS=OFF", "KIT_TESTS=ON"])
        self.assertKeptOff(HEAD + SWITCH + "if(UNIX)\n" + ASKS + "endif()\n")
        self.assertKeptOff(
            HEAD
            + SWITCH
            + ASKS.replace("find_package", "if(UNIX)\nfind_package").replace("endif()", "endif()\nendif()")
        )
        self.assertKeptOff(
            HEAD + SWITCH + ASKS + 'message(STATUS "KIT_DOCS is ${KIT_DOCS}")\nmark_as_advanced(KIT_DOCS)\n'
        )

    def test_a_switch_that_is_on_or_could_be_does_not(self):
        for name, text in {
            "on by default": SWITCH.replace("OFF", "ON") + ASKS,
            "its default is not known here": SWITCH.replace("OFF", "${OTHER}") + ASKS,
            "declared twice, once on": SWITCH + SWITCH.replace("OFF", "ON") + ASKS,
            "never declared": ASKS,
            "set": SWITCH + "set(KIT_DOCS ON)\n" + ASKS,
            "set after it is asked for": SWITCH + ASKS + "set(KIT_DOCS ON)\n",
            "passed on to another command": SWITCH + "kit_configure(FLAGS -DKIT_DOCS=ON)\n" + ASKS,
            "in a list that is read later": SWITCH + 'set(WANTED "KIT_TESTS;KIT_DOCS")\n' + ASKS,
            "a loop that sets it": SWITCH + "foreach(KIT_DOCS ON)\n" + ASKS + "endforeach()\n",
            "a name that could be it, by its start": SWITCH + "set(KIT_${part} ON)\n" + ASKS,
            "a name that could be it, by its end": SWITCH + "set(${project}_DOCS ON)\n" + ASKS,
            "a name that could be it, passed on": SWITCH + "kit_configure(-DKIT_${part}=ON)\n" + ASKS,
            "the default of another switch": SWITCH + 'option(KIT_ALL "Everything" KIT_DOCS)\n' + ASKS,
            "too many arguments": SWITCH.replace("OFF", "OFF FORCE") + ASKS,
        }.items():
            with self.subTest(name):
                self.assertNeeded(HEAD + text)
        self.assertNeeded(HEAD + SWITCH + ASKS, "set(KIT_DOCS ON)\n")  # set in another file
        self.assertNeeded(HEAD + SWITCH + ASKS, options=["KIT_DOCS=ON"])
        self.assertNeeded(HEAD + SWITCH + ASKS, options=["KIT_DOCS=1"])

    def test_only_what_is_inside_the_switch_is_kept_off(self):
        inside = "find_package(Doxygen REQUIRED)\n"
        for name, text in {
            "before": inside + "if(KIT_DOCS)\nendif()\n",
            "after": "if(KIT_DOCS)\nendif()\n" + inside,
            "else": "if(KIT_DOCS)\nelse()\n" + inside + "endif()\n",
            "elseif": "if(KIT_DOCS)\nelseif(UNIX)\n" + inside + "endif()\n",
            "elseif of another": "if(UNIX)\nelseif(KIT_DOCS)\n" + inside + "endif()\n",
            "not": "if(NOT KIT_DOCS)\n" + inside + "endif()\n",
            "or": "if(KIT_DOCS OR UNIX)\n" + inside + "endif()\n",
            "its text": 'if("${KIT_DOCS}" STREQUAL "OFF")\n' + inside + "endif()\n",
            "inside and outside": ASKS + inside,
            "a name that is not known": ASKS.replace("Doxygen", "${TOOL}"),
            "a second package beside it": ASKS + "find_package(Foo REQUIRED)\n",
        }.items():
            with self.subTest(name):
                self.assertNeeded(HEAD + SWITCH + text)

    def test_the_outermost_switch_is_named_and_else_goes_back_to_it(self):
        """Which switch keeps a package off, when several if() blocks are open around it."""
        more = SWITCH + 'option(KIT_MORE "x" OFF)\n'
        asks = "find_package(Doxygen REQUIRED)\n"
        for text in (
            "if(KIT_DOCS)\nif(KIT_MORE)\n" + asks + "endif()\nendif()\n",
            "if(KIT_DOCS)\nif(KIT_MORE)\nelse()\n" + asks + "endif()\nendif()\n",
            "if(KIT_DOCS)\nif(KIT_MORE)\nendif()\n" + asks + "endif()\n",
            "if(UNIX)\nif(KIT_DOCS)\nif(WIN32)\nelseif(APPLE)\n" + asks + "endif()\nendif()\nendif()\n",
        ):
            with self.subTest(text):
                self.assertKeptOff(HEAD + more + text)
        self.assertKeptOff(HEAD + more + "if(UNIX)\nif(KIT_MORE)\n" + asks + "endif()\nendif()\n", switch="KIT_MORE")
        for text in (
            "if(KIT_DOCS)\nif(KIT_MORE)\nendif()\nelse()\n" + asks + "endif()\n",
            "if(KIT_DOCS)\nif(KIT_MORE)\nendif()\nendif()\n" + asks,
            "endif()\nelse()\nif(KIT_DOCS)\nendif()\nendif()\n" + asks,
        ):
            with self.subTest(text):
                self.assertNeeded(HEAD + more + text)

    def test_a_dependent_switch_is_off_only_when_both_its_values_are(self):
        """base64 guards its Python script this way: off when its condition holds, and off when it does not."""

        def dependent(value, forced, rest=""):
            text = 'cmake_dependent_option(KIT_DOCS "Documents" %s "NOT CMAKE_CROSSCOMPILING" %s%s)\n'
            return HEAD + text % (value, forced, rest) + ASKS

        self.assertKeptOff(dependent("OFF", "OFF"))
        self.assertKeptOff(dependent("off", "0"))
        for values in (("ON", "OFF"), ("OFF", "ON"), ("ON", "ON"), ("OFF", ""), ("OFF", "OFF", " MORE")):
            with self.subTest(values):
                self.assertNeeded(dependent(*values))
        # A name in another switch's condition could be anything there, so it counts as used.
        other = 'cmake_dependent_option(KIT_ALL "Everything" OFF "KIT_DOCS" OFF)\n'
        self.assertNeeded(HEAD + SWITCH + other + ASKS)

    def test_a_switch_named_after_the_project_counts_only_in_its_own_file(self):
        """SPSCQueue writes `option(${PROJECT_NAME}_COVERAGE ... OFF)`. Another file may have another project."""
        named = SWITCH.replace("KIT_DOCS", "${PROJECT_NAME}_DOCS")
        asks = ASKS.replace("KIT_DOCS", "${PROJECT_NAME}_DOCS")
        self.assertKeptOff(HEAD + named + asks, switch="${PROJECT_NAME}_DOCS")
        self.assertNeeded(HEAD + named, asks)
        self.assertNeeded(HEAD + named + asks, named)
        self.assertNeeded(HEAD + named + asks + "set(kit_DOCS ON)\n")
        self.assertNeeded(HEAD + named + asks + SWITCH, "the other switch could be the same one")
        self.assertNeeded(HEAD + named + asks, options=["kit_DOCS=ON"])
        self.assertKeptOff(HEAD + named + asks, switch="${PROJECT_NAME}_DOCS", options=["kit_TESTS=ON"])

    def test_the_projects_own_names_and_threads_are_never_outside_packages(self):
        guarded = "if(KIT_DOCS)\nfind_package(Threads REQUIRED)\nfind_package(kit REQUIRED)\nendif()\n"
        self.assertEqual(self.read(HEAD + SWITCH + guarded)[1:], ([], False, {}))
        self.assertKeptOff(HEAD + SWITCH + guarded + ASKS)

    def test_a_project_that_was_accepted_before_is_read_the_same_way(self):
        """With no required package outside, nothing about switches is even looked at."""
        text = HEAD + SWITCH + ASKS.replace("REQUIRED", "QUIET") + "find_package(Foo)\n"
        found, outside, required, kept_off = self.read(text)
        self.assertEqual([p["name"] for p in found], ["Doxygen", "Foo"])
        self.assertEqual([p["name"] for p in outside], ["Doxygen", "Foo"])
        self.assertEqual((required, kept_off), (False, {}))
        files = {"CMakeLists.txt": text.encode()}
        self.assertNotIn("packages_kept_off", wire.dependency_metadata(files))

    def test_requests_made_by_earlier_helpers_are_still_read_their_way(self):
        _, outside, required, kept_off = self.read(HEAD + SWITCH + ASKS, earlier=True)
        self.assertEqual(([p["name"] for p in outside], required, kept_off), (["Doxygen"], True, {}))

    def test_a_hostile_build_file_cannot_make_this_slow(self):
        many = "".join('option(A%d "x" OFF)\nset(B${x}C%d ON)\n' % (n, n) for n in range(20000))
        deep = "if(KIT_DOCS)\n" * 30000
        # In our first version, each of these took about four times as long for twice the text. The first
        # was still going after four minutes.
        unfinished = "".join('option(A${x}B%d "x")\n' % n for n in range(40000))
        both = "".join('cmake_dependent_option(A${x}B%d "x" OFF "c" OFF)\n' % n for n in range(40000))
        inside = SWITCH + "if(OTHER)\n" * 120000 + "find_package(Doxygen REQUIRED)\n" * 120000
        for text in (many, deep, unfinished, both, inside):
            started = time.monotonic()
            self.assertNeeded(HEAD + text + "find_package(Doxygen REQUIRED)\n")
            self.assertLess(time.monotonic() - started, 30, "two readers, a build file of a few megabytes")


class ALibraryWithAPackageBehindASwitch(Planned):
    TESTS = "add_library(kit kit.c)\nenable_testing()\nadd_executable(kit_test test.c)\ntarget_link_libraries(kit_test kit)\nadd_test(NAME basics COMMAND kit_test)\n"

    def test_it_is_planned_and_the_build_stops_if_the_package_is_needed_after_all(self):
        plan, selected = self.plan(HEAD + SWITCH + ASKS + self.TESTS)
        self.assertEqual(plan["missing_configuration"], [])
        self.assertEqual(plan["packages_kept_off"], {"Doxygen": "KIT_DOCS"})
        said = "CMake package Doxygen is only needed with a switch that is off (KIT_DOCS)."
        self.assertEqual([note for note in plan["notes"] if note.startswith(said)], plan["notes"][-1:])
        # CMake itself stops at a required package it is told not to look for.
        self.assertIn("-DCMAKE_DISABLE_FIND_PACKAGE_Doxygen=TRUE", by_name(plan["commands"])["configure"])

        request = a_request(wire, selected, plan["configuration"], plan["checks"], wire.PLATFORMS["linux-x64"])
        archive, _ = github.produce(request, 46000000019, github.tests(["basics"]), {})
        returned = read_archive(archive)
        report = wire.decode(returned["comparison.json"])
        wire.verify_response(request, report, returned)
        self.assertIn("-DCMAKE_DISABLE_FIND_PACKAGE_Doxygen=TRUE", by_name(report["response"]["stages"])["configure"])

    def test_turning_the_switch_on_makes_both_sides_stop(self):
        build = HEAD + SWITCH + ASKS + self.TESTS
        plan, selected = self.plan(build)
        wanted = dict(plan["configuration"])
        wanted["build"] = dict(wanted["build"], options=["KIT_DOCS=ON"])
        with github._worker(github.REPOSITORY["full_name"]) as (runner, _):
            for side in (wire, runner.ci):
                side.configuration(selected, plan["configuration"])
                with self.subTest(side=side.__name__), self.assertRaisesRegex(ValueError, REFUSED):
                    side.configuration(selected, wanted)
        stopped, _ = self.plan(build, options={"build": {"options": ["KIT_DOCS=ON"]}})
        self.assertNotIn("packages_kept_off", stopped)
        self.assertTrue(any(REFUSED in reason for reason in stopped["missing_configuration"]))

    def test_a_plan_without_one_has_no_new_field(self):
        plan, _ = self.plan(HEAD + self.TESTS)
        self.assertNotIn("packages_kept_off", plan)
        self.assertNotIn("tests_elsewhere", plan)

    def test_a_test_behind_such_a_switch_is_named_and_the_switch_stays_off(self):
        """SPSCQueue has a second test that needs Python. Turning its switch on stopped the whole build."""
        extra = "if(KIT_DOCS)\n  find_package(Doxygen REQUIRED)\n  add_test(NAME documents COMMAND kit_test docs)\nendif()\n"
        plan, _ = self.plan(HEAD + SWITCH + self.TESTS + extra)
        self.assertEqual(plan["missing_configuration"], [])
        self.assertEqual(plan["tests_elsewhere"], ["documents"])
        self.assertNotIn("options", plan["configuration"]["build"])
        self.assertEqual(plan["packages_kept_off"], {"Doxygen": "KIT_DOCS"})
        said = [note for note in plan["notes"] if "documents" in note]
        self.assertEqual(len(said), 1)
        self.assertIn("switch KIT_DOCS (documents). That switch needs the package Doxygen", said[0])

    def test_when_every_test_needs_the_package_the_plan_still_says_the_package_is_missing(self):
        """A library whose tests all use GoogleTest, say. Dropping every test would hide the real reason."""
        guarded = "if(KIT_TESTS)\nfind_package(GTest REQUIRED)\n" + self.TESTS + "endif()\n"
        plan, _ = self.plan(HEAD + 'option(KIT_TESTS "Build the tests" OFF)\n' + guarded)
        self.assertEqual(plan["configuration"]["build"]["options"], ["KIT_TESTS=ON"])
        self.assertNotIn("tests_elsewhere", plan)
        self.assertTrue(any(REFUSED in reason for reason in plan["missing_configuration"]))

    def test_only_the_switch_nearest_the_package_is_left_off(self):
        inner = (
            "if(KIT_DOCS)\nfind_package(Doxygen REQUIRED)\nadd_test(NAME documents COMMAND kit_test docs)\nendif()\n"
        )
        build = (
            HEAD
            + SWITCH
            + 'option(KIT_TESTS "Build the tests" OFF)\nif(KIT_TESTS)\n'
            + self.TESTS
            + inner
            + "endif()\n"
        )
        plan, _ = self.plan(build)
        self.assertEqual(plan["missing_configuration"], [])
        self.assertEqual(plan["configuration"]["build"]["options"], ["KIT_TESTS=ON"])
        self.assertEqual(plan["tests_elsewhere"], ["documents"])


class TestsThatAreNotInThisBuild(Planned):
    """base64 keeps a small separate project that tries out the installed library. Its test is not in the build."""

    BUILD = HEAD + "add_library(kit kit.c)\nenable_testing()\nadd_subdirectory(test)\n"
    OURS = b"add_executable(kit_test ../test.c)\ntarget_link_libraries(kit_test kit)\nadd_test(NAME basics COMMAND kit_test)\n"
    THEIRS = (
        b"project(try_kit C)\nadd_executable(try_kit t.c)\nenable_testing()\nadd_test(NAME installed COMMAND try_kit)\n"
    )

    def names(self, build=BUILD, theirs=THEIRS, **files):
        files = {
            "test__CMakeLists.txt": self.OURS,
            "test__installed__CMakeLists.txt": theirs,
            "test__installed__t.c": b"int main(void) { return 0; }\n",
            **files,
        }
        plan, _ = self.plan(build, files=files)
        tests = plan["inspection"]["tests"]["declarations"]
        return [cmake_reading.test_name(test["arguments"]) for test in tests if test["system"] == "ctest"], plan

    def test_a_test_in_a_build_file_that_is_never_read_is_not_a_check(self):
        names, plan = self.names()
        self.assertEqual(names, ["basics"])
        said = [note for note in plan["notes"] if "never reads" in note]
        self.assertEqual(len(said), 1)
        self.assertIn("1 test is in a build file that the project's own build never reads", said[0])
        self.assertIn("test/installed/CMakeLists.txt", said[0])
        self.assertTrue(
            any(path.endswith("test/installed/CMakeLists.txt") for path in plan["source_mapping"]), "it still travels"
        )

    def test_it_stays_when_something_could_have_read_it(self):
        for name, line in {
            "a folder whose name is not known": "add_subdirectory(${WHERE})\n",
            "a folder that is not in the project": "add_subdirectory(made_by_the_build)\n",
            "a file whose name is not known": "include(${WHERE}/more.cmake)\n",
            "a file that is not in the project": "include(made/by/the/build.cmake)\n",
            "a download": "include(FetchContent)\nFetchContent_MakeAvailable(other)\n",
            "the older command": "subdirs(test/installed)\n",
            "a loop over numbers": "foreach(n RANGE 1 2)\nadd_subdirectory(test/installed)\nendforeach()\n",
            "a while loop": "while(MORE)\nendwhile()\n",
            "text run as code": 'cmake_language(EVAL CODE "add_subdirectory(test/installed)")\n',
        }.items():
            with self.subTest(name):
                self.assertIn("installed", self.names(self.BUILD + line)[0])

    def test_a_file_that_is_read_keeps_its_tests(self):
        for line in (
            "add_subdirectory(test/installed)\n",
            "if(KIT_EXTRA)\nadd_subdirectory(test/installed)\nendif()\n",
        ):
            self.assertEqual(self.names(self.BUILD + line)[0], ["basics", "installed"])
        modules = "include(CTest)\ninclude(GNUInstallDirs)\n"
        self.assertEqual(self.names(self.BUILD + modules)[0], ["basics"], "CMake's own modules bring in no tests")

    def test_a_test_that_is_also_in_the_build_is_left_as_it_was(self):
        """tinyxml2 lists its one test in two places. Its plan, which has been built for real, does not change."""
        names, plan = self.names(theirs=self.THEIRS.replace(b"NAME installed", b"NAME basics"))
        self.assertEqual(names, ["basics", "basics"])
        self.assertFalse(any("never reads" in note for note in plan["notes"]))


class ReadingLikeCMake(unittest.TestCase):
    def names(self, text):
        reading = cmake_reading.read({"CMakeLists.txt": text.encode()})
        return [test["arguments"][1] for test in reading.tests]

    def test_a_loop_over_a_variable_that_holds_nothing_runs_no_times(self):
        """utf8.h: Portsmith made up a test called `utf8__test`, which CMake never creates."""
        loop = "foreach(kind %s)\nadd_test(NAME kit_${kind}_test COMMAND kit)\nendforeach()\n"
        self.assertEqual(self.names("set(KINDS)\n" + loop % "${KINDS}"), [])
        self.assertEqual(self.names("set(KINDS)\n" + loop % "IN ITEMS ${KINDS}"), [])
        self.assertEqual(self.names("set(KINDS)\n" + loop % "IN LISTS KINDS"), [])
        self.assertEqual(self.names("set(KINDS)\n" + loop % "fast ${KINDS} slow"), ["kit_fast_test", "kit_slow_test"])
        self.assertEqual(self.names("set(KINDS a b)\n" + loop % "${KINDS}"), ["kit_a_test", "kit_b_test"])

    def test_an_empty_item_that_is_written_out_is_a_turn(self):
        loop = 'foreach(kind %s)\nadd_test(NAME "kit${kind}" COMMAND kit)\nendforeach()\n'
        self.assertEqual(self.names(loop % '"" _static'), ["kit", "kit_static"])
        self.assertEqual(self.names(loop % 'IN ITEMS "" _static'), ["kit", "kit_static"])

    def switches(self, text, *conditions, **more):
        files = {"CMakeLists.txt": text.encode(), **{k.replace("__", "/") + ".txt": v for k, v in more.items()}}
        return cmake_reading.switches(cmake_reading.read(files), list(conditions))

    def test_two_plain_conditions_joined_by_and_are_both_met(self):
        both = "PROJECT_IS_TOP_LEVEL AND BUILD_TESTING"
        self.assertEqual(self.switches("project(kit)\ninclude(CTest)\n", both), ([], []))
        self.assertEqual(self.switches("project(kit)\n", both), (["BUILD_TESTING=ON"], []))
        self.assertEqual(self.switches('project(kit)\noption(A "a" OFF)\n', "A AND B"), (["A=ON", "B=ON"], []))
        self.assertEqual(self.switches("project(kit)\n", "A AND WIN32"), (["A=ON"], ["WIN32"]))

    def test_any_other_condition_is_still_not_read(self):
        for text in (
            "A OR B",
            "NOT A AND B",
            "A AND NOT B",
            "(A AND B)",
            "A AND",
            "A AND B STREQUAL c",
            "not (A AND B)",
        ):
            with self.subTest(text):
                self.assertEqual(self.switches("project(kit)\n", text), ([], [text]))

    def test_the_top_project_is_only_known_when_there_is_one(self):
        top = "PROJECT_IS_TOP_LEVEL"
        self.assertEqual(self.switches("project(kit)\n", top), ([], []))
        self.assertEqual(self.switches("add_library(kit kit.c)\n", top), ([], [top]), "CMake has not set it yet")
        below = {"extra__CMakeLists": b"project(extra)\n"}
        self.assertEqual(self.switches("project(kit)\nadd_subdirectory(extra)\n", top, **below), ([], [top]))


class SavedCMakeSettings(Planned):
    """SPSCQueue has a CMakePresets.json. It only counts when a build picks one of its presets by name."""

    BUILD = HEAD + ALibraryWithAPackageBehindASwitch.TESTS

    def test_a_preset_file_stays_behind_and_the_plan_says_so(self):
        for name in real_projects.PRESETS:
            plan, selected = self.plan(self.BUILD, files={name: b'{"version": 3}'})
            self.assertEqual(plan["missing_configuration"], [])
            self.assertEqual(plan["left_out"], [{"path": name, "reason": "saved CMake settings (presets)"}])
            self.assertNotIn(name, selected)
            self.assertNotIn(name, plan["source_mapping"])
            self.assertIn("1 file of saved CMake settings (presets) (%s)" % name, plan["notes"][0])
            self.assertIn("If the build does need one of them it will fail and say so.", plan["notes"][0])
            self.assertFalse(any("preset" in word for step in plan["commands"] for word in step["argv"]))

    def test_one_below_the_top_folder_travels_as_it_always_did(self):
        plan, selected = self.plan(self.BUILD, files={"extra__CMakePresets.json": b'{"version": 3}'})
        self.assertIn("extra/CMakePresets.json", selected)
        self.assertNotIn("left_out", plan)

    def test_the_helper_still_refuses_one_that_reaches_it(self):
        plan, selected = self.plan(self.BUILD)
        with github._worker(github.REPOSITORY["full_name"]) as (runner, _):
            for side in (wire, runner.ci):
                with self.subTest(side=side.__name__), self.assertRaisesRegex(ValueError, "preset"):
                    side.configuration(dict(selected, **{"CMakePresets.json": b"{}"}), plan["configuration"])


if __name__ == "__main__":
    unittest.main()

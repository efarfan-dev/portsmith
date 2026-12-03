"""A package asked for only in a folder that a switch that is off brings in.

frozen asks for Google's benchmark library in benchmarks/CMakeLists.txt, and adds that folder only
inside if(frozen.benchmark), a switch that is off. CMake never reads that file, so nothing it asks for
is needed. These tests mostly try to fool the rule: anything that could read the file after all must
keep the package needed, and the app and the helper must always give the same answer.
"""

import tempfile
import time
import unittest
from pathlib import Path

import standin_github as github
from test_remote_build import a_request, by_name
from test_switches_and_packages import REFUSED, packed

from mission_control_next import application as app
from mission_control_next.baseline_creation import planner
from mission_control_next.github import wire
from mission_control_next.github.artifacts import read_archive

HEAD = "cmake_minimum_required(VERSION 3.20)\nproject(kit C)\nadd_library(kit kit.c)\n"
SWITCH = 'option(KIT_BENCH "Build the benchmarks" OFF)\n'
ADDS = "if(KIT_BENCH)\n  add_subdirectory(bench)\nendif()\n"
ASKS = "find_package(benchmark REQUIRED)\nadd_executable(kit-bench bench.c)\n"
TESTS = "enable_testing()\nadd_executable(kit-test test.c)\ntarget_link_libraries(kit-test kit)\nadd_test(NAME basics COMMAND kit-test)\n"


class EachSide(unittest.TestCase):
    def read(self, files, options=()):
        raw = {name: text.encode() for name, text in files.items()}
        with github._worker(github.REPOSITORY["full_name"]) as (runner, _):
            answers = [side._cmake_packages(raw, options=options) for side in (wire, runner.ci)]
        self.assertEqual(answers[0], answers[1], "the app and the helper disagree")
        return answers[0]

    def assertKeptOff(self, files, switch="KIT_BENCH", **more):
        _, outside, required, kept_off = self.read(files, **more)
        self.assertEqual([package["name"] for package in outside], ["benchmark"], "it is still named")
        self.assertFalse(required)
        self.assertEqual(kept_off, {"benchmark": switch})

    def assertNeeded(self, files, **more):
        self.assertTrue(self.read(files, **more)[2])


class AFolderBehindASwitch(EachSide):
    def test_a_folder_added_only_behind_a_switch_that_is_off_keeps_its_package_off(self):
        self.assertKeptOff({"CMakeLists.txt": HEAD + SWITCH + ADDS, "bench/CMakeLists.txt": ASKS})
        # Inside a condition that is not a switch, as long as the switch is around it.
        self.assertKeptOff(
            {
                "CMakeLists.txt": HEAD
                + SWITCH
                + "if(KIT_BENCH)\nif(UNIX)\nadd_subdirectory(bench)\nendif()\nendif()\n",
                "bench/CMakeLists.txt": ASKS,
            }
        )
        # Written the long way round, and with a folder name for its build output.
        self.assertKeptOff(
            {
                "CMakeLists.txt": HEAD
                + SWITCH
                + "if(KIT_BENCH)\n  add_subdirectory(./tools/../bench bench-out)\nendif()\n",
                "bench/CMakeLists.txt": ASKS,
            }
        )

    def test_a_folder_that_only_such_a_folder_adds_is_kept_off_with_it(self):
        self.assertKeptOff(
            {
                "CMakeLists.txt": HEAD + SWITCH + ADDS,
                "bench/CMakeLists.txt": "add_subdirectory(more)\n",
                "bench/more/CMakeLists.txt": ASKS,
            }
        )

    def test_the_switch_of_the_folder_is_the_one_named(self):
        both = 'option(KIT_EXTRA "More" OFF)\n'
        _, _, required, kept_off = self.read(
            {
                "CMakeLists.txt": HEAD + SWITCH + both + "if(KIT_EXTRA)\n" + ADDS + "endif()\n",
                "bench/CMakeLists.txt": ASKS,
            }
        )
        self.assertFalse(required)
        self.assertEqual(kept_off, {"benchmark": "KIT_EXTRA"}, "the outermost switch, as for packages")

    def test_anything_that_could_read_the_folder_keeps_the_package_needed(self):
        cases = {
            "also added outside the switch": {"CMakeLists.txt": HEAD + SWITCH + ADDS + "add_subdirectory(bench)\n"},
            "added in the else of the switch": {
                "CMakeLists.txt": HEAD + SWITCH + "if(KIT_BENCH)\nelse()\nadd_subdirectory(bench)\nendif()\n"
            },
            "the switch is on by default": {"CMakeLists.txt": HEAD + SWITCH.replace("OFF", "ON") + ADDS},
            "the switch is set": {"CMakeLists.txt": HEAD + SWITCH + "set(KIT_BENCH ON)\n" + ADDS},
            "a folder whose name is worked out": {
                "CMakeLists.txt": HEAD + SWITCH + ADDS + 'set(WHERE "bench")\nadd_subdirectory(${WHERE})\n'
            },
            "added in a function": {
                "CMakeLists.txt": HEAD
                + SWITCH
                + ADDS
                + "function(kit_add)\n  add_subdirectory(bench)\nendfunction()\nkit_add()\n"
            },
            "added in a macro": {
                "CMakeLists.txt": HEAD + SWITCH + ADDS + "macro(kit_add)\n  add_subdirectory(bench)\nendmacro()\n"
            },
            # What a function does depends on where it is called, not where it is written: not read here.
            "added in a function written behind the switch": {
                "CMakeLists.txt": HEAD
                + SWITCH
                + "if(KIT_BENCH)\n  function(kit_add)\n    add_subdirectory(bench)\n  endfunction()\nendif()\n"
            },
            "added in a .cmake file": {
                "CMakeLists.txt": HEAD + SWITCH + ADDS + "include(cmake/more.cmake)\n",
                "cmake/more.cmake": "add_subdirectory(bench)\n",
            },
            "build files fetched from elsewhere": {
                "CMakeLists.txt": HEAD + SWITCH + ADDS + "FetchContent_MakeAvailable(other)\n"
            },
            "an older way of adding folders": {"CMakeLists.txt": HEAD + SWITCH + ADDS + "subdirs(bench)\n"},
            "a command that runs any other": {
                "CMakeLists.txt": HEAD + SWITCH + ADDS + "cmake_language(CALL add_subdirectory bench)\n"
            },
            "another project added beside it": {
                "CMakeLists.txt": HEAD + SWITCH + ADDS + "ExternalProject_Add(other SOURCE_DIR bench)\n"
            },
            "a folder above the project": {"CMakeLists.txt": HEAD + SWITCH + ADDS + "add_subdirectory(../bench)\n"},
            "a folder from the root of the disk": {
                "CMakeLists.txt": HEAD + SWITCH + ADDS + "add_subdirectory(/bench)\n"
            },
            "a Windows path": {"CMakeLists.txt": HEAD + SWITCH + ADDS + "add_subdirectory(C:/bench)\n"},
            "a folder no build file adds": {"CMakeLists.txt": HEAD + SWITCH},
            "added only by a folder that is never added": {
                "CMakeLists.txt": HEAD + SWITCH,
                "tools/CMakeLists.txt": "add_subdirectory(../bench)\n",
            },
        }
        for name, files in cases.items():
            with self.subTest(name):
                self.assertNeeded({**files, "bench/CMakeLists.txt": ASKS})
        self.assertNeeded(
            {"CMakeLists.txt": HEAD + SWITCH + ADDS, "bench/CMakeLists.txt": ASKS}, options=["KIT_BENCH=ON"]
        )

    def test_a_package_asked_for_where_it_is_read_is_still_needed(self):
        self.assertNeeded(
            {
                "CMakeLists.txt": HEAD + SWITCH + ADDS + "find_package(benchmark REQUIRED)\n",
                "bench/CMakeLists.txt": ASKS,
            }
        )

    def test_many_folders_are_read_quickly(self):
        files = {"CMakeLists.txt": HEAD + SWITCH + "if(KIT_BENCH)\n  add_subdirectory(d0)\nendif()\n"}
        for number in range(3000):
            files[
                (
                    f"{'/'.join('d' + str(n) for n in range(number + 1))}/CMakeLists.txt"
                    if number < 40
                    else f"x{number}/CMakeLists.txt"
                )
            ] = (
                f"add_subdirectory(d{number + 1})\n"
                if number < 39
                else ASKS if number == 39 else "add_executable(x x.c)\n"
            )
        started = time.monotonic()
        self.assertKeptOff(files)
        self.assertLess(time.monotonic() - started, 5)


class ASwitchThatIsOnlyRead(EachSide):
    """magic_enum passes its switch on as -DMAGIC_ENUM_EXPECT_FMT=${MAGIC_ENUM_MODULE_WITH_FMT}: a read, never a set."""

    BEHIND = "if(KIT_BENCH)\n  find_package(benchmark REQUIRED)\nendif()\n"

    def test_a_switch_whose_value_is_only_read_stays_off(self):
        for reads in (
            'kit_check(FLAGS "-DKIT_EXPECT_BENCH=${KIT_BENCH}")\n',
            "set(KIT_SUMMARY ${KIT_BENCH})\n",
            "list(APPEND KIT_FLAGS ${KIT_BENCH} ${OTHER})\n",
        ):
            with self.subTest(reads):
                self.assertKeptOff({"CMakeLists.txt": HEAD + SWITCH + self.BEHIND + reads})

    def test_anything_that_could_set_it_still_keeps_the_package_needed(self):
        for sets in (
            "kit_check(FLAGS -DKIT_BENCH=ON)\n",
            "set(KIT_BENCH ON)\n",
            "kit_check(FLAGS -DKIT_${part}=ON)\n",  # a name made with ${...}, which could be this one
            "set(${prefix}_BENCH ON)\n",
            'kit_check("-DKIT_BENCH=${ON_OR_OFF}")\n',
        ):
            with self.subTest(sets):
                self.assertNeeded({"CMakeLists.txt": HEAD + SWITCH + self.BEHIND + sets})


class Planned(unittest.TestCase):
    def plan(self, files, **more):
        files = {
            "kit.c": b"int kit(int n) { return n + 1; }\n",
            "test.c": b"int kit(int);\nint main(void) { return kit(0) == 1 ? 0 : 1; }\n",
            "bench/bench.c": b"int main(void) { return 0; }\n",
            **{name: text.encode() for name, text in files.items()},
        }
        with tempfile.TemporaryDirectory() as folder:
            workspace = Path(folder)
            view = app.import_submission("kit.zip", packed(files), workspace=workspace)
            return planner.proposal(
                workspace, view["project"]["id"], platform="linux-x64", target="windows-x64", **more
            )

    def test_it_is_planned_and_cmake_is_told_not_to_look_for_the_package(self):
        files = {"CMakeLists.txt": HEAD + SWITCH + ADDS + TESTS, "bench/CMakeLists.txt": ASKS}
        plan, selected = self.plan(files)
        self.assertEqual(plan["missing_configuration"], [])
        self.assertEqual(plan["packages_kept_off"], {"benchmark": "KIT_BENCH"})
        self.assertIn("-DCMAKE_DISABLE_FIND_PACKAGE_benchmark=TRUE", by_name(plan["commands"])["configure"])
        request = a_request(wire, selected, plan["configuration"], plan["checks"], wire.PLATFORMS["linux-x64"])
        archive, _ = github.produce(request, 46000000021, github.tests(["basics"]), {})
        returned = read_archive(archive)
        report = wire.decode(returned["comparison.json"])
        wire.verify_response(request, report, returned)

    def test_turning_the_switch_on_makes_both_sides_stop(self):
        files = {"CMakeLists.txt": HEAD + SWITCH + ADDS + TESTS, "bench/CMakeLists.txt": ASKS}
        plan, selected = self.plan(files)
        wanted = dict(plan["configuration"])
        wanted["build"] = dict(wanted["build"], options=["KIT_BENCH=ON"])
        with github._worker(github.REPOSITORY["full_name"]) as (runner, _):
            for side in (wire, runner.ci):
                side.configuration(selected, plan["configuration"])
                with self.subTest(side=side.__name__), self.assertRaisesRegex(ValueError, REFUSED):
                    side.configuration(selected, wanted)


if __name__ == "__main__":
    unittest.main()

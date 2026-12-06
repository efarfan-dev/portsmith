"""jsoncpp's three tests: one program, and two that a Python script runs.

On 6 December 2026 jsoncpp was one of ten libraries Portsmith had never seen, and its plan stopped at
"multiple or no literal targets". Two things in its build files were read wrongly:

* `add_test(NAME jsoncpp_test COMMAND ${CMAKE_CROSSCOMPILING_EMULATOR} $<TARGET_FILE:jsoncpp_test>)`.
  The first word is CMake's own name for an emulator. Our builds set none, so CMake drops it and the test
  runs jsoncpp_test. We read the word as the program.
* `set(PYTHONINTERP_FOUND ${Python3_Interpreter_FOUND})`, then `if(PYTHONINTERP_FOUND)` around the other
  two tests. Python3 is a package Portsmith does not fetch, so those two are never built. We read them
  as tests that are.

Everything here is read as text only. Nothing is built.
"""

import unittest

from test_make_and_packaging import KIT
from test_quoted_and_probed import plan, read

from mission_control_next.baseline_creation import cmake_reading, real_projects

EMULATOR = "${CMAKE_CROSSCOMPILING_EMULATOR}"

TOP = """cmake_minimum_required(VERSION 3.20)
project(kit C)
option(KIT_WITH_TESTS "Compile and run the tests" ON)
add_library(kit kit.c)
if(KIT_WITH_TESTS)
  enable_testing()
  add_subdirectory(runner)
  add_subdirectory(unit)
endif()
"""
RUNNER = """if(CMAKE_VERSION VERSION_GREATER_EQUAL 3.12.0)
  find_package(Python3 COMPONENTS Interpreter)
  set(PYTHONINTERP_FOUND ${Python3_Interpreter_FOUND})
  set(PYTHON_EXECUTABLE ${Python3_EXECUTABLE})
else()
  set(Python_ADDITIONAL_VERSIONS 3.8)
  find_package(PythonInterp 3)
endif()
add_executable(kit-runner main.c)
target_link_libraries(kit-runner kit)
if(PYTHONINTERP_FOUND)
  add_test(NAME readerwriter COMMAND "${PYTHON_EXECUTABLE}" -B run.py $<TARGET_FILE:kit-runner>)
endif()
"""
UNIT = """add_executable(kit-test ../test.c)
target_link_libraries(kit-test kit)
add_test(NAME unit COMMAND ${CMAKE_CROSSCOMPILING_EMULATOR} $<TARGET_FILE:kit-test>)
"""
MAIN = b"int kit(int);\nint main(void) { return kit(0) == 1 ? 0 : 1; }\n"


def like_jsoncpp(top=TOP, runner=RUNNER, unit=UNIT, **more):
    files = {"CMakeLists.txt": top.encode(), "runner/CMakeLists.txt": runner.encode(), "runner/main.c": MAIN}
    return {**files, "runner/run.py": b"print('ok')\n", "unit/CMakeLists.txt": unit.encode(), **KIT, **more}


class TheWholePlan(unittest.TestCase):
    def test_the_one_program_is_planned_and_the_two_script_tests_are_set_aside(self):
        proposal, _ = plan(like_jsoncpp())
        self.assertEqual(proposal["missing_configuration"], [])
        self.assertEqual(proposal["state"], "Ready for exact review")
        self.assertEqual(proposal["configuration"]["build"]["target"], "kit-test")
        self.assertEqual(proposal["test_program"], "kit-test")
        self.assertEqual(proposal["tests_elsewhere"], ["readerwriter"])
        notes = "\n".join(proposal["notes"])
        self.assertIn("a package Portsmith does not fetch is found (readerwriter)", notes)
        self.assertIn("run through its test program, kit-test", notes)

    def test_for_windows_too(self):
        proposal, _ = plan(like_jsoncpp(), target="windows-x64")
        self.assertEqual(proposal["missing_configuration"], [])
        self.assertEqual(proposal["tests_elsewhere"], ["readerwriter"])

    def test_script_tests_that_are_built_still_stop_the_plan(self):
        # Not behind anything: the build makes them, and one program does not run them all. We do not
        # plan that yet, and a plan that pretended to would be wrong.
        always = RUNNER.replace("if(PYTHONINTERP_FOUND)\n", "").replace("endif()\n", "")
        proposal, _ = plan(like_jsoncpp(runner=always))
        self.assertTrue(any("multiple or no literal targets" in m for m in proposal["missing_configuration"]))
        self.assertFalse(proposal.get("tests_elsewhere"))

    def test_a_name_the_project_gives_another_value_keeps_its_tests(self):
        # The same name set to ON in a file the build never reads: we cannot say the tests are never built.
        proposal, _ = plan(like_jsoncpp(**{"cmake/extra.cmake": b"set(PYTHONINTERP_FOUND ON)\n"}))
        self.assertFalse(proposal.get("tests_elsewhere"))
        self.assertTrue(any("multiple or no literal targets" in m for m in proposal["missing_configuration"]))


class TheEmulatorWord(unittest.TestCase):
    def program(self, *command):
        return cmake_reading.test_program(["NAME", "unit", "COMMAND", *command])

    def test_it_is_dropped_and_the_next_word_is_the_program(self):
        self.assertEqual(self.program(EMULATOR, "$<TARGET_FILE:kit-test>"), "kit-test")
        self.assertEqual(self.program(EMULATOR, "kit-test", "--all"), "kit-test")
        self.assertEqual(self.program(EMULATOR, EMULATOR, "kit-test"), "kit-test")
        self.assertEqual(cmake_reading.test_program(["unit", EMULATOR, "kit-test"]), "kit-test", "the short form")

    def test_alone_it_runs_nothing(self):
        self.assertIsNone(self.program(EMULATOR))

    def test_only_that_word_and_only_in_front(self):
        self.assertEqual(self.program("${SOME_WRAPPER}", "kit-test"), "${SOME_WRAPPER}")
        self.assertEqual(self.program("${CMAKE_CROSSCOMPILING}", "kit-test"), "${CMAKE_CROSSCOMPILING}")
        self.assertEqual(self.program("sh", EMULATOR, "kit-test"), "sh")
        self.assertEqual(self.program(EMULATOR + "/qemu", "kit-test"), EMULATOR + "/qemu")

    def test_a_project_that_sets_an_emulator_keeps_it(self):
        # Then the word is not empty: the test runs the emulator, and the emulator is not the project's.
        text = "project(kit C)\nset(CMAKE_CROSSCOMPILING_EMULATOR qemu-arm)\nadd_executable(kit-test test.c)\n"
        text += "add_test(NAME unit COMMAND ${CMAKE_CROSSCOMPILING_EMULATOR} $<TARGET_FILE:kit-test>)\n"
        reading = read(text)
        self.assertEqual(cmake_reading.test_program(reading.tests[0]["arguments"], reading.executables), "qemu-arm")

    def test_read_from_a_build_file(self):
        reading = read("project(kit C)\nadd_executable(kit-test test.c)\n" + UNIT.splitlines()[2] + "\n")
        self.assertEqual(cmake_reading.test_program(reading.tests[0]["arguments"], reading.executables), "kit-test")


BEHIND = "project(kit C)\nfind_package(Foo)\n%s\nif (HAVE_FOO)\n  add_test(NAME a COMMAND x)\nendif ()\n"


class ACopiedFoundName(unittest.TestCase):
    def never(self, text, outside=("Foo",), **more):
        reading = read(text, **more)
        named = [t for t in reading.tests if cmake_reading.test_name(t["arguments"])]
        return real_projects._never_or_maybe(reading, named, set(outside))[0]

    def test_a_copy_of_the_found_name_of_a_package_not_fetched(self):
        for found in ("Foo_FOUND", "FOO_FOUND", "Foo_Interpreter_FOUND", "Foo_Development_FOUND"):
            with self.subTest(found=found):
                self.assertEqual(self.never(BEHIND % ("set(HAVE_FOO ${%s})" % found)), ["a"])
        quoted = BEHIND % 'set(HAVE_FOO "${Foo_FOUND}")'
        self.assertEqual(self.never(quoted), ["a"])
        handed_up = BEHIND % "set(HAVE_FOO ${Foo_FOUND} PARENT_SCOPE)\nset(HAVE_FOO ${Foo_FOUND})"
        self.assertEqual(self.never(handed_up), ["a"])

    def test_as_jsoncpp_writes_it(self):
        reading = cmake_reading.read(like_jsoncpp(), {"linux"})
        named = [t for t in reading.tests if cmake_reading.test_name(t["arguments"])]
        both = {"Python3", "PythonInterp"}
        self.assertEqual(real_projects._never_or_maybe(reading, named, both), (["readerwriter"], []))
        # With the older package found some other way, its own found-name may be true: the tests stay.
        self.assertEqual(real_projects._never_or_maybe(reading, named, {"Python3"}), ([], []))

    def test_not_when_the_package_is_fetched(self):
        self.assertEqual(self.never(BEHIND % "set(HAVE_FOO ${Foo_FOUND})", outside=()), [])
        self.assertEqual(self.never(BEHIND % "set(HAVE_FOO ${Foo_FOUND})", outside=("Bar",)), [])

    def test_not_a_copy_of_anything_else(self):
        for value in (
            "ON",
            "${Foo_VERSION}",
            "${Foo_FOUND_TOO}",
            "${FooBar_FOUND}",
            "${Bar_FOUND}",
            "${Bar_Interpreter_FOUND}",
            "${Foo_FOUND} ${OTHER}",
            '"${Foo_FOUND};ON"',
            "x${Foo_FOUND}",
            "${Foo__FOUND}",
            "${Foo_A_B_FOUND}",
            "",
        ):
            with self.subTest(value=value):
                self.assertEqual(self.never(BEHIND % ("set(HAVE_FOO %s)" % value)), [])

    def test_not_when_the_name_gets_another_value_anywhere(self):
        copy = "set(HAVE_FOO ${Foo_FOUND})"
        for other in (
            "set(HAVE_FOO ON)",
            "if (X)\n  set(HAVE_FOO ON)\nendif ()",
            'option(HAVE_FOO "use foo" ON)',
            "list(APPEND HAVE_FOO yes)",
            "unset(HAVE_FOO)",
            "kit_decide(HAVE_FOO)",
            "set(NAME HAVE_FOO)",
            "set(${PRE}_FOO ON)",
            "set(HAVE_${POST} ON)",
            "foreach(HAVE_FOO a b)\nendforeach()",
        ):
            with self.subTest(other=other):
                self.assertEqual(self.never(BEHIND % (copy + "\n" + other)), [])
                self.assertEqual(self.never(BEHIND % (other + "\n" + copy)), [])
        # In a build file the build never reaches, too: we read them all.
        self.assertEqual(self.never(BEHIND % copy, **{"cmake/other.cmake": b"set(HAVE_FOO ON)\n"}), [])
        self.assertEqual(self.never(BEHIND % copy, **{"old/CMakeLists.txt": b"set(HAVE_FOO ON)\n"}), [])
        # A file that is no build file is not read for this.
        self.assertEqual(self.never(BEHIND % copy, **{"notes.txt": b"set(HAVE_FOO ON)\n"}), ["a"])

    def test_a_function_that_hands_back_a_result_is_let_through(self):
        # jsoncpp's cmake/JoinPaths.cmake ends with set(${joined_path} "${temp_path}" PARENT_SCOPE).
        helper = b'function(join out first)\n  set(${out} "${first}" PARENT_SCOPE)\nendfunction()\n'
        copy = "set(HAVE_FOO ${Foo_FOUND})"
        self.assertEqual(self.never(BEHIND % copy, **{"cmake/join.cmake": helper}), ["a"])
        # Handed our name, it could set it.
        self.assertEqual(self.never(BEHIND % (copy + "\njoin(HAVE_FOO yes)"), **{"cmake/join.cmake": helper}), [])

    def test_not_when_the_found_name_itself_is_the_projects(self):
        text = BEHIND % "set(Foo_FOUND TRUE)\nset(HAVE_FOO ${Foo_FOUND})"
        self.assertEqual(self.never(text), [])
        # Set by the project where planning cannot tell whether that runs: it may be found.
        maybe = BEHIND % "if (X)\n  set(Foo_FOUND TRUE)\nendif ()\nset(HAVE_FOO ${Foo_FOUND})"
        self.assertEqual(self.never(maybe), [])
        part = BEHIND % "if (X)\n  set(Foo_Lib_FOUND TRUE)\nendif ()\nset(HAVE_FOO ${Foo_Lib_FOUND})"
        self.assertEqual(self.never(part), [])

    def test_not_a_name_the_project_never_sets(self):
        # It may be given when the build is asked for. That is the older rule's to say, not this one's.
        self.assertEqual(self.never(BEHIND % ""), [])
        self.assertEqual(self.never(BEHIND % "set(OTHER ${Foo_FOUND})"), [])

    def test_not_the_found_name_of_a_package_found_another_way(self):
        text = "project(kit C)\nfind_package(Foo)\nfind_package(Bar)\nset(Bar_FOUND ${Foo_FOUND})\n"
        text += "if (Bar_FOUND)\n  add_test(NAME a COMMAND x)\nendif ()\n"
        self.assertEqual(self.never(text, outside=("Foo",)), [])
        self.assertEqual(self.never(text.replace("Bar_FOUND", "BAR_FOUND"), outside=("Foo",)), [])

    def test_not_when_a_build_file_cannot_be_read(self):
        copy = BEHIND % "set(HAVE_FOO ${Foo_FOUND})"
        self.assertEqual(self.never(copy, **{"cmake/latin.cmake": b"# caf\xe9\nset(HAVE_FOO ON)\n"}), [])

    def test_the_rule_for_a_plain_found_name_is_as_it_was(self):
        text = "project(kit C)\nfind_package(Foo)\nif (Foo_FOUND)\n  add_test(NAME a COMMAND x)\nendif ()\n"
        self.assertEqual(self.never(text), ["a"])
        self.assertEqual(self.never(text.replace("find_package(Foo)\n", "set(Foo_FOUND TRUE)\n")), [])


if __name__ == "__main__":
    unittest.main()

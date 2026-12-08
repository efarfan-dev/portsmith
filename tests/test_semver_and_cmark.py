"""semver's and cmark's plans: two of the ten libraries picked blind on 7 Dec 2026, both stopped at
"multiple or no literal targets".

* semver: `SEMVER_CONFIG_FILE=\\"semver_test_config.hpp\\"` in its test folder. a `\\"` outside quotes is
  cmake's escape, not a string; we read it as one, and the rest of the file, every test with it, was
  hidden. its first command was lost to a BOM too. and four of its tests are only built when the
  compiler knows C++20, 23 or 26: no one can say before the build.
* cmark: one test program, api_test, beside nine tests run by Python, behind
  `if(Python3_Interpreter_FOUND)`. Python3 isn't fetched (the build is told not to find it), so they're
  never built. we only knew `Python3_FOUND`.

these self-tests plan small copies of both, then try the same reading where it doesn't belong: a C
string, a name the project sets itself, a package that is fetched. all read as text; nothing's built.
"""

import unittest

from test_jsoncpps_tests import started
from test_quoted_and_probed import plan, read

from mission_control_next.baseline_creation import cmake_reading, real_projects
from mission_control_next.project_analysis.inspection import mask_non_code

SEMVER_TOP = """cmake_minimum_required(VERSION 3.15)
project(kit VERSION 1.0 LANGUAGES CXX)
option(KIT_TESTS "Build the tests" ON)
add_library(kit INTERFACE)
target_include_directories(kit INTERFACE include)
if(KIT_TESTS)
  enable_testing()
  add_subdirectory(test)
endif()
"""
SEMVER_TESTS = """﻿include(CheckCXXCompilerFlag)
set(SOURCES test.cpp)
function(make_test target std)
  add_executable(${target} ${SOURCES})
  target_link_libraries(${target} PRIVATE kit)
  target_compile_features(${target} PRIVATE cxx_std_${std})
  add_test(NAME ${target} COMMAND ${target})
endfunction()
function(make_config_test target std)
  add_executable(${target} test_config.cpp)
  target_compile_definitions(${target} PRIVATE KIT_CONFIG_FILE=\\"kit_test_config.hpp\\" ${ARGN})
  target_link_libraries(${target} PRIVATE kit)
  add_test(NAME ${target} COMMAND ${target})
endfunction()
make_test(${PROJECT_NAME}-cpp17.t 17)
make_config_test(${PROJECT_NAME}-config-cpp17.t 17)
if("cxx_std_20" IN_LIST CMAKE_CXX_COMPILE_FEATURES)
  make_test(${PROJECT_NAME}-cpp20.t 20)
endif()
"""
PROGRAM = b"int main() { return 0; }\n"


def like_semver(tests=SEMVER_TESTS, **more):
    return {
        "CMakeLists.txt": SEMVER_TOP.encode(),
        "include/kit.hpp": b"#pragma once\ninline int kit() { return 1; }\n",
        "test/CMakeLists.txt": tests.encode(),
        "test/test.cpp": b'#include "kit.hpp"\nint main() { return kit() == 1 ? 0 : 1; }\n',
        "test/test_config.cpp": PROGRAM,
        **more,
    }


CMARK_TOP = """cmake_minimum_required(VERSION 3.15)
project(kit C)
include(CTest)
add_subdirectory(src)
if(BUILD_TESTING)
  add_subdirectory(api_test)
  add_subdirectory(test testdir)
endif()
"""
CMARK_SRC = "add_library(kit kit.c)\nadd_executable(kit_exe main.c)\ntarget_link_libraries(kit_exe kit)\n"
CMARK_API = (
    "add_executable(api_test main.c)\ntarget_link_libraries(api_test kit)\nadd_test(NAME api_test COMMAND api_test)\n"
)
CMARK_SPEC = """find_package(Python3 COMPONENTS Interpreter)
if(Python3_Interpreter_FOUND)
  add_test(NAME spectest COMMAND "$<TARGET_FILE:Python3::Interpreter>" spec.py --program "$<TARGET_FILE:kit_exe>")
  add_test(NAME roundtrip COMMAND "$<TARGET_FILE:Python3::Interpreter>" roundtrip.py)
endif()
"""


def like_cmark(spec=CMARK_SPEC, **more):
    return {
        "CMakeLists.txt": CMARK_TOP.encode(),
        "src/CMakeLists.txt": CMARK_SRC.encode(),
        "src/kit.c": b"int kit(int x) { return x + 1; }\n",
        "src/main.c": b"int kit(int);\nint main(void) { return kit(0) == 1 ? 0 : 1; }\n",
        "api_test/CMakeLists.txt": CMARK_API.encode(),
        "api_test/main.c": b"int kit(int);\nint main(void) { return kit(1) == 2 ? 0 : 1; }\n",
        "test/CMakeLists.txt": spec.encode(),
        "test/spec.py": b"print('ok')\n",
        "test/roundtrip.py": b"print('ok')\n",
        **more,
    }


def names(text, cmake=True):
    masked = mask_non_code(text, cmake=cmake)
    return [name for name, _, _ in cmake_reading.commands(text)] if cmake else masked


class AnEscapeOutsideQuotes(unittest.TestCase):
    def test_does_not_hide_the_rest_of_the_file(self):
        text = 'target_compile_definitions(t PRIVATE A=\\"b.hpp\\")\nadd_test(NAME x COMMAND x)\n'
        self.assertEqual(names(text), ["target_compile_definitions", "add_test"])

    def test_an_escaped_parenthesis_is_not_one(self):
        self.assertEqual(names("message(STATUS a\\)b)\nadd_test(NAME x COMMAND x)\n"), ["message", "add_test"])

    def test_inside_quotes_it_is_still_part_of_the_string(self):
        text = 'set(A "x\\"(y")\nadd_test(NAME x COMMAND x)\n'
        self.assertEqual(names(text), ["set", "add_test"])

    def test_a_single_quote_is_only_text_in_cmake(self):
        self.assertEqual(names("message(STATUS 'a)\nadd_test(NAME x COMMAND x)\n"), ["message", "add_test"])

    def test_c_and_cpp_are_read_as_before(self):
        # a char literal still hides what's in it; a backslash outside quotes means nothing there.
        self.assertEqual(names("f('(');\ng(\\\n);", cmake=False), "f(   );\ng(\\\n);")

    def test_a_bom_up_front_hides_no_command(self):
        self.assertEqual(names("﻿include(X)\nset(A b)\n"), ["include", "set"])
        self.assertEqual(len(mask_non_code("﻿include(X)", cmake=True)), len("﻿include(X)"), "same offsets")


class SemversPlan(unittest.TestCase):
    def test_the_two_tests_every_compiler_builds_are_the_checks(self):
        for target in ("linux-arm64", "windows-x64"):
            with self.subTest(target=target):
                value = started(like_semver(), target)
                self.assertEqual(value["state"], "Ready for exact review")
                self.assertEqual([c["name"] for c in value["baseline_cases"]], ["kit-cpp17.t", "kit-config-cpp17.t"])
                self.assertTrue(value["own_tests_only"])

    def test_the_test_only_some_compilers_build_is_named_and_left_out(self):
        proposal, _ = plan(like_semver())
        self.assertEqual(proposal["tests_elsewhere"], ["kit-cpp20.t"])
        self.assertIn(
            "1 test is only built when the compiler knows a given C or C++ standard (kit-cpp20.t)",
            "\n".join(proposal["notes"]),
        )

    def test_without_that_condition_it_is_a_check(self):
        always = SEMVER_TESTS.replace('if("cxx_std_20" IN_LIST CMAKE_CXX_COMPILE_FEATURES)\n', "").replace(
            "endif()\n", ""
        )
        value = started(like_semver(always))
        self.assertEqual(
            [c["name"] for c in value["baseline_cases"]], ["kit-cpp17.t", "kit-config-cpp17.t", "kit-cpp20.t"]
        )

    def test_any_other_condition_on_a_list_is_not_taken_for_it(self):
        other = SEMVER_TESTS.replace("CMAKE_CXX_COMPILE_FEATURES", "KIT_FEATURES")
        self.assertEqual(real_projects.by_compiler_features(read_tests(other)), [])


def read_tests(tests):
    reading = cmake_reading.read({k: v for k, v in like_semver(tests).items()}, {"linux"})
    return [t for t in reading.tests if cmake_reading.test_name(t["arguments"])]


class CmarksPlan(unittest.TestCase):
    def test_api_test_is_the_one_check_and_the_python_tests_are_left_out(self):
        for target in ("linux-arm64", "windows-x64"):
            with self.subTest(target=target):
                value = started(like_cmark(), target)
                self.assertEqual(value["state"], "Ready for exact review")
                self.assertEqual([c["name"] for c in value["baseline_cases"]], ["api_test"])
                self.assertEqual(value["configuration"]["build"]["target"], "api_test")
        proposal, _ = plan(like_cmark())
        self.assertEqual(proposal["tests_elsewhere"], ["spectest", "roundtrip"])
        self.assertIn("a package Portsmith does not fetch is found (spectest, roundtrip)", "\n".join(proposal["notes"]))

    def test_a_found_name_the_project_sets_itself_keeps_its_tests(self):
        # set under a switch planning can't settle: the name stays in the test's conditions.
        spec = CMARK_SPEC.replace("if(", "if(KIT_LOCAL_PYTHON)\n  set(Python3_Interpreter_FOUND ON)\nendif()\nif(", 1)
        proposal, _ = plan(like_cmark(spec))
        self.assertFalse(proposal.get("tests_elsewhere"))
        self.assertNotEqual(proposal["state"], "Ready for exact review")


BEHIND = "project(kit C)\nfind_package(Foo COMPONENTS Bar)\nif(Foo_Bar_FOUND)\n  add_test(NAME a COMMAND x)\nendif()\n"


class TheFoundNameOfAPart(unittest.TestCase):
    def never(self, text, outside):
        reading = read(text)
        named = [t for t in reading.tests if cmake_reading.test_name(t["arguments"])]
        return real_projects._never_or_maybe(reading, named, set(outside))[0]

    def test_of_a_package_not_fetched_means_never_built(self):
        self.assertEqual(self.never(BEHIND, {"Foo"}), ["a"])

    def test_of_a_package_that_is_fetched_or_another_one_does_not(self):
        self.assertEqual(self.never(BEHIND, set()), [])
        self.assertEqual(self.never(BEHIND, {"Fo"}), [])
        self.assertEqual(self.never(BEHIND, {"Bar"}), [])

    def test_in_an_or_it_is_not_read(self):
        self.assertEqual(self.never(BEHIND.replace("Foo_Bar_FOUND", "Foo_Bar_FOUND OR KIT_ALWAYS"), {"Foo"}), [])


if __name__ == "__main__":
    unittest.main()

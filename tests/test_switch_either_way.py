"""A switch the project sets off, with tests built on each side of it, stays off.

argtable3 builds test_shared `if(BUILD_SHARED_LIBS)` and test_static in its `else()`, with BUILD_SHARED_LIBS
declared OFF. On 3 December its plan turned the switch on for test_shared; test_static, also planned, was
then never built, and the run stopped because the tests that ran differed from the plan. Read as text only.
"""

import unittest

from test_make_and_packaging import KIT
from test_quoted_and_probed import cases, plan

from mission_control_next.baseline_creation import cmake_reading, real_projects

EITHER = """cmake_minimum_required(VERSION 3.20)
project(kit C)
option(BUILD_SHARED_LIBS "Build shared library" OFF)
enable_testing()
add_library(kit kit.c)
if(BUILD_SHARED_LIBS)
  add_executable(test_shared test.c)
  add_test(NAME test_shared COMMAND test_shared)
else()
  add_executable(test_static test.c)
  add_test(NAME test_static COMMAND test_static)
endif()
add_executable(test_src test.c kit.c)
add_test(NAME test_src COMMAND test_src)
"""


def either(build):
    reading = cmake_reading.read({"CMakeLists.txt": build.encode()}, {"linux"})
    named = [t for t in reading.tests if cmake_reading.test_name(t["arguments"])]
    return real_projects._either_way(reading, named)


class ASwitchWithTestsOnEachSide(unittest.TestCase):
    def test_stays_off_and_the_tests_that_need_it_on_are_set_aside(self):
        proposal, _ = plan({"CMakeLists.txt": EITHER.encode(), **KIT})
        self.assertNotIn("BUILD_SHARED_LIBS=ON", proposal["configuration"]["build"].get("options") or [])
        self.assertEqual(proposal["tests_elsewhere"], ["test_shared"])
        notes = [n for n in proposal["notes"] if "BUILD_SHARED_LIBS" in n and "stays off" in n]
        self.assertEqual(len(notes), 1)
        self.assertIn("(test_shared)", notes[0])

    def test_the_check_compares_the_tests_built_as_the_project_sets_it(self):
        names, _ = cases({"CMakeLists.txt": EITHER.encode(), **KIT})
        self.assertEqual(sorted(names), ["test_src", "test_static"])

    def test_written_as_if_not(self):
        build = EITHER.replace("if(BUILD_SHARED_LIBS)", "if(NOT BUILD_SHARED_LIBS)")
        self.assertEqual(either(build), {"BUILD_SHARED_LIBS": ["test_static"]})


class AnythingElse(unittest.TestCase):
    def test_a_switch_with_tests_on_one_side_only_is_still_turned_on(self):
        build = EITHER.replace(
            "else()\n  add_executable(test_static test.c)\n  add_test(NAME test_static COMMAND test_static)\n", ""
        )
        self.assertEqual(either(build), {})
        proposal, _ = plan({"CMakeLists.txt": build.encode(), **KIT})
        self.assertIn("BUILD_SHARED_LIBS=ON", proposal["configuration"]["build"].get("options") or [])

    def test_a_switch_the_project_sets_on_is_not_this(self):
        self.assertEqual(either(EITHER.replace('"Build shared library" OFF', '"Build shared library" ON')), {})

    def test_a_name_that_is_not_an_option_is_not_this(self):
        self.assertEqual(either(EITHER.replace('option(BUILD_SHARED_LIBS "Build shared library" OFF)\n', "")), {})


if __name__ == "__main__":
    unittest.main()

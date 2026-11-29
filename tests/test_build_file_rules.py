"""What a model's proposed repair may change in a project's build file.

A repair may adjust processor-specific compiler options. A repair between two systems may also
add a compiler definition for the target system alone, when the name is one the project's own code
never mentions. Nothing else. If these rules slip, a proposal could switch off a project's tests
or make the build run a command.
"""

import unittest

from mission_control_next.workflow.repairs.repair import added_definitions, portable_build_contract

BASE = """cmake_minimum_required(VERSION 3.20)
project(example C)
# build the app
add_executable(app main.c)
target_compile_options(app PRIVATE -march=x86-64)
enable_testing()
add_test(NAME smoke COMMAND app)
"""
OPTION = "-march=x86-64"


def with_option(replacement):
    return BASE.replace(OPTION, replacement)


class BuildFileRules(unittest.TestCase):
    def assertAllowed(self, edited, original=BASE):
        self.assertEqual(portable_build_contract(original), portable_build_contract(edited))

    def assertRefused(self, edited, original=BASE):
        self.assertNotEqual(portable_build_contract(original), portable_build_contract(edited))

    def test_processor_options_may_change(self):
        self.assertAllowed(with_option("-march=armv8-a"))
        self.assertAllowed(with_option("-march=armv8-a -mcpu=cortex-a72"))
        self.assertAllowed(with_option('"$<$<STREQUAL:${CMAKE_SYSTEM_PROCESSOR},aarch64>:-march=armv8-a>"'))
        self.assertAllowed(BASE.replace("target_compile_options(app PRIVATE -march=x86-64)\n", ""))

    def test_ordinary_comments_may_change(self):
        self.assertAllowed(BASE.replace("# build the app", "# build the application"))
        self.assertAllowed(BASE.replace("enable_testing()", "# tests\nenable_testing()"))

    def test_other_compiler_options_are_refused(self):
        for option in (
            "-O0",
            "-DNDEBUG",
            "-fplugin=evil.so",
            "-include /etc/passwd",
            "-wrapper sh,-c,id",
            "-Wl,--wrap=main",
            "-MFCMakeCache.txt",
            "-MJcompile.json",
        ):
            with self.subTest(option):
                self.assertRefused(with_option("-march=armv8-a " + option))

    def test_new_commands_are_refused(self):
        for line in (
            'execute_process(COMMAND sh -c "id")',
            "add_custom_command(TARGET app POST_BUILD COMMAND curl example.invalid)",
            "file(DOWNLOAD http://example.invalid/x x)",
        ):
            with self.subTest(line):
                self.assertRefused(BASE + line + "\n")

    def test_commands_hidden_on_the_option_line_are_refused(self):
        self.assertRefused(with_option("-march=armv8-a").replace("armv8-a)", "armv8-a) execute_process(COMMAND id)"))
        self.assertRefused(with_option("-march=armv8-a\n -DX"))
        self.assertRefused(
            BASE.replace(
                "target_compile_options(app PRIVATE -march=x86-64)",
                "TARGET_COMPILE_OPTIONS(app PRIVATE -fplugin=evil.so)",
            )
        )

    def test_removing_a_build_or_test_line_is_refused(self):
        self.assertRefused(BASE.replace("add_executable(app main.c)\n", ""))
        self.assertRefused(BASE.replace("add_test(NAME smoke COMMAND app)\n", ""))

    def test_tests_cannot_be_switched_off_inside_a_comment_block(self):
        wrapped = BASE.replace("enable_testing()", "#[[\nenable_testing()") + "#]]\n"
        self.assertRefused(wrapped)
        self.assertRefused(BASE.replace("enable_testing()", "#[=[\nenable_testing()") + "#]=]\n")
        self.assertRefused(BASE.replace("enable_testing()", "#[[\nenable_testing()"))

    def test_an_existing_comment_block_cannot_be_moved_or_opened_up(self):
        original = BASE + "#[[ old notes\nadd_test(NAME legacy COMMAND app)\n#]]\n"
        self.assertAllowed(original.replace(OPTION, "-march=armv8-a"), original)
        self.assertRefused(original.replace("#[[ old notes\n", ""), original)
        self.assertRefused(
            original.replace("#[[ old notes\n", "").replace(
                "cmake_minimum_required", "#[[ old notes\ncmake_minimum_required"
            ),
            original,
        )


BLOCK = "if(WIN32)\n  add_compile_definitions(_CRT_SECURE_NO_WARNINGS)\nendif()\n"
CODE = ["#include <string.h>\n#ifdef SKIP_SLOW\n#endif\nint total(int count) { return count; }\n"]


class ADefinitionForTheTargetSystem(unittest.TestCase):
    """What a repair from Linux to Windows may add to a build file, and every way round it we tried."""

    def added(self, edited, original=BASE, system="windows"):
        if portable_build_contract(original, True) != portable_build_contract(edited, True):
            raise ValueError("the rest of the build file changed")
        return added_definitions(original, edited, system=system, code=CODE)

    def assertRefused(self, edited, original=BASE, system="windows"):
        with self.assertRaises(ValueError):
            self.added(edited, original, system)

    def test_a_definition_for_the_target_system_is_accepted(self):
        self.assertEqual(self.added(BASE + BLOCK), ["_CRT_SECURE_NO_WARNINGS"])
        self.assertEqual(
            self.added(
                BASE
                + 'if(CMAKE_SYSTEM_NAME STREQUAL "Windows")\n  target_compile_definitions(app PRIVATE NOMINMAX)\nendif()\n'
            ),
            ["NOMINMAX"],
        )
        self.assertEqual(
            self.added(BASE.replace("enable_testing()", BLOCK + "enable_testing()")), ["_CRT_SECURE_NO_WARNINGS"]
        )
        self.assertEqual(
            self.added(
                BASE + "if(APPLE)\n  add_compile_definitions(_DARWIN_C_SOURCE _POSIX_C_SOURCE=200809L)\nendif()\n",
                system="macos",
            ),
            ["_DARWIN_C_SOURCE", "_POSIX_C_SOURCE=200809L"],
        )

    def test_it_is_not_offered_unless_the_request_offered_it(self):
        """Without the request's say-so the old rule stands: the same line is a refused change."""
        self.assertNotEqual(portable_build_contract(BASE), portable_build_contract(BASE + BLOCK))

    def test_a_definition_for_any_other_system_is_refused(self):
        for condition in (
            "UNIX",
            "APPLE",
            'CMAKE_SYSTEM_NAME STREQUAL "Linux"',
            "TRUE",
            "1",
            "NOT APPLE",
            "WIN32 OR UNIX",
        ):
            with self.subTest(condition):
                self.assertRefused(BASE + BLOCK.replace("WIN32", condition))
        self.assertRefused(BASE + "add_compile_definitions(_CRT_SECURE_NO_WARNINGS)\n")

    def test_a_name_the_projects_own_code_mentions_is_refused(self):
        """Such a name could switch a piece of the project, or one of its tests, on or off."""
        self.assertRefused(BASE + BLOCK.replace("_CRT_SECURE_NO_WARNINGS", "SKIP_SLOW"))
        self.assertRefused(BASE + BLOCK.replace("_CRT_SECURE_NO_WARNINGS", "total"))
        self.assertRefused(BASE + BLOCK.replace("_CRT_SECURE_NO_WARNINGS", "NOMINMAX count"))

    def test_names_that_switch_checking_off_are_refused(self):
        for name in ("NDEBUG", "NDEBUG=1", "__OPTIMIZE__", "__STDC_VERSION__=1"):
            with self.subTest(name):
                self.assertRefused(BASE + BLOCK.replace("_CRT_SECURE_NO_WARNINGS", name))

    def test_a_value_may_only_be_a_number(self):
        for name in ("strcpy=my_copy", "EXPECTED=ok", "X=1+1", "X=", 'X="a b"', "assert(x)=", "X=${Y}", "X=$<1:Y>"):
            with self.subTest(name):
                self.assertRefused(BASE + BLOCK.replace("_CRT_SECURE_NO_WARNINGS", name))

    def test_nothing_else_fits_inside_the_block(self):
        for inner in (
            "  add_compile_definitions(A)\n  execute_process(COMMAND id)\n",
            "  add_compile_options(-w)\n",
            "  add_compile_definitions(A)\nelse()\n  add_compile_definitions(B)\n",
            "  target_compile_definitions(app INTERFACE A)\n",
            "  add_compile_definitions(A) add_test(NAME x COMMAND id)\n",
            "  remove_definitions(-DA)\n",
        ):
            with self.subTest(inner):
                self.assertRefused(BASE + "if(WIN32)\n" + inner + "endif()\n")

    def test_the_block_cannot_hide_inside_another_command_or_a_comment(self):
        """Written inside another command's brackets the same three lines would be its arguments."""
        spread = BASE.replace("add_test(NAME smoke COMMAND app)", "add_test(NAME smoke COMMAND app\n)")
        self.assertRefused(spread.replace("COMMAND app\n)", "COMMAND app\n" + BLOCK + ")"), spread)
        self.assertRefused(BASE + "#[[\n" + BLOCK + "]]\n", BASE + "#[[\n]]\n")

    def test_an_existing_definition_cannot_be_removed_or_reworded(self):
        original = BASE + BLOCK.replace("_CRT_SECURE_NO_WARNINGS", "UNICODE")
        self.assertRefused(BASE, original)
        self.assertRefused(BASE + BLOCK.replace("_CRT_SECURE_NO_WARNINGS", "ANSI"), original)
        self.assertEqual(self.added(original + BLOCK, original), ["_CRT_SECURE_NO_WARNINGS"])
        self.assertEqual(self.added(original.replace(OPTION, "-march=armv8-a"), original), [])

    def test_the_rest_of_the_build_file_still_may_not_change(self):
        self.assertRefused(BASE.replace("add_test(NAME smoke COMMAND app)\n", "") + BLOCK)
        self.assertRefused(BASE + BLOCK + 'execute_process(COMMAND sh -c "id")\n')
        self.assertRefused(with_option("-march=armv8-a -DNDEBUG") + BLOCK)


if __name__ == "__main__":
    unittest.main()

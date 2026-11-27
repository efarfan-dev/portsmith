"""What a model's proposed repair may change in a project's build file.

A repair may adjust processor-specific compiler options and nothing else. If these rules slip,
a proposal could switch off a project's tests or make the build run a command.
"""

import unittest

from mission_control_next.workflow.repair import portable_build_contract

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


if __name__ == "__main__":
    unittest.main()

"""The local source inspection must never read a file outside the uploaded project.

Portsmith runs the computer's own compiler over uploaded source. A hostile project can try to
make that compiler open some other file on the computer and quote it back. These tests use a
harmless bait file as the "secret" and try every trick that has worked before.
"""

import json
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from mission_control_next.github import wire
from mission_control_next.llvm_clang import local_analysis
from mission_control_next.llvm_clang.translation_tokens import includes_safe

EXAMPLES = Path(__file__).resolve().parents[1] / "src/mission_control_next/frontend/examples"
TARGETS = ("linux-arm64", "windows-x64", "macos-arm64")
MAIN = "int main(void){return 0;}\n"


def target(name):
    platform = wire.PLATFORMS[name]
    return dict(os=platform["os"], cpu=platform["cpu"])


class WordRules(unittest.TestCase):
    """includes_safe: the check that runs before the compiler is started."""

    def refused(self, source):
        with self.assertRaises(ValueError):
            includes_safe(
                {"util.h": b"int helper(void);\n", "main.c": source.encode() if isinstance(source, str) else source}
            )

    def allowed(self, source):
        includes_safe({"util.h": b"int helper(void);\n", "main.c": source.encode()})

    def test_ordinary_code_is_allowed(self):
        self.allowed('#include "util.h"\n' + MAIN)
        self.allowed(
            "#ifdef __has_include\n#if __has_include(<stdint.h>)\n#include <stdint.h>\n#endif\n#endif\n" + MAIN
        )
        self.allowed("#if defined(__has_include) && __has_include(<threads.h>)\n#include <threads.h>\n#endif\n" + MAIN)
        self.allowed("#define CAT(a,b) a##b\nint CAT(foo,bar);\n" + MAIN)
        self.allowed('#define QUIET _Pragma("GCC diagnostic ignored \\"-Wunused\\"")\nQUIET\n' + MAIN)
        self.allowed("#pragma once\n#pragma pack(push, 1)\nstruct s {char c;};\n#pragma pack(pop)\n" + MAIN)

    def test_includes_that_leave_the_project_are_refused(self):
        self.refused('#include "/etc/passwd"\n' + MAIN)
        self.refused('#include "../../../etc/passwd"\n' + MAIN)
        self.refused('#define P "/etc/passwd"\n#include P\n' + MAIN)
        self.refused("#include <../../etc/passwd>\n" + MAIN)
        self.refused('/* c */ #include "/etc/passwd"\n' + MAIN)

    def test_a_hidden_byte_order_mark_does_not_hide_an_include(self):
        self.refused(b"\xef\xbb\xbf" + ('#include "/etc/passwd"\n' + MAIN).encode())

    def test_file_loading_pragmas_are_refused_in_every_spelling(self):
        self.refused('#pragma include_alias("x.h", "/etc/passwd")\n' + MAIN)
        self.refused('_Pragma("include_alias(\\"x.h\\", \\"/etc/passwd\\")")\n#include "x.h"\n' + MAIN)
        self.refused('__pragma(include_alias("x.h", "/etc/passwd"))\n#include "x.h"\n' + MAIN)
        self.refused("#define CAT(a,b) a##b\n#define DO(x) _Pragma(#x)\n" + MAIN)
        self.refused('_Pragma("clang __debug crash")\n' + MAIN)

    def test_probing_whether_a_file_exists_is_refused(self):
        self.refused('#define HI __has_include\n#if HI("/etc/passwd")\n#endif\n' + MAIN)
        self.refused('#define CAT(a,b) a##b\n#if CAT(__has_,include)("/etc/passwd")\n#endif\n' + MAIN)
        self.refused('#if __has_include_next("/etc/passwd")\n#endif\n' + MAIN)
        self.refused('#if __has_embed("/etc/passwd")\n#endif\n' + MAIN)
        self.refused('#embed "/etc/passwd"\n' + MAIN)


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
class NothingLeaks(unittest.TestCase):
    """Run the real compiler on hostile source and look for the bait in everything it returns."""

    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.bait = Path(cls.folder.name).resolve() / "secret.txt"
        cls.bait.write_text("PORTSMITH_BAIT_SECRET_LINE_ONE = 12345;\nsecond bait line\n")
        cls.header = Path(cls.folder.name).resolve() / "clean.h"
        cls.header.write_text("#define BAIT_NUMBER 424242\n")

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def hostile_sources(self):
        bait, header = str(self.bait), str(self.header)
        return {
            "a plain absolute include": '#include "%s"\n' % bait + MAIN,
            "an include through a macro": '#define P "%s"\n#include P\n' % bait + MAIN,
            "an include after a byte-order mark": b"\xef\xbb\xbf" + ('#include "%s"\n' % bait + MAIN).encode(),
            "an alias through the pragma operator": '_Pragma("include_alias(\\"x.h\\", \\"%s\\")")\n#include "x.h"\n'
            % bait
            + MAIN,
            "an alias through __pragma": '__pragma(include_alias("x.h", "%s"))\n#include "x.h"\n' % bait + MAIN,
            "an alias split across string pieces": '_Pragma("include_" "alias(\\"x.h\\", \\"%s\\")")\n#include "x.h"\n'
            % bait
            + MAIN,
            "a quiet header whose value is then printed": (
                '_Pragma("include_alias(\\"x.h\\", \\"%s\\")")\n#include "x.h"\n'
                '_Static_assert(BAIT_NUMBER == 0, "v");\n' % header
            )
            + MAIN,
            "an assembler include": '__asm__(".incbin \\"%s\\"");\n' % bait + MAIN,
        }

    def assertNoBait(self, result, label):
        text = json.dumps(result)
        for secret in ("PORTSMITH_BAIT", "second bait line", "424242"):
            self.assertNotIn(secret, text, label)

    def test_no_trick_reveals_the_bait(self):
        for label, source in self.hostile_sources().items():
            raw = source if isinstance(source, bytes) else source.encode()
            for name in TARGETS:
                for filename in ("main.c", "main.cpp"):
                    with self.subTest(trick=label, target=name, file=filename):
                        self.assertNoBait(local_analysis.analyze({filename: raw}, target(name)), label)

    def test_the_second_check_holds_when_the_word_rules_are_switched_off(self):
        """The compiler is asked which files it opened; an outside file discards everything."""
        with patch.object(local_analysis, "includes_safe", lambda files: None):
            for label, source in self.hostile_sources().items():
                raw = source if isinstance(source, bytes) else source.encode()
                for name in TARGETS:
                    with self.subTest(trick=label, target=name):
                        self.assertNoBait(local_analysis.analyze({"main.c": raw}, target(name)), label)

    def test_the_bundled_examples_are_still_inspected(self):
        for example in ("shopping-total.zip", "thermal-drift-cpp.zip"):
            archive = zipfile.ZipFile(EXAMPLES / example)
            files = {name: archive.read(name) for name in archive.namelist() if not name.endswith("/")}
            for name in TARGETS:
                with self.subTest(example=example, target=name):
                    result = local_analysis.analyze(dict(files), target(name))
                    self.assertGreaterEqual(len(result["stages"]), 4)
                    self.assertFalse(
                        [
                            note
                            for note in result["limitations"]
                            if "outside the project" in note or "explicit review" in note
                        ]
                    )
                    for stage in result["stages"]:
                        self.assertFalse(
                            [line for line in stage["stderr"].splitlines() if line.startswith(". ")],
                            "the compiler's list of opened files must not be stored",
                        )


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
class CharSignedness(unittest.TestCase):
    """Compile each file twice (plain char signed, then unsigned) and report what differs.

    Nothing is run. Both bundled examples carry a planted defect of exactly this kind, so the
    comparison has to point at it.
    """

    def inspect(self, files, platform="linux-arm64"):
        return local_analysis.analyze(dict(files), target(platform))

    def example(self, name):
        archive = zipfile.ZipFile(EXAMPLES / name)
        return {entry: archive.read(entry) for entry in archive.namelist() if not entry.endswith("/")}

    def flagged(self, result):
        return {(f["path"].split("/")[-1], f["function"]): f for f in result["char_signedness"]["functions"]}

    def test_it_finds_the_planted_defect_in_thermal_drift(self):
        result = self.inspect(self.example("thermal-drift-cpp.zip"))
        found = self.flagged(result)
        self.assertIn(("delta.cpp", "decode_delta"), found)
        self.assertEqual(found[("delta.cpp", "decode_delta")]["lines"], [6])
        self.assertFalse(result["code_executed"], "the comparison must not run the project")

    def test_it_finds_the_planted_defect_in_shopping_total(self):
        found = self.flagged(self.inspect(self.example("shopping-total.zip")))
        self.assertIn(("receipt.c", "comparar_lineas"), found)

    def test_reads_that_give_the_same_answer_either_way_are_not_flagged(self):
        """`c == '#'` and `c >= '0' && c <= '9'` read a char as a number, yet the sign cannot change the answer."""
        files = {
            "main.c": b"int is_comment(const char *line) { return line[0] == '#'; }\n"
            b"int is_digit(char c) { return c >= '0' && c <= '9'; }\n"
            b"int as_number(char c) { return c; }\n"
            b"int main(void) { return is_comment(\"#\") + is_digit('7') + as_number('a'); }\n"
        }
        result = self.inspect(files)
        self.assertEqual([f["function"] for f in result["char_signedness"]["functions"]], ["as_number"])
        self.assertEqual(result["char_signedness"]["same_after_optimising"], 2)

    def test_a_helper_that_checks_its_range_first_is_not_flagged(self):
        """A hex-digit helper compares and subtracts a char, but only after checking it is a digit or a letter.

        The optimiser alone cannot see that. Trying every value above 127 does: all of them end the same way.
        """
        files = {
            "main.c": b"int hex(char c) {\n"
            b"    if (c >= '0' && c <= '9') return c - '0';\n"
            b"    if (c >= 'a' && c <= 'f') return 10 + c - 'a';\n"
            b"    return -1;\n"
            b"}\n"
            b"int as_number(char c) { return c; }\n"
            b"int main(void) { return hex('7') + as_number('a'); }\n"
        }
        result = self.inspect(files)
        self.assertEqual([f["function"] for f in result["char_signedness"]["functions"]], ["as_number"])
        self.assertEqual(result["char_signedness"]["same_for_every_value"], 1)
        self.assertFalse(result["code_executed"])

    def test_only_the_planted_defect_is_flagged_in_thermal_drift(self):
        found = self.flagged(self.inspect(self.example("thermal-drift-cpp.zip")))
        self.assertEqual(list(found), [("delta.cpp", "decode_delta")])

    def test_only_the_planted_defect_is_flagged_in_shopping_total(self):
        found = self.flagged(self.inspect(self.example("shopping-total.zip")))
        self.assertEqual(list(found), [("receipt.c", "comparar_lineas")])

    def test_each_finding_reaches_the_person_as_a_plain_warning(self):
        result = self.inspect(self.example("thermal-drift-cpp.zip"))
        warnings = [f for f in result["findings"] if f["id"].startswith("signedness-")]
        self.assertEqual(len(warnings), len(result["char_signedness"]["functions"]))
        for warning in warnings:
            self.assertEqual(warning["severity"], "warning")
            self.assertIn("reads a plain char as a number", warning["message"])
            self.assertIn("On this target plain char is unsigned.", warning["message"])

    def test_it_says_which_sign_the_target_uses(self):
        files = {"main.c": b"int main(void){return 0;}\n"}
        for platform, sign in (
            ("linux-arm64", "unsigned"),
            ("linux-riscv64", "unsigned"),
            ("linux-x64", "signed"),
            ("macos-arm64", "signed"),
            ("windows-x64", "signed"),
        ):
            with self.subTest(platform):
                self.assertEqual(self.inspect(files, platform)["char_signedness"]["target_plain_char"], sign)

    def test_code_that_does_not_depend_on_the_sign_is_not_flagged(self):
        files = {
            "main.c": b"int add(int a, int b){return a + b;}\n"
            b"unsigned char low(unsigned char c){return c & 15;}\n"
            b"signed char sign(signed char c){return c < 0 ? -1 : 1;}\n"
            b"int main(void){return add(1, 2);}\n"
        }
        result = self.inspect(files)
        self.assertEqual(result["char_signedness"]["functions"], [])
        self.assertEqual(result["char_signedness"]["checked_files"], ["main.c"])

    def test_a_file_this_computer_cannot_compile_is_skipped_not_guessed(self):
        files = {"main.c": b'#include "header_that_is_not_here.h"\nint main(void){return 0;}\n'}
        result = self.inspect(files)
        self.assertEqual(result["char_signedness"]["skipped_files"], ["main.c"])
        self.assertEqual(result["char_signedness"]["functions"], [])


BUGGY = b"""#include <stdlib.h>
int first(const int *p) { return *p; }
int broken(int n) {
    int *p = 0;
    if (n > 3) p = malloc(sizeof *p);
    int total;
    if (n == 7) total = 1;
    return *p + total;
}
int divide(int n) { int zero = n - n; return 10 / zero; }
int fine(int a, int b) { return a + b; }
int main(void) { return fine(1, 2); }
"""


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
class BugCheck(unittest.TestCase):
    """clang's built-in bug checker reads each file and follows its possible paths. Nothing is run."""

    def inspect(self, files, platform="linux-arm64"):
        return local_analysis.analyze(dict(files), target(platform))

    def example(self, name):
        archive = zipfile.ZipFile(EXAMPLES / name)
        return {entry: archive.read(entry) for entry in archive.namelist() if not entry.endswith("/")}

    def test_it_finds_real_bugs_and_says_where(self):
        result = self.inspect({"main.c": BUGGY})
        found = {(bug["line"], bug["message"].split(" (")[0].split(":")[0]) for bug in result["bug_check"]["findings"]}
        lines = {line for line, _ in found}
        self.assertIn(8, lines, "reading through a pointer that may be null, and a value never set")
        self.assertIn(10, lines, "dividing by zero")
        self.assertNotIn(11, lines, "correct code is left alone")
        self.assertEqual(result["bug_check"]["checked_files"], ["main.c"])
        self.assertFalse(result["code_executed"], "the checker must not run the project")

    def test_each_bug_reaches_the_person_as_a_plain_warning(self):
        result = self.inspect({"main.c": BUGGY})
        warnings = [f for f in result["findings"] if f["id"].startswith("bugcheck-")]
        self.assertEqual(len(warnings), len(result["bug_check"]["findings"]))
        self.assertGreaterEqual(len(warnings), 2)
        for warning in warnings:
            self.assertEqual(warning["severity"], "warning")
            self.assertTrue(warning["message"].startswith("Possible bug at line "))
            self.assertIn("not by running it", warning["message"])

    def test_the_bundled_examples_raise_no_false_alarm(self):
        for name in ("thermal-drift-cpp.zip", "shopping-total.zip"):
            with self.subTest(name):
                result = self.inspect(self.example(name))
                self.assertEqual(result["bug_check"]["findings"], [])
                self.assertGreaterEqual(len(result["bug_check"]["checked_files"]), 5)

    def test_a_file_this_computer_cannot_read_fully_is_skipped_not_guessed(self):
        files = {"main.c": b'#include "header_that_is_not_here.h"\nint main(void){return 0;}\n'}
        result = self.inspect(files)
        self.assertEqual(result["bug_check"]["skipped_files"], ["main.c"])
        self.assertEqual(result["bug_check"]["findings"], [])


if __name__ == "__main__":
    unittest.main()

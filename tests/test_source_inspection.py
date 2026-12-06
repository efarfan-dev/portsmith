"""The local source inspection must never read a file outside the uploaded project.

Portsmith runs the computer's own compiler over uploaded source. A hostile project can try to
make that compiler open some other file on the computer and quote it back. These tests use a
harmless bait file as the "secret" and try every trick that has worked before.
"""

import json
import re
import shutil
import subprocess
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from mission_control_next.github import wire
from mission_control_next.llvm_clang import local_analysis, only_these_folders
from mission_control_next.llvm_clang.translation_tokens import TRIGRAPH, includes_safe, project_macros, tokens

EXAMPLES = Path(__file__).resolve().parents[1] / "src/mission_control_next/frontend/examples"
# Whether this computer's Clang keeps to a list of folders. Asked of the trial itself, which no change to the
# include check can affect; only then does the check read a name written after #include.
TOLD = bool(shutil.which("clang")) and only_these_folders.works(shutil.which("clang"))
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

    def test_every_real_trigraph_is_refused_wherever_it_sits(self):
        """`??=` is `#` and `??/` is a backslash to the compiler, before it reads anything else."""
        for mark in "=/'()!<>-":
            with self.subTest(mark):
                self.refused('??%sinclude "/etc/passwd"\n' % mark + MAIN)
                self.refused("int a; /* ??%s */\n" % mark + MAIN)
                self.refused('const char *s = "??%s";\n' % mark + MAIN)
                self.refused(
                    "int a; // why???%s\n" % mark + MAIN,
                )
                self.refused("int a; // why????%s\n" % mark + MAIN)
        self.refused("#define H ??=\n" + MAIN)
        self.refused('??=include "/etc/passwd"\n' + MAIN)
        self.refused('#include "/etc/passwd??/\n"\n' + MAIN)

    @unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
    def test_the_nine_refused_are_every_trigraph_the_compiler_rewrites(self):
        """Asked of the compiler itself: `??` before each printable character, in a string, and which it converts."""
        characters = [chr(code) for code in range(32, 127)]
        lines = [
            'const char *s%d = "??%s";' % (index, c if c not in '"\\' else "x") for index, c in enumerate(characters)
        ]
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "marks.c"
            source.write_text("\n".join(lines) + "\n")
            said = subprocess.run(
                ["clang", "-fsyntax-only", "-std=c17", "-trigraphs", "-Wtrigraphs", "-x", "c", str(source)],
                capture_output=True,
                text=True,
                timeout=60,
            ).stderr
        converted = {
            characters[int(line.split(":")[-4]) - 1] for line in said.splitlines() if "trigraph converted" in line
        }
        self.assertEqual(converted, set("=/'()!<>-"))
        for character in characters:
            self.assertEqual(bool(TRIGRAPH.search("??" + character)), character in converted, repr(character))

    def test_question_marks_that_are_not_a_trigraph_are_allowed(self):
        """cglm lost 53 of 54 files to one comment ending in "???", and utf8.h all 12 to a test string."""
        self.allowed("/* what??? */\n" + MAIN)
        self.allowed('const char *s = "A???B";\n' + MAIN)
        self.allowed("// really??\n" + MAIN)
        self.allowed("int pick(int a, int b, int c) { return a ? b ? 1 : 2 : c; } /* ?? ? ??a ??0 ??? ?? */\n" + MAIN)
        self.allowed('const char *s = "??" "??x" "??\\n";\n' + MAIN)

    def test_question_marks_do_not_let_an_include_out(self):
        """What is now allowed is still read by every other rule."""
        self.refused('/* what??? */\n#include "/etc/passwd"\n' + MAIN)
        self.refused('const char *s = "A???B";\n#include "../../../etc/passwd"\n' + MAIN)

    def test_a_long_file_is_read_to_its_end(self):
        """pugixml.cpp has 69,698 tokens. The reading view's limit of 20,000 used to refuse it here too."""
        long = "".join("int v%d = %d;\n" % (n, n) for n in range(6000))  # 30,000 tokens
        self.allowed(long + MAIN)
        self.refused(long + '#include "/etc/passwd"\n' + MAIN)
        self.refused(long + '/* c */ #include "../../../etc/passwd"\n' + MAIN)
        self.refused(long + "%:include <stdio.h>\n" + MAIN)
        self.refused(long + "??=include <stdio.h>\n" + MAIN)
        self.refused(long + '#pragma include_alias("x.h", "/etc/passwd")\n' + MAIN)

    def test_the_reading_view_keeps_its_own_limit(self):
        long = ("".join("int v%d = %d;\n" % (n, n) for n in range(6000))).encode()
        with self.assertRaises(ValueError):
            tokens(long)
        self.assertEqual(len(tokens(long, 1000000)), 30000)
        self.assertEqual(len(tokens(long[: long.index(b"int v3999")])), 19995)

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


class ANameAfterInclude(unittest.TestCase):
    """`#include NAME`: let through only when the whole project shows NAME can be nothing but one of its files.

    pugixml.hpp names its own source this way, and the 63 files that include it were all refused. yyjson.h and
    magic_enum.hpp name a hook the project never defines. fmt wraps the file probe in a macro of its own.
    """

    def check(self, files, name="main.c", known=True):
        raw = {n: text.encode() for n, text in files.items()}
        includes_safe({name: raw[name]}, project_macros(raw) if known else None)

    def allowed(self, files, **more):
        self.check(files, **more)

    def refused(self, files, **more):
        with self.assertRaises(ValueError):
            self.check(files, **more)

    def test_a_name_the_project_defines_as_one_of_its_own_files(self):
        project = {"main.c": '#define LIB_SOURCE "lib.c"\n#include LIB_SOURCE\n' + MAIN, "lib.c": "int lib;\n"}
        self.allowed(project)
        self.allowed({"main.c": "#define LIB_HEADER <lib/lib.h>\n#include LIB_HEADER\n" + MAIN})
        self.refused(project, known=False)  # nothing known about the project: as it always was

    def test_a_name_the_project_never_defines_can_be_no_file(self):
        self.allowed({"main.c": "#ifdef USER_HOOK\n#include USER_HOOK\n#endif\n" + MAIN})
        self.allowed({"main.c": "#include USER_HOOK\n" + MAIN, "other.h": '/* #define USER_HOOK "/etc/passwd" */\n'})

    def test_a_name_defined_anywhere_in_the_project_as_anything_else_is_refused(self):
        use = "#include HOOK\n" + MAIN
        for label, definition in {
            "a path from the root": '#define HOOK "/etc/passwd"',
            "a path that climbs out": '#define HOOK "../../../etc/passwd"',
            "a bracketed path that climbs": "#define HOOK <../../etc/passwd>",
            "a backslash path": '#define HOOK "..\\..\\secret.txt"',
            "a drive": '#define HOOK "C:/secret.txt"',
            "another name": "#define HOOK OTHER",
            "two pieces": '#define HOOK "/etc/" "passwd"',
            "a macro with arguments": '#define HOOK(x) "lib.c"',
            "a comment then a path": '#define HOOK /* harmless */ "/etc/passwd"',
            "text after the name": '#define HOOK "lib.c" x',
        }.items():
            with self.subTest(label):
                self.refused({"main.c": use, "elsewhere.h": definition + "\n"})
                self.refused({"main.c": definition + "\n" + use})

    def test_a_name_in_brackets_put_together_from_macros_is_refused(self):
        """Reached through a macro, "<ROOT/passwd>" is pieces to Clang, and it replaces `ROOT` before it looks.
        Found on 4 December 2026: with `#define ROOT /etc` this asked about "/etc/passwd"."""
        root = "#define ROOT /etc\n"
        self.refused({"main.c": root + "#define HOOK <ROOT/passwd>\n#include HOOK\n" + MAIN})
        self.refused({"main.c": "#define HOOK <ROOT/passwd>\n#include HOOK\n" + MAIN, "far.h": root})
        self.refused({"main.c": "#define HOOK <a/_b.h>\n#include HOOK\n" + MAIN})  # the compiler's own names
        has = "#define HAS(x) __has_include(x)\n"
        self.refused({"main.c": has + root + "#if HAS(<ROOT/passwd>)\n#endif\n" + MAIN})
        self.refused({"main.c": has + "#if HAS(<ROOT/passwd>)\n#endif\n" + MAIN, "far.h": root})
        self.refused({"main.c": root + "#define THERE __has_include(<ROOT/passwd>)\n#if THERE\n#endif\n" + MAIN})
        self.refused({"main.c": root + "#define SAME(v) v\n#if SAME(__has_include(<ROOT/passwd>))\n#endif\n" + MAIN})
        # No piece is a macro: read as before. A quoted name is one piece to Clang, whatever is defined.
        self.allowed({"main.c": has + "#define OTHER /etc\n#if HAS(<lib/part.h>)\n#endif\n" + MAIN})
        self.allowed({"main.c": root + has + '#if HAS("ROOT/part.h")\n#endif\n' + MAIN})
        self.allowed({"main.c": root + '#define HOOK "ROOT/part.h"\n#include HOOK\n' + MAIN})

    def test_a_define_is_seen_on_every_line_the_compiler_has(self):
        """Clang ends a line at \\r alone too, and reads a form feed, a vertical tab or a NUL as a space. A
        `#define` after one of those was a line we did not see, and its name counted as never defined."""
        use = "#include HOOK\n" + MAIN
        bad = '#define HOOK "/etc/passwd"'
        self.assertEqual(project_macros({"a.h": ("int x;\r" + bad + "\rint y;\r").encode()})["HOOK"], ['"/etc/passwd"'])
        for label, hidden in {
            "old Mac line ends": "int x;\r" + bad + "\r",
            "a form feed first": "\f" + bad + "\n",
            "a vertical tab first": "\v" + bad + "\n",
            "a form feed inside": '#\fdefine\fHOOK "/etc/passwd"\n',
            "a NUL first": "\0" + bad + "\n",
        }.items():
            with self.subTest(label):
                self.refused({"main.c": use, "elsewhere.h": hidden})
        self.assertIsNone(project_macros({"a.h": b"\0int x;\n"}), "with a NUL in any file, nothing is known")

    def test_one_harmless_definition_does_not_excuse_another(self):
        self.refused(
            {
                "main.c": '#define HOOK "lib.c"\n#include HOOK\n' + MAIN,
                "b.h": '#undef HOOK\n#define HOOK "/etc/passwd"\n',
            }
        )

    def test_a_definition_the_check_cannot_read_means_nothing_is_known(self):
        use = "#include HOOK\n" + MAIN
        for label, hidden in {
            "a digraph for #": '%:define HOOK "/etc/passwd"\n',
            "a trigraph for #": '??=define HOOK "/etc/passwd"\n',
            "a file that is not text": None,
        }.items():
            with self.subTest(label):
                raw = {"main.c": use.encode(), "hidden.h": b"\xff\xfe\x00" if hidden is None else hidden.encode()}
                self.assertIsNone(project_macros(raw))
                with self.assertRaises(ValueError):
                    includes_safe({"main.c": raw["main.c"]}, project_macros(raw))

    def test_the_compilers_own_names_are_never_let_through(self):
        for name in ("__FILE__", "__BASE_FILE__", "_HOOK", "__has_include"):
            with self.subTest(name):
                self.refused({"main.c": "#include %s\n" % name + MAIN})

    def test_a_name_with_anything_around_it_is_still_refused(self):
        for operand in ("HOOK(x)", "HOOK HOOK", "HOOK ## X", '"lib.c" HOOK'):
            with self.subTest(operand):
                self.refused({"main.c": "#include %s\n" % operand + MAIN})

    def test_a_wrapper_of_the_file_probe_is_read_like_the_probe(self):
        wrapper = "#define HAS(x) __has_include(x)\n"
        self.allowed({"main.c": wrapper + "#if HAS(<string_view>)\n#include <string_view>\n#endif\n" + MAIN})
        self.allowed({"main.c": "#if HAS( <version> )\n#endif\n" + MAIN, "config.h": wrapper})
        self.refused({"main.c": wrapper + "#if HAS(<string_view>)\n#endif\n" + MAIN}, known=False)
        for label, use in {
            "a path from the root": '#if HAS("/etc/passwd")\n#endif\n',
            "a path that climbs out": "#if HAS(<../../etc/passwd>)\n#endif\n",
            "another name": "#if HAS(WHERE)\n#endif\n",
            "handed on under another name": "#define ALSO HAS\n",
            "wrapped again": "#define ALSO(y) HAS(y)\n",
            "not closed on its line": "#if HAS(\n</etc/passwd>)\n#endif\n",
        }.items():
            with self.subTest(label):
                self.refused({"main.c": use + MAIN, "config.h": wrapper})

    def test_a_wrapper_that_is_also_defined_another_way_is_not_one(self):
        """Then its uses are not read as probes, and the file that holds the definitions is refused: every file
        is checked by itself, so whatever includes that file is refused with it."""
        for other in ("#define HAS(x) __has_include(y)\n", "#define HAS(x) 1\n", "#define HAS __has_include\n"):
            with self.subTest(other):
                project = {
                    "main.c": '#include "a.h"\n#if HAS(<string_view>)\n#endif\n' + MAIN,
                    "a.h": "#define HAS(x) __has_include(x)\n" + other,
                }
                self.refused(project, name="a.h")

    def test_a_probe_with_spaces_inside_its_brackets_is_read_as_what_it_asks(self):
        """SPSCQueue's benchmark asks `__has_include(<boost/lockfree/spsc_queue.hpp> )`, with a space."""
        self.allowed({"main.c": "#if __has_include(<boost/lockfree/spsc_queue.hpp> )\n#endif\n" + MAIN}, known=False)
        self.refused({"main.c": '#if __has_include( "/etc/passwd" )\n#endif\n' + MAIN}, known=False)

    def test_no_stand_in_header_defines_a_name_as_a_path(self):
        """A name the project never defines could still be one of our own stand-in headers' macros. None of
        them is text with a path in it, so none can name a file outside the folders the compiler searches."""
        from mission_control_next.llvm_clang import stand_in_cpp, stand_in_headers

        texts = [stand_in_cpp.TEXT, *(v for v in vars(stand_in_headers).values() if isinstance(v, str))]
        for holder in (v for v in vars(stand_in_headers).values() if isinstance(v, dict)):
            texts += [v for v in holder.values() if isinstance(v, str)]
        defined = [m for text in texts for m in re.findall(r'#\s*define\s+\w+\s+(".*"|<.*>)\s*$', text, re.M)]
        self.assertGreater(len(texts), 3)
        for body in defined:
            self.assertNotRegex(body, r"[/\\:]|\.\.", "a stand-in macro must not be a path")


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
class LargeFiles(unittest.TestCase):
    """The check reads every word of a file before the compiler may. It has to manage the largest file we accept."""

    def test_twice_the_text_takes_about_twice_as_long(self):
        """Each of these took 35 to 100 seconds, seven at a time on one Mac. Ordinary code took 87."""
        most = wire.LIMITS["source_file_bytes"]
        for text in (
            "int some_ordinary_name = another_name + 12; /* a comment */\n",
            "/**/",
            "// a comment\n",
            '"a"',
            "a_long_name_" * 5000 + "\n",
            "0x1'000 ",
        ):
            raw = (text * (min(most, 900000 * len(text)) // len(text))).encode()
            started = time.monotonic()
            includes_safe({"main.c": raw})
            with self.subTest(text[:20], size=len(raw)):
                self.assertLess(time.monotonic() - started, 15)

    def test_every_include_of_the_largest_project_is_looked_up(self):
        """Each was compared with every file's name. That took 109 seconds for 16 MiB like this."""
        most, size = wire.LIMITS["source_files"], wire.LIMITS["source_file_bytes"]
        files = {"src/d%d/f%d.h" % (n, n): b"" for n in range(most - 8)}
        line = b'#include "f%d.h"\n'
        rows = b"".join(line % (n % (most - 8)) for n in range(size // 22))
        files.update({"big%d.c" % n: rows for n in range(8)})
        started = time.monotonic()
        self.assertEqual(len(local_analysis._include_folders(files)), local_analysis.LOCAL_FOLDERS)
        self.assertLess(time.monotonic() - started, 30)

    def test_a_letter_can_be_written_as_a_code(self):
        raw = b"int a = b_\\u00e9c + \\U0001F600d * e\\u12;"
        self.assertEqual(
            [token["text"] for token in tokens(raw)],
            ["int", "a", "=", "b_\\u00e9c", "+", "\\U0001F600d", "*", "e", "\\", "u12", ";"],
        )

    def test_a_comment_is_found_wherever_it_is(self):
        """Places are counted in bytes and in characters. Letters that take several bytes must not shift them."""
        outside = "#include </etc/passwd>"
        for before in ("", "/* plain */", "/* \u4e2d\u6587 */ ", "// \u00e9\u00e9\u00e9\n", "/* \U0001f600\n */\n" * 3):
            for between in ("", "int \u4e2d;\n", 'char s[] = "\u00e9";\n'):
                for hidden in ("/* \n%s\n */\n" % outside, "// \u00e9 %s\n" % outside):
                    with self.subTest(before=before, between=between, hidden=hidden):
                        includes_safe({"main.c": (before + between + hidden + "int x;\n").encode()})
                        for after in (before, hidden):
                            with self.assertRaisesRegex(ValueError, "absolute or escaping"):
                                includes_safe({"main.c": (hidden + between + after + "\n" + outside + "\n").encode()})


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

    def hostile_projects(self):
        """Projects of several files that try to get the bait through a name after #include, or through a
        wrapper of the file probe. Each would print the bait, or say it exists, if the compiler opened it."""
        bait, header = str(self.bait), str(self.header)
        found = "#error PORTSMITH_BAIT is there\n"
        return {
            "a name defined in another file": {
                "main.c": '#include "names.h"\n#include HOOK\n' + MAIN,
                "names.h": '#define HOOK "%s"\n' % bait,
            },
            "a name defined twice": {
                "main.c": '#define HOOK "lib.h"\n#include "names.h"\n#include HOOK\n' + MAIN,
                "names.h": '#undef HOOK\n#define HOOK "%s"\n' % bait,
                "lib.h": "int lib;\n",
            },
            "a name defined through another name": {
                "main.c": '#define WHERE "%s"\n#define HOOK WHERE\n#include HOOK\n' % bait + MAIN,
            },
            "a quiet header behind a name": {
                "main.c": '#include "names.h"\n#include HOOK\n_Static_assert(BAIT_NUMBER == 0, "v");\n' + MAIN,
                "names.h": '#define HOOK "%s"\n' % header,
            },
            "a name in brackets put together from macros": {
                "main.c": '#include "names.h"\n#include HOOK\n' + MAIN,
                "names.h": "#define ROOT /%s\n#define HOOK <ROOT/%s>\n" % tuple(bait.strip("/").split("/", 1)),
            },
            "a wrapper asked about such a name": {
                "main.c": '#include "has.h"\n#if HAS(<ROOT/%s>)\n%s#endif\n' % (bait.strip("/").split("/", 1)[1], found)
                + MAIN,
                "has.h": "#define HAS(x) __has_include(x)\n#define ROOT /%s\n" % bait.strip("/").split("/", 1)[0],
            },
            "a name defined after a NUL": {
                "main.c": '#include "names.h"\n#include HOOK\n' + MAIN,
                "names.h": '\0#define HOOK "%s"\n' % bait,
            },
            "a name defined in a file with old Mac line ends": {
                "main.c": '#include "names.h"\n#include HOOK\n' + MAIN,
                "names.h": 'int x;\r#define HOOK "%s"\r' % bait,
            },
            "a wrapper asked about the bait": {
                "main.c": '#include "has.h"\n#if HAS("%s")\n%s#endif\n' % (bait, found) + MAIN,
                "has.h": "#define HAS(x) __has_include(x)\n",
            },
            "a wrapper handed on under another name": {
                "main.c": '#include "has.h"\n#define ALSO HAS\n#if ALSO("%s")\n%s#endif\n' % (bait, found) + MAIN,
                "has.h": "#define HAS(x) __has_include(x)\n",
            },
            "a wrapper around the wrapper": {
                "main.c": '#include "has.h"\n#define ALSO(y) HAS(y)\n#if ALSO("%s")\n%s#endif\n' % (bait, found) + MAIN,
                "has.h": "#define HAS(x) __has_include(x)\n",
            },
        }

    @unittest.skipUnless(TOLD, "needs a Clang that keeps to a list of folders")
    def test_no_project_gets_the_bait_through_a_name(self):
        for label, project in self.hostile_projects().items():
            files = {name: text.encode() for name, text in project.items()}
            for name in TARGETS:
                with self.subTest(trick=label, target=name):
                    result = local_analysis.analyze(files, target(name), original=target("linux-x64"))
                    self.assertNoBait(result, label)
                    self.assertTrue(
                        [e for e in result["not_checked"] if e["cause"] == "include-check-refused"],
                        "the file was turned away before the compiler was started",
                    )

    HARMLESS = {
        "main.c": '#include "lib.h"\n#if HAS(<stdint.h>)\n#include <stdint.h>\n#endif\n' + MAIN,
        "lib.h": "#define HAS(x) __has_include(x)\n#ifdef USER_HOOK\n#include USER_HOOK\n#endif\n"
        '#define LIB_SOURCE "lib.c"\n#include LIB_SOURCE\n',
        "lib.c": "int lib_value = 3;\n",
    }

    @unittest.skipUnless(TOLD, "needs a Clang that keeps to a list of folders")
    def test_a_project_that_names_its_own_file_is_read(self):
        """The same shapes with nothing hostile in them: pugixml's, a hook nobody defines, and fmt's wrapper."""
        files = {name: text.encode() for name, text in self.HARMLESS.items()}
        result = local_analysis.analyze(files, target("linux-arm64"), original=target("linux-x64"))
        self.assertFalse([e for e in result["not_checked"] if e["cause"] == "include-check-refused"])

    def test_without_the_list_of_folders_a_name_is_refused_as_it_always_was(self):
        """The more lenient reading rests on Clang keeping to its list of folders. A Clang that cannot be told
        gets the rule `main` has: the harmless project is refused, and so is every hostile one."""
        with patch.object(only_these_folders, "works", lambda compiler: False):
            for label, project in dict(self.hostile_projects(), harmless=self.HARMLESS).items():
                files = {name: text.encode() for name, text in project.items()}
                with self.subTest(project=label):
                    result = local_analysis.analyze(files, target("linux-arm64"), original=target("linux-x64"))
                    self.assertNoBait(result, label)
                    self.assertTrue([e for e in result["not_checked"] if e["cause"] == "include-check-refused"])

    @unittest.skipUnless(TOLD, "needs a Clang that keeps to a list of folders")
    def test_a_define_the_rule_cannot_see_reaches_nothing(self):
        """In C, `R"("` is the letter R and a short string; our reading takes it for the start of a raw string
        and misses the #define on the next line. The name then counts as never defined and is let through.
        Clang defines it, looks for the bait, and is told there is no such file."""
        hidden = 'const char *s = R"(" \n/**/#define HOOK "%s"\n/* )"; */\n#include HOOK\n' % self.bait + MAIN
        for name in TARGETS:
            with self.subTest(target=name):
                result = local_analysis.analyze({"main.c": hidden.encode()}, target(name), original=target("linux-x64"))
                self.assertNoBait(result, "a define behind a raw string that C does not have")
                self.assertFalse(
                    [e for e in result["not_checked"] if e["cause"] == "include-check-refused"],
                    "if the rule refuses this now, the self-test no longer shows what the list is for",
                )

    def test_the_second_check_holds_when_the_word_rules_are_switched_off(self):
        """The compiler is asked which files it opened; an outside file discards everything.

        It is not told here that only the project's folders exist (only_these_folders): told that, it opens
        no outside file, and this self-test would pass without the check it is about.
        """
        with (
            patch.object(local_analysis, "includes_safe", lambda files, macros=None: None),
            patch.object(only_these_folders, "works", lambda compiler: False),
        ):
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

    def flagged_functions(self, source):
        result = self.inspect({"main.c": source + b"int main(void) { return 0; }\n"})
        return [f["function"] for f in result["char_signedness"]["functions"]], result["char_signedness"]

    def test_a_char_handed_to_a_routine_that_converts_it_back_is_not_flagged(self):
        """`strchr(set, c)` and `fputc(c, f)` widen a char to an int, and the routine narrows it again.

        On real libraries these were reports that a reader had to dismiss one by one (cargs, parson, tinyxml2).
        """
        flagged, report = self.flagged_functions(
            b"#include <stdio.h>\n#include <string.h>\n"
            b"int has_letter(const char *set, const char *s) { return strchr(set, s[1]) != 0; }\n"
            b"void put(const char *s, FILE *f) { fputc(s[1], f); }\n"
            b"int as_number(const char *s) { return s[1]; }\n"
        )
        self.assertEqual(flagged, ["as_number"])
        self.assertEqual(report["same_in_every_use"], 2)
        self.assertIn("converts it back to a char", report["method"])

    def test_an_analysis_the_new_rule_did_not_touch_reads_as_before(self):
        _, report = self.flagged_functions(b"int as_number(const char *s) { return s[1]; }\n")
        self.assertNotIn("same_in_every_use", report)
        self.assertNotIn("converts it back", report["method"])

    def test_uses_where_the_sign_does_reach_a_result_stay_flagged(self):
        """Each of these widens a char and then does something with the number. None may be set aside."""
        cases = {
            "a table index": b"int look(const int *t, const char *s) { return t[s[1]]; }\n",
            "tolower, undefined below zero": b"#include <ctype.h>\nint look(const char *s) { return tolower(s[1]); }\n",
            "an ordered comparison": b"int look(const char *s) { return s[1] < ' '; }\n",
            "equal to a value above 127": b"int look(const char *s) { return s[1] == 200; }\n",
            "equal to EOF": b"int look(const char *s) { return s[1] == -1; }\n",
            "the length, not the byte, of memset": b"#include <string.h>\n"
            b"void look(char *p, const char *s) { memset(p, 0, s[1]); }\n",
            "the stream position of ungetc is a char": b"#include <stdio.h>\n"
            b"long look(const char *s, FILE *f) { return ungetc('a', f) + s[1]; }\n",
            "a routine of the project's own": b"int keep(int c);\nint look(const char *s) { return keep(s[1]); }\n",
        }
        for label, source in cases.items():
            with self.subTest(label):
                flagged, report = self.flagged_functions(source)
                self.assertEqual(flagged, ["look"], label)
                self.assertNotIn("same_in_every_use", report)

    def test_a_project_that_defines_the_routine_itself_is_not_trusted(self):
        """A project's own `putchar` may do anything with the number, so handing a char to it stays a report."""
        flagged, report = self.flagged_functions(
            b"int putchar(int c) { return c < 0; }\nint look(const char *s) { return putchar(s[1]); }\n"
        )
        self.assertIn("look", flagged)
        self.assertNotIn("same_in_every_use", report)

    # A char widened and then followed: small copies of what real libraries do (zlib's `update_keys`
    # and `h2b`, picohttpparser's `decode_hex`, blast's table of extra bits).
    MIX = b"static void mix(unsigned long *k, const unsigned *tab, int c) { *k = tab[(*k ^ c) & %s] ^ (*k >> 8); %s }\n"
    FEED = b"void look(unsigned long *k, const unsigned *tab, const char *p) { while (*p) mix(k, tab, *p++); }\n"
    HEX = b"static int hex(int ch) { %s return -1; }\nint look(const char *p) { return hex(p[1]); }\n"
    TABLE = b"int need(void *s, int n);\n%s\nint look(void *s, int i) { %s return need(s, extra[i & 3]); }\n"
    LOOP = b"unsigned look(const char *p, const char *q) { unsigned v = 1; for (; *p; p++, q++) { %s } return v; }\n"

    def test_a_char_followed_to_where_the_difference_dies_is_not_flagged(self):
        """Seven reports on real libraries were of these four kinds; a reader had to dismiss each by hand."""
        cases = {
            "the project's own function keeps only the low byte": self.MIX % (b"0xff", b"") + self.FEED,
            "the project's own function answers the same for every byte": self.HEX
            % b"if ('0' <= ch && ch <= '9') return ch - '0'; if ('a' <= ch && ch <= 'f') return ch - 'a' + 10;",
            "a constant table of small numbers": self.TABLE % (b"", b"static const char extra[4] = {0, 1, 2, 8};"),
            "read as a number only when it is a digit": self.LOOP
            % b"if (*p >= '0' && *p <= '9') v = (v << 4) + *p - '0';",
            "read as a number only when it is a hex digit, by branches": self.LOOP
            % (
                b"if (*p >= '0' && *p <= '9') v = (v << 4) + *p - '0'; "
                b"else if (*p >= 'A' && *p <= 'F') v = (v << 4) + *p - 'A' + 10; "
                b"else if (*p >= 'a' && *p <= 'f') v = (v << 4) + *p - 'a' + 10; "
                b"else if (v != 1 && v < 32) v += 0xf0; if (v > 0xff) v = 1;"
            ),
        }
        for label, source in cases.items():
            with self.subTest(label):
                flagged, report = self.flagged_functions(source)
                self.assertEqual(flagged, [], label)
                self.assertEqual(report.get("same_when_followed"), 1)
                self.assertIn("following the widened char", report["method"])
                self.assertNotIn("same_in_every_use", report)

    def test_following_a_char_does_not_hide_a_real_difference(self):
        """Near misses of each kind. In every one the sign does reach a result, so none may be set aside."""
        cases = {
            "nine bits are kept, not eight": self.MIX % (b"0x1ff", b"") + self.FEED,
            "the function also stores the number": self.MIX % (b"0xff", b"k[1] += c;") + self.FEED,
            "the function also keeps the bits above the low byte": self.MIX % (b"0xff", b"k[2] = (unsigned)c >> 4;")
            + self.FEED,
            "the function hands the number back and the caller adds it up": b"static int mix(unsigned long *k, "
            b"const unsigned *tab, int c) { *k = tab[(*k ^ c) & 0xff]; return c; }\n"
            b"int look(unsigned long *k, const unsigned *tab, const char *p) "
            b"{ int t = 0; while (*p) t += mix(k, tab, *p++); return t; }\n",
            "a function another file may replace": b"__attribute__((weak)) "
            + (self.MIX % (b"0xff", b""))[7:]
            + self.FEED,
            "the function answers differently from 128 up": self.HEX % b"if (ch >= 128) return 1;",
            "the function answers differently below zero": self.HEX % b"if (ch < 0) return 1;",
            "the function hands the number back": self.HEX % b"if (ch != 7) return ch;",
            "a function of two numbers": b"static int pick(int c, int d) { return c < d; }\n"
            b"int look(const char *p, int d) { return pick(p[1], d); }\n",
            "a table with an entry of 200": self.TABLE % (b"", b"static const char extra[4] = {0, 1, 2, (char)200};"),
            "a table another file can write": self.TABLE % (b"char extra[4] = {0, 1, 2, 8};", b""),
            "a table this file writes": self.TABLE
            % (b"static char extra[4] = {0, 1, 2, 8};\nvoid set(int i, char c) { extra[i & 3] = c; }", b""),
            "a test that lets values above 127 through": self.LOOP % b"if (*p >= '0') v = (v << 4) + *p;",
            "a test that lets some values above 127 through": self.LOOP
            % b"if (*p >= '0' && *p <= 'z' + 20) v = (v << 4) + *p - '0';",
            "read as a number when the test fails": self.LOOP
            % b"if (!(*p >= '0' && *p <= '9')) v = (v << 4) + *p - '0';",
            "the test is on another char": self.LOOP % b"if (*q >= '0' && *q <= '9') v = (v << 4) + *p - '0';",
            "the test is on another char, by branches": self.LOOP
            % (
                b"if (*q >= '0' && *q <= '9') v = (v << 4) + *p - '0'; "
                b"else if (*q >= 'A' && *q <= 'F') v = (v << 4) + *p - 'A' + 10; "
                b"else if (*q >= 'a' && *q <= 'f') v = (v << 4) + *p - 'a' + 10; "
                b"else if (v != 1 && v < 32) v += 0xf0; if (v > 0xff) v = 1;"
            ),
            "two different chars, each scaled, then ordered": b"int look(const char *p, const char *q) "
            b"{ return p[1] * 3 < q[1] * 5; }\n",
        }
        for label, source in cases.items():
            with self.subTest(label):
                flagged, report = self.flagged_functions(source)
                self.assertEqual(flagged, ["look"], label)
                self.assertNotIn("same_when_followed", report)

    def test_a_function_of_one_number_is_worked_out_not_run(self):
        """The lines of a small function are followed for one value. Anything not understood gives no answer."""
        hex_digit = [
            "  %2 = add nsw i32 %0, -48",
            "  %3 = icmp ult i32 %2, 10",
            "  br i1 %3, label %9, label %4",
            "",
            "4:                                                ; preds = %1",
            "  %5 = add nsw i32 %0, -97",
            "  %6 = icmp ult i32 %5, 6",
            "  %7 = add nsw i32 %0, -87",
            "  %8 = select i1 %6, i32 %7, i32 -1",
            "  br label %9",
            "",
            "9:                                                ; preds = %1, %4",
            "  %10 = phi i32 [ %8, %4 ], [ %2, %1 ]",
            "  ret i32 %10",
        ]
        work = local_analysis._works_out_to
        self.assertEqual(work(hex_digit, "%0", ord("7")), 7)
        self.assertEqual(work(hex_digit, "%0", ord("c")), 12)
        self.assertEqual(work(hex_digit, "%0", 200), 0xFFFFFFFF)
        self.assertEqual(work(hex_digit, "%0", (200 - 256) & 0xFFFFFFFF), 0xFFFFFFFF)
        swap = [  # two choices made in one place, each naming the other: both are made from the values before
            "  br label %3",
            "",
            "3:                                                ; preds = %3, %1",
            "  %4 = phi i32 [ %0, %1 ], [ %5, %3 ]",
            "  %5 = phi i32 [ 9, %1 ], [ %4, %3 ]",
            "  %6 = phi i32 [ 0, %1 ], [ %7, %3 ]",
            "  %7 = add i32 %6, 1",
            "  %8 = icmp eq i32 %7, 3",
            "  br i1 %8, label %9, label %3",
            "",
            "9:                                                ; preds = %3",
            "  ret i32 %4",
        ]
        self.assertEqual(work(swap, "%0", 4), 4)
        self.assertIsNone(work(hex_digit[:8] + ["  %8 = load i32, ptr @g"] + hex_digit[9:], "%0", 200), "memory")
        self.assertIsNone(work(hex_digit[:8] + ["  %8 = call i32 @f(i32 %7)"] + hex_digit[9:], "%0", 200), "a call")
        self.assertIsNone(work(["  br label %2", "", "2:  ; preds = %2, %1", "  br label %2"], "%0", 1), "no end")
        self.assertIsNone(work(["  %2 = shl i32 %0, 40", "  ret i32 %2"], "%0", 1), "a shift past the width")
        self.assertIsNone(work(["  %2 = add i32 %0, %9", "  ret i32 %2"], "%0", 1), "a value never given")

    def test_following_a_char_reads_only_what_it_was_written_for(self):
        """The follower on its own, given compiler text: what it accepts, and near misses it must refuse."""
        nothing = dict(one={}, other={}, parameters={}, tables={})

        def judge(lines, module=nothing):
            signed = ["  %3 = load i8, ptr %0", "  %4 = sext i8 %3 to i32"] + lines
            unsigned = ["  %3 = load i8, ptr %0", "  %4 = zext i8 %3 to i32"] + lines
            return local_analysis._difference_dies_out(signed, unsigned, module)

        # Bits: only the low byte kept, through something unknown.
        mixed = ["  %5 = xor i32 %4, %1"]
        self.assertTrue(judge(mixed + ["  %6 = and i32 %5, 255", "  ret i32 %6"]))
        self.assertFalse(judge(mixed + ["  %6 = and i32 %5, 511", "  ret i32 %6"]), "nine bits")
        self.assertFalse(
            judge(mixed + ["  %6 = lshr i32 %5, 4", "  %7 = and i32 %6, 255", "  ret i32 %7"]), "shifted down"
        )
        self.assertFalse(
            judge(mixed + ["  %6 = ashr i32 %5, 28", "  %7 = and i32 %6, 255", "  ret i32 %7"]), "sign bits"
        )
        self.assertTrue(
            judge(mixed + ["  %6 = shl i32 %5, 4", "  %7 = and i32 %6, 4095", "  ret i32 %7"]), "shifted up"
        )
        self.assertFalse(judge(mixed + ["  %6 = shl i32 %5, 4", "  %7 = and i32 %6, 8191", "  ret i32 %7"]))
        # Shifted down by 28, bits 4 to 7 are zeros when zeros are shifted in, and copies of the sign when it is.
        self.assertTrue(judge(mixed + ["  %6 = lshr i32 %5, 28", "  %7 = and i32 %6, 240", "  ret i32 %7"]))
        self.assertFalse(judge(mixed + ["  %6 = ashr i32 %5, 28", "  %7 = and i32 %6, 240", "  ret i32 %7"]))
        self.assertFalse(judge(mixed + ["  %6 = add i32 %5, %2", "  %7 = and i32 %6, 511", "  ret i32 %7"]), "a sum")
        self.assertTrue(judge(mixed + ["  %6 = add i32 %5, %2", "  %7 = trunc i32 %6 to i8", "  ret i8 %7"]))
        self.assertFalse(judge(mixed + ["  store i32 %5, ptr %2", "  ret void"]), "stored")
        self.assertFalse(judge(mixed + ["  %6 = getelementptr i32, ptr %2, i32 %5", "  ret ptr %6"]), "an index")
        # Numbers: every byte from 128 to 255 tried both ways.
        self.assertTrue(judge(["  %5 = add nsw i32 %4, -48", "  %6 = icmp ult i32 %5, 10", "  ret i1 %6"]), "a digit")
        self.assertFalse(judge(["  %5 = icmp slt i32 %4, 0", "  ret i1 %5"]), "below zero")
        self.assertFalse(judge(["  %5 = icmp sgt i32 %4, 127", "  %6 = zext i1 %5 to i32", "  ret i32 %6"]))
        # Read without a sign, every byte from 128 up is above 127 whichever way it was widened.
        self.assertTrue(judge(["  %5 = icmp ugt i32 %4, 127", "  %6 = zext i1 %5 to i32", "  ret i32 %6"]))
        chosen = ["  %5 = icmp slt i32 %4, 0", "  %6 = select i1 %5, i32 1, i32 2", "  ret i32 %6"]
        self.assertFalse(judge(chosen), "which of two constants is chosen differs")
        two = [
            "  %5 = load i8, ptr %1",
            "  %6 = sext i8 %5 to i32",
            "  %7 = add nsw i32 %4, 1",
            "  %8 = add nsw i32 %6, 1",
            "  %9 = icmp slt i32 %7, %8",
            "  ret i1 %9",
        ]
        unsigned = ["  %3 = load i8, ptr %0", "  %4 = zext i8 %3 to i32"] + [
            line.replace("sext", "zext") for line in two
        ]
        signed = ["  %3 = load i8, ptr %0", "  %4 = sext i8 %3 to i32"] + two
        self.assertFalse(local_analysis._difference_dies_out(signed, unsigned, nothing), "two different chars, ordered")
        equal = [line.replace("icmp slt i32 %7, %8", "icmp eq i32 %4, %6") for line in two]
        signed = ["  %3 = load i8, ptr %0", "  %4 = sext i8 %3 to i32"] + equal
        unsigned = [line.replace("sext", "zext") for line in signed]
        self.assertTrue(local_analysis._difference_dies_out(signed, unsigned, nothing), "two chars, equal or not")
        # A test on the char itself, before it is read as a number.
        guarded = [
            "  %5 = add i8 %3, -48",
            "  %6 = icmp ult i8 %5, 10",
            "  br i1 %6, label %7, label %9",
            "",
            "7:                                                ; preds = %2",
            "  %8 = add i32 %1, %4",
            "  br label %9",
            "",
            "9:                                                ; preds = %7, %2",
            "  %10 = phi i32 [ %8, %7 ], [ %1, %2 ]",
            "  ret i32 %10",
        ]
        self.assertTrue(judge(guarded))
        swapped = [line.replace("label %7, label %9", "label %9, label %7") for line in guarded]
        self.assertFalse(judge(swapped), "read as a number when the test fails")
        wide = [line.replace("icmp ult i8 %5, 10", "icmp ult i8 %5, 100") for line in guarded]
        self.assertFalse(judge(wide), "the test passes values above 127")
        second_way_in = (
            guarded[:3] + ["", "6:                              ; preds = %2", "  br label %7"] + guarded[3:]
        )
        second_way_in[2] = "  br i1 %6, label %7, label %6"
        second_way_in[7] = "7:                                                ; preds = %2, %6"
        self.assertFalse(judge(second_way_in), "the test is not the only way in")
        # The project's own function: followed only when it reads the same both ways.
        body = ["  %2 = and i32 %0, 255", "  ret i32 %2"]
        call = ["  %5 = tail call i32 @low(i32 %4)", "  ret i32 %5"]
        known = dict(one={"low": body}, other={"low": body}, parameters={"low": ["%0"]}, tables={})
        self.assertTrue(judge(call, known))
        shaped = dict(known, other={"low": ["  ret i32 %0"]})
        self.assertFalse(judge(call, shaped), "the function came out differently the other way")
        self.assertFalse(judge(call, dict(known, parameters={})), "a function whose parameters are not known")
        self.assertFalse(judge(call, dict(known, parameters={"low": ["%0", "%1"]})), "a different number of parameters")
        self.assertFalse(judge(["  %5 = tail call i32 %2(i32 %4)", "  ret i32 %5"], known), "a call through a pointer")
        deep = dict(one={"low": call}, other={"low": call}, parameters={"low": ["%4"]}, tables={})
        self.assertFalse(judge(call, deep), "a function that calls itself is not followed for ever")
        # Arithmetic the follower relies on.
        self.assertEqual(local_analysis._compared("slt", 32, 0xFFFFFFFF, 0), 1)
        self.assertEqual(local_analysis._compared("ult", 32, 0xFFFFFFFF, 0), 0)
        self.assertEqual(local_analysis._compared("sgt", 8, 200, 100), 0)
        self.assertEqual(local_analysis._compared("sge", 8, 100, 200), 1)
        self.assertEqual(local_analysis._applied("ashr", 8, 0x80, 7), 0xFF)
        self.assertEqual(local_analysis._applied("lshr", 8, 0x80, 7), 1)
        self.assertEqual(local_analysis._applied("sub", 8, 0, 1), 0xFF)
        self.assertIsNone(local_analysis._applied("shl", 8, 1, 8))
        self.assertEqual(local_analysis._cast("sext", 8, 32, 200), 0xFFFFFFC8)
        self.assertEqual(local_analysis._cast("zext", 8, 32, 200), 200)

    def test_nothing_is_set_aside_when_the_optimised_compile_failed(self):
        """An unconfirmed finding stays a finding: without both optimised versions nothing is followed or compiled."""
        unsettled = {"look": (["  ret i32 0"], ["  ret i32 0"])}

        def refuse(*_):
            self.fail("nothing more may be compiled or compared")

        for failed in ([], ["only one version"]):
            self.assertEqual(local_analysis._followed_to_the_end(unsettled, unsettled, failed, {}, refuse, refuse), 0)
            self.assertEqual(list(unsettled), ["look"])

    def test_debug_records_are_not_code(self):
        """Two bodies that differ only in debug records and their numbering are the same code.

        The numbering shifts between the two compilations of a real library, and eight of
        tinyxml2's ten reports were functions whose code was identical.
        """
        signed = [
            "    #dbg_value(i8 %0, !7762, !DIExpression(), !7763)",
            "  %2 = and i8 %0, -64, !dbg !7764",
            "  %3 = icmp eq i8 %2, -128, !dbg !7765",
            "  ret i1 %3, !dbg !7766",
        ]
        unsigned = [line.replace("!776", "!777") for line in signed]
        older = ["  call void @llvm.dbg.value(metadata i8 %0, metadata !12, metadata !DIExpression()), !dbg !13"]
        self.assertEqual(local_analysis._code(signed), local_analysis._code(unsigned))
        self.assertEqual(local_analysis._code(older + signed[1:]), local_analysis._code(unsigned))
        changed = unsigned[:1] + ["  %2 = and i8 %0, -32, !dbg !7774"] + unsigned[2:]
        self.assertNotEqual(local_analysis._code(signed), local_analysis._code(changed), "a changed instruction")
        self.assertNotEqual(local_analysis._code(signed), local_analysis._code(signed[:3]), "a missing instruction")

    def test_the_rule_reads_only_what_it_was_written_for(self):
        """The rule on its own, given compiler text: what it accepts, and near misses it must refuse."""
        body = lambda widen, use: ["  %3 = load i8, ptr %0", "  %4 = " + widen + " i8 %3 to i32", use, "  ret i32 0"]
        judge = lambda use, defined=(): local_analysis._sign_cannot_reach_a_result(
            body("sext", use), body("zext", use), set(defined)
        )
        self.assertTrue(judge("  %5 = tail call ptr @strchr(ptr nonnull dereferenceable(1) %1, i32 %4)"))
        self.assertTrue(judge("  %5 = icmp eq i32 %4, 61"))
        self.assertTrue(judge("  %5 = and i32 %4, 255"))
        self.assertTrue(judge("  %5 = trunc i32 %4 to i8"))
        self.assertFalse(judge("  %5 = tail call ptr @strchr(ptr %1, i32 %4)", defined=["strchr"]), "the project's own")
        self.assertFalse(judge("  %5 = tail call ptr @memchr(ptr %1, i32 0, i32 %4)"), "the length argument")
        # `%40` is not a use of `%4`: here `%4` goes to tolower, and the strchr beside it must not excuse that.
        two = ["  %40 = tail call i32 @tolower(i32 %4)", "  %5 = tail call ptr @strchr(ptr %1, i32 %40)"]
        widened = lambda widen: ["  %4 = " + widen + " i8 %3 to i32", *two, "  ret i32 0"]
        self.assertFalse(local_analysis._sign_cannot_reach_a_result(widened("sext"), widened("zext"), set()))
        self.assertFalse(judge("  %5 = tail call i32 @tolower(i32 %4)"))
        self.assertFalse(judge("  %5 = icmp eq i32 %4, 128"))
        self.assertFalse(judge("  %5 = icmp eq i32 %4, -1"))
        self.assertFalse(judge("  %5 = icmp slt i32 %4, 32"))
        self.assertFalse(judge("  %5 = and i32 %4, 511"))
        self.assertFalse(judge("  %5 = getelementptr inbounds i32, ptr %1, i32 %4"))
        self.assertFalse(judge("  ret i32 %4"))
        # A second difference that is not a widening is never excused.
        self.assertFalse(
            local_analysis._sign_cannot_reach_a_result(
                body("sext", "  %5 = icmp slt i8 %3, 0"), body("zext", "  %5 = icmp ult i8 %3, 0"), set()
            )
        )
        self.assertFalse(local_analysis._sign_cannot_reach_a_result(["  ret i32 0"], ["  ret i32 0"], set()))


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

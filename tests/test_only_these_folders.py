"""the compiler is told nothing exists but the project's folders, and sticks to it.

the include check reads a project's text before the compiler starts. where it and the compiler read a
line differently, a project could ask whether a file on this computer is there. these self-tests turn
the include check off, and the check of which files were opened, and try to reach a bait file with
the list alone.
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import test_source_inspection as inspection
from mission_control_next.llvm_clang import local_analysis, only_these_folders, translation_symbols

CLANG = shutil.which("clang")
MAIN = inspection.MAIN
TARGETS = inspection.TARGETS
target = inspection.target
THERE = "#error PORTSMITH_BAIT is there\n"


def without_the_switch(value):
    """a result without the switch itself, to compare a reading with the list against one without."""
    if isinstance(value, dict):
        return {key: without_the_switch(item) for key, item in value.items()}
    if isinstance(value, list):
        kept, skip = [], False
        for item in value:
            if skip or item == only_these_folders.SWITCH:
                skip = not skip
                continue
            kept.append(without_the_switch(item))
        return kept
    return value


class TheList(unittest.TestCase):
    """only_these_folders.listing: what the compiler gets handed."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.top = Path(folder.name).resolve()
        for name in ("project/src", "headers"):
            (self.top / name).mkdir(parents=True)

    def names(self, *folders):
        listed = json.loads(only_these_folders.listing(folders))
        self.assertIs(listed["fallthrough"], False, "nothing off the list may be looked for on the computer")
        self.assertIs(listed["use-external-names"], False, "a file keeps the name the source gave it")
        for root in listed["roots"]:
            self.assertEqual(root["type"], "directory-remap")
            self.assertEqual(root["name"], root["external-contents"], "a folder stands for itself and no other")
        return [root["name"] for root in listed["roots"]]

    def test_each_folder_stands_for_itself(self):
        self.assertEqual(
            self.names(self.top / "project", self.top / "headers"),
            sorted([str(self.top / "headers"), str(self.top / "project")]),
        )

    def test_a_folder_inside_another_is_not_listed_twice(self):
        self.assertEqual(self.names(self.top / "project", self.top / "project/src"), [str(self.top / "project")])
        self.assertEqual(self.names(self.top / "project/src", self.top / "project"), [str(self.top / "project")])

    def test_a_folder_whose_name_only_starts_the_same_is_kept(self):
        (self.top / "project-two").mkdir()
        self.assertEqual(len(self.names(self.top / "project", self.top / "project-two")), 2)

    def test_what_is_not_a_folder_here_is_left_out(self):
        (self.top / "a-file").write_text("x")
        self.assertEqual(self.names(self.top / "missing", self.top / "a-file", "relative/name"), [])

    @unittest.skipIf(os.name == "nt", "links need a permission on Windows")
    def test_a_linked_folder_is_listed_by_both_names(self):
        (self.top / "link").symlink_to(self.top / "headers")
        self.assertEqual(self.names(self.top / "link"), sorted([str(self.top / "headers"), str(self.top / "link")]))

    def test_a_saved_command_does_not_name_the_temporary_file(self):
        argv = ["clang", only_these_folders.SWITCH, "/tmp/mc-only-1/only-abc.yaml", "-I", "{source}", "{source}/a.c"]
        self.assertEqual(
            only_these_folders.shown(argv),
            ["clang", only_these_folders.SWITCH, only_these_folders.SHOWN, "-I", "{source}", "{source}/a.c"],
        )
        self.assertEqual(only_these_folders.shown(["clang", "a.c"]), ["clang", "a.c"])


@unittest.skipUnless(CLANG, "needs this computer's Clang")
class ThisCompiler(unittest.TestCase):
    def test_a_clang_new_enough_keeps_to_the_list(self):
        """Clang 14 and later can be told. if ours stops sticking to it, every self-test below would be skipped
        without a word, so this one says so.
        """
        said = subprocess.run([CLANG, "--version"], capture_output=True, text=True).stdout
        version = re.search(r"version (\d+)", said)
        if not version or int(version[1]) < 14:
            self.skipTest("this Clang is older than 14")
        only_these_folders._works.pop(CLANG, None)
        self.assertTrue(only_these_folders.works(CLANG))

    def test_a_compiler_that_cannot_be_started_is_not_told(self):
        self.assertFalse(only_these_folders.works("/nowhere/portsmith-no-such-clang"))
        self.assertEqual(only_these_folders.switches("/nowhere/portsmith-no-such-clang", tempfile.gettempdir()), [])

    def test_a_compiler_that_ignores_the_list_is_not_trusted(self):
        """a compiler that reads the file off the list anyway, or fails for another reason, is used as before."""
        for code in ((0, 0), (1, 1), (1, 0)):
            answers = [(code[0], b"", b""), (code[1], b"", b"")]
            with patch.object(only_these_folders, "capture", side_effect=answers):
                with self.subTest(exit_codes=code):
                    self.assertFalse(only_these_folders._tried("clang"))
        with patch.object(only_these_folders, "capture", side_effect=[(0, b"", b""), (1, b"", b"")]):
            self.assertTrue(only_these_folders._tried("clang"), "found its own header, and not the one off the list")


@unittest.skipUnless(CLANG and only_these_folders.works(CLANG), "needs a Clang that keeps to the list")
class TheListAlone(unittest.TestCase):
    """the real compiler on hostile source, with both older checks off."""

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

    def asks(self):
        """sources that ask whether the bait is there. each got past the include check on 4 Dec 2026, because
        the check and the compiler read one of its lines differently.
        """
        bait = str(self.bait)
        first, rest = bait.strip("/").split("/", 1) if "/" in bait.strip("/") else (bait, "")
        ask = '#if __has_include("%s")\n%s#endif\n' % (bait, THERE)
        return {
            "a comment the compiler does not open after #error": "#error x /*\n" + ask + "int y; /* */\n" + MAIN,
            "the same after #warning": "#warning x /*\n" + ask + "int y; /* */\n" + MAIN,
            "a string left open at the end of a line": 'const char *a = " \n" /* ";\n'
            + ask
            + 'const char *b = " */ "; // "\n'
            + MAIN,
            "a character left open at the end of a line": "int a = ' \n' /* ';\n"
            + ask
            + "int b = ' */ '; // '\n"
            + MAIN,
            "a header name with the start of a comment in it": "#if __has_include(<a/*b>)\n#endif\n"
            + ask
            + "/* */\n"
            + MAIN,
            "a name in brackets put together from macros": "#define ROOT /%s\n#define CHECK __has_include(<ROOT/%s>)\n"
            "#if CHECK\n%s#endif\n" % (first, rest, THERE) + MAIN,
            "a digit separator read as a quote": "int a[] = {0'0'/*'};\n" + ask + "int b = '*/'; // '\n" + MAIN,
            "asked plainly": ask + MAIN,
        }

    def opens(self):
        """sources that try to read the bait."""
        bait = str(self.bait)
        return dict(
            inspection.NothingLeaks.hostile_sources(self),
            **{
                "an include after a NUL": b"\0" + ('#include "%s"\n' % bait + MAIN).encode(),
                "an include behind a raw string that C does not have": (
                    'const char*s = R"(" \n/**/#include "%s"\n/* )"; */\n' % bait + MAIN
                ),
                "an include climbing out of the project": '#include "%s"\n' % ("../" * 40 + bait.lstrip("/")) + MAIN,
                "a pragma that looks at the file's date": '#pragma GCC dependency "%s"\n' % bait + MAIN,
            },
        )

    def assertNoBait(self, result, label):
        text = json.dumps(result)
        for secret in ("PORTSMITH_BAIT", "second bait line", "424242"):
            self.assertNotIn(secret, text, label)

    def read(self, source, name, filename):
        raw = source if isinstance(source, bytes) else source.encode()
        return local_analysis.analyze({filename: raw}, target(name), original=target("linux-x64"))

    def with_the_older_checks_off(self):
        """the include check lets everything through, and nothing's thrown away for the files it opened."""
        off = [
            patch.object(local_analysis, "includes_safe", lambda files, macros=None: None),
            patch.object(local_analysis, "_opened_only_project_files", lambda stderr, *a, **k: stderr),
        ]
        for one in off:
            one.start()
            self.addCleanup(one.stop)

    def test_no_source_learns_whether_the_bait_is_there(self):
        self.with_the_older_checks_off()
        for label, source in self.asks().items():
            for name in TARGETS:
                for filename in ("main.c", "main.cpp"):
                    with self.subTest(trick=label, target=name, file=filename):
                        self.assertNoBait(self.read(source, name, filename), label)

    def test_no_source_reads_the_bait(self):
        self.with_the_older_checks_off()
        for label, source in self.opens().items():
            for name in TARGETS:
                for filename in ("main.c", "main.cpp"):
                    with self.subTest(trick=label, target=name, file=filename):
                        self.assertNoBait(self.read(source, name, filename), label)

    def test_the_same_sources_do_reach_it_when_the_list_is_off_too(self):
        """these self-tests can fail: with all three guards off, the bait is read and found to be there."""
        self.with_the_older_checks_off()
        with patch.object(only_these_folders, "works", lambda compiler: False):
            told = json.dumps(self.read(self.asks()["asked plainly"], "linux-arm64", "main.c"))
            read = json.dumps(self.read(self.opens()["a plain absolute include"], "linux-arm64", "main.c"))
        self.assertIn("PORTSMITH_BAIT is there", told)
        self.assertIn("PORTSMITH_BAIT_SECRET", read)

    def test_with_the_include_check_on_they_ask_in_vain_too(self):
        """as the app runs it: every guard on."""
        for label, source in self.asks().items():
            for filename in ("main.c", "main.cpp"):
                with self.subTest(trick=label, file=filename):
                    self.assertNoBait(self.read(source, "windows-x64", filename), label)


@unittest.skipUnless(CLANG and only_these_folders.works(CLANG), "needs a Clang that keeps to the list")
class HonestCode(unittest.TestCase):
    """the list changes nothing for a project that only asks for its own files and the system's."""

    PROJECT = {
        "src/main.c": '#include <stdio.h>\n#include <string.h>\n#include "../include/lib.h"\n#include "part.h"\n'
        '#if __has_include(<stdint.h>) && __has_include("part.h")\n#include <stdint.h>\n#else\n#error not found\n#endif\n'
        'int main(void){char c = (char)lib_value(); if (c < 0) puts("low"); return (int)strlen(PART) + c;}\n',
        "src/part.h": '#define PART "part"\n',
        "include/lib.h": "int lib_value(void);\n",
        "src/lib.c": '#include "../include/lib.h"\nint lib_value(void){return 200;}\n',
        # a message about this header names it as the source did, "src/../include/odd.h", with the list too.
        "src/other.c": '#include "../include/odd.h"\nint other(void){return 1;}\n',
        "include/odd.h": "#include <portsmith_no_such_header.h>\n",
    }

    def both(self, files, name):
        with_list = local_analysis.analyze(dict(files), target(name), original=target("linux-x64"))
        with patch.object(only_these_folders, "works", lambda compiler: False):
            without = local_analysis.analyze(dict(files), target(name), original=target("linux-x64"))
        said = [note for note in without["limitations"] if note.startswith("This computer's Clang could not be told")]
        self.assertEqual(len(said), 1, "a reading without the list says so, once")
        without["limitations"].remove(said[0])
        return with_list, without

    def test_a_small_project_reads_the_same_with_the_list_and_without(self):
        files = {name: text.encode() for name, text in self.PROJECT.items()}
        for name in TARGETS:
            with self.subTest(target=name):
                with_list, without = self.both(files, name)
                self.assertEqual(without_the_switch(with_list), without)
                self.assertIn("src/../include/odd.h", json.dumps(with_list), "named as the source named it")

    def test_the_bundled_examples_read_the_same(self):
        for example in ("shopping-total.zip", "thermal-drift-cpp.zip"):
            archive = zipfile.ZipFile(inspection.EXAMPLES / example)
            files = {name: archive.read(name) for name in archive.namelist() if not name.endswith("/")}
            for name in TARGETS:
                with self.subTest(example=example, target=name):
                    with_list, without = self.both(files, name)
                    self.assertEqual(without_the_switch(with_list), without)

    def test_every_compiler_command_carries_the_list_and_none_names_its_file(self):
        files = {name: text.encode() for name, text in self.PROJECT.items()}
        result = local_analysis.analyze(files, target("linux-arm64"), original=target("linux-x64"))
        self.assertTrue(result["stages"])
        for stage in result["stages"]:
            at = stage["argv"].index(only_these_folders.SWITCH)
            self.assertEqual(stage["argv"][at + 1], only_these_folders.SHOWN)
        self.assertNotIn("mc-only-", json.dumps(result), "a temporary folder of this computer is not saved")
        self.assertFalse([note for note in result["limitations"] if "could not be told" in note])

    def test_every_reading_is_given_the_list(self):
        """the syntax reading, the plain-char check, the bug check and the comparison of the two computers."""
        files = {name: text.encode() for name, text in self.PROJECT.items()}
        seen = []
        real = local_analysis.capture

        def watched(argv, **more):
            listed = None
            if only_these_folders.SWITCH in argv:  # the list's in a temp folder: read it while it's there
                listed = json.loads(Path(argv[argv.index(only_these_folders.SWITCH) + 1]).read_text())
            seen.append((list(argv), listed))
            return real(argv, **more)

        with patch.object(local_analysis, "capture", watched):
            local_analysis.analyze(files, target("linux-arm64"), original=target("linux-x64"))
        reads = [(argv, listed) for argv, listed in seen if any(str(part).endswith((".c", ".cpp")) for part in argv)]
        kinds = {
            "syntax": [r for r in reads if "-fsyntax-only" in r[0] and "-fno-caret-diagnostics" not in r[0]],
            "plain char": [r for r in reads if "-emit-llvm" in r[0]],
            "bug check": [r for r in reads if "--analyze" in r[0]],
            "two computers": [r for r in reads if "-fno-caret-diagnostics" in r[0]],
        }
        for kind, commands in kinds.items():
            with self.subTest(reading=kind):
                self.assertTrue(commands, "this reading ran")
                for _, listed in commands:
                    self.assertIsNotNone(listed, "the command carries the list")
                    self.assertIs(listed["fallthrough"], False)
                    self.assertTrue(listed["roots"])


@unittest.skipUnless(CLANG and only_these_folders.works(CLANG), "needs a Clang that keeps to the list")
class TheIdentifierCheck(unittest.TestCase):
    """the check of names used for translations parses the project too, and nothing looks at what it opened."""

    ORDINARY = {
        "main.c": b'#include <stdio.h>\n#include "lib.h"\nint main(void){return lib + 1;}\n',
        "lib.h": b"int lib;\n",
    }

    @classmethod
    def setUpClass(cls):
        # asked without the list: with it, a list that hid the project would make this check "not available",
        # and every self-test here would be skipped without a word.
        with patch.object(only_these_folders, "works", lambda compiler: False):
            if not translation_symbols.analyze(dict(cls.ORDINARY)).get("available"):
                raise unittest.SkipTest("the identifier check is not available on this computer")
        cls.folder = tempfile.TemporaryDirectory()
        cls.bait = Path(cls.folder.name).resolve() / "secret.h"
        cls.bait.write_text("int PORTSMITH_BAIT_NAME = 12345;\n#define PORTSMITH_BAIT_MACRO 7\n")

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def names(self, text):
        return json.dumps(translation_symbols.analyze({"main.c": text.encode(), "lib.h": b"int lib;\n"}))

    def test_a_hidden_include_does_not_tell_which_names_the_file_has(self):
        """on 4 Dec 2026 the answer named the outside file's variable as one declared elsewhere, and its macro
        as one that was expanded: enough to ask a file, name by name, what it declares.
        """
        source = (
            '#warning x /*\n#include "%s"\nint y; /* */\n'
            "int main(void){return PORTSMITH_BAIT_NAME + PORTSMITH_BAIT_MACRO;}\n" % self.bait
        )
        answer = self.names(source)
        self.assertNotIn("external:c:@PORTSMITH_BAIT_NAME", answer)
        self.assertNotIn('"name": "PORTSMITH_BAIT_MACRO"', answer)

    def test_a_hidden_question_is_answered_no(self):
        source = (
            '#warning x /*\n#if __has_include("%s")\nint PORTSMITH_BAIT_is_there;\n#endif\nint y; /* */\n'
            "int main(void){return 0;}\n" % self.bait
        )
        self.assertNotIn("PORTSMITH_BAIT_is_there", self.names(source))

    def test_both_do_get_through_when_the_list_is_off(self):
        """these self-tests can fail."""
        with patch.object(only_these_folders, "works", lambda compiler: False):
            self.assertIn(
                "PORTSMITH_BAIT_is_there",
                self.names(
                    '#warning x /*\n#if __has_include("%s")\nint PORTSMITH_BAIT_is_there;\n#endif\nint y; /* */\n'
                    "int main(void){return 0;}\n" % self.bait
                ),
            )

    def test_honest_code_gets_the_same_answer(self):
        with_list = translation_symbols.analyze(dict(self.ORDINARY))
        with patch.object(only_these_folders, "works", lambda compiler: False):
            without = translation_symbols.analyze(dict(self.ORDINARY))
        self.assertTrue(with_list["available"])
        self.assertEqual(with_list, without)


if __name__ == "__main__":
    unittest.main()

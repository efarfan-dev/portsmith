"""The before-build analysis on code shaped like real libraries.

The local analysis reads a project with Clang for the target machine. This computer has no system
headers for that machine, so a missing <stdio.h> used to be reported as a problem in the project.
These self-tests hold the line from both sides: what this computer cannot check is reported as
"not checked here" and never as a finding, and a real finding is never hidden along with it.
Each small project below copies a shape we met in the nineteen trial libraries (docs/clang-analysis.md).
"""

import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from test_far_away_names import Watched

from mission_control_next.github import wire
from mission_control_next.llvm_clang import local_analysis, only_these_folders, reported_paths

TARGETS = ("linux-arm64", "windows-x64", "macos-arm64")


def analyze(files, platform="linux-arm64"):
    encoded = {name: text.encode() if isinstance(text, str) else text for name, text in files.items()}
    return local_analysis.analyze(encoded, wire.PLATFORMS[platform])


def findings_at(result, path):
    return [f for f in result["findings"] if f["path"] == path]


def missing_header_findings(result):
    return [f for f in result["findings"] if "file not found" in f["message"]]


# A function whose result really does depend on whether plain char is signed: a byte of 200 is
# -56 on one machine and 200 on another. This is the planted defect the analysis must keep finding.
SIGN_DEPENDENT = "int delta(char c) { return c / 4; }\n"


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
class ANameChosenByTheUpload(unittest.TestCase):
    """ "#line" lets a file choose the name in Clang's messages. On Windows that name can be another computer."""

    # Each line gives a message from a different part of the analysis.
    BODY = (
        "#include <string.h>\n#include <stdio.h>\nint f(char c) { return c < 0; }\nint delta(char c) { return c / 4; }\n"
        'int g(void) { int a[2]; return a[0] + a[5]; }\nvoid h(size_t n) { printf("%lu", n); }\n'
        "long k(void) { long x = 1L << 40; return x; }\nint m(int *p) { if (!p) return *p; return 0; }\n"
    )
    PLAIN = "int f(char c) { return c / 4; }\nint m(int *p) { if (!p) return *p; return 0; }\n"

    def test_it_is_never_looked_for(self):
        names = (
            "//evil.invalid/share/a.c",
            "\\\\\\\\evil.invalid\\\\share\\\\a.c",
            "/\\\\evil.invalid/share/a.c",
            "/??/UNC/evil.invalid/a.c",
        )
        forms = ('#line 5 "%s"\n', '# 5 "%s"\n', '# 5 "%s" 1\n', '#define N "%s"\n#line 5 N\n')
        pairs = (("linux-x64", "windows-x64"), ("linux-x64", "linux-arm64"))
        asked, real = set(), reported_paths.far

        def far(whole, *rest):
            answer = real(whole, *rest)
            if "evil.invalid" in whole:
                asked.add((sys._getframe(2).f_code.co_name, answer))
            return answer

        for name in names:
            for form in forms:
                for body in (self.BODY, self.PLAIN):
                    for suffix, (original, target) in zip(("c", "cpp"), pairs):
                        files = {"a." + suffix: (form % name + body).encode()}
                        with self.subTest(name, form=form, suffix=suffix), patch.object(reported_paths, "far", far):
                            with Watched() as watched:
                                result = local_analysis.analyze(
                                    files, wire.PLATFORMS[target], original=wire.PLATFORMS[original]
                                )
                            self.assertEqual([path for path in watched.far if not self.inside(path)], [])
                            self.assertNotIn("evil.invalid", json.dumps(result["findings"]))
        # It has to get this far, or the test would pass without testing anything.
        self.assertLessEqual({("_opened_only_project_files", True), ("_place", True), ("read_one", True)}, asked)

    @staticmethod
    def inside(path):
        """A name that Clang wrote after our own folder stays there on a Mac or on Linux."""
        return path.startswith("/") and not path.startswith("//") and "mc-static-" in path.split("evil.invalid")[0]

    def test_everything_clang_said_is_thrown_away_with_such_a_name(self):
        """As for any other file outside the project: its words must not be kept or shown."""
        with tempfile.TemporaryDirectory() as made:
            root = Path(made).resolve()
            (root / "a.c").write_text("int a;\n", encoding="utf-8")
            own = str(root / "a.c").encode()
            kept = own + b":1:1: warning: fine\n"
            self.assertEqual(
                local_analysis._opened_only_project_files(b". a.c\n. " + own + b"\n" + kept, root, []), kept
            )
            for line in (
                b". //evil.invalid/share/x.h\n",
                b".. \\\\evil.invalid\\share\\x.h\n",
                b"//evil.invalid/share/a.c:5:1: warning: private words\n",
                b"In file included from //evil.invalid/share/a.c:5:\n",
                b"/??/UNC/evil.invalid/a.c:5:1: warning: private words\n",
            ):
                with self.subTest(line), Watched() as watched:
                    with self.assertRaisesRegex(ValueError, "outside the project"):
                        local_analysis._opened_only_project_files(line + kept, root, [])
                self.assertEqual(watched.far, [])

    def test_an_ordinary_line_directive_changes_nothing(self):
        for line in ("", '#line 1 "a.c"\n', "#line 1\n"):
            with self.subTest(line):
                result = analyze({"a.c": line + SIGN_DEPENDENT})
                self.assertFalse([e for e in result["limitations"] if "outside the project" in e])


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
class RealFindingsAreKept(unittest.TestCase):
    """Moving missing headers out of the findings must not take a real finding with them."""

    def test_an_error_before_the_missing_header_is_still_a_finding(self):
        result = analyze({"main.c": "int broken = ;\n#include <stdio.h>\nint main(void){return 0;}\n"})
        errors = findings_at(result, "main.c")
        self.assertEqual([f["line"] for f in errors], [1], "the real syntax error on line 1 must stay")
        self.assertEqual(missing_header_findings(result), [])
        self.assertEqual([e["header"] for e in result["not_checked"]], ["stdio.h"])

    def test_an_error_in_a_header_found_through_an_include_folder_is_a_finding(self):
        # termcolor and cglm keep their headers in include/ and the build adds -I include.
        files = {
            "lib/include/tc/tc.h": "int tc_value(void);\nint tc_broken = ;\n",
            "lib/src/tc.c": "#include <tc/tc.h>\nint tc_value(void) { return 1; }\n",
        }
        for platform in TARGETS:
            with self.subTest(platform):
                result = analyze(files, platform)
                self.assertEqual([f["line"] for f in findings_at(result, "lib/include/tc/tc.h")], [2])
                self.assertEqual(result["not_checked"], [])

    def test_the_planted_char_defect_is_still_found_behind_an_include_folder(self):
        # Before 2026-11-28 the char and bug checks skipped every file whose header was in a folder.
        files = {
            "p/include/p/p.h": "int delta(char c);\n",
            "p/src/p.c": '#include "p/p.h"\n' + SIGN_DEPENDENT,
        }
        result = analyze(files)
        self.assertIn("p/src/p.c", result["char_signedness"]["checked_files"])
        self.assertIn("delta", [f["function"] for f in result["char_signedness"]["functions"]])
        self.assertTrue([f for f in result["findings"] if f["id"].startswith("signedness-")])

    def test_a_real_error_in_an_included_file_is_reported_through_the_file_that_includes_it(self):
        # base64 compiles lib/arch/*/codec.c, which #includes dec_loop.c; dec_loop.c is not a unit.
        files = {
            "lib/codec.c": 'typedef unsigned char u8;\n#include "dec_loop.c"\nint codec(void) { return loop(0); }\n',
            "lib/dec_loop.c": "static int loop(u8 x) { return x + undeclared_name; }\n",
        }
        result = analyze(files)
        real = findings_at(result, "lib/dec_loop.c")
        self.assertTrue([f for f in real if "undeclared_name" in f["message"]], result["findings"])
        self.assertIn("included-file", [e["cause"] for e in result["not_checked"] if e["path"] == "lib/dec_loop.c"])

    def test_a_file_that_also_compiles_on_its_own_is_still_checked_on_its_own(self):
        # picohttpparser's test.c #includes picohttpparser.c, which is also built by itself. When
        # test.c cannot be read here, picohttpparser.c must still be checked.
        files = {
            "p.c": SIGN_DEPENDENT,
            "test.c": '#include "picotest/picotest.h"\n#include "p.c"\nint main(void){return delta(1);}\n',
        }
        result = analyze(files)
        self.assertIn("p.c", result["char_signedness"]["checked_files"])
        self.assertIn("delta", [f["function"] for f in result["char_signedness"]["functions"]])
        self.assertNotIn("p.c", [e["path"] for e in result["not_checked"]])

    def test_one_refused_file_no_longer_stops_the_rest_of_the_project(self):
        # cxxopts and argh bundle a test framework too large for the include check; the library
        # itself must still be checked, and the refused part reported as not checked.
        files = {
            "lib.c": "int broken = ;\n",
            "test/framework.h": "/* what??/ */\n#define CHECK(x) (x)\n",  # a real trigraph: still refused
            "test/test.c": '#include "framework.h"\nint main(void){return CHECK(0);}\n',
        }
        result = analyze(files)
        self.assertEqual([f["line"] for f in findings_at(result, "lib.c")], [1])
        refused = [e for e in result["not_checked"] if e["cause"] == "include-check-refused"]
        self.assertEqual([(e["path"], e["file"]) for e in refused], [("test/test.c", "test/framework.h")])
        self.assertNotIn("test/test.c", [s["name"].split(": ", 1)[1] for s in result["stages"]])

    def test_a_project_over_the_file_limit_is_read_up_to_the_limit(self):
        """pugixml has 69 source files against a limit of 64, and used to get no analysis at all."""
        files = {"src/part%d.c" % n: "int part%d(void) { return %d; }\n" % (n, n) for n in range(3)}
        files["src/broken.c"] = "int broken = ;\n"
        files.update({"tests/t%d.c" % n: "int t%d(void) { return %d; }\n" % (n, n) for n in range(3)})
        files["examples/demo.c"] = "int also_broken = ;\n"
        with patch.object(local_analysis, "LOCAL_UNITS", 5):
            result = analyze(files)
        self.assertEqual([f["line"] for f in findings_at(result, "src/broken.c")], [1], "its own code is read")
        over = sorted(e["path"] for e in result["not_checked"] if e["cause"] == "over-the-limit")
        # Four files of its own and one of the others fit; the product comes before tests and examples.
        self.assertEqual(over, ["tests/t0.c", "tests/t1.c", "tests/t2.c"])
        self.assertEqual(findings_at(result, "tests/t0.c"), [])
        self.assertTrue(any("8 source files; 5 were read here" in line for line in result["limitations"]))
        self.assertIn("3 are beyond the", result["limitations"][0])
        self.assertIn("of 8 files", result["limitations"][0])
        self.assertFalse(result["target_compiled"], "not every file was compiled, so that is not claimed")

    def test_the_local_checks_take_every_project_the_helper_takes(self):
        self.assertEqual(local_analysis.LOCAL_FILES, wire.SOURCE_FILES)
        self.assertEqual(local_analysis.LOCAL_BYTES, wire.LIMITS["source_bytes"])
        files = {"h%04d.h" % i: b"int x;\n" for i in range(3999)}
        files["main.c"] = b"int main(void) { return 0; }\n"
        refused = "Local analysis is limited to 4000 files / 16 MiB."
        found = local_analysis.analyze(files, wire.PLATFORMS["linux-arm64"])
        self.assertNotIn(refused, " ".join(found["limitations"]))
        self.assertEqual([stage["name"] for stage in found["stages"]][:1], ["Syntax inspection: main.c"])
        files["one_more.h"] = b"\n"
        found = local_analysis.analyze(files, wire.PLATFORMS["linux-arm64"])
        self.assertIn(refused, " ".join(found["limitations"]))

    def test_a_project_only_partly_read_is_not_said_to_be_compiled_for_the_target(self):
        """Only a Linux computer makes the RISC-V object files this claim rests on, so that one step is stood
        in for: each file that passes the syntax check is given an object file of the right kind."""
        import struct
        import sys
        from types import SimpleNamespace

        real = local_analysis.capture
        made = b"\x7fELF\x02\x01" + bytes(10) + struct.pack("<HH", 1, 243) + bytes(60)

        def with_objects(argv, **options):
            if len(argv) > 2 and str(argv[2]).endswith("object_probe.py"):
                Path(argv[argv.index("-o") + 1]).write_bytes(made)
                return 0, b"", b""
            return real(argv, **options)

        files = {"src/part%d.c" % n: "int part%d(void) { return %d; }\n" % (n, n) for n in range(4)}
        linux = SimpleNamespace(platform="linux", executable=sys.executable)
        with patch.object(local_analysis, "sys", linux), patch.object(local_analysis, "capture", with_objects):
            with patch.object(local_analysis, "LOCAL_UNITS", 4):
                whole = analyze(files, "linux-riscv64")
            with patch.object(local_analysis, "LOCAL_UNITS", 3):
                part = analyze(files, "linux-riscv64")
        self.assertEqual(len(whole["objects"]), 4)
        self.assertTrue(whole["target_compiled"], "all four compiled: the project is compiled for the target")
        self.assertEqual(len(part["objects"]), 3)
        self.assertFalse(part["target_compiled"], "three of four files compiled is not the project compiled")

    def test_a_project_within_the_file_limit_is_read_as_before(self):
        files = {"tests/t.c": "int t = ;\n", "src/a.c": "int a = ;\n", "b.c": "int b = ;\n"}
        with patch.object(local_analysis, "LOCAL_UNITS", 3):
            result = analyze(files)
        self.assertEqual([e for e in result["not_checked"] if e["cause"] == "over-the-limit"], [])
        self.assertFalse(any("source files;" in line for line in result["limitations"]))
        # In the order they were uploaded, tests first here: nothing is reordered when nothing is left out.
        names = [s["name"].split(": ", 1)[1] for s in result["stages"] if s["name"].startswith("Syntax inspection")]
        self.assertEqual(names[:3], ["tests/t.c", "src/a.c", "b.c"])

    def test_spliced_macros_no_longer_stop_the_analysis(self):
        # 17 of the 19 trial libraries were refused outright for a backslash at the end of a line.
        files = {"main.c": "#define TWICE(x) \\\n    ((x) + (x))\nint main(void) { return TWICE(1) + ; }\n"}
        result = analyze(files)
        self.assertEqual([f["line"] for f in findings_at(result, "main.c")], [3])

    def test_a_file_that_runs_out_of_time_does_not_stop_the_files_after_it(self):
        # One file over the time or output limit used to end the whole analysis (libhydrogen on
        # Windows: 25 KB of -H lines against a 16 KB limit). Now only that file goes unchecked.
        real = local_analysis.capture

        def slow_on_a(argv, **options):
            if "-fsyntax-only" in argv and Path(argv[-1]).name == "a.c":
                raise ValueError("Application timeout after 15 seconds.")
            return real(argv, **options)

        with patch.object(local_analysis, "capture", slow_on_a):
            result = analyze({"a.c": "int a(void){return 0;}\n", "z.c": "int z = ;\n"})
        self.assertEqual([f["line"] for f in findings_at(result, "z.c")], [1])
        self.assertEqual([(e["path"], e["cause"]) for e in result["not_checked"]], [("a.c", "compiler-limit")])

    def test_a_file_that_includes_itself_by_a_project_name_is_still_a_finding(self):
        # Only a system header's name is excused: on the real machine <windows.h> is found first.
        # A project-only name behaves the same there, so it stays a finding.
        files = {"a.c": '#include "impl/mine.h"\nint a(void){return 0;}\n', "impl/mine.h": "#include <mine.h>\n"}
        result = analyze(files, "windows-x64")
        self.assertTrue(findings_at(result, "impl/mine.h"), result["not_checked"])
        self.assertEqual(result["not_checked"], [])


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
class MissingHeadersAreNotFindings(unittest.TestCase):
    """What this computer cannot check is said plainly, once, and is not called a problem."""

    def test_a_missing_system_header_is_not_checked_here_on_every_target(self):
        for platform in TARGETS:
            with self.subTest(platform):
                result = analyze({"main.c": "#include <stdio.h>\nint main(void){return 0;}\n"}, platform)
                self.assertEqual(result["findings"], [])
                (entry,) = result["not_checked"]
                self.assertEqual(
                    (entry["path"], entry["cause"], entry["header"]), ("main.c", "target-system-header", "stdio.h")
                )
                self.assertIn(platform, entry["reason"])
                summary = result["limitations"][0]
                self.assertTrue(summary.startswith("Not checked here: 1 of 1 files"), summary)
                self.assertIn("not a problem found in the project", summary)
                # The compiler's own words stay in the recorded output for anyone who looks.
                self.assertIn("file not found", result["stages"][0]["stderr"])

    def test_a_project_header_in_a_folder_is_found_rather_than_reported(self):
        files = {"include/cwalk.h": "int cwk(void);\n", "test/t.c": '#include "cwalk.h"\nint cwk(void){return 0;}\n'}
        result = analyze(files, "windows-x64")
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["not_checked"], [])
        self.assertIn("{source}/include", result["stages"][0]["argv"])

    def test_a_folder_that_would_hide_the_system_headers_is_not_searched(self):
        # libhydrogen ships a stdlib.h of its own for WebAssembly builds.
        files = {
            "wasm/include/stdlib.h": "void *malloc(unsigned long);\n",
            "wasm/include/extra.h": "int extra;\n",
            "wasm/libc.c": '#include "extra.h"\nint f(void){return 0;}\n',
            "main.c": "#include <stdlib.h>\nint main(void){return 0;}\n",
        }
        result = analyze(files)
        self.assertNotIn("{source}/wasm/include", result["stages"][0]["argv"])
        self.assertIn("stdlib.h", [e.get("header") for e in result["not_checked"] if e["path"] == "main.c"])

    def test_a_system_header_found_only_as_a_project_file_is_not_a_finding(self):
        # libhydrogen: impl/random/windows.h includes <windows.h>. With no Windows headers here
        # clang falls back to the file's own folder and includes it again and again.
        files = {
            "a.c": '#include "impl/windows.h"\nint a(void){return 0;}\n',
            "impl/windows.h": "#include <windows.h>\n",
            "z.c": "int z = ;\n",
        }
        result = analyze(files, "windows-x64")
        self.assertEqual(findings_at(result, "impl/windows.h"), [])
        self.assertEqual([f["line"] for f in findings_at(result, "z.c")], [1])
        entries = [(e["path"], e["cause"], e["header"]) for e in result["not_checked"]]
        self.assertEqual(entries, [("a.c", "target-system-header", "windows.h")])

    def test_a_header_from_a_dependency_is_named_as_such(self):
        result = analyze({"t.cpp": "#include <gtest/gtest.h>\nint main(){return 0;}\n"})
        (entry,) = result["not_checked"]
        self.assertEqual(entry["cause"], "not-in-upload")
        self.assertEqual(result["findings"], [])

    def test_an_included_file_compiled_alone_raises_no_finding(self):
        files = {
            "lib/codec.c": '#include <stdint.h>\n#include "enc_loop.c"\n',
            "lib/enc_loop.c": "static void enc(uint8_t *out) { *out = 0; }\n",
        }
        result = analyze(files)
        self.assertEqual(findings_at(result, "lib/enc_loop.c"), [])
        causes = {e["path"]: e["cause"] for e in result["not_checked"]}
        self.assertEqual(causes, {"lib/codec.c": "target-system-header", "lib/enc_loop.c": "included-file"})

    def test_real_libraries_give_no_missing_header_findings(self):
        configured = os.environ.get("PORTSMITH_TRIAL_LIBRARIES")
        if not configured:
            self.skipTest("Set PORTSMITH_TRIAL_LIBRARIES to the folder containing the trial library ZIPs.")
        trial = Path(configured).expanduser()
        self.assertTrue(trial.is_dir(), "PORTSMITH_TRIAL_LIBRARIES must point to a directory.")
        for library in ("cwalk", "cargs", "mio"):
            with self.subTest(library):
                with zipfile.ZipFile(trial / (library + ".zip")) as archive:
                    files = {n: archive.read(n) for n in archive.namelist() if not n.endswith("/")}
                result = local_analysis.analyze(files, wire.PLATFORMS["windows-x64"])
                self.assertEqual(missing_header_findings(result), [])
                self.assertTrue(result["not_checked"] or result["findings"] or result["stages"])


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
class TheIncludeCheckStillHolds(unittest.TestCase):
    """Checking each file on its own, and reading spliced lines, must not open a way out."""

    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.bait = Path(cls.folder.name).resolve() / "secret.h"
        cls.bait.write_text("int PORTSMITH_BAIT_LANE_E = 1;\n")

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def assertRefusedBeforeTheCompiler(self, files, platform="linux-arm64"):
        result = analyze(files, platform)
        text = json.dumps(result)
        self.assertNotIn("PORTSMITH_BAIT", text)
        self.assertFalse(
            [n for n in result["limitations"] if "outside the project" in n or "had not read" in n],
            "the include check must refuse this before the compiler opens anything",
        )
        return result

    def test_an_include_hidden_by_a_line_splice_is_refused(self):
        source = '#inc\\\nlude "%s"\nint main(void){return 0;}\n' % self.bait
        result = self.assertRefusedBeforeTheCompiler({"main.c": source})
        self.assertEqual(result["stages"], [])

    def test_an_include_after_a_form_feed_is_refused(self):
        # Clang reads "#<form feed>include" as a directive; the include check used to see two lines.
        for gap in ("\f", "\v"):
            with self.subTest(repr(gap)):
                source = '#%sinclude "%s"\nint main(void){return 0;}\n' % (gap, self.bait)
                for platform in TARGETS:
                    result = self.assertRefusedBeforeTheCompiler({"main.c": source}, platform)
                    self.assertEqual(result["stages"], [])

    def test_a_unit_that_reaches_a_refused_header_is_not_compiled(self):
        files = {
            "main.c": '#include "sub/a.h"\nint main(void){return 0;}\n',
            "sub/a.h": '#include "%s"\n' % self.bait,
            "other.c": "int other(void){return 0;}\n",
        }
        result = self.assertRefusedBeforeTheCompiler(files)
        compiled = [s["name"] for s in result["stages"]]
        self.assertEqual(compiled, ["Syntax inspection: other.c"])
        self.assertEqual([e["path"] for e in result["not_checked"]], ["main.c"])

    def test_a_header_named_in_a_different_capitalisation_counts_as_reachable(self):
        # This computer's disk ignores capitals, so "SUB/A.H" opens sub/a.h.
        files = {"main.c": '#include "SUB/A.H"\nint main(void){return 0;}\n', "sub/a.h": '#include "%s"\n' % self.bait}
        result = self.assertRefusedBeforeTheCompiler(files)
        self.assertEqual(result["stages"], [])
        self.assertEqual(
            [(e["path"], e["cause"]) for e in result["not_checked"]], [("main.c", "include-check-refused")]
        )

    def test_the_compiler_may_only_enter_files_the_check_read(self):
        """If the reachable set were ever too small, the -H list catches it and nothing is kept."""
        files = {"main.c": '#include "a.h"\nint broken = ;\n', "a.h": "int a;\n"}
        narrow = lambda units, joined: {unit: {unit} for unit in units}
        with patch.object(local_analysis, "_reachable", narrow):
            result = analyze(files)
        self.assertEqual(result["findings"], [])
        self.assertTrue([n for n in result["limitations"] if "include check had not read" in n], result["limitations"])

    def test_the_word_rules_still_see_the_whole_project_when_switched_off(self):
        """With includes_safe switched off, the -H check alone still stops an outside file.

        The compiler is also not told that only the project's folders exist (only_these_folders): told that,
        it never opens the file, and this check would have nothing to stop.
        """
        source = '#include "%s"\nint main(void){return 0;}\n' % self.bait
        with (
            patch.object(local_analysis, "includes_safe", lambda files, macros=None: None),
            patch.object(only_these_folders, "works", lambda compiler: False),
        ):
            result = analyze({"main.c": source})
        self.assertNotIn("PORTSMITH_BAIT", json.dumps(result))
        self.assertTrue([n for n in result["limitations"] if "outside the project" in n])


class SplicesAreJoinedAsClangJoinsThem(unittest.TestCase):
    """The joined copy the include check reads must match clang's own rule exactly."""

    def joined(self, text):
        return local_analysis._as_the_compiler_reads_them({"a.c": text.encode()})["a.c"].decode()

    def test_clangs_splices_are_joined(self):
        for ending in ("\\\n", "\\ \t\n", "\\\f\n", "\\\v\n", "\\\r\n", "\\\n\r", "\\\r"):
            with self.subTest(repr(ending)):
                self.assertEqual(self.joined("ab" + ending + "cd"), "abcd")

    def test_what_clang_does_not_join_is_left_for_the_check_to_refuse(self):
        # A no-break space between the backslash and the line end is not a splice to clang.
        self.assertIn("\\", self.joined("ab\\ \ncd"))
        # Two backslashes: only the last one joins, and the one left over is still refused.
        self.assertEqual(self.joined("ab\\\\\n\ncd"), "ab\\\ncd")
        with self.assertRaises(ValueError):
            local_analysis.includes_safe({"a.c": self.joined("ab\\\\\n\ncd").encode()})

    def test_trigraphs_are_still_refused(self):
        with self.assertRaises(ValueError):
            local_analysis.includes_safe(local_analysis._as_the_compiler_reads_them({"a.c": b"int a; /* ??/ */\n"}))


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
class SavedAnalysesReadAsBefore(unittest.TestCase):
    """A new analysis only adds to the old shape; every reader of a saved one still finds its fields."""

    OLD_KEYS = {"profile", "target", "code_executed", "target_compiled", "stages", "findings", "limitations"}

    def test_the_new_shape_keeps_every_old_field(self):
        result = analyze({"main.c": "int broken = ;\n#include <stdio.h>\n"})
        self.assertTrue(self.OLD_KEYS <= set(result))
        self.assertEqual(result["profile"], "local-static-v2", "new analyses can be told apart from saved ones")
        for finding in result["findings"]:
            self.assertTrue({"id", "path", "line", "severity", "message"} <= set(finding))
            self.assertTrue(finding["id"].startswith("local-"))
        # The last limitation, which reports and model requests already rely on, is unchanged.
        self.assertTrue(result["limitations"][-1].startswith("Local syntax inspection uses no target SDK"))

    def test_an_old_finding_id_is_computed_the_same_way(self):
        """A saved run's finding ids are hashes of the compiler line; the same error gets the same id."""
        result = analyze({"main.c": "int broken = ;\n"})
        line = [l for l in result["stages"][0]["stderr"].splitlines() if ": error:" in l][0]
        self.assertEqual(result["findings"][0]["id"], "local-" + local_analysis.sha256(line.encode())[:12])


if __name__ == "__main__":
    unittest.main()

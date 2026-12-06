"""Reading each file as two computers' compilers would, and reporting only what is new on the second.

The known bugs in evidence/known_portability_bugs.json were written and locked with a fingerprint
before they were measured (see docs/known-bugs.md). Nothing here is built or run: Clang only reads.
"""

import collections
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from mission_control_next.github.wire import PLATFORMS, TRIPLES
from mission_control_next.llvm_clang import local_analysis, only_these_folders
from mission_control_next.llvm_clang import platform_differences as differences
from mission_control_next.llvm_clang import stand_in_headers as headers
from mission_control_next.workflow.guided import journey

KNOWN = json.loads((Path(__file__).parent / "evidence/known_portability_bugs.json").read_text(encoding="utf-8"))
CLANG = os.environ.get("PORTSMITH_SOURCE_ONLY") != "1" and shutil.which("clang")
EXAMPLES = Path(local_analysis.__file__).resolve().parents[1] / "frontend/examples"
# What the new check alone does not find. Every miss stays listed as one.
MISSED = {
    "first": {
        "milliseconds-in-long", "hash-in-unsigned-long", "parse-with-strtol", "long-minus-one-mask",
        "wide-character-above-ffff", "sum-of-char-readings", "char-shifted-into-int", "unaligned-read",
        "plain-flag-between-threads", "large-float-to-int", "shift-by-32", "mixed-bit-fields", "long-in-a-union",
    },
    # The one about a header is reported, in the header that asks for it and not in the file that includes that.
    "third": {
        "elapsed-time-in-long", "number-read-with-stol", "record-written-to-a-stream", "record-with-a-string-size",
        "wide-character-literal", "negative-case-label", "sum-of-a-vector-of-char",
    },
    # Problems other people chose and published. The older bug checker finds the shift as well.
    "published": {
        "out-of-range-to-unsigned", "shift-by-the-whole-width", "wide-value-with-percent-d", "order-of-arguments",
        "volatile-as-a-signal", "multiply-and-add-in-one", "last-bit-of-exp", "bits-of-not-a-number",
        "macro-of-one-processor", "byte-swap-in-assembly", "page-size-written-down", "cache-line-written-down",
        "processor-feature-assumed", "shared-without-order", "declared-again-as-variadic",
        "mach-time-as-nanoseconds", "writable-and-executable", "cpuid", "system-register",
    },
    "second": {"header-through-a-header", "home-folder", "stream-opened-as-text", "char-from-a-header-type"},
}  # fmt: skip


def computer(name):
    return {key: PLATFORMS[name][key] for key in ("os", "cpu")}


def read(files, original="linux-x64", target="windows-x64"):
    """What the new check reports, without the two older checks (they are slower and have their own tests)."""
    nothing = dict(functions=[], findings=[], checked_files=[], skipped_files=[], target_plain_char="signed")
    with (
        patch.object(local_analysis, "char_signedness", return_value=dict(nothing)),
        patch.object(local_analysis, "bug_check", return_value=dict(nothing)),
    ):
        files = {name: text.encode() if isinstance(text, str) else text for name, text in files.items()}
        return local_analysis.analyze(files, computer(target), original=computer(original) if original else None)


def found(result):
    return [(row["path"], row["line"], row["kind"]) for row in result["platform_differences"]["findings"]]


@unittest.skipUnless(CLANG, "needs the clang compiler")
class TheKnownBugs(unittest.TestCase):
    def check(self, which):
        missed = set()
        for case in KNOWN[which]["cases"]:
            for version in ("bug", "fixed"):
                mark = case["where"] if version == "bug" else case["fixed_where"] or case["where"]
                lines = [n for n, text in enumerate(case[version].splitlines(), 1) if mark in text]
                self.assertEqual(len(lines), 1, "each case marks one line: " + case["name"])
                result = read({case["file"]: case[version], **case["more"]}, case["original"], case["target"])
                reported = [(path, line) for path, line, _ in found(result)]
                if version == "fixed":
                    with self.subTest(case["name"]):
                        self.assertEqual(reported, [], "a report on a program with nothing wrong")
                elif (case["file"], lines[0]) not in reported:
                    missed.add(case["name"])
        return missed

    def test_the_first_set(self):
        self.assertEqual(len(KNOWN["first"]["cases"]), 36)
        self.assertEqual(self.check("first"), MISSED["first"])

    def test_the_problems_other_people_published(self):
        self.assertEqual(len(KNOWN["published"]["cases"]), 27)
        self.assertEqual(self.check("published"), MISSED["published"])

    def test_nothing_on_the_published_lists_is_left_out_without_a_reason(self):
        """How many separate items each page has. One that is used, merged or left out is in exactly one place."""
        published = KNOWN["published"]
        used = collections.Counter(case["page"] for case in published["cases"])
        self.assertEqual(used, {"microsoft-arm": 5, "microsoft-64": 2, "aws": 6, "alibaba": 3, "apple": 7, "linaro": 4})
        self.assertEqual(set(used), set(published["pages"]))
        for url in published["pages"].values():
            self.assertTrue(url.startswith("https://"), url)
        for row in published["left_out"]:
            self.assertIn(row["page"], published["pages"])
            self.assertTrue(row["item"] and row["why"], row)
        items = [(case["page"], case["item"]) for case in published["cases"]]
        left = [(row["page"], row["item"]) for row in published["left_out"]]
        self.assertEqual(len(set(items + left)), len(items) + len(left), "an item is there twice")

    def test_the_third_set_measured_once(self):
        self.assertEqual(len(KNOWN["third"]["cases"]), 16)
        self.assertEqual(self.check("third"), MISSED["third"])

    def test_the_second_set_written_to_break_it(self):
        self.assertEqual(len(KNOWN["second"]["cases"]), 20)
        self.assertEqual(self.check("second"), MISSED["second"])


@unittest.skipUnless(CLANG, "needs the clang compiler")
class OnlyWhatIsNewOnTheTarget(unittest.TestCase):
    PRINTS = '#include <stdio.h>\n#include <string.h>\nint main(int c, char **v) {\n    size_t n = strlen(v[c - 1]);\n    printf("%s\\n", n);\n    return 0;\n}\n'

    def test_a_mistake_on_both_computers_is_left_to_the_compiler(self):
        self.assertEqual(found(read({"main.c": self.PRINTS % "%d"})), [])
        self.assertEqual(found(read({"main.c": self.PRINTS % "%lu"})), [("main.c", 5, "format")])
        self.assertEqual(found(read({"main.c": self.PRINTS % "%lu"}, "linux-x64", "linux-arm64")), [])
        self.assertEqual(found(read({"main.c": self.PRINTS % "%zu"})), [])
        # int64_t is a long on Linux and a long long on a Mac. Both have 64 bits, so nothing goes wrong there.
        same_size = '#include <stdint.h>\n#include <stdio.h>\nvoid f(int64_t n) { printf("%ld", n); }\n'
        self.assertEqual(found(read({"main.c": same_size}, "linux-x64", "macos-arm64")), [])
        self.assertEqual(found(read({"main.c": same_size})), [("main.c", 3, "format")])

    def test_a_number_that_fits_before_still_fits_when_long_grows(self):
        """Windows to Linux: `long` grows to 64 bits, so nothing that worked is cut short. zlib had 20 such lines."""
        code = "#include <stdlib.h>\nint size(const char *text) {\n    int value = atol(text);\n    return value;\n}\n"
        self.assertEqual(found(read({"main.c": code}, "windows-x64", "linux-x64")), [])
        back = "#include <stddef.h>\nlong size(size_t value) {\n    long result = value;\n    return result;\n}\n"
        self.assertEqual(found(read({"main.c": back}, "windows-x64", "linux-x64")), [])
        self.assertEqual(found(read({"main.c": back})), [("main.c", 3, "shorten-64-to-32")])

    def test_code_that_one_reading_understands_better_is_not_a_difference(self):
        """Reading mio, Clang understood one line as Windows and not as Linux. The same mistake was on both."""
        code = (
            "#ifdef _WIN32\ntypedef unsigned char small;\n#else\ntypedef %s small;\n#endif\n"
            "int pages(void) {\n    small count = 300;\n    return count;\n}\n"
        )
        result = read({"main.c": code % "a_type_nobody_declared"})
        self.assertEqual(found(result), [])
        self.assertEqual(result["platform_differences"]["part_read_files"], ["main.c"])
        # With both readings whole, it is a difference: 300 fits an int and not an unsigned char.
        self.assertEqual(found(read({"main.c": code % "int"})), [("main.c", 7, "constant-conversion")])
        # A type that does differ is enough, however much of the rest was understood.
        bug = "long f(int *p) { return (long)p; }\nunknown_t x;\n"
        self.assertEqual(found(read({"main.c": bug})), [("main.c", 1, "pointer-to-int-cast")])

    def test_code_that_asks_which_computer_it_is_on_is_left_alone(self):
        bug = "    return (long)(p);\n"
        for lines, reported in {
            "": True,
            "#ifdef _WIN32\n": False,
            "#if defined(_MSC_VER) && _MSC_VER > 1900\n": False,
            "#if ULONG_MAX > 0xffffffff\n": False,
            "#ifdef NO_SUCH_SWITCH\n#else\n": True,
        }.items():
            with self.subTest(lines):
                end = "#endif\n" if lines else ""
                body = "#include <limits.h>\nlong f(int *p) {\n" + lines + bug + end + "    return 0;\n}\n"
                self.assertEqual(bool(found(read({"main.c": body}))), reported and "ULONG" not in lines)

    def test_the_sign_of_char_counts_only_where_it_changes(self):
        code = "int bad(char c) {\n    return c < 0;\n}\n"
        expected = {"linux-arm64": True, "linux-riscv64": True, "windows-arm64": False, "macos-arm64": False}
        for target, reported in expected.items():
            with self.subTest(target):
                self.assertEqual(bool(found(read({"main.c": code}, "linux-x64", target))), reported)
        self.assertEqual(found(read({"main.c": code}, "linux-arm64", "linux-riscv64")), [])
        # The other way round: 200 fits a char on ARM Linux and becomes -56 on x64.
        number = "char f(void) {\n    char c = 200;\n    return c;\n}\n"
        self.assertEqual(
            found(read({"main.c": number}, "linux-arm64", "linux-x64")), [("main.c", 2, "constant-conversion")]
        )
        self.assertEqual(found(read({"main.c": number}, "linux-x64", "linux-arm64")), [])
        # Where char has the same sign, a file read in part says nothing about char.
        part = (
            "#ifdef _WIN32\ntypedef char small;\n#else\ntypedef nobody_declared_this small;\n#endif\nsmall s = 300;\n"
        )
        self.assertEqual(found(read({"main.c": part})), [])
        # An unsigned char is the same everywhere, so its sign is no reason to trust a file read in part.
        part = "#ifdef __aarch64__\ntypedef unsigned char small;\n#else\ntypedef nobody_declared_this small;\n#endif\nsmall s = 300;\n"
        self.assertEqual(found(read({"main.c": part}, "linux-x64", "linux-arm64")), [])
        bug = code + "nobody_declared_this x;\n"
        self.assertTrue(found(read({"main.c": bug}, "linux-x64", "linux-arm64")), "the sign is reason enough")
        self.assertEqual(found(read({"main.c": code}, "linux-arm64", "linux-x64")), [], "it is right there")

    def test_our_examples(self):
        import zipfile

        with zipfile.ZipFile(EXAMPLES / "shopping-total.zip") as archive:
            files = {name: archive.read(name) for name in archive.namelist() if not name.endswith("/")}
        to_arm = [(path.rpartition("/")[2], line) for path, line, _ in found(read(files, "linux-x64", "linux-arm64"))]
        self.assertEqual(to_arm, [("receipt.c", 11), ("receipt.c", 12)], "its planted bug")
        self.assertEqual(found(read(files)), [])
        with zipfile.ZipFile(EXAMPLES / "mio.zip") as archive:
            files = {name: archive.read(name) for name in archive.namelist() if not name.endswith("/")}
        # Its test prints a size with %lu. Its other bug, a value that is never set, only shows when it runs.
        self.assertEqual(found(read(files)), [("mio-master/test/test.cpp", 170, "format")])
        self.assertEqual(found(read(files, "linux-x64", "linux-arm64")), [])

    def test_without_a_known_original_nothing_is_compared(self):
        for original, target in ((None, "windows-x64"), ("linux-x64", "linux-x64")):
            result = read({"main.c": self.PRINTS % "%lu"}, original, target)
            self.assertNotIn("platform_differences", result)

    def test_plain_char_is_listed_only_where_the_two_computers_differ(self):
        """10 of 21 projects had warnings about it on Linux x64 to Windows x64, where nothing about it changes."""
        code = b"int f(char c) { return c; }\nint main(int n, char **all) { return f(all[n - 1][0]); }\n"
        others = dict(functions=[], findings=[], checked_files=[], skipped_files=[])

        def listed(original, target):
            with patch.object(local_analysis, "bug_check", return_value=dict(others)):
                result = local_analysis.analyze(
                    {"main.c": code}, computer(target), original=computer(original) if original else None
                )
            self.assertTrue(result["char_signedness"]["functions"], "the record always keeps them")
            notes = [note for note in result["limitations"] if note.startswith("Plain char is ")]
            return [row["id"][:11] for row in result["findings"]].count("signedness-"), notes

        for original, target in (
            ("linux-x64", "windows-x64"),
            ("macos-x64", "macos-arm64"),
            ("windows-x64", "windows-arm64"),
            ("linux-arm64", "linux-riscv64"),
        ):
            with self.subTest(original=original, target=target):
                sign = "unsigned" if original == "linux-arm64" else "signed"
                count, notes = listed(original, target)
                self.assertEqual((count, len(notes)), (0, 1))
                self.assertRegex(
                    notes[0],
                    r"^Plain char is %s on both %s and %s, so (1 function that reads it as a number is"
                    r"|\d+ functions that read it as a number are) not listed\.$" % (sign, original, target),
                )
        count, notes = listed("linux-arm64", "linux-arm64")
        self.assertEqual((count, len(notes)), (0, 1))
        self.assertTrue(notes[0].startswith("Plain char is unsigned on linux-arm64, the original and the target, so "))
        for original, target in (
            ("linux-x64", "linux-arm64"),
            ("linux-arm64", "windows-x64"),
            ("macos-arm64", "linux-arm64"),
        ):
            with self.subTest(original=original, target=target):
                count, notes = listed(original, target)
                self.assertEqual((count > 0, notes), (True, []))
        for target in ("windows-x64", "linux-arm64"):
            with self.subTest(original=None, target=target):
                self.assertEqual((listed(None, target)[0] > 0, listed(None, target)[1]), (True, []))

    def test_both_checks_agree_about_plain_char_on_every_computer(self):
        for name in PLATFORMS:
            with (
                self.subTest(name),
                patch.object(
                    local_analysis,
                    "bug_check",
                    return_value=dict(functions=[], findings=[], checked_files=[], skipped_files=[]),
                ),
            ):
                result = local_analysis.analyze({"main.c": b"int f(char c) { return c; }\n"}, computer(name))
                self.assertEqual(result["char_signedness"]["target_plain_char"], differences.plain_char(computer(name)))

    def test_what_the_move_changes_is_listed_first(self):
        other = dict(
            functions=[],
            checked_files=["main.c"],
            skipped_files=[],
            findings=[dict(path="main.c", line=1, message="It leaks")],
        )
        with patch.object(local_analysis, "bug_check", return_value=other):
            files = {"main.c": b"long f(int *p) { return (long)p; }\n"}
            rows = local_analysis.analyze(files, computer("windows-x64"), original=computer("linux-x64"))["findings"]
        self.assertEqual([row["id"].split("-")[0] for row in rows], ["platform", "bugcheck"])

    def test_each_problem_is_listed_once(self):
        """With no system header in the way, reading as the target alone says the same. 30 bugs were counted as 60."""
        bugs = "long f(int *p) { return (long)p; }\nlong g(int *p) { return (long)p; }\n"
        rows = read({"main.c": bugs})["findings"]
        self.assertEqual([(row["id"][:9], row["line"]) for row in rows], [("platform-", 1), ("platform-", 2)])
        self.assertEqual({row["severity"] for row in rows}, {"warning"})

        # An error stays one, and what is said about the same line for another reason stays too.
        braces = "char c{-1};\nint unused(void) { return c == 200 ? nobody : 0; }\n"
        rows = read({"main.cpp": braces}, "linux-x64", "linux-arm64")["findings"]
        self.assertEqual([row["severity"] for row in rows if row["line"] == 1], ["error"])
        self.assertTrue(any("nobody" in row["message"] for row in rows), rows)
        pause = "void f(void) { __builtin_ia32_pause(); }\n"
        rows = read({"main.c": pause}, "linux-x64", "linux-arm64")["findings"]
        self.assertEqual([(row["id"][:9], row["severity"]) for row in rows], [("platform-", "error")])

        # One in a header comes once, however many files include it. Two in one place can both be said.
        shared = {"h.h": "#pragma once\nstatic inline int old(void) { return missing_name; }\n"}
        files = {"u%d.c" % n: '#include "h.h"\nint u%d;\n' % n for n in range(4)}
        rows = [row for row in read({**shared, **files})["findings"] if "missing_name" in row["message"]]
        self.assertEqual([(row["path"], row["line"]) for row in rows], [("h.h", 2)])

    def test_only_the_same_message_at_the_same_line_is_the_same(self):
        row = dict(path="a.c", line=3, kind="format", message="It does not match. Clang says: some words.")
        earlier = dict(id="local-1", path="a.c", line=3, severity="warning", message="some words [-Wformat]")
        self.assertEqual([len(part) for part in local_analysis._each_once([earlier], [row])], [0, 1])
        for other in (
            dict(earlier, line=4),
            dict(earlier, path="b.c"),
            dict(earlier, message="some"),
            dict(earlier, message="words [-Wformat]"),
            dict(earlier, message=""),
            dict(earlier, id="signedness-1"),
            dict(earlier, id="bugcheck-1"),
            {name: value for name, value in earlier.items() if name != "line"},
        ):
            with self.subTest(other):
                kept, listed = local_analysis._each_once([other], [row])
                self.assertEqual((kept, len(listed)), ([other], 1))
        missing = dict(row, kind="function", message="The standard library on windows-x64 has no 'strndup'.")
        said = dict(earlier, message="call to undeclared function 'strndup'; ISO C99 [-Wimplicit-function-declaration]")
        self.assertEqual(local_analysis._each_once([said], [missing])[0], [])
        another = dict(said, message=said["message"].replace("strndup", "strn"))
        self.assertEqual(local_analysis._each_once([another], [missing])[0], [another])
        quoted = dict(missing, kind="stop", message="The project's own check stops the build: no 'strndup'")
        self.assertEqual(local_analysis._each_once([said], [quoted])[0], [said], "it only names the same function")
        self.assertEqual(len(local_analysis._each_once([another, dict(another), said], [])[0]), 2)

    def test_the_check_says_what_it_did_not_read(self):
        result = read(
            {
                "main.cpp": "#include <vector>\nint n(const std::not_there<int> &v);\n",
                "a.c": "int a;\n",
            }
        )
        report = result["platform_differences"]
        self.assertEqual((report["checked_files"], report["part_read_files"]), (["a.c"], ["main.cpp"]))
        said = [line for line in result["limitations"] if line.startswith("Comparing the two computers")]
        self.assertEqual(len(said), 1)
        self.assertIn("1 of 2 files could be read in full, 1 in part and 0 not at all", said[0])
        # The first stage stops at a system header. This says that the comparison did not.
        read_on = read({"a.c": "#include <stdio.h>\n", "b.c": "int b;\n"})
        self.assertEqual([row["path"] for row in read_on["not_checked"]], ["a.c"])
        self.assertTrue(any("read all 2 files in full" in line for line in read_on["limitations"]))
        whole = read({"a.c": "int a;\n"})
        self.assertFalse([line for line in whole["limitations"] if line.startswith("Comparing")])

    def test_a_long_list_is_cut_and_the_rest_is_counted(self):
        lines = "".join("long f%d(int *p) { return (long)p; }\n" % n for n in range(60))
        result = read({"main.c": lines})
        self.assertEqual(len(found(result)), differences.MOST)
        self.assertEqual(result["platform_differences"]["more_findings"], 20)
        self.assertTrue(any("20 more are not" in line for line in result["limitations"]))

    def test_each_finding_has_its_line_and_its_own_id(self):
        result = read({"main.c": "long a(int *p) { return (long)p; }\nlong b(int *p) { return (long)p; }\n"})
        rows = [row for row in result["findings"] if row["id"].startswith("platform-")]
        self.assertEqual([row["line"] for row in rows], [1, 2])
        self.assertEqual(len({row["id"] for row in rows}), 2)
        # The Workbench shows only the message, so it has to say which file the line is in.
        self.assertTrue(
            rows[0]["message"].startswith("main.c line 1: This type is too small for an address on windows-x64")
        )
        self.assertIn("Read as linux-x64, this line has no such message.", rows[0]["message"])


@unittest.skipUnless(CLANG, "needs the clang compiler")
class HeadersAndFunctionsThatAreNotThere(unittest.TestCase):
    def test_a_header_is_reported_where_it_is_asked_for(self):
        self.assertEqual(found(read({"main.c": "#include <unistd.h>\nint a;\n"})), [("main.c", 1, "header")])
        own = {"main.c": '#include "own.h"\nint a;\n', "own.h": "#pragma once\nint b;\n#include <unistd.h>\n"}
        self.assertEqual(found(read(own)), [("own.h", 3, "header")])
        self.assertEqual(found(read({"main.c": "#include <windows.h>\n"}, "windows-x64", "linux-x64"))[0][2], "header")

    def test_it_is_not_when_the_target_never_asks_or_asks_first(self):
        for code in (
            "#ifndef _WIN32\n#include <unistd.h>\n#endif\n",
            "#if __has_include(<unistd.h>)\n#include <unistd.h>\n#endif\n",
            "#ifdef HAVE_UNISTD_H\n#include <unistd.h>\n#endif\n",
            "// #include <unistd.h>\n",
        ):
            with self.subTest(code):
                self.assertEqual(found(read({"main.c": code + "int a;\n"})), [])

    def test_ordinary_unix_code_is_read_in_full_where_it_can_run(self):
        code = (
            "#include <fcntl.h>\n#include <stdio.h>\n#include <stdlib.h>\n#include <string.h>\n#include <strings.h>\n"
            "#include <sys/mman.h>\n#include <sys/stat.h>\n#include <sys/time.h>\n#include <time.h>\n#include <unistd.h>\n"
            "int main(int count, char **names) {\n"
            "    struct stat info;\n    struct timeval now;\n    struct timespec later = {0, 1};\n    struct tm day;\n"
            "    int file = open(names[0], O_RDONLY | O_CLOEXEC);\n"
            "    if (file < 0 || fstat(file, &info) || !S_ISREG(info.st_mode) || gettimeofday(&now, NULL))\n"
            "        return 1;\n"
            "    void *data = mmap(NULL, (size_t)info.st_size, PROT_READ, MAP_PRIVATE, file, 0);\n"
            "    if (data == MAP_FAILED || munmap(data, (size_t)info.st_size) || close(file))\n        return 2;\n"
            '    char *copy = strdup(names[0]), *rest = NULL;\n    FILE *pipe = popen("ls", "r");\n'
            "    time_t when = time(NULL);\n    localtime_r(&when, &day);\n    nanosleep(&later, NULL);\n"
            '    setenv("A", "b", 1);\n    ssize_t done = write(STDOUT_FILENO, copy, strlen(copy));\n'
            '    return !isatty(fileno(stdout)) + (strcasecmp(copy, "x") == 0) + (strtok_r(copy, "/", &rest) == NULL) +\n'
            "           pclose(pipe) + (int)done + (int)sysconf(_SC_PAGESIZE) + (int)getpid() + count;\n}\n"
        )
        for target in ("linux-arm64", "macos-arm64", "macos-x64", "linux-riscv64"):
            report = read({"main.c": code}, "linux-x64", target)["platform_differences"]
            self.assertEqual((report["checked_files"], report["findings"]), (["main.c"], []), target)
        kinds = {kind for _, _, kind in found(read({"main.c": code}))}
        self.assertEqual(kinds, {"header", "function"}, "Windows has few of these")

    def test_a_project_file_of_that_name_is_never_called_missing(self):
        """libhydrogen has its own windows.h and stdlib.h, in folders that a build may or may not search."""
        files = {"src/main.c": "#include <poll.h>\nint a;\n", "compat/poll.h": "int poll_it(void);\n"}
        self.assertEqual(found(read(files)), [])
        nested = {"lib.c": '#include "random/windows.h"\n', "random/windows.h": "#include <windows.h>\nint a;\n"}
        result = read(nested)
        self.assertEqual(found(result), [])
        self.assertEqual(result["platform_differences"]["skipped_files"], [])

    def test_processor_headers(self):
        code = {"main.c": "#include <immintrin.h>\nint a;\n"}
        self.assertEqual(found(read(code, "linux-x64", "linux-arm64")), [("main.c", 1, "header")])
        self.assertEqual(found(read(code, "linux-x64", "windows-x64")), [])
        self.assertEqual(found(read({"a.c": "#include <arm_neon.h>\n"}, "linux-arm64", "linux-x64"))[0][2], "header")

    def test_a_function_the_target_does_not_have(self):
        code = "#include <string.h>\nint f(char *a) {\n    return strndup(a, 2) != 0;\n}\n"
        self.assertEqual(found(read({"main.c": code})), [("main.c", 3, "function")])
        self.assertEqual(found(read({"main.c": code}, "linux-x64", "macos-arm64")), [])
        ours = "char *strndup(const char *, unsigned long long);\n"
        self.assertEqual(found(read({"main.c": code.replace("int f", ours + "int f")})), [], "the project has its own")

    def test_there_are_two_getlines(self):
        """The one for C++ strings is everywhere. The one for a FILE is not on Windows, in C or in C++."""
        code = "#include <string>\n#include <iostream>\nusing namespace std;\nvoid f() { string s; getline(cin, s); }\n"
        self.assertEqual(found(read({"main.cpp": code})), [])
        in_c = "#include <stdio.h>\nlong f(char **a, size_t *n) { return getline(a, n, stdin); }\n"
        self.assertEqual([kind for _, _, kind in found(read({"main.c": in_c}))], ["function"])
        self.assertEqual([kind for _, _, kind in found(read({"main.cpp": in_c}))], ["function"])

    def test_the_projects_own_stop(self):
        code = "#if defined(__linux__)\nint a;\n#else\n#error This system is not supported\n#endif\n"
        result = read({"main.c": code})
        self.assertEqual(found(result), [("main.c", 4, "stop")])
        self.assertIn("This system is not supported", result["platform_differences"]["findings"][0]["message"])
        # base64 asks which computer it is on by stopping on every one of them.
        asks = "#ifdef _WIN32\n#error windows\n#else\n#error other\n#endif\n"
        self.assertEqual(found(read({"main.c": asks})), [])

    def test_names_of_included_files(self):
        files = {"src/main.c": '#include "Parts/Size.h"\nint a;\n', "src/parts/size.h": "int b;\n"}
        self.assertEqual(found(read(files, "windows-x64", "linux-x64")), [("src/main.c", 1, "capitals")])
        self.assertEqual(found(read(files, "windows-x64", "macos-arm64")), [])
        guarded = dict(files, **{"src/main.c": '#ifdef EXTRA\n#include "Parts/Size.h"\n#endif\nint a;\n'})
        self.assertEqual(found(read(guarded, "windows-x64", "linux-x64")), [])
        right = dict(files, **{"src/main.c": '#include "parts/size.h"\n'})
        self.assertEqual(found(read(right, "windows-x64", "linux-x64")), [])


@unittest.skipUnless(CLANG, "needs the clang compiler")
class OrdinaryCpp(unittest.TestCase):
    """The C++ library has one stand-in: the names and types that are used most, and nothing that works."""

    USES = (Path(__file__).parent / "evidence/ordinary_cpp.cpp").read_text(encoding="utf-8")

    def test_a_file_that_uses_much_of_the_library_is_read_in_full_on_every_computer(self):
        for target in PLATFORMS:
            original = "linux-x64" if target != "linux-x64" else "windows-x64"
            with self.subTest(target):
                result = read({"main.cpp": self.USES}, original, target)
                self.assertEqual(result["platform_differences"]["checked_files"], ["main.cpp"])
                self.assertEqual(found(result), [], "nothing is wrong with it")

    def test_sizes_have_the_type_they_really_have(self):
        head = "#include <string>\n#include <vector>\n#include <limits>\n#include <map>\n"
        for value in (
            "std::vector<int>().size()",
            "std::string().length()",
            "std::string().find('a')",
            "std::map<int, int>().size()",
            "std::hash<int>()(3)",
            "sizeof(int) * std::vector<long>().capacity()",
        ):
            with self.subTest(value):
                code = (
                    head + "#include <functional>\nvoid use() {\n    unsigned long n = %s;\n    (void)n;\n}\n" % value
                )
                self.assertEqual(found(read({"main.cpp": code})), [("main.cpp", 7, "shorten-64-to-32")])
                right = code.replace("unsigned long n", "std::size_t n")
                self.assertEqual(found(read({"main.cpp": right})), [])
        # The limits of each type are its own on every computer.
        limits = "#include <climits>\n" + "".join(
            "static_assert(std::numeric_limits<%s>::max() == %s && std::numeric_limits<%s>::min() == %s, \"\");\n"
            % (kind, most, kind, least)
            for kind, least, most in (
                ("char", "CHAR_MIN", "CHAR_MAX"), ("signed char", "SCHAR_MIN", "SCHAR_MAX"),
                ("unsigned char", "0", "UCHAR_MAX"), ("short", "SHRT_MIN", "SHRT_MAX"),
                ("unsigned short", "0", "USHRT_MAX"), ("int", "INT_MIN", "INT_MAX"), ("unsigned", "0", "UINT_MAX"),
                ("long", "LONG_MIN", "LONG_MAX"), ("unsigned long", "0", "ULONG_MAX"),
                ("long long", "LLONG_MIN", "LLONG_MAX"), ("unsigned long long", "0", "ULLONG_MAX"),
            )
        )  # fmt: skip
        for target in ("windows-x64", "linux-arm64", "macos-arm64"):
            report = read({"main.cpp": head + limits}, "linux-x64", target)["platform_differences"]
            self.assertEqual((report["checked_files"], report["findings"]), (["main.cpp"], []), target)
        code = head + 'static_assert(std::numeric_limits<long>::max() > 2147483647, "a long is wide");\n'
        result = read({"main.cpp": code})
        self.assertEqual(result["platform_differences"]["part_read_files"], ["main.cpp"], "it is not, on Windows")


@unittest.skipUnless(CLANG, "needs the clang compiler")
class FilesAndPaths(unittest.TestCase):
    HEAD = "#include <stdio.h>\n#include <string.h>\n"

    def test_text_mode_counts_only_with_raw_data_in_the_same_function(self):
        def code(mode, kind, gap=""):
            return (
                self.HEAD + 'int f(void) {\n    %s data[4] = {10};\n    FILE *file = fopen("a", "%s");\n%s'
                "    fwrite(data, 1, sizeof data, file);\n    return 0;\n}\n" % (kind, mode, gap)
            )

        self.assertEqual(found(read({"main.c": code("w", "unsigned char")})), [("main.c", 5, headers.TEXT_MODE)])
        self.assertEqual(found(read({"main.c": code("w", "int")}))[0][2], headers.TEXT_MODE)
        for other in (
            code("wb", "unsigned char"),
            code("w+b", "unsigned char"),
            code("w", "char"),  # this can be plain text
            code("w", "unsigned char", "    return 1;\n}\nint g(unsigned char *data, FILE *file) {\n"),
        ):
            self.assertEqual(found(read({"main.c": other})), [])
        self.assertEqual(found(read({"main.c": code("w", "unsigned char")}, "linux-x64", "linux-arm64")), [])

    def test_paths(self):
        code = self.HEAD + 'FILE *f(void) { return fopen("%s", "rb"); }\n'
        for path, reported in (("/etc/a", True), ("a/b", False), ("//server/a", False), ("/", False)):
            with self.subTest(path):
                self.assertEqual(bool(found(read({"main.c": code % path}))), reported)
        self.assertEqual(found(read({"main.c": code % "/etc/a"}, "windows-x64", "linux-x64")), [])

    def test_looking_for_the_last_slash(self):
        code = self.HEAD + "const char *f(const char *p) { return strrchr(p, '/'); }\n"
        self.assertEqual(found(read({"main.c": code})), [("main.c", 3, headers.ONE_SLASH)])
        both = code + "const char *g(const char *p) { return strrchr(p, '\\\\'); }\n"
        self.assertEqual(found(read({"main.c": both})), [])
        self.assertEqual(found(read({"main.c": code.replace("'/'", "'.'")})), [])

    def test_records_saved_as_raw_bytes(self):
        def code(fields, save="fwrite(&r, sizeof r, 1, f)"):
            return self.HEAD + "struct row {\n%s};\nvoid g(FILE *f, struct row r) { %s; }\n" % (fields, save)

        self.assertEqual(found(read({"main.c": code("    int id;\n    long at;\n")})), [("main.c", 5, "layout")])
        self.assertEqual(found(read({"main.c": code("    int id;\n    long long at;\n")})), [])
        self.assertEqual(
            found(read({"main.c": code("    int id;\n    long at;\n", "(void)f, (void)r")})), [], "not saved"
        )
        self.assertEqual(found(read({"main.c": code("    long at;\n")}, "linux-x64", "macos-arm64")), [])
        plain = self.HEAD + "void g(FILE *f) { long n; fread(&n, sizeof n, 1, f); }\n"
        result = read({"main.c": plain})
        self.assertEqual(found(result), [("main.c", 3, "layout")])
        self.assertIn(
            "8 bytes on linux-x64 and 4 on windows-x64", result["platform_differences"]["findings"][0]["message"]
        )

    def test_the_same_size_with_parts_in_other_places(self):
        fields = "    long a;\n    int b;\n    int c;\n    int d[2];\n"
        code = self.HEAD + "struct row {\n%s};\nvoid g(FILE *f, struct row r) { fread(&r, 1, 1, f); }\n" % fields
        message = read({"main.c": code})["platform_differences"]["findings"][0]["message"]
        self.assertIn("because of 'a'", message)

    def test_std_names_and_functions_passed_by_name_still_work(self):
        code = (
            "#include <cstdio>\nstruct Row { long at; };\ntypedef size_t (*Write)(const void *, size_t, size_t, FILE *);\n"
            "void g(FILE *f, Row r) {\n    Write w = std::fwrite;\n    w(&r, 1, 1, f);\n    std::fwrite(&r, 1, 1, f);\n"
            "    ::fwrite(&r, 1, 1, f);\n}\n"
        )
        result = read({"main.cpp": code})
        self.assertEqual(result["platform_differences"]["checked_files"], ["main.cpp"])
        self.assertEqual(found(result), [("main.cpp", 2, "layout")])


@unittest.skipUnless(CLANG, "needs the clang compiler")
class AHostileProject(unittest.TestCase):
    def test_it_cannot_speak_for_the_check(self):
        for word in (*headers.OWN_WORDS, headers.NOT_HERE + " stdio.h", "PORTSMITH_MADE_UP"):
            with self.subTest(word):
                result = read({"main.c": "#warning %s\n#error %s\nint a;\n" % (word, word)})
                self.assertEqual(found(result), [])
                self.assertNotIn("Error", " ".join(result["limitations"]))
        said = '__attribute__((diagnose_if(1, "%s", "warning"))) int f(int); int g(void) { return f(1); }\n'
        self.assertEqual(found(read({"main.c": said % "PORTSMITH_MADE_UP"})), [])

    def test_no_file_outside_the_project_is_ever_named_or_quoted(self):
        with tempfile.TemporaryDirectory() as folder:
            secret = Path(folder).resolve() / "secret.h"
            secret.write_text("#error SECRET-WORDS\n", encoding="utf-8")
            for line in ('#include "%s"', "#include <%s>", '#include "../../../../../../..%s"'):
                result = read({"main.c": (line % secret.as_posix()) + "\nint a;\n"})
                self.assertNotIn("SECRET-WORDS", json.dumps(result))
                self.assertEqual(found(result), [])
            # Even if the first check let it through, what was read is thrown away. The compiler is not told
            # here that only the project's folders exist, or it would never open the file.
            with (
                patch.object(local_analysis, "includes_safe", lambda files, macros=None: None),
                patch.object(only_these_folders, "works", lambda compiler: False),
            ):
                result = read({"main.c": '#include "%s"\nint a;\n' % secret.as_posix()})
            self.assertNotIn("SECRET-WORDS", json.dumps(result))

    def test_a_reading_that_opens_a_file_outside_is_thrown_away(self):
        """The first stage would stop everything, so here it and the include check let the file through, and
        the compiler is not told that only the project's folders exist. This check has to notice by itself."""
        real = local_analysis._opened_only_project_files
        with tempfile.TemporaryDirectory() as folder:
            secret = Path(folder).resolve() / "secret.h"
            secret.write_text("long secret_words(int *p) { return (long)p; }\n", encoding="utf-8")
            files = {"main.c": '#include "%s"\nint a;\n' % secret.as_posix(), "other.c": "int b;\n"}
            with (
                patch.object(local_analysis, "includes_safe", lambda files, macros=None: None),
                patch.object(only_these_folders, "works", lambda compiler: False),
                patch.object(
                    local_analysis,
                    "_opened_only_project_files",
                    lambda err, root, allowed, reachable=None: real(err, root, allowed, reachable) if allowed else b"",
                ),
            ):
                report = read(files)["platform_differences"]
        self.assertEqual((report["skipped_files"], report["checked_files"]), (["main.c"], ["other.c"]))
        self.assertEqual(report["findings"], [])

    def test_a_header_name_never_becomes_a_file_outside_the_stand_ins(self):
        names = [
            "../../evil.h",
            "/evil.h",
            "a//b.h",
            "a\\b.h",
            "sys/../../evil.h",
            "C:/evil.h",
            "x y.h",
            ".hidden.h",
            "",
        ]
        self.assertEqual(set(headers.stand_ins(names, "linux", "x86_64")), set(headers.standard("linux")))

    def test_names_that_cannot_both_be_files_do_not_stop_it(self):
        code = "#include <sys/one.h>\n#include <sys/one.h/two.h>\nlong f(int *p) { return (long)p; }\n"
        result = read({"main.c": code, "other.c": "long g(int *p) { return (long)p; }\n"})
        self.assertIn(("other.c", 1, "pointer-to-int-cast"), found(result))

    def test_no_folder_of_this_computer_is_kept_when_something_fails(self):
        for error, said in (
            (OSError("cannot open /private/folder/of/mine"), "Clang or its files could not be opened."),
            (ValueError("our own words"), "our own words"),
        ):
            with patch.object(differences, "compare", side_effect=error):
                result = read({"main.c": "int a;\n"})
            self.assertNotIn("/private/folder", json.dumps(result))
            self.assertTrue(any(said in line for line in result["limitations"]))
            self.assertNotIn("platform_differences", result)
            self.assertIn("bug_check", result, "the other checks are kept")

    def test_it_makes_a_limited_number_of_stand_ins(self):
        asked = "".join("#include <sys/made_up_%d.h>\n" % n for n in range(3000))
        real = headers.stand_ins
        sizes = []

        def counted(*more):
            made = real(*more)
            sizes.append(len(made))
            return made

        with patch.object(headers, "stand_ins", side_effect=counted):
            read({"main.c": asked + "int a;\n"})
        self.assertEqual(len(sizes), 2)
        self.assertLessEqual(max(sizes), differences.STAND_INS + len(headers.standard("linux")))

    def test_a_shared_header_is_gone_through_once(self):
        """Going through it again for every file that includes it took 30 seconds for 64 files and 8 MB of headers."""
        header = '#pragma once\n#include <stdio.h>\nstatic inline void h(size_t n) { printf("%lu", n); }\n'
        files = {"h.h": header, **{"u%d.c" % n: '#include "h.h"\nint u%d;\n' % n for n in range(6)}}
        calls, real = [], differences.around
        with patch.object(differences, "around", lambda lines, wanted: calls.append(wanted) or real(lines, wanted)):
            self.assertEqual(found(read(files)), [("h.h", 3, "format")])
        self.assertEqual(calls.count({3}), 1)

    def test_many_files_opened_as_text_do_not_make_it_slow(self):
        """Looking for the end of the function again for each of them took 35 seconds here."""
        code = "#include <stdio.h>\nvoid f(int *x, FILE *q) {\n" + 'q = fopen("a", "w");\n' * 1500
        started = time.monotonic()
        result = read({"main.c": code + "\n" * 1000000 + "fwrite(x, 4, 1, q);\n}\n"})
        self.assertLess(time.monotonic() - started, 20)
        self.assertEqual({kind for _, _, kind in found(result)}, {headers.TEXT_MODE})

    def test_huge_files_do_not_make_it_slow(self):
        """The include check reads every word of a file first, and takes most of the time. It is left out here."""
        nested = "#if defined(A)\n" * 4000 + "#endif\n" * 4000
        includes = '#include "none.h"\n' * 4000
        openings = "struct row " * 60000
        for name, text in {
            "nested conditions": "#ifndef G\n#define G\n" + nested * 4 + "#endif\n",
            "many includes": "#ifdef NEVER\n" + includes * 5 + "#endif\n",
            "unfinished records": "#ifdef NEVER\n" + openings + "\n#endif\n",
            "records without names": "#include <stdio.h>\n"
            + "".join(
                "typedef struct { long a%d; } r%d; void s%d(FILE *f, r%d *p) { fwrite(p, 1, 1, f); }\n" % (n, n, n, n)
                for n in range(700)
            )
            + "// nothing here\n" * 60000,
            "many reports": "".join("long f%d(int *p) { return (long)p; }\n" % n for n in range(5000)),
        }.items():
            with self.subTest(name), patch.object(local_analysis, "_refusals", return_value={}):
                started = time.monotonic()
                read({"main.c": text}, "windows-x64", "linux-x64")
                result = read({"main.c": text})
                self.assertLess(time.monotonic() - started, 40, "two analyses of one file of up to 1 MB")
                self.assertEqual(result["platform_differences"]["skipped_files"], [], "it was really read")
                if name in ("records without names", "many reports"):
                    self.assertEqual(len(found(result)), differences.MOST)


class ThePieces(unittest.TestCase):
    """No compiler is needed for these."""

    def test_what_the_conditions_around_a_line_say(self):
        text = """#ifndef KIT_H
#define KIT_H
one
#ifdef _WIN32
two
#elif defined(OTHER)
three
#else
four
#endif
five
#if KIT_VERSION > 2
six
# if SIZEOF_LONG == 8
seven
# endif
eight
#endif
#endif
nine
#ifndef LATE
#define LATE
ten
#endif"""
        lines = text.split("\n")
        numbers = {name: lines.index(name) + 1 for name in "one two three four five six seven eight nine ten".split()}
        near = differences.around(lines, set(numbers.values()))
        says = {name: tuple(near[number]) for name, number in numbers.items()}
        neither, inside, asks = (False, False), (True, False), (True, True)
        self.assertEqual(
            says,
            dict(one=neither, two=asks, three=asks, four=asks, five=neither, six=inside, seven=asks, eight=inside,
                 nine=neither, ten=neither),
        )  # fmt: skip

    def test_a_lost_endif_is_no_error(self):
        self.assertEqual(differences.around(["#endif", "#else", "one"], {3})[3], (False, False))
        self.assertEqual(differences.around([], {3}), {})

    def test_only_so_many_messages_are_looked_at(self):
        root = Path("/project")
        rows = "".join(
            "/project/main.c:%d:1: warning: cast to smaller integer type 'long' from 'int *' [-Wpointer-to-int-cast]\n"
            % n
            for n in range(1, differences.READ + 500)
        )
        texts = {"main.c": [""] * 10}
        with patch.object(Path, "resolve", lambda self: self):
            reading = differences.understand(rows, (root, Path("/stand-ins")), texts, "windows", True)
        self.assertEqual((len(reading.said), reading.complete), (differences.READ, False))

    def test_how_different_versions_of_clang_write_a_layout(self):
        """Only Apple's Clang 21 was at hand. These are the other ways a version can write the same thing."""
        block = "\n*** Dumping AST Record Layout\n         0 | %s\n         0 |   int32_t id\n         8 |   long amount\n           | [sizeof=16, align=8]\n"
        expected = (16, [(0, "int32_t", "id"), (8, "long", "amount")])
        lines = ["#include <stdio.h>", "typedef struct {", "    int32_t id;", "    long amount;", "} item;"]
        for start in ("unnamed at", "unnamed struct at", "anonymous struct at", "anonymous at"):
            record = "(%s /project/main.c:2:9)" % start
            for word in ("struct ", ""):
                with self.subTest(word + record), patch.object(Path, "resolve", lambda self: self):
                    found = differences.layouts(block % (word + record))
                    self.assertEqual(found, {record: expected})
                    named = differences.with_names(found, {"main.c": lines}, (Path("/project"), Path("/stand-ins")))
                    self.assertEqual(named["item"], expected)
                    self.assertEqual(differences._field_line(lines, record, "amount"), 4)
        for written in ("item", "struct item", "class item"):
            self.assertEqual(differences.layouts(block % written), {"item": expected})

    def test_how_different_versions_of_clang_name_what_is_saved(self):
        for ours in ("const struct portsmith_saved *", "struct portsmith_saved *", "const portsmith_saved *"):
            for level in ("warning", "error"):
                row = "/project/main.c:1:1: %s: comparison of distinct pointer types ('%s' and 'struct entry *')%s" % (
                    level,
                    ours,
                    " [-Wcompare-distinct-pointer-types]" if level == "warning" else "",
                )
                with self.subTest(row), patch.object(Path, "resolve", lambda self: self):
                    reading = differences.understand(
                        row, (Path("/project"), Path("/stand-ins")), {"main.c": ["x"]}, "linux", True
                    )
                    self.assertEqual(reading.saved, [("main.c", 1, "'struct entry *'")])
                    self.assertTrue(reading.complete)

    def test_how_different_versions_of_clang_say_that_a_function_is_not_declared(self):
        for said in (
            "error: call to undeclared function 'strcpy_s'; ISO C99 and later do not support implicit function declarations",
            "error: call to undeclared library function 'strcpy_s' with type 'int (char *)'",
            "warning: implicit declaration of function 'strcpy_s' is invalid in C99 [-Wimplicit-function-declaration]",
            "warning: implicitly declaring library function 'strcpy_s' with type 'int (char *)'",
        ):
            with self.subTest(said), patch.object(Path, "resolve", lambda self: self):
                reading = differences.understand(
                    "/project/main.c:1:1: " + said,
                    (Path("/project"), Path("/stand-ins")),
                    {"main.c": ["strcpy_s(a, 1, b);"]},
                    "linux",
                    True,
                )
                self.assertEqual([(one.kind, one.text) for one in reading.said], [("function", "strcpy_s")])

    def test_raw_data_counts_only_until_the_function_ends(self):
        lines = ["open", "save", "}", "open", "}", "save", "open", "save"]
        opened = [differences.Said("a.c", line, 1, headers.TEXT_MODE, "") for line in (1, 2, 3, 4, 5, 6, 7, 8, 9)]
        seen = differences.Seen({"a.c": lines}, opened)
        self.assertEqual(seen.ends, {"a.c": [3, 5]})
        raw = {"a.c": [2, 6, 8]}
        self.assertEqual([seen.raw_data_after(one, raw) for one in opened], [2, 2, None, None, None, 6, 8, 8, None])
        self.assertEqual([seen.raw_data_after(one, {"b.c": [2]}) for one in opened], [None] * 9)
        kept = differences._kept(
            opened[:1],
            seen,
            ("linux", "windows"),
            # In any order, and plain text does not count.
            [
                ("a.c", 8, "'int *'"),
                ("a.c", 2, "'int *'"),
                ("a.c", 6, "'int *'"),
                ("a.c", 1, "'char *'"),
                ("a.c", 1, "'const void *'"),
            ],
            set(),
        )
        self.assertEqual([one.text for one in kept], ["2"])

    def test_the_name_after_a_record_is_looked_for_only_nearby(self):
        root = Path("/project")
        found = {"(unnamed at /project/main.c:1:%d)" % n: (4, [(0, "long", "a")]) for n in range(1, 41)}
        with patch.object(Path, "resolve", lambda self: self):
            near = differences.with_names(
                {"(unnamed at /project/main.c:1:9)": (4, [])},
                {"main.c": ["typedef struct {", "  long a;", "} item, *pointer;"]},
                (root, Path("/stand-ins")),
            )
            started = time.monotonic()
            differences.with_names(found, {"main.c": ["{" + "x" * 1000000]}, (root, Path("/stand-ins")))
        self.assertTrue({"item", "pointer"} <= set(near))
        self.assertLess(time.monotonic() - started, 3, "forty records, in a file of a megabyte with no end to them")
        # The limit itself, which a fast computer would hide.
        record = "(unnamed at /project/main.c:1:9)"
        for between, reached in (
            (" " * 15000, True),
            (" " * 25000, False),
            ("\n" * (differences.RECORD_LINES - 2), True),
            ("\n" * (differences.RECORD_LINES + 2), False),
        ):
            lines = ("typedef struct {" + between + "} item;").split("\n")
            with self.subTest(length=len(between), lines=len(lines)), patch.object(Path, "resolve", lambda self: self):
                named = differences.with_names({record: (4, [])}, {"main.c": lines}, (root, Path("/stand-ins")))
                self.assertEqual("item" in named, reached)

    def test_types_that_differ_between_two_computers(self):
        def differs(original, target, kind):
            return bool(differences.varying(computer(original), computer(target)).search(kind))

        for kind in ("long", "unsigned long", "wchar_t"):
            self.assertTrue(differs("linux-x64", "windows-x64", kind))
            self.assertTrue(differs("windows-x64", "macos-arm64", kind))
            self.assertFalse(differs("linux-x64", "macos-arm64", kind))
        for kind in ("long long", "unsigned long long", "int", "lifelong", "long_name"):
            self.assertFalse(differs("linux-x64", "windows-x64", kind), kind)
        self.assertTrue(differs("linux-x64", "macos-arm64", "long double"))
        self.assertTrue(differs("linux-x64", "windows-x64", "long double"))
        self.assertFalse(differs("linux-x64", "macos-x64", "long double"))
        self.assertFalse(differs("windows-x64", "macos-arm64", "long double"))

    def test_what_a_pointer_points_to(self):
        for written, kind in {
            "'struct record *'": "record",
            "'const item *'": "item",
            "'item_t *' (aka 'struct item *')": "item",
            "'unsigned char *'": "unsigned char",
            "'app::Box<long> *'": "app::Box<long>",
            "'int'": "",
            "": "",
        }.items():
            self.assertEqual(differences.pointed_to(written), kind)

    def test_header_lists_do_not_contradict_each_other(self):
        lists = [
            headers._WINDOWS_ONLY,
            headers._NOT_ON_WINDOWS,
            headers._MAC_ONLY,
            headers._X86_ONLY,
            headers._ARM_ONLY,
        ]
        for number, one in enumerate(lists):
            for other in lists[number + 1 :]:
                self.assertEqual(one & other, set())
        for platform in PLATFORMS.values():
            for name in headers.standard(platform["os"]):
                self.assertFalse(headers.missing_on(name, platform["os"], platform["cpu"]), name)
        self.assertFalse(headers.missing_on("malloc.h", "windows", "x86_64"), "Microsoft has one too")
        self.assertFalse(headers.missing_on("their/own.h", "windows", "x86_64"))

    def test_every_cpp_header_brings_in_the_library(self):
        names = [name for name in local_analysis._SYSTEM_HEADERS if "." not in name]
        self.assertGreater(len(names), 90)
        c_names = {"c" + name for name in headers._WRAPPED + headers._FROM_CLANG}
        for platform in PLATFORMS.values():
            made = headers.stand_ins(names, platform["os"], platform["cpu"])
            self.assertEqual({n for n in names if headers.CPP not in made[n]} - c_names, set())
            self.assertNotIn("Not a name", made)

    def test_function_lists_do_not_contradict_each_other(self):
        self.assertEqual(headers._POSIX & headers._MICROSOFT, set())
        for older in ("fileno", "fdopen", "strdup", "getcwd"):
            self.assertFalse(headers.no_such_function(older, "windows"), "Microsoft still has it")
        everywhere = {name for text in headers._FUNCTIONS.values() for name in headers._declared(text)}
        self.assertEqual(everywhere & (headers._POSIX | headers._MICROSOFT | headers._GNU | headers._APPLE), set())
        unix = {name for text in headers._ALSO_ON_UNIX.values() for name in headers._declared(text)}
        self.assertEqual({name for name in unix if headers.no_such_function(name, "linux")}, set())
        self.assertEqual({name for name in unix if headers.no_such_function(name, "macos")}, set())

    def test_an_explanation_names_the_place_and_not_the_id(self):
        """Both the page and the PDF turn an id into a place. A new kind of id would be shown as it is."""
        source = Path(local_analysis.__file__).resolve().parents[1]
        for name in ("frontend/workbench/journey-actions.js", "reports/journey_report.py"):
            text = (source / name).read_text(encoding="utf-8")
            pattern = re.findall(r"\(\?:task[a-z|]*\)-\[a-f0-9\]\{12\}", text)
            self.assertEqual(len(pattern), 1, name)
            for kind in ("task", "local", "runtime", "platform"):
                self.assertTrue(re.fullmatch(pattern[0], kind + "-0123456789ab"), name)
            # Earlier checks keep reading as they did.
            for kind in ("signedness", "bugcheck"):
                self.assertFalse(re.fullmatch(pattern[0], kind + "-0123456789ab"), name)

    def test_a_check_knows_its_original_computer_or_says_nothing(self):
        root = {"document": {"original": "windows-x64", "target": "linux-arm64"}}
        self.assertEqual(journey._original_platform({"plan": None}, root), PLATFORMS["windows-x64"])
        chosen = {"plan": {"original": "macos-arm64"}}
        self.assertEqual(journey._original_platform(chosen, root), PLATFORMS["macos-arm64"])
        for unknown in ("unknown", "solaris-sparc"):
            self.assertIsNone(journey._original_platform({"plan": {"original": unknown}}, root))
        self.assertIsNone(journey._original_platform({"plan": {}}, {"document": {}}))


@unittest.skipUnless(CLANG, "needs the clang compiler")
class TheStandInHeaders(unittest.TestCase):
    """A mistake in one of these would look like a mistake in somebody's project."""

    def test_common_functions_are_there_so_a_file_that_uses_them_is_read_in_full(self):
        """A missing declaration reports nothing false. It quietly leaves less of every project read."""
        everywhere = {
            "stdio.h": "printf fprintf snprintf sscanf fopen fclose fread fwrite fseek ftell fgets fputs remove rename",
            "stdlib.h": "malloc calloc realloc free strtol strtoul strtoll strtod atoi exit abort qsort getenv",
            "string.h": "memcpy memmove memset memcmp strlen strcpy strncpy strcmp strncmp strcat strtok strerror",
            "time.h": "time clock mktime strftime localtime gmtime difftime",
            "math.h": "sqrt pow floor ceil fabs sin cos exp log",
            "ctype.h": "isalpha isdigit isspace isupper tolower toupper",
        }
        unix = {
            "stdio.h": "fileno fdopen popen pclose getline fseeko ftello",
            "stdlib.h": "setenv unsetenv mkstemp realpath posix_memalign",
            "string.h": "strdup strndup strtok_r strnlen",
            "strings.h": "strcasecmp strncasecmp",
            "time.h": "localtime_r gmtime_r clock_gettime nanosleep",
            "unistd.h": "read write close lseek isatty usleep sleep getpid fork unlink access sysconf pipe dup2",
            "fcntl.h": "open fcntl",
            "sys/stat.h": "stat fstat lstat mkdir chmod",
            "sys/mman.h": "mmap munmap msync mprotect",
            "sys/time.h": "gettimeofday",
        }
        for name in ("linux-x64", "macos-arm64", "windows-x64"):
            for functions in (everywhere,) if name == "windows-x64" else (everywhere, unix):
                for header, names in functions.items():
                    code = "#include <%s>\nvoid use(void (*)(void));\nvoid f(void) {\n" % header
                    code += "".join("use((void (*)(void))%s);\n" % function for function in names.split()) + "}\n"
                    with self.subTest(computer=name, header=header):
                        result = read({"main.c": code}, "linux-arm64", name)["platform_differences"]
                        self.assertEqual((result["part_read_files"], result["findings"]), ([], []))

    def test_every_one_is_read_without_a_single_message_on_every_computer(self):
        own = Path(subprocess.run(["clang", "-print-resource-dir"], capture_output=True, text=True).stdout.strip())
        asked = ["vector", "string", "sys/socket.h", "windows.h", "immintrin.h", "arm_neon.h", "stdatomic.h"]
        for name, platform in PLATFORMS.items():
            made = headers.stand_ins(asked, platform["os"], platform["cpu"])
            here = {header: text for header, text in made.items() if headers.NOT_HERE not in text}
            for language, standard in (("c", "c17"), ("c", "c99"), ("c++", "c++17"), ("c++", "c++20")):
                with self.subTest(platform=name, standard=standard), tempfile.TemporaryDirectory() as folder:
                    top = Path(folder)
                    for header, text in here.items():
                        (top / "h" / header).parent.mkdir(parents=True, exist_ok=True)
                        (top / "h" / header).write_text(text, encoding="utf-8")
                    names = [header for header in here if language == "c++" or header.endswith(".h")]
                    uses = (
                        '#include <inttypes.h>\nint main(void) { char text[8]; FILE *f = fopen("a", "rb");\n'
                        'printf("%" PRId64 " %" PRIu32 " %" PRIxPTR " %zu", (int64_t)1, (uint32_t)2, (uintptr_t)3, sizeof f);\n'
                        'if (sscanf("1", "%" SCNd64, &(int64_t){0}) != 1 || !strchr("ab", 98)) return errno;\n'
                        "fwrite(text, 1, 1, f); assert(isalpha(65)); return memchr(text, 0, 8) != NULL; }\n"
                    )
                    formats = re.findall(r"#define ((?:PRI|SCN)\w+)", made["inttypes.h"])
                    self.assertGreater(len(formats), 130)
                    uses += "const char *const formats[] = {%s};\n" % ", ".join(formats)
                    if language == "c++":
                        uses = uses.replace("&(int64_t){0}", "(int64_t *)text")
                    (top / "all.c").write_text("".join("#include <%s>\n" % n for n in names) + uses, encoding="utf-8")
                    done = subprocess.run(
                        ["clang", "--target=" + TRIPLES[name], "-fsyntax-only", "-nostdinc", "-Wall", "-Wextra",
                         "-Wno-unused-value", "-Wno-unused-comparison", "-Wno-uninitialized",
                         "-Wno-compare-distinct-pointer-types", "-x", language, "-std=" + standard,
                         "-isystem", str(top / "h"), "-isystem", str(own / "include"), str(top / "all.c")],
                        capture_output=True, text=True,
                    )  # fmt: skip
                    said = [line for line in done.stderr.splitlines() if "error:" in line or "warning:" in line]
                    # In C++, comparing two kinds of pointer is an error: that is how the type of what is saved is read.
                    self.assertEqual([line for line in said if "distinct pointer types" not in line], [])


if __name__ == "__main__":
    unittest.main()

"""Things that work on a Mac and on Linux by luck, and would fail on Windows. Checked on any system."""

import ast
from pathlib import Path
import shutil
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from mission_control_next.ai.shared import process_io
from mission_control_next.file_handling import archives
from mission_control_next.llvm_clang import local_analysis, translation_symbols
import saved_runs_compare

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src/mission_control_next"
FROZEN = ("capture_kit.py", "portable_format.py", "worker_template", "worker_versions")


class TextAndPermissions(unittest.TestCase):
    def calls(self):
        for path in sorted(SOURCE.rglob("*.py")):
            if not any(part in str(path) for part in FROZEN):
                for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                    yield path.relative_to(SOURCE).as_posix(), node

    def test_text_is_always_read_and_written_as_utf8(self):
        """Windows otherwise uses its own language's encoding, and spoils anything that is not plain English."""
        unnamed = [
            "%s:%d" % (name, node.lineno)
            for name, node in self.calls()
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in ("read_text", "write_text")
            and not any(keyword.arg == "encoding" for keyword in node.keywords)
        ]
        self.assertEqual(unnamed, [])

    def test_unix_permission_bits_decide_privacy_only_where_they_mean_something(self):
        """Windows reports 0o666 for every file, so this test would call every sign-in unsafe there."""
        allowed = {"storage/host_files.py": 1, "ai/claude/api.py": 1}  # both stop before this line on Windows
        found = {}
        for path in sorted(SOURCE.rglob("*.py")):
            if not any(part in str(path) for part in FROZEN):
                uses = path.read_text(encoding="utf-8").count("& 0o077")
                if uses:
                    found[path.relative_to(SOURCE).as_posix()] = uses
        self.assertEqual(found, allowed)

    def test_git_never_changes_a_files_bytes(self):
        """The build helper is checked by exact fingerprints, and Git for Windows can change line endings."""
        self.assertIn("* -text", (ROOT / ".gitattributes").read_text(encoding="utf-8").splitlines())


class WhatClangIsStartedWith(unittest.TestCase):
    def environment(self, system):
        here = {
            "PATH": "tools",
            "ProgramData": "data",
            "ProgramFiles(x86)": "programs",
            "GITHUB_TOKEN": "secret",
            "INCLUDE": "project headers",
            "CPATH": "project headers",
        }
        with patch.object(process_io, "os", SimpleNamespace(name=system, environ=here)):
            return process_io.compiler_environment(), process_io.provider_environment()

    def test_on_windows_it_also_gets_the_standard_folders_and_nothing_else(self):
        compiler, provider = self.environment("nt")
        self.assertEqual(compiler, {"PATH": "tools", "ProgramData": "data", "ProgramFiles(x86)": "programs"})
        self.assertEqual(provider, {"PATH": "tools"}, "a model's program is given no more than before")

    def test_elsewhere_it_gets_what_it_always_did(self):
        compiler, provider = self.environment("posix")
        self.assertEqual(compiler, provider)

    def test_only_windows_is_told_to_read_headers_made_for_a_newer_clang(self):
        for system, switches in (("nt", ["-D_ALLOW_COMPILER_AND_STL_VERSION_MISMATCH"]), ("posix", [])):
            with self.subTest(system=system), patch.object(process_io, "os", SimpleNamespace(name=system)):
                self.assertEqual(process_io.compiler_switches(), switches)

    def test_both_checks_use_those_switches(self):
        """The two checks that read this computer's headers; the syntax check reads none of them."""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            (root / "a.c").write_text("int a(char c) { return c; }\n", encoding="utf-8")
            for check in (
                lambda: local_analysis.char_signedness("clang", root, ["a.c"], {"os": "linux", "cpu": "arm64"}),
                lambda: local_analysis.bug_check("clang", root, ["a.c"]),
            ):
                with (
                    patch.object(local_analysis, "compiler_switches", return_value=["-DTOLD"]),
                    patch.object(local_analysis, "capture", return_value=(1, b"", b"")) as asked,
                ):
                    report = check()
                started = [call.args[0] for call in asked.call_args_list]
                compiles = [argv for argv in started if "-std=c17" in argv]
                self.assertTrue(compiles)
                self.assertTrue(all("-DTOLD" in argv for argv in compiles))
                self.assertEqual(report["skipped_files"], ["a.c"])


class HowLongTheBugCheckMayTake(unittest.TestCase):
    def test_windows_gets_longer_and_the_others_what_they_always_had(self):
        self.assertEqual(local_analysis._bug_check_limits("nt"), (60, 120))
        self.assertEqual(local_analysis._bug_check_limits("posix"), (20, 45))

    def test_both_limits_are_the_ones_used(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            for name in ("a.c", "b.c"):
                (root / name).write_text("int x;\n", encoding="utf-8")
            with (
                patch.object(local_analysis, "_bug_check_limits", return_value=(7, 11)),
                patch.object(local_analysis, "_system_include_roots", return_value=[]),
                patch.object(local_analysis, "capture", return_value=(0, b"", b"")) as asked,
            ):
                read = local_analysis.bug_check("clang", root, ["a.c", "b.c"])
                self.assertEqual(read["checked_files"], ["a.c", "b.c"])
                self.assertEqual([call.kwargs["seconds"] for call in asked.call_args_list], [7, 7])
                with patch.object(local_analysis.time, "monotonic", side_effect=[100.0, 111.1, 111.1]):
                    late = local_analysis.bug_check("clang", root, ["a.c", "b.c"])
                self.assertEqual(late["skipped_files"], ["a.c", "b.c"], "no file is started after the second limit")


class WhatWasNotRead(unittest.TestCase):
    """Nothing found in a file that was never read is not a clean result, and the person is told."""

    def said(self, char=((), ()), bugs=((), ())):
        reports = {
            name: dict(checked_files=list(read), skipped_files=list(skipped))
            for name, (read, skipped) in (("char_signedness", char), ("bug_check", bugs))
        }
        return local_analysis._unread_by_the_checks(reports)

    def test_each_check_says_how_many_of_how_many(self):
        said = self.said(char=(["a.c"], ["b.c", "c.c"]), bugs=([], ["a.c", "b.c", "c.c"]))
        self.assertIn("The plain char check could not read 2 of 3 files", said)
        self.assertIn("the bug check could not read 3 of 3 files", said)
        self.assertIn("does not mean there is nothing to find", said)

    def test_only_the_check_that_skipped_files_is_named(self):
        said = self.said(char=(["a.c"], []), bugs=(["a.c"], ["b.c"]))
        self.assertTrue(said.startswith("The bug check could not read 1 of 2 files."), said)
        self.assertNotIn("plain char", said)

    def test_nothing_is_added_when_everything_was_read_or_nothing_was_checked(self):
        self.assertIsNone(self.said(char=(["a.c"], []), bugs=(["a.c"], [])))
        self.assertIsNone(local_analysis._unread_by_the_checks({}))

    @unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
    def test_a_whole_analysis_says_it(self):
        files = {"a.c": b"#include <no_computer_has_this_header.h>\nint a;\n", "b.c": b"int b;\n"}
        said = [line for line in local_analysis.analyze(files, {"os": "linux", "cpu": "arm64"})["limitations"]]
        self.assertTrue(any("The plain char check could not read 1 of 2 files" in line for line in said), said)
        clean = local_analysis.analyze({"b.c": b"int b;\n"}, {"os": "linux", "cpu": "arm64"})["limitations"]
        self.assertFalse(any("could not read" in line for line in clean), clean)


class TheSavedRunsComparison(unittest.TestCase):
    """The tool that compares saved data starts nothing and contacts nothing, with one exception on Windows."""

    SYSTEM = "C:\\Windows\\System32\\"

    def allowed(self, command, system="nt", executable=None):
        here = SimpleNamespace(name=system, environ={"SystemRoot": "C:\\Windows"})
        with patch.object(saved_runs_compare, "os", here):
            try:
                saved_runs_compare.refuse_online("subprocess.Popen", (executable, command, None, None))
            except saved_runs_compare.OfflineError:
                return False
        return True

    def test_only_the_three_windows_tools_the_privacy_check_uses_may_start(self):
        for tool in ("whoami.exe /user", "icacls.exe file", "WindowsPowerShell\\v1.0\\powershell.exe -NoProfile"):
            with self.subTest(tool=tool):
                self.assertTrue(self.allowed(self.SYSTEM + tool))
                self.assertFalse(self.allowed(self.SYSTEM + tool, system="posix"), "only on Windows")
                self.assertFalse(self.allowed(self.SYSTEM + tool, executable="C:\\other.exe"))
                self.assertFalse(self.allowed("C:\\Users\\me\\" + tool), "only from the system folder")
                self.assertFalse(self.allowed(tool), "only by its full path")

    def test_every_other_program_and_every_connection_is_still_refused(self):
        for command in (self.SYSTEM + "cmd.exe /c x", self.SYSTEM + "curl.exe x", "git status", ["whoami.exe"], ""):
            with self.subTest(command=command):
                self.assertFalse(self.allowed(command))
        for event in ("socket.connect", "urllib.Request", "os.system", "os.startfile"):
            with self.subTest(event=event), self.assertRaises(saved_runs_compare.OfflineError):
                saved_runs_compare.refuse_online(event, (None, self.SYSTEM + "whoami.exe"))

    def test_no_system_library_may_be_opened(self):
        """Not even the ones Python's ctypes opens as it loads: the tool loads it before the rule starts."""
        for library in (None, "kernel32", "libSystem.B.dylib"):
            with self.subTest(library=library), self.assertRaises(saved_runs_compare.OfflineError):
                saved_runs_compare.refuse_online("ctypes.dlopen", (library,))

    def test_the_private_copy_is_removed_even_when_a_file_is_in_use_for_a_moment(self):
        remove, tries = shutil.rmtree, []

        def busy_twice(folder):
            tries.append(folder)
            if len(tries) < 3:
                raise PermissionError("in use")
            remove(folder)

        with tempfile.TemporaryDirectory() as parent:
            with patch.object(saved_runs_compare, "shutil", SimpleNamespace(rmtree=busy_twice)):
                with self.assertRaisesRegex(ValueError, "stopped"):
                    with saved_runs_compare.private_scratch(Path(parent)) as scratch:
                        (scratch / "private").write_text("x", encoding="utf-8")
                        raise ValueError("stopped")
            self.assertEqual((len(tries), scratch.exists()), (3, False))

    def test_a_private_copy_that_cannot_be_removed_is_an_error(self):
        def in_use(folder):
            raise PermissionError("in use")

        with tempfile.TemporaryDirectory() as parent:
            with patch.object(saved_runs_compare, "shutil", SimpleNamespace(rmtree=in_use)):
                with self.assertRaises(PermissionError):
                    with saved_runs_compare.private_scratch(Path(parent), seconds=0):
                        pass


class ZipsAreTheSameEverywhere(unittest.TestCase):
    def test_a_zip_written_on_windows_is_byte_for_byte_the_same(self):
        files, folders = {"a/b.c": b"int b;\n"}, ["a"]
        here = archives.pack(files, folders)
        with patch("zipfile.sys.platform", "win32"):
            self.assertEqual(archives.pack(files, folders), here)


class WhatClangSaysOnWindows(unittest.TestCase):
    ROOT = "C:\\Temp\\mc-static-1"
    TARGET = {"os": "linux", "cpu": "arm64"}

    def read(self, message, files=("lib/src/a.c",)):
        text = local_analysis._named_from_the_project(message, self.ROOT, "\\")
        result = dict(findings=[], not_checked=[])
        stage = dict(exit_code=1, stderr=text)
        local_analysis._read_syntax(result, stage, "lib/src/a.c", {}, dict.fromkeys(files, b""), self.TARGET)
        return text, result

    def test_a_file_that_could_not_be_read_is_reported(self):
        """It was passed over, so a Windows user saw a clean result for code Clang never read."""
        _, result = self.read(self.ROOT + "\\lib\\src\\a.c:2:10: fatal error: 'stdlib.h' file not found\r\n")
        self.assertEqual([(e["path"], e["header"]) for e in result["not_checked"]], [("lib/src/a.c", "stdlib.h")])
        self.assertEqual(result["findings"], [])

    def test_a_real_error_is_reported_against_the_projects_own_name_for_the_file(self):
        for path in ("\\lib\\src\\a.c", "\\lib/src/a.c"):  # Clang joins some parts with a forward slash
            with self.subTest(path=path):
                _, result = self.read(self.ROOT + path + ":7:3: error: unknown type name 'x'\r\n")
                self.assertEqual(
                    [(f["path"], f["line"], f["message"]) for f in result["findings"]],
                    [("lib/src/a.c", 7, "unknown type name 'x'")],
                )

    def test_only_the_path_is_changed(self):
        text, _ = self.read(self.ROOT + "\\a.c:1:1: error: stray '\\\\' in C:\\other\\b.c\n  path = \"d\\e\"\n")
        self.assertEqual(text, "{source}/a.c:1:1: error: stray '\\\\' in C:\\other\\b.c\n  path = \"d\\e\"\n")

    def test_elsewhere_the_text_is_exactly_what_it_was(self):
        raw = "/tmp/x/a\\b.c:1:1: error: /tmp/x/c d\n"
        self.assertEqual(local_analysis._named_from_the_project(raw, "/tmp/x", "/"), raw.replace("/tmp/x", "{source}"))


class WhereClangsLibraryIsOnWindows(unittest.TestCase):
    def toolchain(self, root, folders, library=True):
        home = root / "Program Files/LLVM/bin"
        home.mkdir(parents=True)
        (home / "clang.exe").write_text("")
        if library:
            (home / "libclang.dll").write_text("")
        listing = "#include <...> search starts here:\r\n"
        for folder in folders:
            (root / folder).mkdir(parents=True, exist_ok=True)
            listing += " " + str(root / folder) + "\r\n"
        answer = (0, b"", (listing + "End of search list.\r\n").encode())
        with (
            patch.object(translation_symbols.sys, "platform", "win32"),
            patch.object(translation_symbols.shutil, "which", return_value=str(home / "clang.exe")),
            patch.object(
                translation_symbols, "compiler_environment", return_value={"ProgramFiles": str(root / "Program Files")}
            ),
            patch.object(translation_symbols, "capture", return_value=answer),
        ):
            return translation_symbols._toolchain()

    def test_it_is_the_one_beside_the_compiler_with_that_compilers_headers(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            inside = ["Program Files/LLVM/lib/clang/20/include", "Program Files/Visual Studio/include"]
            library, flags = self.toolchain(root, [*inside, "Users/someone/project/include"])
            self.assertEqual(library, root / "Program Files/LLVM/bin/libclang.dll")
            self.assertEqual(
                [flags[i + 1] for i, flag in enumerate(flags) if flag == "-isystem"], [str(root / f) for f in inside]
            )
            self.assertIn("-nostdinc", flags)

    def test_without_it_or_without_headers_the_reason_is_said(self):
        for headers, library, reason in (
            (["Program Files/LLVM/include"], False, "libclang.dll"),
            (["Users/someone/include"], True, "include paths are unavailable"),
        ):
            with self.subTest(reason=reason), tempfile.TemporaryDirectory() as folder:
                with self.assertRaisesRegex(ValueError, reason):
                    self.toolchain(Path(folder).resolve(), headers, library)


class TheCodexSignIn(unittest.TestCase):
    def test_its_privacy_is_asked_of_the_system_it_is_on(self):
        source = (SOURCE / "ai/codex/client.py").read_text(encoding="utf-8")
        self.assertIn("or not is_private(auth)\n", source)


if __name__ == "__main__":
    unittest.main()

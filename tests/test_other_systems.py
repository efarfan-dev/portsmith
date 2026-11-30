"""Things that work on a Mac and on Linux by luck, and would fail on Windows. Checked on any system."""

import ast
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from mission_control_next.ai.shared import process_io
from mission_control_next.llvm_clang import local_analysis, translation_symbols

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

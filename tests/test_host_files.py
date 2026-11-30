"""Private files: what Portsmith accepts as private, and what it must refuse, on each system."""

import os
from pathlib import Path
import re
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from mission_control_next.storage import host_files


class WhatWindowsIsAsked(unittest.TestCase):
    """The question put to Windows, checked on any system with the answer played by a stand-in."""

    def asked(self, path, returncode=0):
        windows = SimpleNamespace(name="nt", environ={"SystemRoot": "C:/Windows", "PSModulePath": "PowerShell 7"})
        with (
            patch.object(host_files, "os", windows),
            patch.object(host_files, "windows_sid", return_value="S-1-5-21-1000"),
            patch.object(host_files.subprocess, "run", return_value=SimpleNamespace(returncode=returncode)) as run,
        ):
            return host_files.is_private(path), run.call_args

    def test_it_needs_no_command_from_a_powershell_module(self):
        with tempfile.TemporaryDirectory() as folder:
            _, call = self.asked(Path(folder))
        script = call.args[0][-1]
        self.assertEqual(re.findall(r"(?i)(?<![\w$-])[a-z]+-[a-z]+\b(?!\s*\$ok)", script), [], script)

    def test_a_file_and_a_folder_are_each_read_as_what_they_are(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "connections.json"
            file.write_text("{}")
            for path, kind in ((file, "File"), (Path(folder), "Directory")):
                with self.subTest(kind=kind):
                    _, call = self.asked(path)
                    self.assertIn("[System.IO.%s]::GetAccessControl($env:MC_ACL_PATH)" % kind, call.args[0][-1])
                    self.assertEqual(call.kwargs["env"]["MC_ACL_PATH"], str(path))

    def test_the_rule_is_the_owner_the_system_and_administrators_and_nobody_else(self):
        with tempfile.TemporaryDirectory() as folder:
            private, call = self.asked(Path(folder))
            refused, _ = self.asked(Path(folder), returncode=1)
        script = call.args[0][-1]
        self.assertIn("$ok=@($env:MC_OWNER,'S-1-5-18','S-1-5-32-544');", script)
        owner = script.index("if($a.GetOwner($t).Value -notin $ok){exit 1}")
        # "Owner rights" means whoever owns the file, so it is accepted only after the owner was checked.
        self.assertLess(owner, script.index("$ok+='S-1-3-4'"))
        self.assertEqual(
            set(re.findall(r"S-1-[0-9-]+", script)), {"S-1-5-18", "S-1-5-32-544", "S-1-3-4"}, "nobody else"
        )
        self.assertIn("-eq 'Allow' -and $r.IdentityReference.Value -notin $ok){exit 1}", script)
        self.assertEqual(call.kwargs["env"]["MC_OWNER"], "S-1-5-21-1000")
        self.assertTrue(private)
        self.assertFalse(refused, "any failure to read the access list must count as not private")


class OnThisComputer(unittest.TestCase):
    def test_a_protected_file_and_folder_are_private(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "connections.json"
            file.write_text("{}")
            inside = Path(folder) / "inside"
            inside.mkdir()
            for path in (file, inside):
                host_files.protect(path)
                self.assertTrue(host_files.is_private(path), path)

    @unittest.skipUnless(os.name == "posix", "opens the file up the way Unix does")
    def test_a_file_others_can_read_is_not_private(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "connections.json"
            file.write_text("{}")
            host_files.protect(file)
            file.chmod(0o604)
            self.assertFalse(host_files.is_private(file))

    @unittest.skipUnless(os.name == "nt", "opens the file up the way Windows does")
    def test_a_file_everyone_can_read_is_not_private_on_windows(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "connections.json"
            file.write_text("{}")
            host_files.protect(file)
            icacls = Path(os.environ["SystemRoot"]) / "System32/icacls.exe"
            subprocess.run([str(icacls), str(file), "/grant", "*S-1-1-0:R"], check=True, capture_output=True)
            self.assertFalse(host_files.is_private(file))

    def test_a_file_in_a_folder_made_for_the_owner_only_is_private(self):
        """Python 3.13 gives such a folder "owner rights" on Windows. It is how the connections file is kept."""
        with tempfile.TemporaryDirectory() as folder:
            local = Path(folder) / ".local"
            local.mkdir(mode=0o700)
            file = local / "connections.json"
            file.write_text("{}")
            host_files.protect(file)
            self.assertTrue(host_files.is_private(file))

    @unittest.skipUnless(os.name == "nt", "another account's access is given the way Windows does")
    def test_owner_rights_do_not_let_in_another_account_on_windows(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "connections.json"
            file.write_text("{}")
            host_files.protect(file)
            icacls = Path(os.environ["SystemRoot"]) / "System32/icacls.exe"
            for account in ("*S-1-5-32-545", "*S-1-5-11"):  # the Users group, and anyone signed in
                with self.subTest(account=account):
                    subprocess.run([str(icacls), str(file), "/grant", account + ":R"], check=True, capture_output=True)
                    self.assertFalse(host_files.is_private(file))
                    subprocess.run([str(icacls), str(file), "/remove:g", account], check=True, capture_output=True)
                    self.assertTrue(host_files.is_private(file))

    @unittest.skipUnless(os.name == "nt", "PowerShell 7 and Windows PowerShell only meet on Windows")
    def test_starting_portsmith_from_powershell_7_changes_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "connections.json"
            file.write_text("{}")
            host_files.protect(file)
            with patch.dict(os.environ, PSModulePath=r"C:\Program Files\PowerShell\7\Modules"):
                self.assertTrue(host_files.is_private(file))


if __name__ == "__main__":
    unittest.main()

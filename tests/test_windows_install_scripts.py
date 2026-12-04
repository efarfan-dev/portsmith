"""Guard the Windows installer against PowerShell module lookup through its caller."""

import os
from pathlib import PureWindowsPath
import re
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from test_install import ROOT, setup


# These commands are present before any module import. Other commands must be
# supplied by a module loaded from the running PowerShell's own module folder.
CORE = {"get-command", "import-module", "out-host", "out-null"}
SYSTEM_MODULES = {
    "Microsoft.PowerShell.Management": {
        "get-childitem",
        "get-content",
        "get-item",
        "join-path",
        "new-item",
        "remove-item",
        "set-content",
        "set-item",
        "split-path",
        "test-path",
    },
    "Microsoft.PowerShell.Utility": {"add-type", "select-object", "write-host"},
}
PS_TEXT = re.compile(r"""(?:<#.*?#>|#[^\r\n]*|'(?:''|[^'])*'|"(?:`.|[^"`])*")""", re.DOTALL)
PS_COMMAND = re.compile(r"(?<![\w$-])[a-z]+-[a-z][\w-]*", re.IGNORECASE)
PS_FUNCTION = re.compile(r"(?im)^function\s+(\w+-[\w-]+)")


class WindowsInstallerModules(unittest.TestCase):
    def assert_available(self, script, allowed):
        source = PS_TEXT.sub(" ", script).lower()
        commands = set(PS_COMMAND.findall(source))
        local = set(PS_FUNCTION.findall(source))
        self.assertEqual(sorted(commands - allowed - local), [], "commands unavailable to this installer")

    def test_install_scripts_use_commands_available_without_inherited_modules(self):
        install = ROOT / "install"
        bootstrap = (install / "bootstrap.ps1").read_text()
        remaining = bootstrap
        available = CORE.copy()
        for module, commands in SYSTEM_MODULES.items():
            source = f"Import-Module ([IO.Path]::Combine($PSHOME, 'Modules', '{module}', '{module}.psd1'))"
            before, separator, remaining = remaining.partition(source)
            self.assertTrue(separator, f"{module} must be loaded from this PowerShell's own modules")
            self.assert_available(before, available)
            available.update(commands)
        available.update(PS_FUNCTION.findall(bootstrap.lower()))

        # Read the same prelude and body that are concatenated into install-online.ps1.
        online = (install / "online.ps1.in").read_text()
        installer = (install / "install.ps1").read_text()
        entry = ". ([IO.Path]::Combine($PSScriptRoot, 'bootstrap.ps1'))"
        before, separator, after = installer.partition(entry)
        self.assertTrue(separator, "install.ps1 must load the bootstrap before using its modules")
        self.assert_available(before, CORE)
        for name, script in (
            ("bootstrap.ps1", remaining),
            ("install.ps1", after),
            ("install-online.ps1", online),
        ):
            with self.subTest(script=name):
                self.assert_available(script, available)
        self.assert_available((install / "uninstall.ps1").read_text(), CORE)
        launch = online.index("[IO.Path]::Combine($desktop, 'powershell.exe')")
        self.assertIn("$env:PSModulePath = [IO.Path]::Combine($desktop, 'Modules')", online[:launch])
        self.assertIn("$env:PSModulePath = $previousModules", online[launch:])

        command = (ROOT / "install" / "start-here" / "Install Portsmith.cmd").read_text().splitlines()
        launcher = next(index for index, line in enumerate(command) if "powershell.exe" in line)
        self.assertIn(
            r'set "PSModulePath=%SystemRoot%\System32\WindowsPowerShell\v1.0\Modules"',
            command[:launcher],
        )
        shim = setup.windows_launcher_text(PureWindowsPath(r"C:\Portsmith\python.exe"))
        self.assertEqual(shim.splitlines()[1], "$env:PSModulePath = [IO.Path]::Combine($PSHOME, 'Modules')")
        self.assert_available(shim, CORE | set().union(*SYSTEM_MODULES.values()))

    def test_shortcut_powershell_child_gets_the_windows_module_path(self):
        powershell = PureWindowsPath(r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe")
        inherited = r"C:\Program Files\PowerShell\7\Modules"
        with (
            patch.dict(os.environ, PSMODULEPATH=inherited),
            patch.object(setup, "windows_powershell", return_value=powershell),
            patch.object(setup.subprocess, "run", return_value=SimpleNamespace(stdout="shortcut")) as run,
        ):
            self.assertEqual(setup.powershell("New-Object -ComObject WScript.Shell"), "shortcut")
            self.assertEqual(os.environ["PSMODULEPATH"], inherited)
        self.assertEqual(run.call_args.kwargs["env"]["PSMODULEPATH"], str(powershell.parent / "Modules"))

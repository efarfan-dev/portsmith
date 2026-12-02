"""Check the boundaries that make a Portsmith bundle relocatable."""

from configparser import ConfigParser
import os
from pathlib import Path
import plistlib
import stat
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from mission_control_next import __version__
from mission_control_next.llvm_clang import local_analysis
from mission_control_next.startup import processes
from test_install import download, install_module, setup


with patch.dict(sys.modules, make_download=download, portsmith_setup=setup):
    pack = install_module("build_bundle")


class BundleProcesses(unittest.TestCase):
    def test_frozen_children_never_pass_python_interpreter_flags_to_the_app(self):
        module = "mission_control_next.llvm_clang.symbol_probe"
        path = Path("path with spaces/symbol_probe.py")
        with patch.object(processes, "frozen", return_value=False):
            self.assertEqual(processes.probe_command(module, path, "-I"), [sys.executable, "-I", str(path)])
        with patch.object(processes, "frozen", return_value=True):
            self.assertEqual(
                processes.probe_command(module, path, "-I"), [sys.executable, "--portsmith-process", module]
            )
            self.assertEqual(
                processes.module_command("mission_control_next.launcher", "_serve"),
                [sys.executable, "--portsmith-process", "mission_control_next.launcher", "_serve"],
            )

    def test_short_path_gets_local_tools_without_adding_the_working_directory(self):
        with TemporaryDirectory() as folder:
            home = Path(folder)
            tools = home / ".local/bin"
            tools.mkdir(parents=True)
            with patch.object(Path, "home", return_value=home), patch.dict(os.environ, PATH=".:"):
                path = processes.desktop_path().split(os.pathsep)
            self.assertIn(str(tools), path)
            self.assertNotIn(".", path)
            self.assertNotIn("", path)

    def test_source_only_trial_does_not_even_look_up_clang(self):
        with (
            patch.dict(os.environ, PORTSMITH_SOURCE_ONLY="1"),
            patch.object(local_analysis.shutil, "which", side_effect=AssertionError("looked up clang")),
        ):
            value = local_analysis.analyze({"main.cpp": b"int main() {}"}, {"os": "linux", "cpu": "arm64"})
        self.assertFalse(value["target_compiled"])
        self.assertFalse(value["code_executed"])
        self.assertIn("Local Clang is unavailable; source inspection only.", value["limitations"])


class BundleContents(unittest.TestCase):
    def test_packed_linux_desktop_entry_names_the_shipped_portsmith_mark(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            bundle = root / "Unpacked bundle"
            apps = bundle / "Portsmith"
            apps.mkdir(parents=True)
            pack.install_linux_desktop_assets(apps)
            packed = root / "Portsmith-Linux.zip"
            pack.write_zip(bundle, packed)
            with ZipFile(packed) as archive:
                entry = ConfigParser(interpolation=None)
                entry.read_string(archive.read("Portsmith/Portsmith.desktop").decode("utf-8"))
                icon = entry["Desktop Entry"]["Icon"]
                self.assertEqual(archive.read(f"Portsmith/{icon}.png"), (pack.ROOT / setup.ICON).read_bytes())

    def test_mac_app_has_portsmiths_version_before_it_is_sealed(self):
        with TemporaryDirectory() as folder:
            info = Path(folder) / "Portsmith.app/Contents/Info.plist"
            info.parent.mkdir(parents=True)
            packed = dict(
                CFBundleExecutable="Portsmith-runtime",
                CFBundleIconFile="Portsmith.icns",
                CFBundleShortVersionString="0.0.0",
            )
            info.write_bytes(plistlib.dumps(packed))
            sealed = []

            def record(command, **_):
                sealed.append((command[1], plistlib.loads(info.read_bytes())))

            with patch.object(pack, "build_mac_launcher"), patch.object(pack.subprocess, "run", side_effect=record):
                pack.finish_mac_app(Path(folder), "arm64")
            expected = dict(
                packed,
                CFBundleExecutable="Portsmith",
                CFBundleShortVersionString=__version__,
                CFBundleVersion=__version__,
            )
            self.assertEqual(sealed, [("--force", expected)] * 3 + [("--verify", expected)])

    def test_mac_archive_names_follow_the_runtime_architecture(self):
        for architecture, expected in (
            ("arm64", "Portsmith-macOS-AppleSilicon.zip"),
            ("x86_64", "Portsmith-macOS-Intel.zip"),
        ):
            with self.subTest(architecture=architecture):
                self.assertEqual(pack.archive_name("macOS", architecture), expected)
        self.assertEqual(pack.archive_name("Linux"), "Portsmith-Linux.zip")
        with self.assertRaisesRegex(ValueError, "one supported architecture"):
            pack.archive_name("macOS", "x86_64 arm64")

    def test_runtime_data_includes_hidden_helper_files_and_frozen_kit_sources(self):
        paths = pack.resource_files()
        for name in (
            "frontend/examples/thermal-drift-cpp.zip",
            "frontend/examples/shopping-total.zip",
            "frontend/examples/mio.zip",
            "github/worker_provenance.json",
            "github/worker_template/.github/workflows/byteorder-repaired-build.yml",
            "baseline_creation/capture_kit.py",
            "baseline_creation/portable_format.py",
            "ai/codex/codex_model_policy.json",
        ):
            self.assertIn(name, paths)
        for prefix in ("frontend/fonts/", "reports/fonts/", "github/worker_versions/", "storage/migrations/"):
            self.assertTrue(any(path.startswith(prefix) for path in paths), prefix)
        self.assertNotIn("startup/launcher.py", paths)

    @unittest.skipUnless(os.name == "posix", "checks the Unix ZIP link and executable representation")
    def test_zip_preserves_relative_links_and_refuses_a_link_outside_the_app(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            bundle = root / "App With Spaces"
            bundle.mkdir()
            binary = bundle / "Portsmith"
            binary.write_bytes(b"fixture")
            binary.chmod(0o755)
            (bundle / "relative").symlink_to("Portsmith")
            packed = root / "artifact.zip"
            pack.write_zip(bundle, packed)
            with ZipFile(packed) as archive:
                self.assertEqual(archive.read("relative"), b"Portsmith")
                self.assertTrue(stat.S_ISLNK(archive.getinfo("relative").external_attr >> 16))
                self.assertEqual(archive.getinfo("Portsmith").external_attr >> 16 & 0o777, 0o755)
            (root / "private").write_text("keep outside")
            (bundle / "escape").symlink_to("../private")
            with self.assertRaisesRegex(ValueError, "leaves the bundle"):
                pack.write_zip(bundle, root / "unsafe.zip")

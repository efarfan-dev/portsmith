"""Installing, upgrading and uninstalling Portsmith (install/portsmith_setup.py), with no network.

The real install downloads Portsmith's pinned packages from PyPI, so here the step that does that
is replaced by one that only makes an empty environment. Everything else is the real code: the
package lists in pyproject.toml, the start command it writes, the launcher that command runs, and
the uninstall. The whole install, with downloads, is tried by .github/workflows/install.yml.
"""

import hashlib
import importlib.util
import os
from pathlib import Path
import plistlib
import re
import shlex
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import venv

from mission_control_next import frontend

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
PACKAGE = SRC / "mission_control_next"


def load_setup():
    spec = importlib.util.spec_from_file_location("portsmith_setup", ROOT / "install" / "portsmith_setup.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


setup = load_setup()


# ----- what pyproject.toml packages -----


def _strings(text):
    return re.findall(r'"([^"]*)"', text)


def _table(text, name):
    found = re.search(r"^\[%s\]\n(.*?)(?=^\[|\Z)" % re.escape(name), text, re.S | re.M)
    return found.group(1) if found else ""


def packaging(text):
    """packages, package-data and exclude-package-data, read from pyproject.toml's text.

    A small reader of our own, because Python 3.9 has no TOML reader. Where Python has one
    (3.11 and later), a test below checks the two agree.
    """
    packages = _strings(re.search(r"^packages = \[(.*?)\]", _table(text, "tool.setuptools"), re.S | re.M).group(1))
    tables = []
    for name in ("tool.setuptools.package-data", "tool.setuptools.exclude-package-data"):
        entries = re.findall(r'^"?([\w.*]+)"? = \[(.*?)\]', _table(text, name), re.S | re.M)
        tables.append({key: _strings(body) for key, body in entries})
    return packages, tables[0], tables[1]


def every_file(root):
    return {p for p in root.rglob("*") if p.is_file() and "__pycache__" not in p.parts}


def unpackaged(text, src=SRC):
    """Files under src/mission_control_next that the lists in pyproject.toml leave out of the package."""
    packages, data, exclude = packaging(text)
    included = set()
    for package in packages:
        included |= set((src / package.replace(".", "/")).glob("*.py"))
    for package, patterns in data.items():
        folder = src / package.replace(".", "/")
        for pattern in patterns:
            included |= {p for p in folder.glob(pattern) if p.is_file()}
    for patterns in exclude.values():
        included = {p for p in included if not any(p.match(pattern) for pattern in patterns)}
    return sorted(p.relative_to(src).as_posix() for p in every_file(src / "mission_control_next") - included)


class EveryServedFileIsPackaged(unittest.TestCase):
    """A file left out of the package works from the source folder and is missing once installed."""

    def setUp(self):
        self.text = (ROOT / "pyproject.toml").read_text()

    def test_every_file_of_the_app_is_in_the_package(self):
        self.assertEqual(unpackaged(self.text), [], "add these to [tool.setuptools.package-data] in pyproject.toml")

    def without(self, entry):
        changed = self.text.replace(entry, "", 1)
        self.assertNotEqual(changed, self.text, "the planted fault must really change the lists")
        return unpackaged(changed)

    def test_a_file_left_out_of_the_lists_is_found(self):
        self.assertIn("mission_control_next/frontend/fonts/Onest-latin.woff2", self.without('"fonts/*.woff2",'))
        self.assertEqual(
            self.without('"examples/shopping-total.zip",'),
            ["mission_control_next/frontend/examples/shopping-total.zip"],
        )
        self.assertIn("mission_control_next/storage/database.py", self.without('"mission_control_next.storage",'))
        self.assertIn("mission_control_next/storage/migrations/001_foundation.sql", self.without('"migrations/*.sql"'))

    @unittest.skipIf(sys.version_info < (3, 11), "Python 3.11 is the first with a TOML reader; 3.13 runs this")
    def test_our_reader_agrees_with_pythons_toml_reader(self):
        import tomllib

        tool = tomllib.loads(self.text)["tool"]["setuptools"]
        self.assertEqual(packaging(self.text), (tool["packages"], tool["package-data"], tool["exclude-package-data"]))

    def test_every_page_and_everything_it_names_is_served_from_the_package_files(self):
        """Each page, each file a page names, each font in fonts.css, and both examples."""
        named = set()
        for page in ["/", *("/" + name for name in frontend.PAGES)]:
            found = frontend.read_asset(page)
            self.assertIsNotNone(found, page)
            for path in re.findall(r'(?:href|src)="(/[^"#?]*)"', found[0].decode()):
                if path != "/" and not path.startswith("/api/"):
                    named.add(path)
        fonts = re.findall(r"url\(([^)]+)\)", (PACKAGE / "frontend/fonts/fonts.css").read_text())
        self.assertGreater(len(fonts), 5)
        named |= {"/fonts/" + font.strip("'\"") for font in fonts}
        named |= {"/" + example for example in frontend.EXAMPLE_DOWNLOADS}
        missing = sorted(path for path in named if frontend.read_asset(path) is None)
        self.assertEqual(missing, [])
        self.assertIsNone(frontend.read_asset("/fonts/no-such-font.woff2"))


# ----- install, upgrade and uninstall -----


def fake_prepare(environment, source):
    """Stands in for the real build: makes what a Python environment looks like, with no download."""
    (environment / ("Scripts" if os.name == "nt" else "bin")).mkdir(parents=True, exist_ok=True)
    (environment / "pyvenv.cfg").write_text("home = nowhere\n")
    setup.environment_python(environment).write_text("")


def snapshot(root):
    """Every folder and file under root, with each file's contents."""
    result = {}
    for path in sorted(root.rglob("*")):
        key = path.relative_to(root).as_posix()
        result[key] = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "folder"
    return result


class InstallAndUninstall(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        self.lay = setup.layout(self.root / "data" / "Mission Control Next", self.root / "bin")
        # Things a person already has: saved checks, settings, a log, and another program
        # beside where the start command goes.
        (self.lay.home / "projects" / ".local").mkdir(parents=True)
        (self.lay.home / "projects" / ".local" / "development.sqlite3").write_bytes(b"saved checks")
        (self.lay.home / "settings.json").write_text("{}")
        (self.lay.home / "launcher.log").write_text("earlier runs\n")
        (self.lay.home / "environment-notes.txt").write_text("mine")
        self.lay.command.parent.mkdir()
        (self.lay.command.parent / "other-tool").write_text("someone else's")

    def tearDown(self):
        self.folder.cleanup()

    def install(self, lay=None):
        with mock.patch("sys.stdout"):
            return setup.install(lay or self.lay, prepare=fake_prepare)

    def uninstall(self, lay=None):
        with mock.patch("sys.stdout"):
            return setup.uninstall(lay or self.lay)

    def test_uninstall_leaves_exactly_what_was_there_before_install(self):
        before = snapshot(self.root)
        self.install()
        self.assertTrue(setup.is_our_command(self.lay.command))
        self.assertTrue((self.lay.environment / "pyvenv.cfg").is_file())
        self.assertTrue((self.lay.home / setup.RECORD).is_file())
        removed = self.uninstall()
        self.assertEqual(snapshot(self.root), before)
        self.assertEqual(set(removed), {self.lay.command, self.lay.environment, self.lay.home / setup.RECORD})

    def test_folders_install_made_go_with_it_and_saved_checks_stay(self):
        lay = setup.layout(self.root / "new" / "Data", self.root / "new-home" / ".local" / "bin")
        self.install(lay)
        (lay.home / "projects").mkdir()
        (lay.home / "projects" / "a-check.sqlite3").write_bytes(b"made by using the app")
        self.uninstall(lay)
        self.assertFalse((self.root / "new-home").exists(), "the start command's folder and its new parents go")
        self.assertEqual(
            sorted(snapshot(self.root / "new")), ["Data", "Data/projects", "Data/projects/a-check.sqlite3"]
        )
        self.assertEqual((lay.home / "projects" / "a-check.sqlite3").read_bytes(), b"made by using the app")

    def test_an_upgrade_leaves_saved_checks_alone(self):
        self.install()
        before = snapshot(self.lay.home)
        (self.lay.environment / "old-file").write_text("from the earlier version")
        self.install()
        after = snapshot(self.lay.home)
        for name in ("projects/.local/development.sqlite3", "settings.json", "launcher.log", "environment-notes.txt"):
            self.assertEqual(after[name], before[name], name)
        self.assertTrue(setup.read_record(self.lay.home)["environment_created"])

    def test_a_program_of_the_same_name_is_never_replaced_or_removed(self):
        self.lay.command.write_text("#!/bin/sh\necho another portsmith\n")
        before = snapshot(self.root)
        with self.assertRaises(SystemExit):
            self.install()
        self.assertEqual(snapshot(self.root), before, "a refused install changes nothing")
        # Installed elsewhere, with a record that names that other program: uninstall keeps it.
        lay = self.lay._replace(command=self.root / "elsewhere" / self.lay.command.name)
        self.install(lay)
        record = setup.read_record(lay.home)
        record["command"] = str(self.lay.command)
        setup.write_record(lay.home, record)
        self.uninstall(lay)
        self.assertEqual(self.lay.command.read_text(), "#!/bin/sh\necho another portsmith\n")

    # ----- what a person double-clicks: Portsmith.app on a Mac, a menu entry on Linux -----

    def with_app(self, name="Portsmith.app"):
        return self.lay._replace(app=self.root / "Applications" / name)

    def test_the_app_goes_in_and_out_with_everything_else(self):
        (self.root / "Applications" / "Other.app").mkdir(parents=True)
        (self.root / "Applications" / "Other.app" / "note").write_text("someone else's")
        before = snapshot(self.root)
        lay = self.with_app()
        self.install(lay)
        self.assertTrue(setup.is_our_app(lay.app))
        program = lay.app / "Contents" / "MacOS" / "Portsmith"
        self.assertIn("-I -m mission_control_next.launcher start", program.read_text())
        self.assertIn(str(setup.environment_python(lay.environment)), program.read_text())
        if os.name != "nt":
            self.assertTrue(os.access(program, os.X_OK), "the system must be able to run it")
        with (lay.app / "Contents" / "Info.plist").open("rb") as stream:
            details = plistlib.load(stream)
        self.assertEqual((details["CFBundleExecutable"], details["CFBundlePackageType"]), ("Portsmith", "APPL"))
        self.assertEqual(setup.read_record(lay.home)["app"], str(lay.app))
        self.assertIn(str(lay.app), "\n".join(setup.where_lines(lay)))
        self.assertIn("Open Portsmith from", setup.start_advice(lay)[0])
        removed = self.uninstall(lay)
        self.assertIn(lay.app, removed)
        self.assertEqual(snapshot(self.root), before, "someone else's app, and everything else, is as it was")

    def test_the_applications_folder_goes_only_if_install_made_it(self):
        before = snapshot(self.root)
        lay = self.with_app()  # there is no Applications folder yet
        self.install(lay)
        self.uninstall(lay)
        self.assertEqual(snapshot(self.root), before)

    def test_an_app_of_the_same_name_is_never_replaced_or_removed(self):
        lay = self.with_app()
        (lay.app / "Contents").mkdir(parents=True)
        (lay.app / "Contents" / "Info.plist").write_bytes(plistlib.dumps({"CFBundleName": "Portsmith"}))
        before = snapshot(self.root)
        with self.assertRaises(SystemExit):
            self.install(lay)
        self.assertEqual(snapshot(self.root), before, "a refused install changes nothing")
        # Installed with another name, and a record that points at the stranger: uninstall keeps it.
        other = self.with_app("Portsmith Two.app")
        self.install(other)
        record = setup.read_record(other.home)
        record["app"] = str(lay.app)
        setup.write_record(other.home, record)
        self.uninstall(other)
        self.assertTrue((lay.app / "Contents" / "Info.plist").is_file())
        # A link of that name is not ours either, whatever it points at.
        self.assertFalse(setup.is_our_app(self.root / "nowhere.app"))

    def test_an_upgrade_writes_the_app_again(self):
        lay = self.with_app()
        self.install(lay)
        program = lay.app / "Contents" / "MacOS" / "Portsmith"
        program.write_text("stale")
        (lay.app / "Contents" / "left-over").write_text("from an older version")
        self.install(lay)
        self.assertIn("launcher start", program.read_text())
        self.assertFalse((lay.app / "Contents" / "left-over").exists())
        self.assertFalse(lay.app.with_name(lay.app.name + ".new").exists())

    def test_on_linux_it_is_an_entry_in_the_applications_menu(self):
        before = snapshot(self.root)
        lay = self.lay._replace(app=self.root / "share" / "applications" / "portsmith.desktop")
        self.install(lay)
        entry = lay.app.read_text()
        self.assertTrue(entry.startswith("[Desktop Entry]\n"))
        self.assertIn("Exec=" + shlex.quote(str(lay.command)) + " start\n", entry)
        self.assertTrue(setup.is_our_app(lay.app))
        self.assertIn("applications menu", setup.start_advice(lay)[0])
        self.uninstall(lay)
        self.assertEqual(snapshot(self.root), before)
        # An entry of that name that someone else wrote stays, and stops the install.
        lay.app.parent.mkdir(parents=True)
        lay.app.write_text("[Desktop Entry]\nName=Another Portsmith\n")
        with self.assertRaises(SystemExit):
            self.install(lay)
        self.assertEqual(lay.app.read_text(), "[Desktop Entry]\nName=Another Portsmith\n")

    def test_with_no_app_asked_for_none_is_written_or_recorded(self):
        self.install()
        self.assertNotIn("app", setup.read_record(self.lay.home))
        self.assertEqual(len(setup.where_lines(self.lay)), 4)
        self.assertFalse(setup.start_advice(self.lay)[0].startswith("Open Portsmith"))

    @unittest.skipIf(os.name == "nt", "a shell script is what a Mac runs")
    def test_double_clicking_runs_exactly_what_the_start_command_runs(self):
        """The environment's Python is replaced by a script that writes down how it was called."""
        lay = self.with_app()
        self.install(lay)
        called = self.root / "called.txt"
        python = setup.environment_python(lay.environment)
        python.write_text('#!/bin/sh\necho "$@" > %s\n' % shlex.quote(str(called)))
        python.chmod(0o755)
        subprocess.run([str(lay.app / "Contents" / "MacOS" / "Portsmith")], check=True, timeout=30)
        self.assertEqual(called.read_text().strip(), "-I -m mission_control_next.launcher start")

    @unittest.skipUnless(sys.platform == "darwin", "the icon is made with the Mac's own tools")
    def test_on_a_mac_the_app_carries_the_portsmith_icon(self):
        lay = self.with_app()
        self.install(lay)
        icon = lay.app / "Contents" / "Resources" / "Portsmith.icns"
        self.assertEqual(icon.read_bytes()[:4], b"icns")
        with (lay.app / "Contents" / "Info.plist").open("rb") as stream:
            self.assertEqual(plistlib.load(stream)["CFBundleIconFile"], "Portsmith")

    def test_without_the_picture_the_app_is_still_written(self):
        lay = self.with_app()
        with mock.patch("sys.stdout"):
            setup.install(lay, source=self.root / "no-such-source", prepare=fake_prepare)
        self.assertTrue(setup.is_our_app(lay.app))
        with (lay.app / "Contents" / "Info.plist").open("rb") as stream:
            self.assertNotIn("CFBundleIconFile", plistlib.load(stream))

    def test_uninstall_removes_no_environment_but_the_one_in_the_data_folder(self):
        self.install()
        outside = self.root / "someone-elses-venv"
        fake_prepare(outside, ROOT)
        record = setup.read_record(self.lay.home)
        record["environment"] = str(outside)
        setup.write_record(self.lay.home, record)
        self.uninstall()
        self.assertTrue((outside / "pyvenv.cfg").is_file())

    def test_a_folder_that_is_not_an_environment_is_left_alone(self):
        (self.lay.environment).mkdir()
        (self.lay.environment / "something.txt").write_text("not a venv")
        with self.assertRaises(SystemExit):
            self.install()
        self.assertEqual((self.lay.environment / "something.txt").read_text(), "not a venv")

    def test_without_a_record_uninstall_removes_nothing(self):
        fake_prepare(self.lay.environment, ROOT)
        before = snapshot(self.root)
        self.assertEqual(self.uninstall(), [])
        self.assertEqual(snapshot(self.root), before)


# ----- where the start command keeps data -----


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class TheStartCommandUsesTheDataFolderItClaims(unittest.TestCase):
    """Install says where your checks are kept; the command it writes must use exactly that folder."""

    def test_the_written_start_command_keeps_data_where_install_says(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder) / "home"
            home.mkdir()
            env = {
                key: value
                for key, value in os.environ.items()
                if not key.startswith(("PYTHON", "XDG_")) and key not in ("LOCALAPPDATA", "APPDATA")
            }
            env.update(HOME=str(home), USERPROFILE=str(home), PYTHONDONTWRITEBYTECODE="1")
            env.update(LOCALAPPDATA=str(home / "AppData" / "Local"), APPDATA=str(home / "AppData" / "Roaming"))
            # What install prints, worked out in a separate Python with that home.
            told = subprocess.run(
                [sys.executable, str(ROOT / "install" / "portsmith_setup.py"), "where"],
                env=env,
                capture_output=True,
                text=True,
                check=True,
            ).stdout
            claimed = Path(re.search(r"^Data folder [^:]*: (.*)$", told, re.M).group(1))
            command = Path(re.search(r"^Start command: (.*)$", told, re.M).group(1))
            expected = {
                "darwin": home / "Library" / "Application Support" / "Mission Control Next",
                "win32": home / "AppData" / "Local" / "Mission Control Next",
            }.get(sys.platform, home / ".local" / "share" / "mission-control-next")
            self.assertEqual(claimed, expected, "the folder the README names")
            self.assertEqual(re.search(r"^Saved checks: (.*)$", told, re.M).group(1), str(expected / "projects"))

            # Install with a real (empty) environment that sees this folder's source. It is kept
            # outside the data folder here so the data folder can be removed again, and the test
            # can watch the start command make it.
            def prepare(environment, source):
                venv.EnvBuilder(with_pip=False).create(environment)
                purelib = subprocess.run(
                    [
                        str(setup.environment_python(environment)),
                        "-c",
                        "import sysconfig; print(sysconfig.get_paths()['purelib'])",
                    ],
                    capture_output=True,
                    text=True,
                    check=True,
                ).stdout.strip()
                (Path(purelib) / "portsmith-source.pth").write_text(str(SRC) + "\n")

            lay = setup.Layout(claimed, Path(folder) / "environment", command)
            with mock.patch("sys.stdout"):
                setup.install(lay, prepare=prepare)
            self.assertTrue(setup.is_our_command(command))
            (claimed / setup.RECORD).unlink()
            claimed.rmdir()
            folders_before = {p for p in home.rglob("*") if p.is_dir()}

            run = ["cmd", "/c", str(command)] if os.name == "nt" else [str(command)]
            shown = subprocess.run(
                [*run, "status", "--port", str(free_port())], env=env, capture_output=True, text=True, timeout=60
            )
            self.assertEqual(shown.stdout.strip(), "No managed server", shown.stderr)
            self.assertEqual({p for p in home.rglob("*") if p.is_dir()} - folders_before, {claimed})


# ----- what the person brings -----


class WhatThePersonBrings(unittest.TestCase):
    def test_each_missing_tool_is_named_with_what_it_is_for_and_that_portsmith_starts_without_it(self):
        with tempfile.TemporaryDirectory() as empty:
            report = "\n".join(setup.tool_report(search=empty))
        for name in ("Clang: not found", "GitHub CLI: not found", "neither Codex nor Claude Code was found"):
            self.assertIn(name, report)
        self.assertEqual(report.count("It is for:"), 3)
        self.assertEqual(report.count("Portsmith starts without it."), 3)

    def test_tools_that_are_present_are_reported_as_found(self):
        with tempfile.TemporaryDirectory() as folder:
            for name in ("clang", "gh", "claude"):
                program = Path(folder) / (name + (".exe" if os.name == "nt" else ""))
                program.write_text("#!/bin/sh\n")
                program.chmod(0o755)
            report = "\n".join(setup.tool_report(search=folder))
        self.assertIn("Clang: found at", report)
        self.assertIn("GitHub CLI: found at", report)
        self.assertIn("Claude Code: found at", report)
        self.assertNotIn("not found", report)
        self.assertNotIn("starts without it", report)


if __name__ == "__main__":
    unittest.main()

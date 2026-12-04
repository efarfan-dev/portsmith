"""Installing, upgrading and uninstalling Portsmith (install/portsmith_setup.py), with no network.

The real install downloads Portsmith's pinned packages from PyPI, so here the step that does that
is replaced by one that only makes an empty environment. Everything else is the real code: the
package lists in pyproject.toml, the start command it writes, the launcher that command runs, and
the uninstall. The whole install, with downloads, is tried by .github/workflows/install.yml.
"""

from contextlib import redirect_stdout
import hashlib
import io
import json
import importlib.util
import os
from pathlib import Path, PureWindowsPath
import plistlib
import re
import shlex
import shutil
import socket
import struct
import subprocess
import sys
import tarfile
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock
import venv
import zipfile

from mission_control_next import frontend

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
PACKAGE = SRC / "mission_control_next"


def install_module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "install" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


setup = install_module("portsmith_setup")
with mock.patch.dict(sys.modules, portsmith_setup=setup):
    verify = install_module("verify_install")
download = install_module("make_download")


class NoPythonInstallTrial(unittest.TestCase):
    def test_windows_system_path_when_environment_names_are_uppercase(self):
        with (
            mock.patch.object(sys, "path", sys.path[:]),
            mock.patch.dict(sys.modules, portsmith_setup=setup, verify_install=verify, make_download=download),
        ):
            trial = install_module("try_install")
        system_root = r"D:\Windows Folder"
        system_path = system_root + r"\System32"
        expected = system_path + ";" + system_path + r"\WindowsPowerShell\v1.0"
        for key in ("SYSTEMROOT", "SystemRoot"):
            with self.subTest(system_root_key=key):
                env = {
                    key: system_root,
                    "PATH": r"C:\Python313",
                    "PORTSMITH_PYTHON": r"C:\Python313\python.exe",
                    "PORTSMITH_NO_BOOTSTRAP": "1",
                }
                windows = SimpleNamespace(name="nt", environ=env, pathsep=";")
                tools = mock.Mock(spec=shutil)
                tools.which.return_value = None
                with (
                    mock.patch.object(trial, "os", windows),
                    mock.patch.object(trial, "Path", PureWindowsPath),
                    mock.patch.object(trial, "shutil", tools),
                ):
                    result = trial.without_python_on_path(PureWindowsPath(r"D:\Trial Folder"))
                self.assertEqual(result["PATH"], expected)
                self.assertNotIn("PORTSMITH_PYTHON", result)
                self.assertNotIn("PORTSMITH_NO_BOOTSTRAP", result)
                self.assertEqual(env["PATH"], r"C:\Python313")
                self.assertEqual(
                    tools.which.call_args_list, [mock.call(name, path=expected) for name in trial.PYTHON_COMMANDS]
                )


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
        """Each page, each file a page names, each font in fonts.css, and every example."""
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

    def install(self, lay=None, source=ROOT):
        with mock.patch("sys.stdout"):
            return setup.install(lay or self.lay, source=source, prepare=fake_prepare)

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

    @unittest.skipIf(os.name == "nt", "a Windows path is written differently in a Linux menu entry")
    def test_on_linux_it_is_an_entry_in_the_applications_menu(self):
        before = snapshot(self.root)
        lay = self.lay._replace(app=self.root / "share" / "applications" / "portsmith.desktop")
        self.install(lay)
        entry = lay.app.read_text()
        self.assertTrue(entry.startswith("[Desktop Entry]\n"))
        self.assertIn('Exec="' + str(lay.command) + '" start --desktop\n', entry)
        self.assertIn("Terminal=false\n", entry)
        icon = setup.linux_icon(lay)
        self.assertIn("Icon=" + setup.desktop_value(str(icon)) + "\n", entry)
        self.assertEqual(icon.read_bytes(), (ROOT / setup.ICON).read_bytes())
        if os.name != "nt":
            self.assertEqual(verify.desktop_problems(lay, setup.environment_python(lay.environment)), [])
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
    def test_double_clicking_runs_the_installed_command_after_the_extraction_is_deleted(self):
        """A desktop launch must work even when the source and original icon have gone."""
        lay = self.with_app()
        extracted = self.root / "Unzipped Portsmith"
        picture = extracted / setup.ICON
        picture.parent.mkdir(parents=True)
        shutil.copyfile(ROOT / setup.ICON, picture)
        self.install(lay, source=extracted)
        shutil.rmtree(extracted)
        called = self.root / "called.txt"
        python = setup.environment_python(lay.environment)
        python.write_text('#!/bin/sh\necho "$@" > %s\n' % shlex.quote(str(called)))
        python.chmod(0o755)
        subprocess.run([str(lay.app / "Contents" / "MacOS" / "Portsmith")], check=True, timeout=30)
        self.assertEqual(called.read_text().strip(), "-I -m mission_control_next.launcher start --desktop")
        self.assertEqual(verify.desktop_problems(lay, python), [])

    @unittest.skipIf(os.name == "nt", "the .desktop entry launches a shell script")
    def test_the_linux_entry_executes_the_installed_copy_and_reports_a_missing_python(self):
        lay = self.lay._replace(
            command=self.root / "user bin" / "portsmith", app=self.root / "menu" / "portsmith.desktop"
        )
        self.install(lay)
        executable = setup.environment_python(lay.environment)
        message = self.root / "message"
        invoked = self.root / "invoked"
        zenity = self.root / "zenity"
        zenity.write_text(
            '#!/bin/sh\nfor arg; do last=$arg; done\nprintf "%s" "$last" > %s\n' % ("%s", shlex.quote(str(message)))
        )
        zenity.chmod(0o755)
        command = shlex.split(next(line[5:] for line in lay.app.read_text().splitlines() if line.startswith("Exec=")))
        session = dict(os.environ, PATH=str(self.root))
        executable.unlink()
        failure = subprocess.run(command, env=session, timeout=10)
        self.assertEqual(failure.returncode, 1)
        self.assertEqual(message.read_text(), "--text=" + setup.MISSING_PYTHON)

        executable.write_text(
            '#!/bin/sh\ncase "$2" in -c) exit 0;; esac\nprintf "%s" "$*" > %s\n' % ("%s", shlex.quote(str(invoked)))
        )
        executable.chmod(0o755)
        subprocess.run(command, env=session, check=True, timeout=10)
        self.assertEqual(invoked.read_text(), "-I -m mission_control_next.launcher start --desktop")
        self.uninstall(lay)
        self.assertEqual(verify.desktop_leftovers(lay), [])

    @unittest.skipIf(os.name == "nt", "a shell script is what a Mac runs")
    def test_the_mac_bundle_shows_one_sentence_when_python_is_missing(self):
        lay = self.with_app()
        self.install(lay)
        setup.environment_python(lay.environment).unlink()
        receipt = self.root / "dialog"
        dialog = self.root / "osascript"
        dialog.write_text(
            '#!/bin/sh\nfor arg; do last=$arg; done\nprintf "%s" "$last" > %s\n' % ("%s", shlex.quote(str(receipt)))
        )
        dialog.chmod(0o755)
        program = lay.app / "Contents" / "MacOS" / "Portsmith"
        program.write_text(program.read_text().replace("/usr/bin/osascript", shlex.quote(str(dialog))))
        failure = subprocess.run([str(program)], timeout=10)
        self.assertEqual(failure.returncode, 1)
        self.assertEqual(receipt.read_text(), setup.MISSING_PYTHON)
        self.uninstall(lay)
        self.assertEqual(verify.desktop_leftovers(lay), [])

    def test_windows_start_menu_points_to_a_hidden_launcher_with_a_real_icon(self):
        lay = self.lay._replace(app=self.root / "Start Menu" / "Programs" / "Portsmith.lnk")
        script, icon = setup.windows_companions(lay.command)
        windows = self.root / "Windows" / "powershell.exe"
        native_calls = []
        settings = dict(
            TargetPath=str(windows),
            Arguments=subprocess.list2cmdline(setup.windows_launch_options(script)),
            WorkingDirectory=str(script.parent),
            IconLocation=str(icon) + ",0",
            Description=setup.APP_MARKER,
        )

        def play_powershell(code):
            native_calls.append(code)
            if "$link.Save()" in code:
                destination = re.search(r"CreateShortcut\('([^']+)'\)", code).group(1)
                Path(destination).write_bytes(b"reviewed Windows link fixture")
                return ""
            return json.dumps(settings)

        with (
            mock.patch.object(setup, "windows_powershell", return_value=windows),
            mock.patch.object(setup, "powershell", side_effect=play_powershell),
        ):
            self.install(lay)
            record = setup.read_record(lay.home)
            self.assertEqual(record["app"], str(lay.app))
            self.assertFalse(setup.is_our_app(lay.app), "a link without a record is never owned")
            self.assertTrue(setup.is_our_app(lay.app, record))
            self.assertIn("Start menu", setup.start_advice(lay)[0])
            for field, value in settings.items():
                self.assertIn("$link." + field + " = " + setup.ps_string(value), native_calls[0])
            self.assertIn("-WindowStyle Hidden", native_calls[0])
            self.assertIn("mission_control_next.launcher start --desktop", script.read_text(encoding="utf-8-sig"))
            self.assertIn("System.Windows.Forms.MessageBox", script.read_text(encoding="utf-8-sig"))
            self.assertIn(setup.ps_string(setup.MISSING_PYTHON), script.read_text(encoding="utf-8-sig"))
            raw = icon.read_bytes()
            sizes = (16, 20, 24, 30, 32, 36, 40, 48, 60, 64, 72, 80, 96, 128, 192, 256)
            self.assertEqual(struct.unpack_from("<HHH", raw), (0, 1, len(sizes)))
            self.assertEqual(raw, (ROOT / setup.WINDOWS_ICON).read_bytes())
            for index, size in enumerate(sizes):
                width, height, _, _, _, depth, length, offset = struct.unpack_from("<BBBBHHII", raw, 6 + 16 * index)
                self.assertEqual((width or 256, height or 256, depth), (size, size, 32))
                png = raw[offset : offset + length]
                self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
                self.assertEqual(struct.unpack_from(">II", png, 16), (size, size))
            installed_python = lay.environment / "Scripts/python.exe"
            with mock.patch.object(setup, "environment_python", return_value=installed_python):
                self.assertEqual(verify.desktop_problems(lay, installed_python), [])
                settings["Arguments"] = settings["Arguments"].replace("Hidden", "Normal")
                self.assertTrue(verify.desktop_problems(lay, installed_python))
            self.assertIn(lay.app, self.uninstall(lay))
            self.assertEqual(verify.desktop_leftovers(lay), [])

    def test_windows_uninstall_leaves_an_unrecorded_or_replaced_shortcut_alone(self):
        lay = self.lay._replace(app=self.root / "menus" / "Portsmith.lnk")
        lay.app.parent.mkdir()
        lay.app.write_bytes(b"someone else's shortcut")
        with self.assertRaises(SystemExit):
            self.install(lay)
        self.assertEqual(lay.app.read_bytes(), b"someone else's shortcut")
        lay.app.unlink()

        def create(code):
            destination = re.search(r"CreateShortcut\('([^']+)'\)", code).group(1)
            Path(destination).write_bytes(b"shortcut written by setup")

        with (
            mock.patch.object(setup, "windows_powershell", return_value=self.root / "powershell.exe"),
            mock.patch.object(setup, "powershell", side_effect=create),
        ):
            self.install(lay)
        lay.app.write_bytes(b"user replaced shortcut")
        removed = self.uninstall(lay)
        self.assertNotIn(lay.app, removed)
        self.assertEqual(lay.app.read_bytes(), b"user replaced shortcut")
        self.assertTrue(all(not path.exists() for path in setup.windows_companions(lay.command)))

    def test_every_icon_is_a_square_picture_with_a_clear_background(self):
        """The icons are the P on its glass tile. They once were the plain logo, which has no tile."""
        images = setup.ICON.parent
        logo = (ROOT / images / "portsmith-mark.png").read_bytes()
        for picture, size in ((setup.ICON, 512), (setup.MAC_ICON, 1024), (images / "portsmith-tab.png", 64)):
            with self.subTest(picture=str(picture)):
                raw = (ROOT / picture).read_bytes()
                self.assertEqual(raw[:8], b"\x89PNG\r\n\x1a\n")
                width, height, depth, kind = struct.unpack_from(">IIBB", raw, 16)
                self.assertEqual((width, height, depth, kind), (size, size, 8, 6), "8-bit colour with transparency")
                self.assertNotEqual(raw, logo)
        self.assertNotEqual((ROOT / setup.ICON).read_bytes(), (ROOT / setup.MAC_ICON).read_bytes())

    def test_every_page_shows_the_same_icon_in_its_browser_tab(self):
        frontend = ROOT / "src/mission_control_next/frontend"
        pages = sorted(page for page in frontend.rglob("*.html"))
        self.assertEqual(len(pages), 5)
        for page in pages:
            with self.subTest(page=page.name):
                text = page.read_text(encoding="utf-8")
                self.assertEqual(
                    re.findall(r'<link rel="(icon|apple-touch-icon)"[^>]* href="([^"]+)"', text),
                    [("icon", "/images/portsmith-tab.png"), ("apple-touch-icon", "/images/portsmith-icon.png")],
                )
        for icon in json.loads((frontend / "manifest.json").read_text(encoding="utf-8"))["icons"]:
            raw = (frontend / icon["src"].lstrip("/")).read_bytes()
            self.assertEqual("%dx%d" % struct.unpack_from(">II", raw, 16), icon["sizes"])

    @unittest.skipUnless(sys.platform == "darwin", "the icon is made with the Mac's own tools")
    def test_on_a_mac_the_app_carries_the_portsmith_icon(self):
        lay = self.with_app()
        with mock.patch.object(setup, "make_icon", wraps=setup.make_icon) as made:
            self.install(lay)
        self.assertEqual([call.args[0].name for call in made.call_args_list], [setup.MAC_ICON.name])
        icon = lay.app / "Contents" / "Resources" / "Portsmith.icns"
        self.assertEqual(icon.read_bytes()[:4], b"icns")
        self.assertIn(b"ic10", icon.read_bytes(), "the largest size, 1024 pixels, is in it")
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


def current(workspace, **changes):
    """Describe a running server as the launcher sees it: this version, from this copy's folder."""
    from mission_control_next import __version__
    from mission_control_next.startup import launcher

    return dict(
        dict(workspace=str(workspace), secret="s", instance="i", pid=1, version=__version__, program=launcher.PROGRAM),
        **changes,
    )


class DesktopLocationsAndReuse(unittest.TestCase):
    def test_each_platform_uses_its_own_applications_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            with mock.patch.object(setup.Path, "home", return_value=home):
                with mock.patch.object(setup.sys, "platform", "win32"), mock.patch.dict(os.environ, APPDATA=str(home)):
                    self.assertEqual(setup.default_app(), home / "Microsoft/Windows/Start Menu/Programs/Portsmith.lnk")
                with mock.patch.object(setup.sys, "platform", "darwin"):
                    self.assertEqual(setup.default_app(), home / "Applications/Portsmith.app")
                with (
                    mock.patch.object(setup.sys, "platform", "linux"),
                    mock.patch.dict(os.environ, XDG_DATA_HOME=str(home)),
                ):
                    self.assertEqual(setup.default_app(), home / "applications/portsmith.desktop")

    def test_a_desktop_click_only_opens_the_browser_when_the_workspace_already_runs(self):
        from mission_control_next.startup import launcher

        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder).resolve()
            workspace = home / "projects"
            # The other port answers, but belongs to another workspace.
            for port in (8765, 8799, 8921):
                (home / f"server-{port}.json").touch()
            entries = {8765: None, 8799: current(home / "elsewhere"), 8921: current(workspace)}
            with (
                mock.patch.object(launcher, "default_home", return_value=home),
                mock.patch.object(launcher, "workspace_for", return_value=workspace),
                mock.patch.object(launcher, "running", side_effect=lambda path, port: entries[port]),
                mock.patch.object(launcher.subprocess, "Popen", side_effect=AssertionError("a new server was started")),
                mock.patch.object(launcher.webbrowser, "open") as opened,
                mock.patch.object(sys, "argv", ["portsmith", "start", "--desktop"]),
                redirect_stdout(io.StringIO()),
            ):
                launcher.main()
            opened.assert_called_once_with("http://127.0.0.1:8921/#opening")

    def test_only_the_desktop_app_asks_for_the_opening(self):
        """Typing the command opens the plain address, and the address it prints is always plain."""
        from mission_control_next.startup import launcher

        for options, opened_at in (([], "/"), (["--desktop"], "/#opening"), (["--desktop", "--no-browser"], None)):
            with self.subTest(options), tempfile.TemporaryDirectory() as folder:
                home = Path(folder).resolve()
                workspace = home / "projects"
                printed = io.StringIO()
                with (
                    mock.patch.object(launcher, "default_home", return_value=home),
                    mock.patch.object(launcher, "workspace_for", return_value=workspace),
                    mock.patch.object(launcher, "running", return_value=current(workspace)),
                    mock.patch.object(launcher.subprocess, "Popen", side_effect=AssertionError("a server started")),
                    mock.patch.object(launcher.webbrowser, "open") as opened,
                    mock.patch.object(sys, "argv", ["portsmith", "start", "--port", "8921", *options]),
                    redirect_stdout(printed),
                ):
                    launcher.main()
                self.assertEqual(printed.getvalue(), "http://127.0.0.1:8921/\n")
                wanted = [mock.call("http://127.0.0.1:8921" + opened_at)] if opened_at else []
                self.assertEqual(opened.mock_calls, wanted)


class EarlierServerOnThePort(unittest.TestCase):
    """A server left by an earlier version or another copy is replaced, never reused."""

    def launch(self, servers, argv, stops=True):
        """Run the launcher against stand-in servers keyed by port; report what it did."""
        from mission_control_next.startup import launcher

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        home = Path(folder.name).resolve()
        workspace = home / "projects"
        for port in servers:
            (home / f"server-{port}.json").touch()
        servers = {port: (made(workspace) if made else None) for port, made in servers.items()}
        asked, started = [], []

        def running(path, port):
            asked.append((path.name, port))
            return servers.get(port)

        def remote(port, path, secret=None):
            self.assertEqual((path, secret), ("stop", "s"))
            if stops:
                servers[port] = None
            return {"stopping": True}

        def popen(cmd, **_):
            port = int(cmd[cmd.index("--port") + 1])
            servers[port] = current(workspace)
            started.append(port)
            return mock.Mock(poll=mock.Mock(return_value=None))

        out = io.StringIO()
        with (
            mock.patch.object(launcher, "default_home", return_value=home),
            mock.patch.object(launcher, "workspace_for", return_value=workspace),
            mock.patch.object(launcher, "running", side_effect=running),
            mock.patch.object(launcher, "remote", side_effect=remote) as stopped,
            mock.patch.object(launcher.subprocess, "Popen", side_effect=popen),
            mock.patch.object(launcher.time, "sleep"),
            mock.patch.object(launcher.webbrowser, "open") as opened,
            mock.patch.object(sys, "argv", ["portsmith", *argv]),
            redirect_stdout(out),
        ):
            try:
                launcher.main()
                code = 0
            except SystemExit as leaving:
                code = leaving.code
        return SimpleNamespace(code=code, stops=stopped.call_count, started=started, opened=opened, asked=asked)

    def test_an_earlier_version_is_stopped_and_this_copy_starts_on_the_port(self):
        did = self.launch({8765: lambda w: current(w, version="0.6.9")}, ["start", "--desktop"])
        self.assertEqual((did.code, did.stops, did.started), (0, 1, [8765]))
        did.opened.assert_called_once_with("http://127.0.0.1:8765/#opening")

    def test_another_copy_of_the_same_version_is_replaced_too(self):
        """The server that showed "Unknown resource" was this version, run from a folder now gone."""
        did = self.launch({8765: lambda w: current(w, program="/private/var/folders/gone/Portsmith")}, ["start"])
        self.assertEqual((did.code, did.stops, did.started), (0, 1, [8765]))

    def test_a_server_from_before_the_identity_said_its_folder_is_replaced(self):
        did = self.launch({8765: lambda w: current(w, version=None, program=None)}, ["start"])
        self.assertEqual((did.code, did.stops, did.started), (0, 1, [8765]))

    def test_this_copy_already_running_is_reused_and_nothing_is_stopped(self):
        did = self.launch({8765: current}, ["start", "--desktop"])
        self.assertEqual((did.code, did.stops, did.started), (0, 0, []))
        did.opened.assert_called_once_with("http://127.0.0.1:8765/#opening")

    def test_an_earlier_server_that_will_not_stop_leaves_the_browser_closed(self):
        did = self.launch({8765: lambda w: current(w, version="0.6.9")}, ["start", "--desktop"], stops=False)
        self.assertEqual((did.code, did.started), (1, []))
        did.opened.assert_not_called()

    def test_an_earlier_server_on_another_port_is_replaced_on_that_port(self):
        """The desktop finds the workspace on 8921; the wait for the new server must read that port's record."""
        did = self.launch({8765: None, 8921: lambda w: current(w, version="0.6.9")}, ["start", "--desktop"])
        self.assertEqual((did.code, did.stops, did.started), (0, 1, [8921]))
        did.opened.assert_called_once_with("http://127.0.0.1:8921/#opening")
        self.assertNotIn(("server-8765.json", 8921), did.asked)

    def test_status_and_stop_still_reach_an_earlier_server(self):
        did = self.launch({8765: lambda w: current(w, version="0.6.9")}, ["stop"])
        self.assertEqual((did.code, did.stops, did.started), (0, 1, []))

    def test_the_identity_answer_carries_the_version_and_folder_into_the_record(self):
        from mission_control_next.startup import launcher

        with tempfile.TemporaryDirectory() as folder:
            record = Path(folder) / "server-8765.json"
            record.write_text(json.dumps(dict(instance="i", pid=7, secret="s", workspace="/w")))
            answer = dict(instance="i", pid=7, version="0.6.9", program="/old")
            with mock.patch.object(launcher, "remote", return_value=answer):
                entry = launcher.running(record, 8765)
            self.assertEqual((entry["version"], entry["program"], entry["secret"]), ("0.6.9", "/old", "s"))
            self.assertFalse(launcher.same_program(entry))
            self.assertTrue(launcher.same_program(dict(entry, version=launcher.__version__, program=launcher.PROGRAM)))


def release_tree():
    """Supply a committed-tree stand-in with real installer files and some private paths."""
    names = (
        "install/start-here/Install Portsmith.command",
        "install/start-here/Install Portsmith.cmd",
        "install/start-here/install.sh",
        "LICENSE",
        "pyproject.toml",
        "install/portsmith_setup.py",
        "install/bootstrap.sh",
        "install/install.sh",
        "install/uninstall.sh",
        "install/bootstrap.ps1",
        "install/install.ps1",
        "install/uninstall.ps1",
        "install/Portsmith.ico",
        "install/portsmith-icon-mac.png",
        "install/read-first/macOS.txt",
        "install/read-first/Windows.txt",
        "install/read-first/Linux.txt",
        "install/online.sh.in",
        "install/online.ps1.in",
        "install/release-location.txt",
        "install/try_install.py",
    )
    files = {name: (ROOT / name).read_bytes() for name in names}
    files.update(
        {
            "src/mission_control_next/__init__.py": b'__version__ = "1.2.3"\n',
            "src/mission_control_next/github/worker_template/.github/workflows/build.yml": b"worker\n",
            "src/mission_control_next/.local/auth.json": b"private",
            "src/mission_control_next/credentials.json": b"private",
            "src/mission_control_next/.env": b"private",
            "src/mission_control_next/saved.sqlite3": b"private",
            "docs/private.txt": b"private",
        }
    )
    tree = io.BytesIO()
    with tarfile.open(fileobj=tree, mode="w") as source:
        for name, content in files.items():
            member = tarfile.TarInfo(name)
            member.size = len(content)
            member.mtime = 1744268711
            member.mode = 0o755 if name.endswith((".sh", ".command")) else 0o644
            source.addfile(member, io.BytesIO(content))
    return tree.getvalue()


class SourceDownload(unittest.TestCase):
    def test_each_zip_has_fixed_bytes_and_only_the_install_files_for_its_system(self):
        tree = release_tree()
        common = {
            "LICENSE",
            "READ-FIRST.txt",
            "pyproject.toml",
            "install/portsmith_setup.py",
            "src/mission_control_next/__init__.py",
            "src/mission_control_next/github/worker_template/.github/workflows/build.yml",
        }
        shell = {"install/install.sh", "install/uninstall.sh", "install/bootstrap.sh"}
        windows = {"install/install.ps1", "install/uninstall.ps1", "install/bootstrap.ps1", "install/Portsmith.ico"}
        entries = {
            "macOS": ("Install Portsmith.command", shell | {"install/portsmith-icon-mac.png"}, 0o100755),
            "Windows": ("Install Portsmith.cmd", windows, 0o100644),
            "Linux": ("install.sh", shell, 0o100755),
        }
        with tempfile.TemporaryDirectory() as folder:
            first = download.write_downloads(Path(folder) / "first", tree)
            second = download.write_downloads(Path(folder) / "second", tree)
            self.assertEqual(set(first), set(entries))
            for system, (entry, helpers, mode) in entries.items():
                with self.subTest(system=system), zipfile.ZipFile(first[system]) as archive:
                    self.assertEqual(first[system].name, f"Portsmith-1.2.3-Installer-{system}.zip")
                    self.assertEqual(first[system].read_bytes(), second[system].read_bytes())
                    self.assertEqual(archive.namelist(), sorted(common | {entry} | helpers))
                    installer = archive.getinfo(entry)
                    self.assertEqual(installer.external_attr >> 16, mode)
                    self.assertEqual(installer.date_time, (1980, 1, 1, 0, 0, 0))
                    guide = archive.read("READ-FIRST.txt").decode()
                    self.assertTrue(guide.startswith(f"Portsmith for {system}\n"))
                    self.assertIn(entry, guide)
                    for other, (other_entry, _, _) in entries.items():
                        if other != system:
                            self.assertNotRegex(guide, rf"(?<![\w/]){re.escape(other_entry)}")


class InstallCompletion(unittest.TestCase):
    def test_success_shows_the_location_and_opens_only_the_installed_copy_on_yes(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            installed = setup.layout(root / "installed data", root / "bin", root / "menu" / "portsmith.desktop")
            mark = root / setup.ICON
            mark.parent.mkdir(parents=True)
            shutil.copyfile(ROOT / setup.ICON, mark)
            terminal = mock.Mock()
            terminal.isatty.return_value = True
            output = io.StringIO()
            with (
                mock.patch.object(setup, "layout", return_value=installed),
                mock.patch.object(setup, "install", side_effect=lambda lay: setup.write_app(lay, root)),
                mock.patch.object(setup, "tool_report", return_value=[]),
                mock.patch.object(setup.sys, "stdin", terminal),
                mock.patch("builtins.input", return_value="yes") as prompt,
                mock.patch.object(setup.subprocess, "run") as launched,
                redirect_stdout(output),
            ):
                installed.app.parent.mkdir()
                installed.home.mkdir()
                self.assertEqual(setup.main(["install"]), 0)
            self.assertIn("your applications menu", output.getvalue())
            self.assertIn("delete the unzipped installer folder", output.getvalue())
            prompt.assert_called_once_with("Open Portsmith now? [y/N] ")
            launched.assert_called_once_with(
                [
                    str(setup.environment_python(installed.environment)),
                    "-I",
                    "-m",
                    "mission_control_next.launcher",
                    "start",
                    "--desktop",
                ],
                cwd=installed.home,
                stdin=subprocess.DEVNULL,
                check=True,
            )

    def test_unattended_install_never_prompts_and_enter_leaves_portsmith_closed(self):
        with (
            mock.patch.object(setup.sys, "stdin", io.StringIO()),
            mock.patch("builtins.input", return_value="") as prompt,
            mock.patch.object(setup.subprocess, "run") as launched,
        ):
            setup.offer_to_open(None)
            prompt.assert_not_called()
            terminal = mock.Mock()
            terminal.isatty.return_value = True
            with mock.patch.object(setup.sys, "stdin", terminal):
                setup.offer_to_open(None)
            prompt.assert_called_once()
            launched.assert_not_called()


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

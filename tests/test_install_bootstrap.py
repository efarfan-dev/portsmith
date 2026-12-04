"""Verify no-Python installation and release entry points without package downloads."""

import hashlib
import io
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
from tempfile import TemporaryDirectory
import unittest

from test_app_bundle import pack
from test_install import ROOT, download, release_tree

CODEX = "src/mission_control_next/ai/codex/connection.py"
FAKE_UV = """#!/bin/sh
set -eu
case "$*" in
  *"python install --no-bin"*)
    mkdir -p "$UV_PYTHON_INSTALL_DIR/fixture/bin"
    cat > "$UV_PYTHON_INSTALL_DIR/fixture/bin/python3" <<'PYTHON'
#!/bin/sh
if [ "$2" = -c ]; then exit 0; fi
printf '%s\\n' "$3" >> "$PORTSMITH_BOOT_TEST_LOG"
PYTHON
    chmod +x "$UV_PYTHON_INSTALL_DIR/fixture/bin/python3"
    ;;
  *"python find --managed-python --no-python-downloads"*)
    printf '%s\\n' "$UV_PYTHON_INSTALL_DIR/fixture/bin/python3"
    ;;
  *) exit 9 ;;
esac
"""


@unittest.skipUnless(os.name == "posix", "runs the POSIX installer with stand-ins")
class InstallerWithoutPython(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(prefix="portsmith bootstrap test ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.folder = self.root / "unzipped Portsmith" / "install"
        self.folder.mkdir(parents=True)
        for name in ("install.sh", "uninstall.sh", "bootstrap.sh"):
            shutil.copyfile(ROOT / "install" / name, self.folder / name)
        for name in ("install.sh", "Install Portsmith.command"):
            shutil.copyfile(ROOT / "install" / "start-here" / name, self.folder.parent / name)
        self.tools = self.root / "system tools"
        self.tools.mkdir()
        for name in (
            "dirname",
            "mkdir",
            "rm",
            "cat",
            "cp",
            "chmod",
            "env",
            "mktemp",
            "tar",
            "gzip",
            "sha256sum",
            "shasum",
        ):
            choice = shutil.which(name, path="/usr/bin:/bin")
            if choice:
                (self.tools / name).symlink_to(choice)
        self.fake_tool("uname", 'if [ "$1" = -s ]; then echo Linux; else echo x86_64; fi\n')
        self.fake_tool(
            "curl",
            'printf "%s\\n" "$*" >> "$PORTSMITH_BOOT_TEST_FETCH"; '
            'for argument; do destination=$argument; done; cp "$PORTSMITH_BOOT_TEST_ARCHIVE" "$destination"\n',
        )
        self.archive = self.root / "uv-release.tar.gz"
        with tarfile.open(self.archive, "w:gz") as archive:
            uv = FAKE_UV.encode()
            member = tarfile.TarInfo("uv-x86_64-unknown-linux-gnu/uv")
            member.size = len(uv)
            member.mode = 0o755
            archive.addfile(member, io.BytesIO(uv))
        home = self.root / "user home"
        home.mkdir()
        self.boot = home / ".local/share/mission-control-next/bootstrap-python"
        self.log = self.root / "setup-called"
        self.fetched = self.root / "curl-called"
        self.env = {
            "PATH": str(self.tools),
            "HOME": str(home),
            "TMPDIR": str(self.root),
            "PORTSMITH_BOOT_TEST_ARCHIVE": str(self.archive),
            "PORTSMITH_BOOT_TEST_LOG": str(self.log),
            "PORTSMITH_BOOT_TEST_FETCH": str(self.fetched),
        }

    def fake_tool(self, name, code):
        path = self.tools / name
        path.write_text("#!/bin/sh\n" + code)
        path.chmod(0o755)

    def run_setup(self, file="install.sh", *args):
        return subprocess.run(
            ["/bin/sh", str(self.folder / file), *args],
            cwd=self.root,
            env=self.env,
            capture_output=True,
            text=True,
            timeout=30,
        )

    def test_refusal_does_not_download_or_create_an_environment(self):
        result = self.run_setup("install.sh", "--no-bootstrap")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("download was declined", result.stderr)
        self.assertFalse(self.fetched.exists())
        self.assertFalse(self.boot.exists())

    def test_bad_uv_bytes_are_refused_before_they_execute(self):
        result = self.run_setup()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("did not match its reviewed SHA-256", result.stderr)
        self.assertIn("astral-sh/uv/releases/download/0.13.10", self.fetched.read_text())
        self.assertFalse(self.boot.exists())
        self.assertFalse(self.log.exists())

    def test_private_python_is_reused_and_only_owned_files_are_removed(self):
        source = self.folder / "bootstrap.sh"
        text = source.read_text()
        digest = hashlib.sha256(self.archive.read_bytes()).hexdigest()
        changed = re.sub(r"(x86_64-unknown-linux-gnu\) digest=)[a-f0-9]{64}", r"\g<1>" + digest, text)
        self.assertNotEqual(text, changed)
        source.write_text(changed)

        installed = self.run_setup("../Install Portsmith.command")
        self.assertEqual(installed.returncode, 0, installed.stderr)
        self.assertIn("will download uv", installed.stderr)
        self.assertTrue(self.boot.joinpath("interpreter").is_file())
        self.assertFalse(any(self.boot.rglob("uv")))
        self.assertEqual(sorted(p.name for p in self.tools.iterdir() if p.name.startswith("python")), [])
        saved = self.boot.parent / "saved-check.txt"
        saved.write_text("keep")

        upgraded = self.run_setup("../install.sh", "--no-bootstrap")
        self.assertEqual(upgraded.returncode, 0, upgraded.stderr)
        self.assertEqual(len(self.fetched.read_text().splitlines()), 1)
        removed = self.run_setup("uninstall.sh")
        self.assertEqual(removed.returncode, 0, removed.stderr)
        self.assertEqual(self.log.read_text().splitlines(), ["install", "install", "uninstall"])
        self.assertFalse(self.boot.exists())
        self.assertEqual(saved.read_text(), "keep")

    def test_uninstall_never_fetches_python(self):
        result = self.run_setup("uninstall.sh")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.fetched.exists())


class ReleaseEntrypoints(unittest.TestCase):
    def test_online_entry_points_bind_the_correct_members_and_notes_name_each_entry(self):
        tree = release_tree()
        with TemporaryDirectory() as folder:
            directory = Path(folder)
            archives = download.write_downloads(directory, tree)
            download.release_files(archives, tree)
            origin = (ROOT / "install/release-location.txt").read_text().strip()
            notes = (directory / "release-notes.md").read_text()
            self.assertIn("Portsmith-macOS-AppleSilicon.zip", notes)
            self.assertIn("Portsmith-macOS-Intel.zip", notes)
            shell = (directory / "install-online.sh").read_text()
            powershell = (directory / "install-online.ps1").read_text()
            for system, entry, place, expected, unexpected in (
                ("macOS", "Install Portsmith.command", "your Applications folder", shell, powershell),
                ("Linux", "install.sh", "your applications menu", shell, powershell),
                ("Windows", "Install Portsmith.cmd", "the Start menu", powershell, shell),
            ):
                with self.subTest(system=system):
                    archive = archives[system]
                    url = f"{origin}/releases/download/v1.2.3/{archive.name}"
                    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
                    self.assertIn(url, expected)
                    self.assertIn(digest, expected)
                    self.assertNotIn(url, unexpected)
                    self.assertNotIn(digest, unexpected)
                    line = next(line for line in notes.splitlines() if line.startswith(f"- **{system} installer**"))
                    for detail in (archive.name, entry, place):
                        self.assertIn(detail, line)

    def release_folder(self, folder):
        """Everything the Release workflow gathers: the real installers, and stand-ins for the four built apps."""
        directory = Path(folder)
        tree = release_tree()
        installers = download.write_downloads(directory, tree)
        download.release_files(installers, tree)
        apps = [pack.archive_name("macOS", architecture) for architecture in ("arm64", "x86_64")]
        apps += [pack.archive_name(system) for system in ("Windows", "Linux")]
        return directory, installers, apps

    def test_an_app_and_an_installer_never_share_a_name(self):
        """They did on Windows and Linux: the README's Portsmith.exe download was the installer ZIP."""
        with TemporaryDirectory() as folder:
            directory, installers, apps = self.release_folder(folder)
            names = [path.name for path in installers.values()] + apps
            self.assertEqual(len(names), 7)
            self.assertEqual(len(set(name.lower() for name in names)), 7, names)
            for name in apps:
                (directory / name).write_bytes(b"app")
            assets = download.release_assets(directory, "1.2.3")
            self.assertEqual(
                sorted(path.name for path in assets), sorted(names + ["install-online.ps1", "install-online.sh"])
            )
            for system, path in installers.items():
                self.assertNotEqual(path.read_bytes(), b"app", f"the {system} installer was replaced by an app")

    def test_a_release_with_a_missing_an_extra_or_an_older_file_is_not_made(self):
        with TemporaryDirectory() as folder:
            directory, _, apps = self.release_folder(folder)
            for name in apps[1:]:
                (directory / name).write_bytes(b"app")
            with self.assertRaisesRegex(ValueError, "Missing: " + re.escape(apps[0])):
                download.release_assets(directory, "1.2.3")
            (directory / apps[0]).write_bytes(b"app")
            self.assertEqual(len(download.release_assets(directory, "1.2.3")), 9)
            with self.assertRaisesRegex(ValueError, "Missing: .*1\\.2\\.4"):
                download.release_assets(directory, "1.2.4")
            for extra in ("Portsmith-1.2.2-Installer-Windows.zip", "notes.sqlite3"):
                with self.subTest(extra=extra):
                    (directory / extra).write_bytes(b"left over")
                    with self.assertRaisesRegex(ValueError, "Unexpected: " + re.escape(extra)):
                        download.release_assets(directory, "1.2.3")
                    (directory / extra).unlink()

    def test_the_notes_and_the_readme_name_the_downloads_the_release_carries(self):
        with TemporaryDirectory() as folder:
            directory, installers, apps = self.release_folder(folder)
            notes = (directory / "release-notes.md").read_text()
        named = set(re.findall(r"Portsmith-[\w.<>-]+?\.zip", notes))
        self.assertEqual(named, {path.name for path in installers.values()} | set(apps))
        self.assertLess(notes.index(apps[0]), notes.index(installers["macOS"].name), "ready to run comes first")
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        address = (ROOT / "install/release-location.txt").read_text().strip() + "/releases/latest/download/"
        links = re.findall(r"\]\((https://[^)]+\.zip)\)", readme)
        self.assertEqual(sorted(links), sorted(address + name for name in apps), "one working link for each app")

    def test_the_download_links_are_the_first_thing_to_do_and_need_no_command(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        headings = re.findall(r"(?m)^## (.+)$", readme)
        self.assertEqual(headings[0], "Download")
        self.assertNotIn("```", readme, "commands belong in the guides")
        codex = re.search(r'CLI_VERSION = "codex-cli ([0-9.]+)"', (ROOT / CODEX).read_text(encoding="utf-8"))[1]
        self.assertIn("version `%s`" % codex, readme, "the only Codex version Portsmith accepts")

    def test_the_release_is_a_draft_made_from_main_out_of_apps_built_in_the_same_run(self):
        release = (ROOT / ".github/workflows/release.yml").read_text()
        started_by = release.split("\non:\n", 1)[1].split("\npermissions:", 1)[0]
        self.assertEqual(started_by.split(), ["workflow_dispatch:"], "only ever started by hand")
        bundles, draft = release.split("\n  draft:\n", 1)
        self.assertIn("if: github.ref == 'refs/heads/main'", bundles)
        self.assertIn("uses: ./.github/workflows/bundle.yml", bundles)
        self.assertIn("needs: bundles", draft)
        self.assertIn('--target "$GITHUB_SHA" --draft', draft)
        self.assertLess(draft.index("--check-release"), draft.index("gh release create"))
        self.assertNotIn("--clobber", release)
        self.assertIn("\n  workflow_call:\n", (ROOT / ".github/workflows/bundle.yml").read_text())

    @unittest.skipUnless(os.name == "posix", "runs the POSIX release entry point with stand-ins")
    def test_online_shell_selects_by_system_and_rejects_the_other_zip(self):
        tree = release_tree()
        with TemporaryDirectory(prefix="portsmith online test ") as folder:
            root = Path(folder).resolve()
            archives = download.write_downloads(root, tree)
            download.release_files(archives, tree)
            scripts = {
                "uname": 'printf "%s\\n" "$PORTSMITH_TEST_SYSTEM"\n',
                "curl": (
                    'printf "%s\\n" "$*" > "$PORTSMITH_TEST_FETCH"\n'
                    "for argument; do destination=$argument; done\n"
                    'cp "$PORTSMITH_TEST_ZIP" "$destination"\n'
                ),
                "python fixture": (
                    'if [ "$2" = -c ]; then exit 0; fi\n'
                    'test -f "$2" || exit 3\n'
                    'printf "%s\\n" "$3" > "$PORTSMITH_TEST_SETUP"\n'
                ),
            }
            for name, lines in scripts.items():
                program = root / name
                program.write_text("#!/bin/sh\n" + lines)
                program.chmod(0o755)
            fetched, setup = root / "fetched", root / "setup"
            env = dict(
                os.environ,
                PATH=str(root) + os.pathsep + "/usr/bin:/bin",
                HOME=str(root),
                XDG_DATA_HOME=str(root),
                PORTSMITH_PYTHON=str(root / "python fixture"),
                PORTSMITH_TEST_FETCH=str(fetched),
                PORTSMITH_TEST_SETUP=str(setup),
            )
            for uname, system, wrong in (("Darwin", "macOS", "Linux"), ("Linux", "Linux", "macOS")):
                with self.subTest(system=system):
                    env["PORTSMITH_TEST_SYSTEM"] = uname
                    for asset, expected_status in ((system, 0), (wrong, 1)):
                        env["PORTSMITH_TEST_ZIP"] = str(archives[asset])
                        result = subprocess.run(
                            ["/bin/sh", str(root / "install-online.sh")],
                            cwd=root,
                            env=env,
                            stdin=subprocess.DEVNULL,
                            capture_output=True,
                            text=True,
                            timeout=30,
                        )
                        self.assertIn(f"/download/v1.2.3/{archives[system].name}", fetched.read_text())
                        self.assertEqual(result.returncode, expected_status, result.stderr)
                        if expected_status == 0:
                            self.assertEqual(setup.read_text(), "install\n")
                            setup.unlink()
                        else:
                            self.assertIn("did not match its release SHA-256", result.stderr)
                            self.assertFalse(setup.exists())

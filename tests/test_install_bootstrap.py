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

from test_install import ROOT, download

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
            shutil.copyfile(ROOT / name, self.folder.parent / name)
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
    def test_both_online_entry_points_name_and_verify_the_same_zip(self):
        tree = io.BytesIO()
        names = (
            "src/mission_control_next/__init__.py",
            "Install Portsmith.command",
            "Install Portsmith.cmd",
            "install.sh",
            "READ-FIRST.txt",
            "install/release-location.txt",
            "install/bootstrap.sh",
            "install/bootstrap.ps1",
            "install/online.sh.in",
            "install/online.ps1.in",
        )
        with tarfile.open(fileobj=tree, mode="w") as archive:
            for name in names:
                raw = (ROOT / name).read_bytes()
                entry = tarfile.TarInfo(name)
                entry.size = len(raw)
                entry.mode = 0o755 if name.endswith((".sh", ".command")) else 0o644
                archive.addfile(entry, io.BytesIO(raw))
        with TemporaryDirectory() as folder:
            archive = download.write_download(Path(folder), tree.getvalue())
            download.online_installers(archive, tree.getvalue())
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            origin = (ROOT / "install/release-location.txt").read_text().strip()
            url = f"{origin}/releases/download/v{archive.stem.removeprefix('portsmith-')}/{archive.name}"
            for extension in ("sh", "ps1"):
                raw = (Path(folder) / f"install-online.{extension}").read_text()
                self.assertIn(url, raw)
                self.assertIn(digest, raw)
                self.assertNotIn("@DOWNLOAD", raw)

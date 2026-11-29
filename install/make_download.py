"""Package one committed Portsmith checkout as a reproducible local download."""

import argparse
import hashlib
import io
from pathlib import Path, PurePosixPath
import re
import subprocess
import tarfile
from zipfile import ZIP_STORED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
INCLUDE = (
    "src",
    "install",
    "examples",
    "mission_control.py",
    "pyproject.toml",
    "README.md",
    "LICENSE",
    "install.sh",
    "Install Portsmith.command",
    "Install Portsmith.cmd",
    "READ-FIRST.txt",
)


def public_file(name):
    """Admit distributable source and reject workspace, credential, and cache names."""
    path = PurePosixPath(name)
    if not path.parts or path.parts[0] not in INCLUDE or path.as_posix() != name:
        return False
    for part in path.parts:
        lower = part.lower()
        if part == ".github":
            # The package includes the reviewed worker workflow as source data.
            if not name.startswith("src/mission_control_next/github/worker_template/.github/workflows/"):
                return False
            continue
        if (
            part.startswith(".")
            or lower in ("__pycache__", "auth.json")
            or lower.startswith(("credentials", "secrets"))
            or lower.endswith((".sqlite", ".sqlite3", ".sqlite3-wal", ".sqlite3-shm", ".pem", ".key", ".pyc"))
        ):
            return False
    return True


def write_download(output, tree):
    """Write identical ZIP bytes for identical paths, modes, and source bytes."""
    with tarfile.open(fileobj=io.BytesIO(tree)) as files:
        version_file = files.extractfile("src/mission_control_next/__init__.py")
        if version_file is None:
            raise ValueError("The committed source has no Portsmith version.")
        version = re.search(rb'(?m)^__version__\s*=\s*"([0-9]+\.[0-9]+\.[0-9]+)"', version_file.read())
        if version is None:
            raise ValueError("Expected a three-part Portsmith release version.")
        title = "portsmith-" + version[1].decode("ascii")
        destination = output / (title + ".zip")
        members = sorted((m for m in files if m.isfile() and public_file(m.name)), key=lambda m: m.name)
        output.mkdir(parents=True, exist_ok=True)
        with ZipFile(destination, "x", compression=ZIP_STORED) as bundle:
            for member in members:
                info = ZipInfo(title + "/" + member.name)
                info.create_system = 3
                info.external_attr = (0o100755 if member.mode & 0o111 else 0o100644) << 16
                with files.extractfile(member) as raw:
                    bundle.writestr(info, raw.read())
    return destination


def online_installers(download, tree):
    """Make the two shell entry points for the exact ZIP that will be attached to the draft."""
    with tarfile.open(fileobj=io.BytesIO(tree)) as files:
        location = files.extractfile("install/release-location.txt").read().decode("ascii").strip()
        if not re.fullmatch(r"https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", location):
            raise ValueError("The release location must name a GitHub repository.")
        tag = "v" + download.stem.removeprefix("portsmith-")
        fields = {
            "@DOWNLOAD_URL@": f"{location}/releases/download/{tag}/{download.name}",
            "@DOWNLOAD_SHA256@": hashlib.sha256(download.read_bytes()).hexdigest(),
            "@ARCHIVE_ROOT@": download.stem,
        }
        for extension in ("sh", "ps1"):
            bootstrap = files.extractfile(f"install/bootstrap.{extension}").read().decode("utf-8")
            body = files.extractfile(f"install/online.{extension}.in").read().decode("utf-8")
            for key, value in fields.items():
                body = body.replace(key, value)
            shebang = "#!/bin/sh\n" if extension == "sh" else ""
            output = download.with_name(f"install-online.{extension}")
            with output.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(shebang + bootstrap + "\n" + body)
            print(output)


def main():
    """Export the committed files only, following the checked-in distribution allowlist."""
    command = argparse.ArgumentParser(description=__doc__)
    command.add_argument("--output-dir", type=Path, default=Path.cwd(), help="where to write the new ZIP")
    command.add_argument("--online-installers", action="store_true", help="also generate the two release entry points")
    args = command.parse_args()
    tree = subprocess.check_output(["git", "archive", "--format=tar", "HEAD", *INCLUDE], cwd=ROOT)
    download = write_download(args.output_dir, tree)
    print(download)
    if args.online_installers:
        online_installers(download, tree)


if __name__ == "__main__":
    main()

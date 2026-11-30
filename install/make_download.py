"""Package one committed Portsmith checkout as three desktop downloads."""

import argparse
import hashlib
import io
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tarfile
from typing import NamedTuple
from zipfile import ZIP_STORED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
INCLUDE = (
    "src",
    "install",
    "pyproject.toml",
    "LICENSE",
    "install.sh",
    "Install Portsmith.command",
    "Install Portsmith.cmd",
)
COMMON = ("LICENSE", "pyproject.toml", "install/portsmith_setup.py")
MAC_BUNDLES = {
    "AppleSilicon": "Portsmith-{version}-macOS-AppleSilicon.zip",
    "Intel": "Portsmith-{version}-macOS-Intel.zip",
}


class Platform(NamedTuple):
    """The files and desktop instructions for one downloadable installer."""

    entry: str
    opens_from: str
    installer_files: tuple[str, ...]


SHELL_FILES = ("install/bootstrap.sh", "install/install.sh", "install/uninstall.sh")
PLATFORMS = {
    "macOS": Platform("Install Portsmith.command", "your Applications folder", SHELL_FILES),
    "Windows": Platform(
        "Install Portsmith.cmd",
        "the Start menu",
        ("install/bootstrap.ps1", "install/install.ps1", "install/uninstall.ps1", "install/Portsmith.ico"),
    ),
    "Linux": Platform("install.sh", "your applications menu", SHELL_FILES),
}


def platform_name():
    """Name the download for the current host."""
    return {"darwin": "macOS", "win32": "Windows", "linux": "Linux"}[sys.platform]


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


def write_downloads(output, tree):
    """Write one ZIP per system, each with the same bytes for the same source."""
    with tarfile.open(fileobj=io.BytesIO(tree)) as files:
        version_file = files.extractfile("src/mission_control_next/__init__.py")
        if version_file is None:
            raise ValueError("The committed source has no Portsmith version.")
        version = re.search(rb'(?m)^__version__\s*=\s*"([0-9]+\.[0-9]+\.[0-9]+)"', version_file.read())
        if version is None:
            raise ValueError("Expected a three-part Portsmith release version.")
        title = "Portsmith-" + version[1].decode("ascii")
        members = {m.name: m for m in files if m.isfile() and public_file(m.name)}
        source = [name for name in members if name.startswith("src/")]
        downloads = {}
        output.mkdir(parents=True, exist_ok=True)
        for system, platform in PLATFORMS.items():
            guide = f"install/read-first/{system}.txt"
            entries = {name: members[name] for name in (*COMMON, *source, platform.entry, *platform.installer_files)}
            entries["READ-FIRST.txt"] = members[guide]
            destination = output / f"{title}-{system}.zip"
            with ZipFile(destination, "x", compression=ZIP_STORED) as bundle:
                for name, member in sorted(entries.items()):
                    info = ZipInfo(name)
                    info.create_system = 3
                    info.external_attr = (0o100755 if member.mode & 0o111 else 0o100644) << 16
                    with files.extractfile(member) as raw:
                        bundle.writestr(info, raw.read())
            downloads[system] = destination
    return downloads


def release_files(downloads, tree):
    """Make the release notes and bind both online installers to the right ZIPs."""
    output = downloads["macOS"].parent
    version = downloads["macOS"].stem.removeprefix("Portsmith-").removesuffix("-macOS")
    with tarfile.open(fileobj=io.BytesIO(tree)) as files:
        location = files.extractfile("install/release-location.txt").read().decode("ascii").strip()
        if not re.fullmatch(r"https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", location):
            raise ValueError("The release location must name a GitHub repository.")
        urls = {system: f"{location}/releases/download/v{version}/{path.name}" for system, path in downloads.items()}
        hashes = {system: hashlib.sha256(path.read_bytes()).hexdigest() for system, path in downloads.items()}
        substitutions = {
            "sh": {
                "@MACOS_URL@": urls["macOS"],
                "@MACOS_SHA256@": hashes["macOS"],
                "@LINUX_URL@": urls["Linux"],
                "@LINUX_SHA256@": hashes["Linux"],
            },
            "ps1": {"@DOWNLOAD_URL@": urls["Windows"], "@DOWNLOAD_SHA256@": hashes["Windows"]},
        }
        for extension, fields in substitutions.items():
            bootstrap = files.extractfile(f"install/bootstrap.{extension}").read().decode("utf-8")
            body = files.extractfile(f"install/online.{extension}.in").read().decode("utf-8")
            for key, value in fields.items():
                body = body.replace(key, value)
            shebang = "#!/bin/sh\n" if extension == "sh" else ""
            entry = output / f"install-online.{extension}"
            with entry.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(shebang + bootstrap + "\n" + body)
            print(entry)
    notes = output / "release-notes.md"
    lines = ["Extract the ZIP for your system and open its installer.", ""]
    for system, platform in PLATFORMS.items():
        lines.append(
            f"- **{system}** — Download `{downloads[system].name}`, "
            f"double-click `{platform.entry}`, then open Portsmith from {platform.opens_from}."
        )
    lines.extend(
        (
            "",
            "See READ-FIRST.txt in your ZIP for help with download warnings.",
            "",
            "### Ready-to-run Mac bundles",
            "",
            'In the Apple menu, open About This Mac and check whether it says "Chip: Apple" or "Processor: Intel".',
            "When the ready-to-run ZIPs are available, choose the one for your Mac, unzip it, and open Portsmith.app.",
            f'- **Apple silicon** — `{MAC_BUNDLES["AppleSilicon"].format(version=version)}`',
            f'- **Intel** — `{MAC_BUNDLES["Intel"].format(version=version)}`',
        )
    )
    with notes.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write("\n".join(lines) + "\n")
    print(notes)


def main():
    """Export the committed files only, following the checked-in distribution allowlist."""
    command = argparse.ArgumentParser(description=__doc__)
    command.add_argument("--output-dir", type=Path, default=Path.cwd(), help="where to write the new ZIP")
    command.add_argument(
        "--online-installers", action="store_true", help="also generate online installers and release notes"
    )
    args = command.parse_args()
    tree = subprocess.check_output(["git", "archive", "--format=tar", "HEAD", *INCLUDE], cwd=ROOT)
    downloads = write_downloads(args.output_dir, tree)
    for path in downloads.values():
        print(path)
    if args.online_installers:
        release_files(downloads, tree)


if __name__ == "__main__":
    main()

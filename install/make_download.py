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
INCLUDE = ("src", "install", "pyproject.toml", "LICENSE")
# The one file a person opens. In the project these are kept in this folder; in a download each sits at
# the top, beside the install folder it starts, exactly as before.
START_HERE = "install/start-here/"
COMMON = ("LICENSE", "pyproject.toml", "install/portsmith_setup.py")
MAC_BUNDLES = {
    "AppleSilicon": "Portsmith-macOS-AppleSilicon.zip",
    "Intel": "Portsmith-macOS-Intel.zip",
}
# One release carries both kinds of download, so no two may share a name. The ready-to-run apps have
# plain names with no version in them, so that the README's download links always fetch the newest
# one. The installers say what they are, and carry the version: the one-line installers check the
# fingerprint of the ZIP they fetch by name.
INSTALLER = "Portsmith-{version}-Installer-{system}.zip"
BUNDLES = {
    "Mac with Apple silicon": (MAC_BUNDLES["AppleSilicon"], "`Portsmith.app`"),
    "Mac with Intel": (MAC_BUNDLES["Intel"], "`Portsmith.app`"),
    "Windows": ("Portsmith-Windows.zip", "`Portsmith.exe` in the Portsmith folder"),
    "Linux": ("Portsmith-Linux.zip", "`Portsmith` in the Portsmith folder"),
}
ONLINE = ("install-online.sh", "install-online.ps1")
NOTES = "release-notes.md"


class Platform(NamedTuple):
    """The files and desktop instructions for one downloadable installer."""

    entry: str
    opens_from: str
    installer_files: tuple[str, ...]


SHELL_FILES = ("install/bootstrap.sh", "install/install.sh", "install/uninstall.sh")
PLATFORMS = {
    "macOS": Platform(
        "Install Portsmith.command", "your Applications folder", (*SHELL_FILES, "install/portsmith-icon-mac.png")
    ),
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


def release_version(tree):
    """Read the version the committed source gives itself."""
    with tarfile.open(fileobj=io.BytesIO(tree)) as files:
        version_file = files.extractfile("src/mission_control_next/__init__.py")
        if version_file is None:
            raise ValueError("The committed source has no Portsmith version.")
        version = re.search(rb'(?m)^__version__\s*=\s*"([0-9]+\.[0-9]+\.[0-9]+)"', version_file.read())
    if version is None:
        raise ValueError("Expected a three-part Portsmith release version.")
    return version[1].decode("ascii")


def release_assets(folder, version):
    """List everything one release carries, and stop if a file is missing or one is there that should not be."""
    expected = {INSTALLER.format(version=version, system=system) for system in PLATFORMS}
    expected.update(name for name, _ in BUNDLES.values())
    expected.update(ONLINE)
    found = {path.name for path in folder.iterdir()} - {NOTES}
    if found != expected:
        raise ValueError(
            "The release files are not the ones expected. Missing: %s. Unexpected: %s."
            % (", ".join(sorted(expected - found)) or "none", ", ".join(sorted(found - expected)) or "none")
        )
    return [folder / name for name in sorted(expected)]


def write_downloads(output, tree):
    """Write one installer ZIP per system, each with the same bytes for the same source."""
    version = release_version(tree)
    with tarfile.open(fileobj=io.BytesIO(tree)) as files:
        members = {m.name: m for m in files if m.isfile() and public_file(m.name)}
        source = [name for name in members if name.startswith("src/")]
        downloads = {}
        output.mkdir(parents=True, exist_ok=True)
        for system, platform in PLATFORMS.items():
            guide = f"install/read-first/{system}.txt"
            entries = {name: members[name] for name in (*COMMON, *source, *platform.installer_files)}
            entries[platform.entry] = members[START_HERE + platform.entry]
            entries["READ-FIRST.txt"] = members[guide]
            destination = output / INSTALLER.format(version=version, system=system)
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
    version = release_version(tree)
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
    notes = output / NOTES
    lines = [
        "### Download Portsmith",
        "",
        "Pick your computer. The files are under **Assets** below. "
        "You don't need to install anything or type any commands.",
        "",
    ]
    for computer, (name, opens) in BUNDLES.items():
        lines.append(f"- **{computer}**: download `{name}`, unzip all of it, then open {opens}.")
    lines.extend(
        (
            "",
            "**Not sure which Mac you have?** Click the Apple menu, then About This Mac. "
            'It says "Chip: Apple" or "Processor: Intel".',
            "",
            "**Your computer might show a warning the first time**, because we haven't paid to have the app signed. "
            "Open READ-FIRST.txt in your download to see what to do.",
            "",
            "### If you'd rather install it",
            "",
            "Most people don't need this. The installer needs the internet while it runs.",
            "",
        )
    )
    for system, platform in PLATFORMS.items():
        lines.append(
            f"- **{system} installer**: download `{downloads[system].name}`, unzip it, "
            f"open `{platform.entry}`, then open Portsmith from {platform.opens_from}."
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
    command.add_argument(
        "--check-release",
        action="store_true",
        help="make nothing: check the output folder holds exactly the files a release carries, and list them",
    )
    args = command.parse_args()
    tree = subprocess.check_output(["git", "archive", "--format=tar", "HEAD", *INCLUDE], cwd=ROOT)
    if args.check_release:
        for path in release_assets(args.output_dir, release_version(tree)):
            print(path)
        return
    downloads = write_downloads(args.output_dir, tree)
    for path in downloads.values():
        print(path)
    if args.online_installers:
        release_files(downloads, tree)


if __name__ == "__main__":
    main()

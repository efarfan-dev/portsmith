"""Build or zip the current system's private Portsmith bundle."""

import argparse
from pathlib import Path
import os
import shutil
import stat
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from make_download import platform_name
from portsmith_setup import make_icon

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "src/mission_control_next"
PYINSTALLER = "6.22.3"
RESOURCE_PREFIXES = (
    "frontend/",
    "github/worker_template/",
    "github/worker_versions/",
    "storage/migrations/",
    "reports/fonts/",
)
RESOURCE_FILES = {
    "github/worker_provenance.json",
    "ai/codex/codex_model_policy.json",
    "baseline_creation/portable_format.py",
    "baseline_creation/capture_kit.py",
}
ENTRY = {
    "macOS": Path("Portsmith.app/Contents/MacOS/Portsmith"),
    "Windows": Path("Portsmith/Portsmith.exe"),
    "Linux": Path("Portsmith/Portsmith"),
}
DATA = {
    "macOS": Path("Portsmith.app/Contents/Frameworks/mission_control_next"),
    "Windows": Path("Portsmith/_internal/mission_control_next"),
    "Linux": Path("Portsmith/_internal/mission_control_next"),
}


def resource_files():
    """Find committed paths that the app reads as files at runtime."""
    names = subprocess.check_output(["git", "ls-files", "-z", "--", "src/mission_control_next"], cwd=ROOT)
    paths = (
        Path(os.fsdecode(name)).relative_to("src/mission_control_next").as_posix()
        for name in names.split(b"\0")
        if name
    )
    return sorted(name for name in paths if name in RESOURCE_FILES or name.startswith(RESOURCE_PREFIXES))


def build(destination, work, system):
    """Pack the host's app with PyInstaller's directory bootloader."""
    import PyInstaller

    if PyInstaller.__version__ != PYINSTALLER:
        raise SystemExit(f"Expected PyInstaller {PYINSTALLER}, found {PyInstaller.__version__}.")
    if system == "macOS":
        icon = work / "Portsmith.icns"
        work.mkdir(parents=True, exist_ok=True)
        if not make_icon(PACKAGE / "frontend/images/portsmith-mark.png", icon):
            raise SystemExit("Could not make the macOS app icon.")
    else:
        icon = ROOT / "install/Portsmith.ico"
    env = dict(os.environ, PORTSMITH_BUNDLE_ICON=str(icon), PYTHONDONTWRITEBYTECODE="1")
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--distpath",
            str(destination),
            "--workpath",
            str(work),
            str(ROOT / "install/portsmith.spec"),
        ],
        cwd=ROOT,
        env=env,
        check=True,
    )
    if system == "macOS":
        shutil.rmtree(destination / "Portsmith")
    if system == "Linux":
        folder = destination / "Portsmith"
        shutil.copyfile(PACKAGE / "frontend/images/portsmith-mark.png", folder / "portsmith.png")
        shutil.copyfile(ROOT / "install/bundle-linux.desktop", folder / "Portsmith.desktop")
        (folder / "Portsmith.desktop").chmod(0o755)
    shutil.copyfile(ROOT / f"install/bundle-read-first/{system}.txt", destination / "READ-FIRST.txt")


def write_zip(bundle, destination):
    """Keep relative macOS/Linux links and the executable modes when zipping the bundle."""
    with ZipFile(destination, "x", compression=ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(bundle.rglob("*")):
            if path.is_dir() and not path.is_symlink():
                continue
            if path.is_symlink():
                target = Path(os.readlink(path))
                if target.is_absolute() or not path.resolve(strict=True).is_relative_to(bundle.resolve()):
                    raise ValueError(f"The bundle link leaves the bundle: {path}")
                info = ZipInfo(path.relative_to(bundle).as_posix())
                info.create_system = 3
                info.external_attr = (stat.S_IFLNK | 0o777) << 16
                archive.writestr(info, os.fsencode(target))
            else:
                archive.write(path, path.relative_to(bundle))


def main():
    """Build from source or archive a verified bundle directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["build", "zip"])
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument("--work", type=Path)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    system = platform_name()
    bundle = args.bundle.resolve()
    if args.action == "build":
        if args.work is None or bundle.exists():
            parser.error("build needs --work and a new --bundle directory")
        build(bundle, args.work.resolve(), system)
    else:
        if args.output_dir is None or not (bundle / ENTRY[system]).is_file():
            parser.error("zip needs --output-dir and an existing bundle")
        from mission_control_next import __version__

        args.output_dir.mkdir(parents=True, exist_ok=True)
        destination = args.output_dir / f"Portsmith-{__version__}-{system}.zip"
        write_zip(bundle, destination)
        print(f"{destination} ({destination.stat().st_size} bytes)")


if __name__ == "__main__":
    main()

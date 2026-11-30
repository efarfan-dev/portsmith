"""Build or zip the current system's private Portsmith bundle."""

import argparse
from pathlib import Path
import os
import platform
import plistlib
import shutil
import stat
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from make_download import BUNDLES, MAC_BUNDLES, platform_name
from portsmith_setup import ICON, MAC_ICON, __version__, make_icon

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
MAC_ARCHITECTURES = {"arm64": "AppleSilicon", "x86_64": "Intel"}
MAC_LABELS = {"arm64": "Apple silicon", "x86_64": "Intel"}


def mac_architecture():
    """Read the architecture of the Python that will go into this Mac bundle."""
    architecture = platform.machine()
    if architecture not in MAC_ARCHITECTURES:
        raise ValueError(f"Unsupported Mac architecture {architecture}.")
    return architecture


def archive_name(system, architecture=None):
    """Name the ready-to-run download for the runtime inside it."""
    if system == "macOS":
        if architecture not in MAC_ARCHITECTURES:
            raise ValueError("Expected a Mac runtime with one supported architecture.")
        return MAC_BUNDLES[MAC_ARCHITECTURES[architecture]]
    return BUNDLES[system][0]


def mac_runtime_architecture(bundle):
    """Read the packaged runtime's Mach-O architecture, independently of the launcher and host."""
    runtime = bundle / ENTRY["macOS"].with_name("Portsmith-runtime")
    return subprocess.check_output(["/usr/bin/lipo", "-archs", str(runtime)], text=True).strip()


def build_mac_launcher(destination, architecture):
    """Build a small native entry point that can explain an incompatible download on either Mac."""
    flag = {"arm64": "1", "x86_64": "0"}[architecture]
    subprocess.run(
        [
            "/usr/bin/xcrun",
            "clang",
            "-arch",
            "arm64",
            "-arch",
            "x86_64",
            "-mmacosx-version-min=11.0",
            f"-DPORTSMITH_NEEDS_ARM={flag}",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-framework",
            "CoreFoundation",
            str(ROOT / "install/macos_bundle_launcher.c"),
            "-o",
            str(destination),
        ],
        check=True,
    )


def finish_mac_app(destination, architecture):
    """Give Finder the universal launcher and Portsmith's version, then seal the completed bundle."""
    app = destination / "Portsmith.app"
    launcher = destination / ENTRY["macOS"]
    build_mac_launcher(launcher, architecture)
    info = app / "Contents/Info.plist"
    metadata = plistlib.loads(info.read_bytes())
    metadata.update(
        CFBundleExecutable=launcher.name,
        CFBundleShortVersionString=__version__,  # PyInstaller writes 0.0.0
        CFBundleVersion=__version__,
    )
    info.write_bytes(plistlib.dumps(metadata))
    # PyInstaller signed the runtime as the main executable against the old plist.
    for item in (launcher.with_name("Portsmith-runtime"), launcher, app):
        subprocess.run(["/usr/bin/codesign", "--force", "--sign", "-", str(item)], check=True)
    subprocess.run(["/usr/bin/codesign", "--verify", "--deep", "--strict", str(app)], check=True)


def install_linux_desktop_assets(folder):
    """Add the portable desktop entry and its Portsmith mark to the bundle."""
    shutil.copyfile(ROOT / ICON, folder / "portsmith.png")
    shutil.copyfile(ROOT / "install/bundle-linux.desktop", folder / "Portsmith.desktop")
    (folder / "Portsmith.desktop").chmod(0o755)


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
    architecture = mac_architecture() if system == "macOS" else ""
    if architecture:
        icon = work / "Portsmith.icns"
        work.mkdir(parents=True, exist_ok=True)
        if not make_icon(ROOT / MAC_ICON, icon):
            raise SystemExit("Could not make the macOS app icon.")
    else:
        icon = ROOT / "install/Portsmith.ico"
    env = dict(
        os.environ, PORTSMITH_BUNDLE_ICON=str(icon), PORTSMITH_BUNDLE_ARCH=architecture, PYTHONDONTWRITEBYTECODE="1"
    )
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
    if architecture:
        finish_mac_app(destination, architecture)
        shutil.rmtree(destination / "Portsmith")
    if system == "Linux":
        install_linux_desktop_assets(destination / "Portsmith")
    guide = ROOT / f"install/bundle-read-first/{system}.txt"
    read_first = destination / "READ-FIRST.txt"
    if architecture:
        contents = guide.read_text(encoding="utf-8").replace("@MAC_ARCHITECTURE@", MAC_LABELS[architecture])
        read_first.write_text(contents, encoding="utf-8")
    else:
        shutil.copyfile(guide, read_first)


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
        args.output_dir.mkdir(parents=True, exist_ok=True)
        architecture = mac_runtime_architecture(bundle) if system == "macOS" else None
        destination = args.output_dir / archive_name(system, architecture)
        write_zip(bundle, destination)
        print(f"{destination} ({destination.stat().st_size} bytes)")


if __name__ == "__main__":
    main()

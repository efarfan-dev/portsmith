"""Install, check or uninstall Portsmith for one person on this computer.

You normally run this through install/install.sh (macOS, Linux) or install/install.ps1
(Windows), which find a Python 3.9 or newer and call it. It uses only Python's own library.

    python3 install/portsmith_setup.py install     build Portsmith from this folder into its own environment
    python3 install/portsmith_setup.py check       say which of the tools you bring are present
    python3 install/portsmith_setup.py where       print the folders Portsmith uses
    python3 install/portsmith_setup.py uninstall   remove what install added; your saved checks stay

What install adds, and nothing else:
  - the environment: Portsmith and its pinned packages, in "environment" inside the data folder
    (the same place `python3 mission_control.py install` uses, so the two share one copy);
  - the start command: a two-line file called portsmith (portsmith.cmd on Windows);
  - install-record.json in the data folder, which lists the two above so uninstall removes
    exactly them;
  - the data folder and the start command's folder themselves, if they did not exist yet.
It never touches the system Python, your saved checks, or anything else in the data folder.
It installs none of the tools you bring (Clang, the GitHub CLI, Codex or Claude Code) and signs
in to nothing.
"""

import argparse
import json
import os
from pathlib import Path
import plistlib
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from typing import Callable, List, NamedTuple, Optional
import venv
import zipfile

SOURCE = Path(__file__).resolve().parents[1]
# Read the data folder from the launcher itself, so what we print is what the app uses.
sys.dont_write_bytecode = True
if str(SOURCE / "src") not in sys.path:
    sys.path.insert(0, str(SOURCE / "src"))
from mission_control_next import __version__  # noqa: E402
from mission_control_next.launcher import default_home, running, workspace_for  # noqa: E402

MARKER = "Portsmith start command, written by install/portsmith_setup.py"
APP_MARKER = "Portsmith app, written by install/portsmith_setup.py"
ICON = Path("src/mission_control_next/frontend/images/portsmith-mark.png")
RECORD = "install-record.json"


class Layout(NamedTuple):
    """Record the locations of the installed launcher, environment, and optional desktop app."""

    home: Path  # the data folder: saved checks, settings, sign-ins, and the environment
    environment: Path
    command: Path  # the start command
    # What a person double-clicks: Portsmith.app on a Mac, an entry in the applications menu on Linux.
    # None where there is none (Windows) or when install is asked for the start command alone.
    app: Optional[Path] = None


def default_app() -> Optional[Path]:
    """Where the thing a person double-clicks goes on this system, in their own folders. None on Windows."""
    if sys.platform == "darwin":
        return Path.home() / "Applications" / "Portsmith.app"
    if os.name != "nt":
        return Path.home() / ".local" / "share" / "applications" / "portsmith.desktop"
    return None


def layout(home: Optional[Path] = None, bin_dir: Optional[Path] = None, app: Optional[Path] = None) -> Layout:
    """Resolve the install locations for the current host and requested home."""
    home = Path(home) if home else default_home()
    if bin_dir is None:
        if os.name == "nt":
            bin_dir = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Portsmith"
        else:
            bin_dir = Path.home() / ".local" / "bin"
    name = "portsmith.cmd" if os.name == "nt" else "portsmith"
    return Layout(home, home / "environment", Path(bin_dir) / name, Path(app) if app else None)


def environment_python(environment: Path) -> Path:
    """Locate the interpreter in the Portsmith environment on this host."""
    return environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def start_command_text(python: Path) -> str:
    """Prepare the command shim that launches the installed Portsmith environment."""
    if os.name == "nt":
        return (
            '@echo off\r\nrem %s. Remove it with install\\uninstall.ps1.\r\n"%s" -I -m mission_control_next.launcher %%*\r\n'
            % (
                MARKER,
                python,
            )
        )
    return (
        '#!/bin/sh\n# %s. Remove it with install/uninstall.sh.\nexec %s -I -m mission_control_next.launcher "$@"\n'
        % (
            MARKER,
            shlex.quote(str(python)),
        )
    )


def is_our_command(path: Path) -> bool:
    """Recognize a launcher shim that the installer owns."""
    if not path.is_file() or path.is_symlink():
        return False
    try:
        return MARKER in path.read_text(errors="replace")[:1000]
    except OSError:
        return False


def is_our_app(path: Path) -> bool:
    """True for a Portsmith.app or a menu entry that install wrote, and for nothing else of that name."""
    if path.is_symlink():
        return False
    try:
        if path.suffix == ".app":
            with (path / "Contents" / "Info.plist").open("rb") as stream:
                return plistlib.load(stream).get("PortsmithWrittenBy") == APP_MARKER
        return path.is_file() and APP_MARKER in path.read_text(errors="replace")[:1000]
    except (OSError, ValueError, plistlib.InvalidFileException):
        return False


def make_icon(picture: Path, icon: Path) -> bool:
    """The app's icon, made from the Portsmith mark with the Mac's own tools. False when it could not be made:
    the app then shows the system's plain icon and works the same."""
    if not picture.is_file() or not all(Path(tool).is_file() for tool in ("/usr/bin/sips", "/usr/bin/iconutil")):
        return False
    sizes = [(16, "16x16"), (32, "16x16@2x"), (32, "32x32"), (64, "32x32@2x"), (128, "128x128")]
    sizes += [(256, "128x128@2x"), (256, "256x256"), (512, "256x256@2x"), (512, "512x512")]
    with tempfile.TemporaryDirectory() as folder:
        pictures = Path(folder) / "Portsmith.iconset"
        pictures.mkdir()
        try:
            for size, name in sizes:
                made = pictures / ("icon_%s.png" % name)
                subprocess.run(
                    ["/usr/bin/sips", "-z", str(size), str(size), str(picture), "--out", str(made)],
                    check=True,
                    capture_output=True,
                    timeout=60,
                )
            subprocess.run(
                ["/usr/bin/iconutil", "-c", "icns", str(pictures), "-o", str(icon)],
                check=True,
                capture_output=True,
                timeout=60,
            )
        except (OSError, subprocess.SubprocessError):
            return False
    return icon.is_file()


def write_app(lay: Layout, source: Path) -> None:
    """Write what a person double-clicks. It starts Portsmith exactly as the start command does.

    It is made here, on this computer, so the system has no reason to warn about where it came from.
    """
    if lay.app is None:
        return
    python = environment_python(lay.environment)
    lay.app.parent.mkdir(parents=True, exist_ok=True)
    if lay.app.suffix != ".app":
        entry = (
            "[Desktop Entry]\n# %s. Remove it with install/uninstall.sh.\nType=Application\nName=Portsmith\n"
            "Comment=Check that a C or C++ project behaves the same on another system\n"
            "Exec=%s start\nTerminal=false\nCategories=Development;\n"
        ) % (APP_MARKER, shlex.quote(str(lay.command)))
        temporary = lay.app.with_name(lay.app.name + ".new")
        temporary.write_text(entry)
        os.replace(temporary, lay.app)
        return
    building = lay.app.with_name(lay.app.name + ".new")
    remove_tree(building)
    (building / "Contents" / "MacOS").mkdir(parents=True)
    (building / "Contents" / "Resources").mkdir()
    has_icon = make_icon(source / ICON, building / "Contents" / "Resources" / "Portsmith.icns")
    details = dict(
        CFBundleName="Portsmith",
        CFBundleDisplayName="Portsmith",
        CFBundleIdentifier="local.portsmith.launcher",
        CFBundleExecutable="Portsmith",
        CFBundlePackageType="APPL",
        CFBundleShortVersionString=__version__,
        CFBundleVersion=__version__,
        LSMinimumSystemVersion="11.0",
        PortsmithWrittenBy=APP_MARKER,
    )
    if has_icon:
        details["CFBundleIconFile"] = "Portsmith"
    with (building / "Contents" / "Info.plist").open("wb") as stream:
        plistlib.dump(details, stream)
    program = building / "Contents" / "MacOS" / "Portsmith"
    program.write_text(
        "#!/bin/sh\n# %s. Remove it with install/uninstall.sh.\nexec %s -I -m mission_control_next.launcher start\n"
        % (APP_MARKER, shlex.quote(str(python)))
    )
    program.chmod(0o755)
    remove_tree(lay.app)  # only ever one that install wrote: install has checked
    os.replace(building, lay.app)


def is_environment(path: Path) -> bool:
    """Recognize an existing virtual environment before changing it."""
    return path.is_dir() and not path.is_symlink() and (path / "pyvenv.cfg").is_file()


def running_ports(home: Path) -> List[int]:
    """Ports where this data folder's Portsmith is answering right now."""
    ports = []
    for control in sorted(home.glob("server-*.json")):
        port = control.stem[len("server-") :]
        if port.isdigit() and running(control, int(port)):
            ports.append(int(port))
    return ports


def read_record(home: Path) -> Optional[dict]:
    """Recover the installer's previous record of the components it placed."""
    try:
        value = json.loads((home / RECORD).read_text())
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def write_record(home: Path, record: dict) -> None:
    """Save the installation receipt so checks and uninstall know what was installed."""
    temporary = home / (RECORD + ".new")
    temporary.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    os.replace(temporary, home / RECORD)


# ----- install -----


def wheel_requirements(wheel: Path) -> List[str]:
    """The dependency pins written into the wheel, exactly as pyproject.toml states them."""
    with zipfile.ZipFile(wheel) as archive:
        (metadata,) = [n for n in archive.namelist() if n.endswith(".dist-info/METADATA")]
        text = archive.read(metadata).decode()
    return [line.split(":", 1)[1].strip() for line in text.splitlines() if line.startswith("Requires-Dist:")]


def build_environment(environment: Path, source: Path) -> None:
    """Make (or reuse) the environment and install this folder's Portsmith into it. Needs PyPI."""
    python = environment_python(environment)
    if is_environment(environment):
        works = subprocess.run([str(python), "-I", "-c", "pass"], capture_output=True).returncode == 0
        if not works:
            # Usually the Python it was made from has been removed or upgraded. It is ours to replace.
            print("The existing environment no longer starts; making a new one.", flush=True)
            remove_tree(environment)
    if not is_environment(environment):
        try:
            venv.EnvBuilder(with_pip=True).create(environment)
        except (subprocess.CalledProcessError, OSError) as failure:
            remove_tree(environment)
            raise SystemExit(
                "Could not make a Python environment (%s).\n"
                "On Debian or Ubuntu, install the python3-venv package first, then run this again." % failure
            ) from None
    pip = [str(python), "-I", "-m", "pip", "--quiet"]
    # No download cache and no version check, so nothing of the install is left behind outside the
    # environment. Set through the environment so the pip that fetches the build tools obeys too.
    quiet = dict(os.environ, PIP_NO_CACHE_DIR="1", PIP_DISABLE_PIP_VERSION_CHECK="1", PIP_NO_INPUT="1")
    with tempfile.TemporaryDirectory(prefix="portsmith-install-") as directory:
        # Build from a disposable copy so installing leaves the source folder clean.
        staging = Path(directory) / "source"
        shutil.copytree(
            source / "src", staging / "src", ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.egg-info")
        )
        for name in ("pyproject.toml", "LICENSE"):
            shutil.copy2(source / name, staging / name)
        wheels = Path(directory) / "wheels"
        print("Building Portsmith %s from %s" % (__version__, source), flush=True)
        subprocess.run([*pip, "wheel", "--no-deps", "--wheel-dir", str(wheels), str(staging)], check=True, env=quiet)
        (wheel,) = wheels.glob("mission_control_next-*.whl")
        pins = wheel_requirements(wheel)
        print("Installing its pinned packages: " + ", ".join(pins), flush=True)
        # The pins are installed by name so a changed pin takes effect even when the version
        # number of Portsmith itself has not changed.
        subprocess.run([*pip, "install", *pins], check=True, env=quiet)
        subprocess.run([*pip, "install", "--no-deps", "--force-reinstall", str(wheel)], check=True, env=quiet)


def install(lay: Layout, source: Path = SOURCE, prepare: Callable[[Path, Path], None] = build_environment) -> Layout:
    """Set up the launcher and environment while preserving unrelated host files."""
    if (lay.command.exists() or lay.command.is_symlink()) and not is_our_command(lay.command):
        raise SystemExit(
            "There is already a file at %s that we did not write. We leave it alone.\n"
            "Move it away, then run the install again." % lay.command
        )
    if lay.environment.exists() and not is_environment(lay.environment):
        raise SystemExit("%s exists but is not a Python environment. We leave it alone." % lay.environment)
    if lay.app is not None and (lay.app.exists() or lay.app.is_symlink()) and not is_our_app(lay.app):
        raise SystemExit(
            "There is already a %s at %s that we did not write. We leave it alone.\n"
            "Move it away, then run the install again." % (lay.app.name, lay.app.parent)
        )
    busy = running_ports(lay.home) if lay.home.is_dir() else []
    if busy:
        raise SystemExit(
            "Portsmith is running (port %s). Stop it first with:  %s stop --port %s"
            % (busy[0], lay.command if lay.command.exists() else "portsmith", busy[0])
        )
    previous = read_record(lay.home) or {}
    created = list(previous.get("created_folders", []))
    for folder in (lay.home, lay.command.parent, *([lay.app.parent] if lay.app else [])):
        while not folder.exists():  # this folder and any parents that are made along with it
            created.append(str(folder))
            folder = folder.parent
    environment_created = previous.get("environment_created", not lay.environment.exists())
    lay.home.mkdir(mode=0o700, parents=True, exist_ok=True)
    prepare(lay.environment, source)
    lay.command.parent.mkdir(parents=True, exist_ok=True)
    temporary = lay.command.with_name(lay.command.name + ".new")
    temporary.write_bytes(start_command_text(environment_python(lay.environment)).encode())
    if os.name != "nt":
        temporary.chmod(0o755)
    os.replace(temporary, lay.command)
    write_app(lay, source)
    write_record(
        lay.home,
        dict(
            format=1,
            version=__version__,
            environment=str(lay.environment),
            environment_created=environment_created,
            command=str(lay.command),
            created_folders=sorted(set(created)),
            # Named only when there is one, so a record from before reads as it did.
            **({"app": str(lay.app)} if lay.app else {}),
        ),
    )
    return lay


# ----- uninstall -----


def remove_tree(path: Path) -> None:
    """Remove an installer-owned directory even when its files need permission repair."""

    def writable_then_retry(function, name, _):  # Windows marks some files read-only
        os.chmod(name, stat.S_IWRITE)
        function(name)

    # On Windows a Portsmith that has just stopped can hold its python.exe open for a moment.
    for attempt in range(20):
        if not path.exists():
            return
        try:
            if sys.version_info >= (3, 12):
                shutil.rmtree(path, onexc=writable_then_retry)
            else:
                shutil.rmtree(path, onerror=writable_then_retry)
            return
        except PermissionError:
            if os.name != "nt" or attempt == 19:
                raise
            time.sleep(0.5)


def uninstall(lay: Layout) -> List[Path]:
    """Remove what install recorded, after checking each item is still ours. Returns what went."""
    record = read_record(lay.home)
    if record is None:
        print("Nothing to remove: there is no %s in %s." % (RECORD, lay.home))
        return []
    busy = running_ports(lay.home)
    if busy:
        raise SystemExit(
            "Portsmith is running (port %s). Stop it first with:  portsmith stop --port %s" % (busy[0], busy[0])
        )
    removed = []
    command = Path(record.get("command", ""))
    if is_our_command(command):
        command.unlink()
        removed.append(command)
    elif command.exists():
        print("Left %s in place: it is not the start command we wrote." % command)
    app = Path(record["app"]) if record.get("app") else None
    if app is not None and is_our_app(app):
        if app.suffix == ".app":
            remove_tree(app)
        else:
            app.unlink()
        removed.append(app)
    elif app is not None and (app.exists() or app.is_symlink()):
        print("Left %s in place: it is not the one we wrote." % app)
    environment = Path(record.get("environment", ""))
    # Only ever the environment inside this data folder, whatever the record says.
    if environment == lay.environment and is_environment(environment):
        remove_tree(environment)
        removed.append(environment)
    elif environment.exists():
        print("Left %s in place: it is not Portsmith's environment in %s." % (environment, lay.home))
    (lay.home / RECORD).unlink()
    removed.append(lay.home / RECORD)
    ours = (lay.home, command.parent, *([app.parent] if app else []))
    for folder in sorted(map(Path, record.get("created_folders", [])), key=lambda p: len(p.parts), reverse=True):
        # Only the two folders install needed, or parents made with them, and only when empty.
        related = any(folder == place or folder in place.parents for place in ours)
        if related and folder.is_dir() and not folder.is_symlink() and not any(folder.iterdir()):
            folder.rmdir()
            removed.append(folder)
    return removed


# ----- what the person brings -----

# The same extra places the launcher adds to the search path when it starts the app
# (launcher.py, main), so this reports what the app itself will find.
if sys.platform == "darwin":
    EXTRA_PLACES = [Path.home() / ".local/bin", Path("/opt/homebrew/bin"), Path("/usr/local/bin")]
elif os.name == "nt":
    EXTRA_PLACES = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/WinGet/Links",
        Path(os.environ.get("APPDATA", "")) / "npm",
    ]
else:
    EXTRA_PLACES = [Path.home() / ".local/bin"]


def find(program: str, search: Optional[str] = None) -> Optional[str]:
    """Find the requested executable on the selected search path."""
    if search is None:
        places = os.environ.get("PATH", "").split(os.pathsep)
        places += [str(p) for p in EXTRA_PLACES if p.is_dir() and str(p) not in places]
        search = os.pathsep.join(places)
    return shutil.which(program, path=search)


def codex_signed_in() -> bool:
    """Whether Codex has a saved sign-in. Only checks that its file exists; never opens it."""
    folder = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    return (folder / "auth.json").is_file()


def tool_report(search: Optional[str] = None) -> List[str]:
    """Plain-words lines about Clang, the GitHub CLI, and a Codex or Claude sign-in."""
    lines = ["What you bring (Portsmith installs none of these and signs in to nothing):"]
    clang = find("clang", search)
    if clang:
        lines.append("  Clang: found at %s." % clang)
    else:
        lines += [
            "  Clang: not found.",
            "    It is for: reading your C and C++ before anything is built, to point at code that may",
            "    behave differently on another machine.",
            "    Portsmith starts without it. It then reads your source as text and skips that step.",
            "    To get it: on macOS  xcode-select --install ; on Linux your package manager",
            "    (for example  sudo apt install clang ); on Windows  winget install LLVM.LLVM",
        ]
    gh = find("gh", search)
    if gh:
        lines.append("  GitHub CLI: found at %s. You choose your GitHub account in Portsmith's Settings." % gh)
    else:
        lines += [
            "  GitHub CLI: not found.",
            "    It is for: signing in to GitHub, where Portsmith builds and tests your project on",
            "    real machines.",
            "    Portsmith starts without it. It still reads your code, but cannot build or verify it.",
            "    To get it: https://cli.github.com",
        ]
    codex, claude = find("codex", search), find("claude", search)
    if codex:
        state = "a saved sign-in is present" if codex_signed_in() else "not signed in yet; sign in from Settings"
        lines.append("  Codex: found at %s (%s)." % (codex, state))
    if claude:
        lines.append(
            "  Claude Code: found at %s. Portsmith checks its sign-in when you connect it in Settings." % claude
        )
    if not codex and not claude:
        lines += [
            "  Codex or Claude sign-in: neither Codex nor Claude Code was found.",
            "    It is for: the Repair step, where an AI model on your own sign-in proposes a fix.",
            "    Portsmith starts without it. It still finds problems, but cannot propose a fix.",
            "    To get one: Codex https://github.com/openai/codex or",
            "    Claude Code https://docs.anthropic.com/en/docs/claude-code",
        ]
    return lines


# ----- the command line -----


def where_lines(lay: Layout) -> List[str]:
    """Tell the owner where the installation, saved checks, and launcher live."""
    return [
        "Data folder (settings, sign-ins, the environment): %s" % lay.home,
        "Saved checks: %s" % workspace_for(lay.home),
        "Environment: %s" % lay.environment,
        "Start command: %s" % lay.command,
        *(["Portsmith to double-click: %s" % lay.app] if lay.app else []),
    ]


def start_advice(lay: Layout) -> List[str]:
    """Explain how to start the installation available on the current host."""
    if lay.app is not None and is_our_app(lay.app):
        opened = (
            "Open Portsmith from %s, or" % lay.app.parent
            if lay.app.suffix == ".app"
            else "Open Portsmith from your applications menu, or"
        )
        return [opened, *_command_advice(lay)]
    return _command_advice(lay)


def _command_advice(lay: Layout) -> List[str]:
    on_path = str(lay.command.parent) in os.environ.get("PATH", "").split(os.pathsep)
    if on_path:
        return ["Start it:  portsmith        Stop it:  portsmith stop"]
    if os.name == "nt":
        return ['Start it:  & "%s"' % lay.command, '(add "stop" after it to stop it)']
    return [
        "Start it:  %s        Stop it:  %s stop" % (lay.command, lay.command),
        "%s is not on your PATH. To type just  portsmith , add this line to your shell's start-up file"
        % lay.command.parent,
        '(~/.zshrc or ~/.bashrc):  export PATH="%s:$PATH"' % lay.command.parent,
    ]


def main(argv: Optional[List[str]] = None) -> int:
    """Run the requested install, check, location, or removal command."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=["install", "check", "where", "uninstall"])
    args = parser.parse_args(argv)
    if sys.version_info < (3, 9):
        raise SystemExit("Portsmith needs Python 3.9 or newer.")
    lay = layout(app=default_app())
    if args.action == "where":
        print("\n".join(where_lines(lay)))
    elif args.action == "check":
        print("\n".join(tool_report()))
    elif args.action == "install":
        upgrade = read_record(lay.home) is not None or lay.environment.exists()
        print("Using Python %s at %s" % (sys.version.split()[0], sys.executable), flush=True)
        install(lay)
        print()
        print("Portsmith %s is %s." % (__version__, "upgraded" if upgrade else "installed"))
        print("\n".join(start_advice(lay)))
        print("It opens in your browser at http://127.0.0.1:8765/")
        print()
        print("\n".join(where_lines(lay)))
        print("Your saved checks are never touched by install, upgrade or uninstall.")
        print()
        print("\n".join(tool_report()))
    else:
        removed = uninstall(lay)
        for path in removed:
            print("Removed %s" % path)
        if removed:
            print("Portsmith is uninstalled. Your saved checks and settings stay in %s;" % lay.home)
            print("delete that folder yourself if you want them gone.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Install, check or uninstall Portsmith for one person on this computer.

You normally run this through install/install.sh (macOS, Linux) or install/install.ps1
(Windows), which find a Python 3.9 or newer and call it. It uses only Python's own library.

    python3 install/portsmith_setup.py install     build Portsmith from this folder into its own environment
    python3 install/portsmith_setup.py check       say which of the tools you bring are present
    python3 install/portsmith_setup.py where       print the folders Portsmith uses
    python3 install/portsmith_setup.py uninstall   remove what install added; your saved checks stay

What install adds, and nothing else:
  - the environment: Portsmith and its pinned packages, in "environment" inside the data folder
    (the same place `python3 install/mission_control.py install` uses, so the two share one copy);
  - the start command: portsmith (portsmith.cmd on Windows);
  - the desktop app: an Applications bundle, applications menu entry, or Start menu shortcut;
  - install-record.json, which identifies the files and folders the installer owns.
It never touches the system Python, your saved checks, or anything else in the data folder.
It installs none of the tools you bring (Clang, the GitHub CLI, Codex or Claude Code) and signs
in to nothing.
"""

import argparse
import base64
import hashlib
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
# Drawn by tests/design-previews/app_icon.py. A Mac picture leaves a margin around the tile for its shadow.
ICON = Path("src/mission_control_next/frontend/images/portsmith-icon.png")
MAC_ICON = Path("install/portsmith-icon-mac.png")
WINDOWS_ICON = Path("install/Portsmith.ico")
WINDOWS_SCRIPT = "Portsmith-launch.ps1"
MISSING_PYTHON = "Install Python and run the Portsmith installer again to restore its Python environment."
START_FAILED = "Check launcher.log in the Portsmith data folder to see why it could not start."
PROBE = "import mission_control_next.startup.launcher"
RECORD = "install-record.json"


class Layout(NamedTuple):
    """Record the locations of the installed launcher, environment, and optional desktop app."""

    home: Path  # the data folder: saved checks, settings, sign-ins, and the environment
    environment: Path
    command: Path  # the start command
    app: Optional[Path] = None  # None when only the start command was requested


def default_app() -> Path:
    """Locate this user's graphical launch entry on the current system."""
    if sys.platform == "darwin":
        return Path.home() / "Applications" / "Portsmith.app"
    if sys.platform == "win32":
        roaming = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
        return roaming / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Portsmith.lnk"
    data = Path(os.environ.get("XDG_DATA_HOME", ""))
    if not data.is_absolute():
        data = Path.home() / ".local" / "share"
    return data / "applications" / "portsmith.desktop"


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
        "#!/bin/sh\n# %s. Remove it with install/uninstall.sh.\n" % MARKER
        + 'if [ "${1-}" = start ] && [ "${2-}" = --desktop ]; then\n'
        + "    shift 2\n"
        + unix_desktop_start(python, mac=False)
        + "fi\n"
        + 'exec %s -I -m mission_control_next.launcher "$@"\n' % shlex.quote(str(python))
    )


def unix_desktop_start(python: Path, *, mac: bool) -> str:
    """Start from a graphical session and report a missing interpreter without a terminal."""
    message = (
        """/usr/bin/osascript -e 'on run argv' -e 'display alert "Portsmith" message (item 1 of argv)' -e 'end run' "$1"
"""
        if mac
        else """if command -v zenity >/dev/null && zenity --error --title=Portsmith --text="$1"; then return; fi
if command -v kdialog >/dev/null && kdialog --error "$1" --title Portsmith; then return; fi
if command -v xmessage >/dev/null && xmessage -center -title Portsmith -buttons OK:0 "$1"; then return; fi
if command -v notify-send >/dev/null && notify-send Portsmith "$1"; then return; fi
if command -v xdg-open >/dev/null && page=$(mktemp -d); then
    printf '<!doctype html><meta charset=utf-8><title>Portsmith</title><p>%s</p>\\n' "$1" > "$page/Portsmith.html"
    xdg-open "$page/Portsmith.html" >/dev/null 2>&1 && return
fi
printf '%s\\n' "$1" >&2
"""
    )
    path = shlex.quote(str(python))
    return (
        "show_problem() {\n"
        + message
        + "}\n"
        + f"if [ ! -x {path} ] || ! {path} -I -c {shlex.quote(PROBE)} >/dev/null 2>&1; then\n"
        + f"    show_problem {shlex.quote(MISSING_PYTHON)}\n    exit 1\nfi\n"
        + f'if {path} -I -m mission_control_next.launcher start --desktop "$@" >/dev/null 2>&1; then exit 0; fi\n'
        + f"show_problem {shlex.quote(START_FAILED)}\nexit 1\n"
    )


def desktop_value(value: str) -> str:
    """Escape a string in a Desktop Entry field."""
    return value.replace("\\", "\\\\").replace("\n", r"\n").replace("\t", r"\t").replace("\r", r"\r")


def desktop_exec(path: Path) -> str:
    """Quote a path using Desktop Entry escaping, which is separate from shell quoting."""
    value = str(path).replace("%", "%%")
    quoted = '"' + "".join("\\" + char if char in ("\\", '"', "$", "`") else char for char in value) + '"'
    return desktop_value(quoted)


def linux_icon(lay: Layout) -> Path:
    """Keep the menu icon inside the managed environment so uninstall removes it."""
    return lay.environment / "share" / "portsmith" / "portsmith-mark.png"


def is_our_command(path: Path) -> bool:
    """Recognize a launcher shim that the installer owns."""
    if not path.is_file() or path.is_symlink():
        return False
    try:
        return MARKER in path.read_text(errors="replace")[:1000]
    except OSError:
        return False


def is_our_app(path: Path, record: Optional[dict] = None) -> bool:
    """True for a Portsmith.app or a menu entry that install wrote, and for nothing else of that name."""
    if path.is_symlink():
        return False
    if path.suffix.lower() == ".lnk":
        return bool(record and record.get("app") == str(path) and recorded_file(path, record))
    try:
        if path.suffix == ".app":
            with (path / "Contents" / "Info.plist").open("rb") as stream:
                return plistlib.load(stream).get("PortsmithWrittenBy") == APP_MARKER
        return path.is_file() and APP_MARKER in path.read_text(errors="replace")[:1000]
    except (OSError, ValueError, plistlib.InvalidFileException):
        return False


def recorded_file(path: Path, record: dict) -> bool:
    """A Windows shortcut or companion is removable only at its recorded path and digest."""
    hashes = record.get("desktop_files")
    if not isinstance(hashes, dict) or str(path) not in hashes or path.is_symlink():
        return False
    try:
        return (
            path.is_file()
            and path.stat().st_size <= 1048576
            and hashlib.sha256(path.read_bytes()).hexdigest() == hashes[str(path)]
        )
    except OSError:
        return False


def windows_companions(command: Path) -> tuple[Path, Path]:
    """Locate the launch script and icon beside the installed Windows command."""
    return command.with_name(WINDOWS_SCRIPT), command.with_name("Portsmith.ico")


def windows_powershell() -> Path:
    """Use Windows PowerShell from the system directory."""
    return Path(os.environ["SystemRoot"]) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"


def ps_string(value: str) -> str:
    """Quote a value for a PowerShell single-quoted string."""
    return "'" + value.replace("'", "''") + "'"


def powershell(script: str) -> str:
    """Run a local shortcut operation without relying on a PowerShell profile or the console encoding."""
    raw = "[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false); $ErrorActionPreference = 'Stop'; " + script
    executable = windows_powershell()
    return subprocess.run(
        [
            str(executable),
            "-NoProfile",
            "-NonInteractive",
            "-EncodedCommand",
            base64.b64encode(raw.encode("utf-16-le")).decode("ascii"),
        ],
        env=dict(os.environ, PSMODULEPATH=str(executable.parent / "Modules")),
        capture_output=True,
        encoding="utf-8",
        check=True,
        timeout=30,
    ).stdout


def windows_launch_options(script: Path) -> list[str]:
    """Start the graphical shim without a lasting console window, using its absolute path."""
    return [
        "-NoProfile",
        "-NonInteractive",
        "-WindowStyle",
        "Hidden",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(script),
    ]


def windows_launcher_text(python: Path) -> str:
    """Open Portsmith with its installed interpreter or show a native error dialog."""
    return f"""# {APP_MARKER}
$env:PSModulePath = [IO.Path]::Combine($PSHOME, 'Modules')
$python = {ps_string(str(python))}
function Show-Problem([string]$text) {{
    Add-Type -AssemblyName System.Windows.Forms
    [void][System.Windows.Forms.MessageBox]::Show($text, 'Portsmith')
}}
try {{
    if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {{ throw 'Missing interpreter' }}
    & $python -I -c {ps_string(PROBE)} 2>$null | Out-Null
    if ($LASTEXITCODE -ne 0) {{ throw 'Interpreter unavailable' }}
}} catch {{
    Show-Problem {ps_string(MISSING_PYTHON)}
    exit 1
}}
& $python -I -m mission_control_next.launcher start --desktop @args 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {{
    Show-Problem {ps_string(START_FAILED)}
    exit 1
}}
"""


def write_windows_app(lay: Layout, source: Path, app: Path) -> dict:
    """Create the per-user shortcut and record exactly which bytes were installed."""
    script, icon = windows_companions(lay.command)
    with tempfile.TemporaryDirectory(dir=app.parent) as folder:
        link = Path(folder) / app.name
        powershell(
            "$shell = New-Object -ComObject WScript.Shell; "
            f"$link = $shell.CreateShortcut({ps_string(str(link))}); "
            f"$link.TargetPath = {ps_string(str(windows_powershell()))}; "
            f"$link.Arguments = {ps_string(subprocess.list2cmdline(windows_launch_options(script)))}; "
            f"$link.WorkingDirectory = {ps_string(str(script.parent))}; "
            f"$link.IconLocation = {ps_string(str(icon) + ',0')}; "
            f"$link.Description = {ps_string(APP_MARKER)}; "
            "$link.Save()"
        )
        raw_link = link.read_bytes()
        raw_icon = (source / WINDOWS_ICON).read_bytes()
        raw_script = windows_launcher_text(lay.environment / "Scripts/python.exe").encode("utf-8-sig")
        for path, raw in ((script, raw_script), (icon, raw_icon)):
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
                file = Path(temporary.name)
                temporary.write(raw)
            try:
                os.replace(file, path)
            finally:
                file.unlink(missing_ok=True)
        os.replace(link, app)
    return {
        str(path): hashlib.sha256(raw).hexdigest()
        for path, raw in ((script, raw_script), (icon, raw_icon), (app, raw_link))
    }


def make_icon(picture: Path, icon: Path) -> bool:
    """The app's icon, made from the Mac picture with the Mac's own tools. False when it could not be made:
    the app then shows the system's plain icon and works the same."""
    if not picture.is_file() or not all(Path(tool).is_file() for tool in ("/usr/bin/sips", "/usr/bin/iconutil")):
        return False
    sizes = [(16, "16x16"), (32, "16x16@2x"), (32, "32x32"), (64, "32x32@2x"), (128, "128x128")]
    sizes += [(256, "128x128@2x"), (256, "256x256"), (512, "256x256@2x"), (512, "512x512"), (1024, "512x512@2x")]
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


def write_app(lay: Layout, source: Path) -> dict:
    """Write what a person double-clicks. It starts Portsmith exactly as the start command does.

    It is made here, on this computer, so the system has no reason to warn about where it came from.
    """
    if lay.app is None:
        return {}
    python = environment_python(lay.environment)
    lay.app.parent.mkdir(parents=True, exist_ok=True)
    if lay.app.suffix.lower() == ".lnk":
        return write_windows_app(lay, source, lay.app)
    if lay.app.suffix != ".app":
        icon = linux_icon(lay)
        icon.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / ICON, icon)
        entry = (
            "[Desktop Entry]\n# %s. Remove it with install/uninstall.sh.\nType=Application\nName=Portsmith\n"
            "Comment=Check that a C or C++ project behaves the same on another system\n"
            "Exec=%s start --desktop\nIcon=%s\nTerminal=false\nCategories=Development;\n"
        ) % (APP_MARKER, desktop_exec(lay.command), desktop_value(str(icon)))
        temporary = lay.app.with_name(lay.app.name + ".new")
        temporary.write_text(entry)
        os.replace(temporary, lay.app)
        return {}
    building = lay.app.with_name(lay.app.name + ".new")
    remove_tree(building)
    (building / "Contents" / "MacOS").mkdir(parents=True)
    (building / "Contents" / "Resources").mkdir()
    has_icon = make_icon(source / MAC_ICON, building / "Contents" / "Resources" / "Portsmith.icns")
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
        "#!/bin/sh\n# %s. Remove it with install/uninstall.sh.\n" % APP_MARKER
        + 'case "$1" in -psn_*) shift;; esac\n'
        + unix_desktop_start(python, mac=True)
    )
    program.chmod(0o755)
    remove_tree(lay.app)  # only ever one that install wrote: install has checked
    os.replace(building, lay.app)
    return {}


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
    previous = read_record(lay.home) or {}
    if lay.app is not None and (lay.app.exists() or lay.app.is_symlink()) and not is_our_app(lay.app, previous):
        raise SystemExit(
            "There is already a %s at %s that we did not write. We leave it alone.\n"
            "Move it away, then run the install again." % (lay.app.name, lay.app.parent)
        )
    if lay.app is not None and lay.app.suffix.lower() == ".lnk":
        for path in windows_companions(lay.command):
            if (path.exists() or path.is_symlink()) and not recorded_file(path, previous):
                raise SystemExit("Portsmith cannot replace the existing file %s." % path)
    busy = running_ports(lay.home) if lay.home.is_dir() else []
    if busy:
        raise SystemExit(
            "Portsmith is running (port %s). Stop it first with:  %s stop --port %s"
            % (busy[0], lay.command if lay.command.exists() else "portsmith", busy[0])
        )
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
    desktop_files = write_app(lay, source)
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
            **({"desktop_files": desktop_files} if desktop_files else {}),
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
    if app is not None and is_our_app(app, record):
        if app.suffix == ".app":
            remove_tree(app)
        else:
            app.unlink()
        removed.append(app)
    elif app is not None and (app.exists() or app.is_symlink()):
        print("Left %s in place: it is not the one we wrote." % app)
    if app is not None and app.suffix.lower() == ".lnk":
        for path in windows_companions(command):
            if recorded_file(path, record):
                path.unlink()
                removed.append(path)
            elif path.exists() or path.is_symlink():
                print("Left %s in place: it is not the one we wrote." % path)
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
    if lay.app is not None and is_our_app(lay.app, read_record(lay.home)):
        place = {
            ".app": str(lay.app.parent),
            ".lnk": "the Start menu",
        }.get(lay.app.suffix.lower(), "your applications menu")
        return ["Open Portsmith from %s, or" % place, *_command_advice(lay)]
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


def offer_to_open(lay: Layout) -> None:
    """Let a person in a terminal open the installed copy after setup."""
    if not sys.stdin.isatty():
        return
    try:
        choice = input("Open Portsmith now? [y/N] ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print()
        return
    if choice not in ("y", "yes"):
        return
    try:
        subprocess.run(
            [
                str(environment_python(lay.environment)),
                "-I",
                "-m",
                "mission_control_next.launcher",
                "start",
                "--desktop",
            ],
            cwd=lay.home,
            stdin=subprocess.DEVNULL,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        print("Portsmith is installed. Try opening it from the location shown above.", file=sys.stderr)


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
        print()
        print("\n".join(where_lines(lay)))
        print("Your saved checks are never touched by install, upgrade or uninstall.")
        print()
        print("\n".join(tool_report()))
        print("\nYou can now delete the unzipped installer folder. Keep the ZIP if you want to uninstall later.")
        offer_to_open(lay)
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

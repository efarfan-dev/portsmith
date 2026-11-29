"""Locate desktop tools and start Portsmith's own child processes."""

import os
from pathlib import Path
import sys


INTERNAL = "--portsmith-process"


def frozen():
    """Whether the current interpreter is the packaged Portsmith executable."""
    return bool(getattr(sys, "frozen", False))


def module_command(module, *arguments):
    """Run a Portsmith child with the source interpreter or the packaged executable."""
    return [sys.executable, INTERNAL if frozen() else "-m", module, *arguments]


def probe_command(module, script, isolation):
    """Keep the source probe's interpreter options and route the frozen probe internally."""
    return module_command(module) if frozen() else [sys.executable, isolation, str(script)]


def desktop_path():
    """Append common system, package-manager, and per-user tool locations."""
    search = [path for path in os.get_exec_path() if path and Path(path).is_absolute()]
    home = Path.home()
    locations = [home / ".local/bin", home / ".volta/bin", home / ".npm-global/bin"]
    if os.name == "nt":
        system = Path(os.environ.get("SystemRoot", r"C:\Windows"))
        local = Path(os.environ.get("LOCALAPPDATA") or home / "AppData/Local")
        roaming = Path(os.environ.get("APPDATA") or home / "AppData/Roaming")
        locations += [system / "System32", local / "Microsoft/WinGet/Links", roaming / "npm", home / "scoop/shims"]
        for key in ("ProgramFiles", "ProgramFiles(x86)"):
            if value := os.environ.get(key):
                locations.extend(Path(value) / folder for folder in ("LLVM/bin", "GitHub CLI", "nodejs"))
    else:
        locations += [Path(part) for part in ("/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin")]
        node_folders = (
            Path(os.environ.get("NVM_DIR") or home / ".nvm"),
            Path(os.environ.get("FNM_DIR") or home / ".local/share/fnm"),
            home / "Library/Application Support/fnm",
        )
        for versions in node_folders:
            locations.extend(sorted(versions.glob("versions/node/*/bin"), reverse=True))
            locations.extend(sorted(versions.glob("node-versions/*/installation/bin"), reverse=True))
    search.extend(str(path) for path in locations if path.is_dir() and str(path) not in search)
    return os.pathsep.join(search)

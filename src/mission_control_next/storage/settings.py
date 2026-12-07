"""private workspace choices. sign-ins stay with the official clients."""

from typing import Any
import json
import os
from pathlib import Path
import tempfile
from mission_control_next.storage.identities import encoded
from mission_control_next.storage.host_files import is_private, protect


def path(workspace: Path) -> Any:
    """where the workspace's private connection settings are."""
    return Path(workspace).resolve() / ".local" / "connections.json"


def load(workspace: Path) -> Any:
    """read the chosen connections."""
    file = path(workspace)
    if file.is_symlink() or file.parent.is_symlink():
        raise ValueError("Connection configuration must not be linked.")
    if not file.exists():
        return {"version": 1, "codex": None, "github": None}
    if file.stat().st_size > 1048576 or not is_private(file):
        raise ValueError("Connection configuration is oversized or not private.")
    value = json.loads(file.read_text(encoding="utf-8"))
    if value.get("version") != 1:
        raise ValueError("Unrecognized connection configuration; preserve it.")
    return value


def save(workspace: Path, value: dict) -> dict:
    """save the chosen connections."""
    file = path(workspace)
    load(workspace)  # check the old file and its permissions before replacing it
    file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=file.parent, delete=False) as out:
        temporary = Path(out.name)
        out.write(encoded(value))
        out.flush()
        os.fsync(out.fileno())
    protect(temporary)
    os.replace(temporary, file)
    return value


def credential_home(value: Any, workspace: Path) -> Any:
    """check a local sign-in folder before using it."""
    home = Path(value).expanduser()
    if not home.is_absolute() or any(p.is_symlink() for p in (home, *home.parents)):
        raise ValueError("Choose an absolute, unlinked credential directory outside source/projects.")
    home = home.resolve()
    package = Path(__file__).resolve().parents[1]
    source = package.parent.parent if package.parent.name == "src" else package
    for forbidden in (Path(workspace).resolve(), source):
        if home == forbidden or forbidden in home.parents or home in forbidden.parents:
            raise ValueError("Credential directories must stay outside application source and project workspaces.")
    if any((parent / ".git").exists() or (parent / "pyproject.toml").is_file() for parent in (home, *home.parents)):
        raise ValueError("Credential directories must stay outside application source and project workspaces.")
    if home.exists() and (not home.is_dir() or not is_private(home)):
        raise ValueError("Existing credential directory must be private; it was not modified.")
    return home


def disconnect(workspace: Path, provider: Any) -> Any:
    """forget the chosen provider, keep the local sign-in."""
    value = load(workspace)
    if value.get(provider):
        value[provider]["active"] = False
    if provider == "claude":
        value["comparison_enabled"] = False
    save(workspace, value)
    return {
        "provider": provider,
        "connected": False,
        "credentials_removed": False,
        "notice": (
            "Application disconnected. Your private API-key file was retained."
            if provider == "claude"
            else "Application disconnected. CLI-managed credentials remain in their original location."
        ),
    }

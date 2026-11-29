"""Save downloads in the selected workspace unless a path is explicit."""

from typing import Any
from pathlib import Path


def save(raw: Any, workspace: Path, name: Any, output: Any = None) -> Any:
    """Write a download to the requested destination or the workspace's downloads folder."""
    target = Path(output).expanduser() if output else Path(workspace).resolve() / "downloads" / name
    if output is None:
        target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("xb") as stream:
        stream.write(raw)
    return target

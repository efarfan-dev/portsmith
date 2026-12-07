"""save downloads to the workspace unless a path is given."""

from typing import Any
from pathlib import Path


def save(raw: Any, workspace: Path, name: Any, output: Any = None) -> Any:
    """write a download to the path, or the workspace downloads folder."""
    target = Path(output).expanduser() if output else Path(workspace).resolve() / "downloads" / name
    if output is None:
        target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("xb") as stream:
        stream.write(raw)
    return target

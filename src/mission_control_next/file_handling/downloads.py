"""Save downloads in the selected workspace unless a path is explicit."""

from pathlib import Path


def save(raw, workspace, name, output=None):
    target = Path(output).expanduser() if output else Path(workspace).resolve() / "downloads" / name
    if output is None:
        target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("xb") as stream:
        stream.write(raw)
    return target

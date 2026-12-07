"""app record identities, with versions. not the worker's wire format."""

from typing import Any, Union
import hashlib
import json


def encoded(value: dict) -> Any:
    """a record as bytes, the same way every time, so saved digests match."""
    return (
        json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode("utf-8")


def sha256(raw: bytes) -> Any:
    """the digest that checks saved bytes."""
    return hashlib.sha256(raw).hexdigest()


def identity(value: Any) -> Any:
    """content identity of a record."""
    return sha256(encoded(value))


def source_manifest(files: Any) -> Any:
    """project files by path, size and digest."""
    return [{"path": name, "size": len(raw), "sha256": sha256(raw)} for name, raw in sorted(files.items())]


def source_tree(files: Any, directories: Union[list, tuple]) -> Any:
    """project files plus its folders, for revisions."""
    return {"format": "source-tree-v1", "files": source_manifest(files), "directories": sorted(directories)}

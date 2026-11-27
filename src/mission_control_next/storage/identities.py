"""Versioned application identities; separate from a future worker wire format."""

import hashlib
import json


def encoded(value):
    return (
        json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode("utf-8")


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def identity(value):
    return sha256(encoded(value))


def source_manifest(files):
    return [{"path": name, "size": len(raw), "sha256": sha256(raw)} for name, raw in sorted(files.items())]


def source_tree(files, directories):
    return {"format": "source-tree-v1", "files": source_manifest(files), "directories": sorted(directories)}

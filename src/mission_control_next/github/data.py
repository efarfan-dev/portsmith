"""Canonical data-only execution identities and duplicate-key rejection."""

from typing import Any, Union
import hashlib
import json


def encode(value: Union[dict, list]) -> Any:
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def sha(raw: bytes) -> Any:
    return hashlib.sha256(raw).hexdigest()


def identity(value: Any) -> Any:
    return sha(encode(value))


def manifest(files: dict) -> Any:
    return [dict(path=n, sha256=sha(raw), size=len(raw)) for n, raw in sorted(files.items())]


def decode(raw: Union[bytes, str]) -> Any:
    def unique(pairs: list) -> dict:
        result = {}
        for k, v in pairs:
            if k in result:
                raise ValueError("Duplicate evidence key.")
            result[k] = v
        return result

    return json.loads(raw, object_pairs_hook=unique)

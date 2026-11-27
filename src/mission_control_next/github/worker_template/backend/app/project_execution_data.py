"""Canonical data-only execution identities and duplicate-key rejection."""
import hashlib
import json

def encode(value):
    return (
        json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n"
    ).encode()

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def identity(value):
    return sha(encode(value))

def manifest(files):
    return [
        dict(path=n, sha256=sha(raw), size=len(raw)) for n, raw in sorted(files.items())
    ]

def decode(raw):
    def unique(pairs):
        result = {}
        for k, v in pairs:
            if k in result:
                raise ValueError("Duplicate evidence key.")
            result[k] = v
        return result

    return json.loads(raw, object_pairs_hook=unique)


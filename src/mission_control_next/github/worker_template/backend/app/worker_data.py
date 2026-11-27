"""Shared bounded data primitives; no host records, scanner or execution.

Host_files re-exports these exact functions, preserving its existing API.
"""
import hashlib
import json
import re

class Refused(ValueError):
    """Only fixed, non-sensitive messages are safe for the CLI."""

def digest(data):
    return hashlib.sha256(data).hexdigest()

def encode(value):
    return json.dumps(value, indent=2, sort_keys=True).encode() + b'\n'

def source_manifest(files):
    return {name:dict(sha256=digest(raw),size_bytes=len(raw)) for name,raw in sorted(files.items())}

def safe_source_name(name):
    if (not isinstance(name,str) or len(name)>200
            or not re.fullmatch(r'[A-Za-z0-9_./-]+',name)
            or any(part in ('','.','..') for part in name.split('/')) or len(name.split('/'))>4):
        raise Refused('Unsafe or excessively nested archive path')
    return name

def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r'[a-f0-9]{32}', value):
        raise Refused('Use the 32-character project/run ID printed by the CLI')
    return value

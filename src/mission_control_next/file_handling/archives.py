"""Deterministic source downloads; no extraction or submitted-code execution."""

from typing import Any, Union
import io
import stat
import zipfile


def pack(files: dict, directories: Union[list, tuple] = ()) -> Any:
    """Package a project file tree into ZIP bytes for transfer or download."""
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(directories):
            item = zipfile.ZipInfo(name.rstrip("/") + "/", (1980, 1, 1, 0, 0, 0))
            item.create_system = 3  # the modes below are Unix ones, whichever system writes the ZIP
            item.external_attr = (stat.S_IFDIR | 0o755) << 16
            archive.writestr(item, b"")
        for name, raw in sorted(files.items()):
            item = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            item.create_system = 3
            item.external_attr = (stat.S_IFREG | 0o644) << 16
            item.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(item, raw)
    return output.getvalue()

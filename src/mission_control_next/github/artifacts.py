"""Read authenticated CI artifacts as bounded data before writing any member."""

from typing import Any
import io
from pathlib import PurePosixPath
import stat
import zipfile

Refused = ValueError


class EmptyArchive(ValueError):
    """A ZIP with nothing in it. GitHub sends one as the log of a run that never started."""


# At least what the build helper may keep (wire.LIMITS: artifact_bytes and artifact_files).
ZIP_BYTES = 64 * 1048576
EXPANDED_BYTES = 128 * 1048576
MEMBER_BYTES = 64 * 1048576
ENTRIES = 8192


def read_archive(raw: bytes) -> Any:
    if len(raw) > ZIP_BYTES:
        raise Refused("GitHub artifact ZIP exceeds its download bound.")
    files, names, expanded = {}, set(), 0
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            entries = archive.infolist()
            if not entries:
                raise EmptyArchive("GitHub sent an empty ZIP.")
            if len(entries) > ENTRIES:
                raise Refused("GitHub artifact entry count exceeds its bound.")
            for entry in entries:
                name = entry.filename.rstrip("/") if entry.is_dir() else entry.filename
                path = PurePosixPath(name)
                mode = stat.S_IFMT(entry.external_attr >> 16)
                if (
                    not name
                    or len(name) > 512
                    or len(path.parts) > 16
                    or name != "/".join(path.parts)
                    or path.is_absolute()
                    or any(part in (".", "..") for part in path.parts)
                    or any(ord(c) < 32 or c in "\\:" for c in name)
                    or name.casefold() in names
                    or mode not in (0, stat.S_IFREG, stat.S_IFDIR)
                    or mode == stat.S_IFDIR
                    and not entry.is_dir()
                    or entry.flag_bits & 1
                    or entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                ):
                    raise Refused("Unsafe or conflicting GitHub artifact member.")
                names.add(name.casefold())
                if entry.is_dir():
                    continue
                expanded += entry.file_size
                if entry.file_size > MEMBER_BYTES or expanded > EXPANDED_BYTES:
                    raise Refused("GitHub artifact expanded data exceeds its bound.")
                with archive.open(entry) as stream:
                    data = stream.read(MEMBER_BYTES + 1)
                if len(data) != entry.file_size:
                    raise Refused("GitHub artifact member size changed.")
                files[name] = data
    except Refused:
        raise
    except (
        zipfile.BadZipFile,
        RuntimeError,
        NotImplementedError,
        EOFError,
        OSError,
        ValueError,
    ):
        # Do not include a remote filename or archive content in a public error.
        raise Refused("Invalid or unsafe GitHub artifact archive.") from None
    folded = {name.casefold() for name in files}
    if not files:
        raise Refused("GitHub artifact contains no files.")
    if any(
        str(parent).casefold() in folded
        for name in files
        for parent in PurePosixPath(name).parents
        if str(parent) != "."
    ):
        raise Refused("Conflicting GitHub artifact file and directory.")
    return files

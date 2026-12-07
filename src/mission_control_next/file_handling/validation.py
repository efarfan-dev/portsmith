"""upload checks only: nothing unpacked, inspected or stored here."""

from typing import Any
from dataclasses import dataclass
import re
import io
import os
from pathlib import Path, PurePosixPath
import posixpath
import stat
from types import MappingProxyType
from typing import Mapping, Tuple
import unicodedata
import zipfile
import zlib

import mission_control_next.file_handling.policy as policy
from mission_control_next.file_handling import encodings
from mission_control_next.storage.identities import identity
from mission_control_next.storage.identities import source_tree


class UploadError(ValueError):
    """this upload can't be taken as project material."""

    pass


@dataclass(frozen=True)
class ValidatedUpload:
    """what we accepted from an upload, and where it came from."""

    filename: str
    kind: str
    original: bytes
    files: Mapping[str, bytes]
    directories: Tuple[str, ...]
    # {path: {"from": encoding, "prints": bool}} for files kept as UTF-8 copies.
    # `original` is the upload as it arrived.
    converted: Mapping[str, Any] = MappingProxyType({})
    # {link: file it points at} for links to files inside the project. each kept as a copy of that file.
    # `original` still has the links as they arrived.
    links: Mapping[str, str] = MappingProxyType({})
    # {link: what it points at, in words} for links to a folder or to nothing. not in `files`.
    links_left_out: Mapping[str, str] = MappingProxyType({})

    @property
    def tree(self) -> dict:
        """the accepted file tree."""
        return source_tree(self.files, self.directories)

    @property
    def tree_sha256(self) -> str:
        """fingerprint of the accepted tree, so later records can check their source."""
        return identity(self.tree)


SECRET_FOLDERS = (".git", ".ssh", ".aws", ".codex", ".claude", ".gnupg", ".kube", ".docker", ".azure")
SECRET_FILES = (
    ".env",
    "auth.json",
    "credentials.json",
    "credentials",
    "id_rsa",
    "id_dsa",
    "id_ecdsa",
    "id_ed25519",
    ".netrc",
    "_netrc",
    ".npmrc",
    ".pypirc",
    ".git-credentials",
    ".htpasswd",
    ".dockercfg",
)
SECRET_SUFFIXES = (".p12", ".pfx", ".jks", ".keystore", ".ppk", ".kdbx")
# a private key saved as a file: its first line, then the key. the same words inside C source don't match.
PRIVATE_KEY = re.compile(rb"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----[ \t]*\r?\n(?:[A-Za-z0-9+/=]{32,}[ \t]*\r?\n)")


def member_path(name: str) -> Any:
    """a zip member path that's safe to use inside a project."""
    if not isinstance(name, str) or not name or len(name.encode("utf-8")) > policy.LIMITS["path_bytes"]:
        raise UploadError("A file in that upload has no name or a name that is too long. Rename it and upload again.")
    parts = name.split("/")
    if (
        name.startswith("/")
        or "\\" in name
        or ":" in name
        or any(ord(c) < 32 or ord(c) == 127 for c in name)
        or len(parts) > policy.LIMITS["path_depth"]
        or any(part in ("", ".", "..") or len(part.encode("utf-8")) > 255 for part in parts)
    ):
        raise UploadError(
            "A file name in that upload points outside the project folder or holds characters that cannot be used. Rename it, or make the ZIP again from inside the project folder, and upload again."
        )
    # anything here can later go to the model and to the GitHub repo, so files that usually hold
    # sign-ins or private keys are refused at the door. certificates and public stuff are fine.
    if (
        any(part.casefold() in SECRET_FOLDERS for part in parts)
        or parts[-1].casefold() in SECRET_FILES
        or parts[-1].casefold().startswith(".env.")
        or parts[-1].casefold().endswith(SECRET_SUFFIXES)
    ):
        raise UploadError(
            "That upload holds saved passwords, keys or version-control folders ("
            + parts[-1]
            + "). Nothing was added. Remove them and upload again."
        )
    return name


def collision_key(name: str) -> Any:
    """paths that would clash on a disk that ignores case or normalizes names."""
    return unicodedata.normalize("NFC", name).casefold()


SOURCE_KINDS = ("source", "header", "module", "included_implementation")


def _validate_contents(files: dict) -> Any:
    if not files or not any(policy.project_material(name) for name in files):
        raise UploadError(
            "Portsmith found no C or C++ code in that upload. Choose a C or C++ file, or a ZIP of the project."
        )
    for name, raw in files.items():
        if PRIVATE_KEY.search(raw):
            raise UploadError(
                "That upload holds a private key ("
                + name.rsplit("/", 1)[-1]
                + "). Nothing was added. Remove it and upload again."
            )
        if policy.classify(name)["kind"] in SOURCE_KINDS:
            try:
                raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                raise UploadError(
                    "Portsmith cannot read the text in "
                    + name
                    + ". Save a copy as plain text (UTF-8) and upload that. Your file was not changed."
                ) from None
            if b"\0" in raw:
                raise UploadError(
                    "Portsmith cannot read "
                    + name
                    + ": it does not look like plain text. Save a copy as plain text (UTF-8) and upload that. Your file was not changed."
                )


# a link in a zip holds the path it points at. json-c has 24 of them, all to one test script.
LINK_BYTES = 1024  # longest path a link may hold
LINK_HOPS = 8  # a link may point at a link; follow this many


def _points_at(link: str, held: bytes) -> Any:
    """the path inside the project a link points at. None if we can't read it.

    points outside (absolute path, another drive, up past the top) -> raise. same as a file named that way.
    """
    try:
        text = held.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if not text.strip() or len(held) > LINK_BYTES or any(ord(c) < 32 or ord(c) == 127 for c in text):
        return None
    outside = UploadError(
        "That ZIP holds links that point outside the project folder: "
        + link
        + ". Remove them, or put real files in their place, then make the ZIP again and upload it."
    )
    if text.startswith("/") or "\\" in text or ":" in text:
        raise outside
    target = posixpath.normpath(posixpath.join(posixpath.dirname(link), text))
    if target == ".." or target.startswith("../"):
        raise outside
    return None if target == "." else target


def _follow_links(held: dict, files: dict, directories: list) -> tuple:
    """({link: file it stands for}, {link: what else it points at}) for one zip's links.

    only followed inside the zip's own file list. nothing on this computer is looked at.
    """
    followed, left_out = {}, {}
    # a zip may skip its folders, so every file's parent counts as one.
    folders = set(directories) | {str(parent) for name in files for parent in PurePosixPath(name).parents}
    for link in held:
        target, seen = _points_at(link, held[link]), {link}
        while target in held and target not in seen and len(seen) < LINK_HOPS:
            seen.add(target)
            target = _points_at(target, held[target])
        if target in files:
            followed[link] = target
        elif target in folders:
            left_out[link] = "a folder"
        elif target in held:
            left_out[link] = "a link that leads back to itself, or through too many links"
        else:
            left_out[link] = "nothing in the project"
    return followed, left_out


def validate_upload(filename: Any, raw: Any) -> Any:
    """check the upload, return only the accepted source, folders and where they came from."""
    if not isinstance(filename, str) or PurePosixPath(filename).name != filename:
        raise UploadError("That file name could not be used. Rename the file with a simple name and upload it again.")
    member_path(filename)
    if not isinstance(raw, bytes) or len(raw) > policy.LIMITS["upload_bytes"]:
        raise UploadError("That upload is larger than 16 MB. Choose a smaller part of the project.")
    directories = []
    followed: dict[str, str] = {}
    left_out: dict[str, str] = {}
    if Path(filename).suffix.lower() != ".zip":
        kind = policy.classify(filename)["kind"]
        if kind not in ("source", "header", "module", "included_implementation", "unsupported_source"):
            raise UploadError("That is not a C or C++ file. Choose a C or C++ file, or put the whole project in a ZIP.")
        if len(raw) > policy.LIMITS["file_bytes"]:
            raise UploadError("That file is larger than 8 MB. Choose a smaller file, or put the project in a ZIP.")
        if not raw.strip():
            # an empty file used to become an empty project.
            raise UploadError("That file is empty: " + filename + ". Choose a C or C++ file that has code in it.")
        files = {filename: raw}
        upload_kind = "file"
    else:
        path_spellings: dict[Any, Any]
        files, names, path_spellings, expanded = {}, {}, {}, 0
        held: dict[str, bytes] = {}  # what each link holds: the path it points at
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                entries = archive.infolist()
                if not entries or len(entries) > policy.LIMITS["archive_entries"]:
                    raise UploadError(
                        "That ZIP is empty or holds more than 8192 items. Choose a smaller part of the project."
                    )
                for entry in entries:
                    if entry.orig_filename != entry.filename:
                        raise UploadError("A file name inside that ZIP is damaged. Make the ZIP again and upload it.")
                    name = member_path(entry.filename[:-1] if entry.is_dir() else entry.filename)
                    key = collision_key(name)
                    if key in names:
                        raise UploadError(
                            "Two files inside that ZIP have the same name, or names that differ only by capital letters. Rename one, make the ZIP again and upload it."
                        )
                    mode = stat.S_IFMT(entry.external_attr >> 16)
                    is_link = mode == stat.S_IFLNK and not entry.is_dir()
                    if not is_link and (
                        mode not in (0, stat.S_IFREG, stat.S_IFDIR)
                        or mode == stat.S_IFDIR
                        and not entry.is_dir()
                        or mode == stat.S_IFREG
                        and entry.is_dir()
                    ):
                        raise UploadError(
                            "That ZIP holds shortcuts or links instead of real files. Make the ZIP again with the real files and upload it."
                        )
                    if entry.flag_bits & 1 or entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                        raise UploadError(
                            "That ZIP is password-protected or packed in a way Portsmith cannot open. Save it again as a normal ZIP with no password."
                        )
                    names[key] = "directory" if entry.is_dir() else "file"
                    # refuse case-clashing parents, like A/x.c and a/y.h.
                    for path in (PurePosixPath(name), *PurePosixPath(name).parents):
                        spelling = str(path)
                        if spelling == ".":
                            continue
                        normalized = collision_key(spelling)
                        if normalized in path_spellings and path_spellings[normalized] != spelling:
                            raise UploadError(
                                "Two folders inside that ZIP have names that differ only by capital letters. Rename one, make the ZIP again and upload it."
                            )
                        path_spellings[normalized] = spelling
                    if entry.is_dir():
                        if entry.file_size:
                            raise UploadError("A folder inside that ZIP is damaged. Make the ZIP again and upload it.")
                        directories.append(name)
                        continue
                    if is_link:
                        # held back until we know every real file: a link can come before its target.
                        with archive.open(entry) as stream:
                            held[name] = stream.read(LINK_BYTES + 1)
                        continue
                    expanded += entry.file_size
                    if entry.file_size > policy.LIMITS["file_bytes"] or expanded > policy.LIMITS["expanded_bytes"]:
                        raise UploadError(
                            "That ZIP unpacks to more than 64 MB, or holds a file larger than 8 MB. Nothing was added. Choose a smaller part of the project."
                        )
                    if len(files) >= policy.LIMITS["files"]:
                        raise UploadError("That ZIP holds more than 4096 files. Choose a smaller part of the project.")
                    with archive.open(entry) as stream:
                        data = stream.read(policy.LIMITS["file_bytes"] + 1)
                    if len(data) != entry.file_size or len(data) > policy.LIMITS["file_bytes"]:
                        raise UploadError(
                            "That ZIP is damaged: a file inside is not the size it claims. Make the ZIP again and upload it."
                        )
                    files[name] = data
                followed, left_out = _follow_links(held, files, directories)
                for link, target in followed.items():
                    # a link counts as the file it stands for: its bytes are in the project twice.
                    expanded += len(files[target])
                    if expanded > policy.LIMITS["expanded_bytes"]:
                        raise UploadError(
                            "That ZIP unpacks to more than 64 MB, or holds a file larger than 8 MB. Nothing was added. Choose a smaller part of the project."
                        )
                    if len(files) >= policy.LIMITS["files"]:
                        raise UploadError("That ZIP holds more than 4096 files. Choose a smaller part of the project.")
                    files[link] = files[target]
                for name in [*files, *directories]:
                    for parent in PurePosixPath(name).parents:
                        if str(parent) != "." and names.get(collision_key(str(parent))) == "file":
                            raise UploadError(
                                "Inside that ZIP a file and a folder share the same name. Rename one, make the ZIP again and upload it."
                            )
        except UploadError:
            raise
        except (
            zipfile.BadZipFile,
            zipfile.LargeZipFile,
            zlib.error,
            RuntimeError,
            NotImplementedError,
            OSError,
            EOFError,
            ValueError,
            UnicodeError,
        ):
            raise UploadError(
                "That ZIP is damaged or could not be read. Nothing was added. Make the ZIP again and try once more."
            ) from None
        upload_kind = "zip"
    files, converted = encodings.to_utf8(files, lambda name: policy.classify(name)["kind"] in SOURCE_KINDS)
    _validate_contents(files)
    return ValidatedUpload(
        filename,
        upload_kind,
        raw,
        MappingProxyType(dict(files)),
        tuple(sorted(directories)),
        MappingProxyType(dict(converted)),
        MappingProxyType(dict(sorted(followed.items()))),
        MappingProxyType(dict(sorted(left_out.items()))),
    )


def read_upload(path: Any) -> Any:
    """read a local upload through the same checks as the browser."""
    path = Path(path)
    if not stat.S_ISREG(path.lstat().st_mode):
        raise UploadError("Choose a real file, not a folder or a shortcut. To upload a folder, put it in a ZIP first.")
    descriptor = os.open(str(path), os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    with os.fdopen(descriptor, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise UploadError(
                "Choose a C or C++ file or a project ZIP, not a folder. To upload a folder, put it in a ZIP first."
            )
        if info.st_size > policy.LIMITS["upload_bytes"]:
            raise UploadError("That upload is larger than 16 MB. Choose a smaller part of the project.")
        raw = stream.read(policy.LIMITS["upload_bytes"] + 1)
    return validate_upload(path.name, raw)

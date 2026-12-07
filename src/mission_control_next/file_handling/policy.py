"""the one C/C++ file-name policy everything uses.

a name is a hint, never proof. inspection can add roles from what it sees (a .c included by another file).
"""

from typing import Any
from pathlib import PurePosixPath
import re

VERSION = "cpp-intake-v1"
SOURCE_SUFFIXES = {".c": "C", ".cc": "C++", ".cpp": "C++", ".cxx": "C++", ".c++": "C++"}
HEADER_SUFFIXES = {".h": "C/C++", ".hh": "C++", ".hpp": "C++", ".hxx": "C++", ".h++": "C++"}
MODULE_SUFFIXES = {".ixx", ".cppm", ".ccm", ".cxxm", ".c++m", ".mpp"}
INCLUDED_SUFFIXES = {".inc", ".inl", ".ipp", ".tpp", ".tcc"}
ADJACENT_SUFFIXES = {".cu": "CUDA", ".cuh": "CUDA", ".m": "Objective-C", ".mm": "Objective-C++", ".s": "assembly"}
BUILD_NAMES = {
    "CMakeLists.txt": "cmake",
    "CMakePresets.json": "cmake-preset",
    "CMakeUserPresets.json": "cmake-preset",
    "Makefile": "make",
    "makefile": "make",
    "GNUmakefile": "make",
    "meson.build": "meson",
    "meson_options.txt": "meson",
    "build.ninja": "ninja",
    "configure.ac": "autotools",
    "configure.in": "autotools",
    "Dockerfile": "container",
    "BUILD.bazel": "bazel",
    "WORKSPACE": "bazel",
}
MANIFEST_NAMES = {
    "conanfile.txt": "conan",
    "conanfile.py": "conan",
    "conan.lock": "conan",
    "vcpkg.json": "vcpkg",
    "vcpkg-configuration.json": "vcpkg",
}
LIMITS = {
    "upload_bytes": 16 * 1024 * 1024,
    "expanded_bytes": 64 * 1024 * 1024,
    "file_bytes": 8 * 1024 * 1024,
    "files": 4096,
    "archive_entries": 8192,
    "path_bytes": 1024,
    "path_depth": 32,
}


def classify(path: str) -> Any:
    """file roles: how inspection and planning treat a path."""
    p = PurePosixPath(path)
    suffix = p.suffix.lower()
    language = None
    system = None
    if p.name in MANIFEST_NAMES:
        kind, system = "dependency_manifest", MANIFEST_NAMES[p.name]
    elif p.name in BUILD_NAMES or suffix in (".cmake", ".mk"):
        kind = "build_file"
        system = BUILD_NAMES.get(p.name, "cmake" if suffix == ".cmake" else "make")
    elif suffix in MODULE_SUFFIXES:
        kind, language = "module", "C++"
    elif suffix in INCLUDED_SUFFIXES:
        kind, language = "included_implementation", "C/C++"
    elif p.suffix == ".C":
        kind, language = "source", "C++"
    elif suffix in SOURCE_SUFFIXES:
        kind, language = "source", SOURCE_SUFFIXES[suffix]
    elif suffix in HEADER_SUFFIXES:
        kind, language = "header", HEADER_SUFFIXES[suffix]
    elif suffix in ADJACENT_SUFFIXES:
        kind, language = "unsupported_source", ADJACENT_SUFFIXES[suffix]
    else:
        kind = "supporting_asset"
    roles = [kind]
    if kind == "module":
        roles.append("source")
    if any(part.casefold() in ("test", "tests", "testing") for part in p.parts[:-1]) or re.match(
        r"^(?:test_|tests_)|_(?:test|tests)$", p.stem, re.I
    ):
        roles.append("test")
    if suffix in (".md", ".rst", ".txt") and kind == "supporting_asset":
        roles.append("documentation")
    if suffix in (".o", ".obj", ".a", ".so", ".dll", ".dylib", ".exe", ".bc"):
        roles.append("prebuilt_artifact")
    return {"kind": kind, "roles": roles, "language": language, "system": system}


def project_material(path: str) -> bool:
    """which paths count as source or build material."""
    return classify(path)["kind"] in {
        "source",
        "header",
        "module",
        "included_implementation",
        "build_file",
        "unsupported_source",
    }


def describe() -> dict:
    """the file roles and extensions we accept."""
    return {
        "version": VERSION,
        "source_suffixes": SOURCE_SUFFIXES,
        "header_suffixes": HEADER_SUFFIXES,
        "module_suffixes": sorted(MODULE_SUFFIXES),
        "included_implementation_suffixes": sorted(INCLUDED_SUFFIXES),
        "case_sensitive_exceptions": {".C": "C++ source"},
        "adjacent_unsupported_languages": ADJACENT_SUFFIXES,
        "build_filenames": BUILD_NAMES,
        "dependency_manifests": MANIFEST_NAMES,
        "supporting_files": "All accepted regular files are preserved, including binary assets.",
        "limits": dict(LIMITS),
        "inspection_executes_code": False,
    }


def tests_by_name(rows: Any) -> set[str]:
    """code files ending in `_test` or `_tests`, which the saved inspection doesn't call tests.

    `classify` only sees `test_` at the start, and that's saved with every project, so it stays.
    this is asked when deciding something new. nothing else left to repair (one program called
    `char_test.c`) -> no file is a test by name.
    """
    code = {
        row["path"]
        for row in rows
        if "test" not in row["roles"] and set(row["roles"]) & {"source", "header", "included_implementation"}
    }
    named = {path for path in code if re.search(r"_tests?$", PurePosixPath(path).stem, re.I)}
    return named if code - named else set()

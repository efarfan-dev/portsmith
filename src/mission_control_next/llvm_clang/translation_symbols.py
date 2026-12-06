"""Bounded native syntax/binding checks for translation, never a build or run."""

from typing import Any, Optional

from functools import lru_cache
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import sys
import tempfile

from mission_control_next.llvm_clang import only_these_folders
from mission_control_next.llvm_clang.translation_tokens import tokens, includes_safe
from mission_control_next.storage.identities import identity, sha256
from mission_control_next.ai.shared.process_io import capture, compiler_environment, compiler_switches

VERSION = "translation-symbol-bindings-v1"
SOURCE_SUFFIXES = {
    ".c",
    ".cc",
    ".cpp",
    ".cxx",
    ".c++",
    ".h",
    ".hh",
    ".hpp",
    ".hxx",
    ".h++",
    ".inc",
    ".inl",
    ".ipp",
    ".tpp",
    ".tcc",
    ".ixx",
    ".cppm",
    ".ccm",
    ".cxxm",
    ".c++m",
    ".mpp",
}
OBSERVERS = {
    "__func__",
    "__FUNCTION__",
    "__PRETTY_FUNCTION__",
    "__builtin_FUNCTION",
    "__builtin_COLUMN",
    "source_location",
}


@lru_cache(maxsize=4)
def _library_hash(name: str, size: int, modified: int) -> str:
    digest = hashlib.sha256()
    with open(name, "rb") as stream:
        for block in iter(lambda: stream.read(1048576), b""):
            digest.update(block)
    return digest.hexdigest()


def _linux_libclang(resource: Path) -> Optional[Path]:
    """The libclang library that belongs to the compiler whose resource folder is given, or None.

    Only the compiler's own folder and the system library folders are searched, and only for the
    compiler's own major version, so a mismatched or user-supplied library is never loaded.
    """
    major = resource.name.split(".")[0]
    home = resource.parents[2]  # for example /usr/lib/llvm-21
    candidates = [home / "lib/libclang.so.1", home / ("lib/libclang-" + major + ".so.1")]
    candidates += sorted(Path("/usr/lib").glob("*/libclang-" + major + ".so*"))
    return next((found for found in candidates if found.is_file()), None)


def _windows_toolchain() -> tuple[Path, list[str]]:
    """The libclang.dll that came with the installed Clang, and the headers that Clang itself uses.

    Only the library beside the compiler is loaded, so it is the same version. A header folder is
    used only when it is inside Clang's own folder or one of the Program Files folders.
    """
    compiler = shutil.which("clang")
    if not compiler:
        raise ValueError("Install Clang to check identifier scope.")
    home = Path(compiler).resolve().parent
    library = home / "libclang.dll"
    if not library.is_file():
        raise ValueError(
            "The libclang.dll that comes with Clang is required for identifier checks. Install LLVM from llvm.org."
        )
    environment = compiler_environment()
    trusted = [home.parent] + [
        Path(environment[name]).resolve()
        for name in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432")
        if environment.get(name)
    ]
    code, _, diagnostic = capture(
        [compiler, "-E", "-x", "c++", "-", "-v"], stdin=b"", seconds=15, limit=65536, env=environment
    )
    listing = diagnostic.decode("utf-8", "replace").partition("#include <...> search starts here:")[2]
    flags = [
        "-nostdinc",
        "-nostdinc++",
        "-fsyntax-only",
        "-fno-modules",
        "-fno-implicit-modules",
        "-ferror-limit=5",
        "-Wno-everything",
        *compiler_switches(),
    ]
    bare = len(flags)
    for name in listing.partition("End of search list.")[0].splitlines():
        folder = Path(name.strip()).resolve() if name.strip() else None
        if folder and folder.is_dir() and any(base in folder.parents for base in trusted):
            flags += ["-isystem", str(folder)]
    if code or len(flags) == bare:
        raise ValueError("The native system include paths are unavailable.")
    return library, flags


def _toolchain() -> tuple[Path, list[str]]:
    if sys.platform == "win32":
        return _windows_toolchain()
    library = Path("/Library/Developer/CommandLineTools/usr/lib/libclang.dylib")
    if sys.platform.startswith("linux"):
        compiler = shutil.which("clang++")
        if not compiler:
            raise ValueError("Install Clang to check identifier scope.")
        code, raw, _ = capture([compiler, "-print-resource-dir"], seconds=5, limit=16384)
        if code:
            raise ValueError("Clang resource discovery failed.")
        resource = Path(raw.decode().strip()).resolve()
        matching = _linux_libclang(resource)
        if matching is None:
            raise ValueError(
                "A matching system libclang is required for identifier checks. On Debian or Ubuntu: "
                "apt install libclang1-" + resource.name.split(".")[0]
            )
        library = matching
        # Query only the trusted compiler's system paths. Never ingest project build flags.
        code, _, diagnostic = capture(
            [compiler, "-E", "-x", "c++", "-", "-v"],
            stdin=b"",
            seconds=5,
            limit=32768,
            env={"PATH": "/usr/bin:/bin", "LANG": "C"},
        )
        listing = (
            diagnostic.decode().partition("#include <...> search starts here:")[2].partition("End of search list.")[0]
        )
        flags = [
            "-nostdinc",
            "-nostdinc++",
            "-fsyntax-only",
            "-fno-modules",
            "-fno-implicit-modules",
            "-ferror-limit=5",
            "-Wno-everything",
        ]
        for name in listing.splitlines():
            folder = Path(name.strip()).resolve()
            if (
                folder.is_dir()
                and str(folder).startswith(("/usr/include/", "/usr/lib/", "/usr/local/include/"))
                or folder in (Path("/usr/include"), Path("/usr/local/include"))
            ):
                flags += ["-isystem", str(folder)]
        if code or len(flags) == 7:
            raise ValueError("The native system include paths are unavailable.")
        return library, flags
    if not library.is_file():
        raise ValueError(
            "A supported local libclang installation is unavailable. Identifier changes require its scope/binding check; comments can still be proposed."
        )
    compiler = shutil.which("clang")
    if not compiler:
        raise ValueError("Local Clang resource discovery is unavailable.")
    code, raw, _ = capture([compiler, "-print-resource-dir"], seconds=5, limit=16384)
    if code:
        raise ValueError("Clang resource discovery failed.")
    resource = Path(raw.decode().strip())
    code, raw, _ = capture(["/usr/bin/xcrun", "--show-sdk-path"], seconds=5, limit=16384)
    if code:
        raise ValueError("The native SDK could not be located.")
    sdk = Path(raw.decode().strip())
    # Submitted flags, build scripts, plugins, PCH/modules and response files
    # never enter this parser command. Only project files and trusted SDK roots.
    flags = [
        "-nostdinc",
        "-nostdinc++",
        "-fsyntax-only",
        "-fno-modules",
        "-fno-implicit-modules",
        "-ferror-limit=5",
        "-Wno-everything",
        "-isysroot",
        str(sdk),
    ]
    for folder in (sdk / "usr/include/c++/v1", resource / "include", sdk / "usr/include"):
        if folder.is_dir():
            flags += ["-isystem", str(folder)]
    return library, flags


def analyze(files: dict[str, bytes]) -> dict[str, Any]:
    """Return a source-linked symbol catalogue or an explicit unavailable reason."""
    try:
        if len(files) > 512 or sum(len(raw) for raw in files.values()) > 2 * 1048576:
            raise ValueError("Local parser scope exceeds 512 files / 2 MiB.")
        for name in files:
            path = PurePosixPath(name)
            if (
                path.is_absolute()
                or str(path) != name
                or any(p in (".", "..") for p in path.parts)
                or any(c in name for c in ("\\", ":", "\0"))
            ):
                raise ValueError("Unsafe parser source path.")
        includes_safe(files)
        units = sorted(n for n in files if Path(n).suffix.lower() in {".c", ".cc", ".cpp", ".cxx", ".c++"})
        if not units:
            raise ValueError(
                "No complete C/C++ translation unit is supplied; header-only names require a reviewed consumer."
            )
        if len(units) > 8:
            raise ValueError("Native translation checks support at most eight translation units.")
        library, flags = _toolchain()
        with (
            tempfile.TemporaryDirectory(prefix="mc-translation-syntax-") as temporary,
            tempfile.TemporaryDirectory(prefix="mc-only-") as beside,
        ):
            root = Path(temporary)
            for name, raw in files.items():
                local_path = root / name
                local_path.parent.mkdir(parents=True, exist_ok=True)
                local_path.write_bytes(raw)
            for folder in sorted({str((root / n).parent) for n in files}):
                flags += ["-I", folder]
            # The parser is told that nothing exists but the project and the folders named so far. The include
            # check above reads the text, and where it and the parser read a line differently a file outside
            # the project could be opened; nothing here looks at which files were opened.
            named = [value for flag, value in zip(flags, flags[1:]) if flag in ("-I", "-isystem", "-isysroot")]
            compiler = shutil.which("clang") or shutil.which("clang++")
            if compiler:
                flags += only_these_folders.switches(compiler, beside, root, *named)
            data = dict(library=str(library), root=str(root), units=units, flags=flags)
            from mission_control_next.startup.processes import probe_command

            code, raw, errors = capture(
                probe_command(
                    "mission_control_next.llvm_clang.symbol_probe", Path(__file__).with_name("symbol_probe.py"), "-B"
                ),
                stdin=json.dumps(data).encode(),
                seconds=30,
                limit=2 * 1048576,
                env=compiler_environment(),
                cwd=root,
            )
            if code or not raw:
                try:
                    reason = json.loads(raw)["error"]
                except (ValueError, KeyError):
                    reason = "Local parser failed or exceeded its bounds; diagnostic SHA256 " + sha256(errors)
                raise ValueError(reason)
            value = json.loads(raw)
        value.update(
            available=True,
            profile=VERSION,
            library_sha256=_library_hash(str(library), library.stat().st_size, library.stat().st_mtime_ns),
        )
        return value
    except (ValueError, OSError, UnicodeError) as error:
        return dict(
            available=False,
            profile=VERSION,
            reason=str(error),
            declarations=[],
            references=[],
            syntax_only=True,
            code_executed=False,
        )


def _macro_arguments(files: dict[str, bytes], expansions: list[dict[str, Any]]) -> set[tuple[str, int]]:
    # Protect the invocation and all arguments. Stringification and token-pasting
    # can observe a spelling even when the ordinary C++ bindings look identical.
    offsets: dict[str, set[int]] = {}
    for macro in expansions:
        offsets.setdefault(macro["path"], set()).add(macro["offset"])
    spans = set()
    for name, starts in offsets.items():
        row = [t for t in tokens(files[name]) if t["kind"] != "comment"]
        for i, token in enumerate(row):
            if token["start"] not in starts:
                continue
            spans.add((name, token["start"]))
            if i + 1 >= len(row) or row[i + 1]["text"] != "(":
                continue
            depth = 0
            for arg in row[i + 1 :]:
                depth += (arg["text"] == "(") - (arg["text"] == ")")
                spans.add((name, arg["start"]))
                if not depth:
                    break
    return spans


def catalogue(files: dict[str, bytes], eligible: Any, *, reading_copy: bool = False) -> dict[str, Any]:
    """Identify symbols and protected names for the source translation review."""
    index = analyze(files)
    if not index["available"]:
        return dict(index, symbols=[], protected=[])
    if not reading_copy and any(m["path"] in eligible for m in index.get("macro_expansions", [])):
        blocker = "Project macro expansions may expose names or source positions (including dependency macros); translation requires explicit clarification of that scope."
        return dict(
            index,
            symbols=[],
            protected=[dict(name=d["name"], target=d["target"], reason=blocker) for d in index["declarations"]],
            translation_blockers=[blocker],
        )
    macro_tokens = _macro_arguments(files, index.get("macro_expansions", [])) if reading_copy else set()
    by_token = {(name, t["start"]): t for name, raw in files.items() for t in tokens(raw) if t["kind"] == "identifier"}
    groups: dict[str, list[dict[str, Any]]] = {}
    known: dict[tuple[str, int], set[str]] = {}
    for d in index["declarations"]:
        groups.setdefault(d["target"], []).append(d)
        known.setdefault((d["path"], d["offset"]), set()).add(d["target"])
    for ref in index["references"]:
        known.setdefault((ref["path"], ref["offset"]), set()).add(ref["target"])
    all_names = {name: [t for t in tokens(raw) if t["kind"] == "identifier"] for name, raw in files.items()}
    observers = any(t["text"] in OBSERVERS for row in all_names.values() for t in row)
    symbols = []
    protected = []
    for target, decls in sorted(groups.items()):
        first = decls[0]
        name = first["name"]
        reason: Optional[str] = None
        occurrences = [*decls, *[r for r in index["references"] if r["target"] == target]]
        if not name or not target.startswith("project:"):
            continue
        if first["kind"] == 8:
            if any(d["linkage"] != 2 for d in decls):
                reason = "Externally linked/public function name is protected."
            elif observers:
                reason = "Function/source-name observability requires clarification; output may depend on the name."
        elif first["kind"] in (9, 10):
            if first["parent_kind"] not in (8, 21, 24) and any(d["linkage"] != 2 for d in decls):
                reason = "Public/global/member or dependency name is protected."
        else:
            reason = "Unsupported declaration kind."
        if any(d["path"] not in eligible for d in decls):
            reason = "Declaration occurs in a frozen/read-only file."
        if any(Path(d["path"]).suffix.lower() in {".h", ".hh", ".hpp", ".hxx", ".h++"} for d in decls):
            reason = (
                "Header interface names are protected; translate comments or clarify a private implementation scope."
            )
        if any(r["macro"] or (r["path"], r["offset"]) in macro_tokens for r in occurrences):
            reason = "Macro-expanded identifiers require clarification."
        if any(r["path"] not in eligible for r in occurrences):
            reason = "A reference occurs in a frozen/read-only file."
        if any(len(known.get((r["path"], r["offset"]), set())) > 1 for r in occurrences):
            reason = "A source token has different bindings across translation units."
        spans = []
        for item in occurrences:
            token = by_token.get((item["path"], item["offset"]))
            if not token:
                reason = "A declaration/reference has no exact source-token span."
                continue
            spelling = re.sub(
                r"\\u([0-9a-fA-F]{4})|\\U([0-9a-fA-F]{8})", lambda m: chr(int(m[1] or m[2], 16)), token["text"]
            )
            if spelling != name:
                reason = "An ambiguous token spelling requires clarification."
            spans.append(
                dict(
                    path=item["path"],
                    start=token["start"],
                    end=token["end"],
                    line=token["line"],
                    original=token["text"],
                )
            )
        # A same-spelled but unbound token can be a macro, label, dependent
        # reference, reflection/stringification or unsupported construct.
        for path, row in all_names.items():
            if (
                reading_copy
                and first["kind"] in (9, 10)
                and first["parent_kind"] in (8, 21, 24)
                and path != first["path"]
                and Path(path).suffix.lower() in {".c", ".cpp", ".cc", ".cxx"}
            ):
                continue
            for token in row:
                if token["text"] == name and (
                    (path, token["start"]) not in known or "external:" in known.get((path, token["start"]), set())
                ):
                    reason = "Some same-spelled identifiers lack semantic bindings; clarification is required."
        if any(
            d["kind"] == 8 and d["target"] != target and d["parent"] == first["parent"] and d["name"] == name
            for d in index["declarations"]
        ):
            reason = "Overloaded function set requires explicit review; no partial overload rename."
        value = dict(
            id=identity(dict(target=target, spans=spans)),
            name=name,
            kind="function" if first["kind"] == 8 else "parameter" if first["kind"] == 10 else "variable",
            target=target,
            scope=first["parent"],
            occurrences=sorted(
                {(s["path"], s["start"]): s for s in spans}.values(), key=lambda x: (x["path"], x["start"])
            ),
        )
        if reason:
            protected.append(dict(name=name, target=target, reason=reason))
        else:
            symbols.append(value)
    return dict(index, symbols=symbols, protected=protected)


def validate_renames(
    files: dict[str, bytes],
    candidate: dict[str, bytes],
    index: dict[str, Any],
    renames: Any,
    edits: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    """Check that proposed renames preserve Clang's source bindings."""
    if not renames:
        return dict(
            syntax_only=True,
            identifier_changes=0,
            scope_bindings_checked=False,
            code_executed=False,
            note="Comments only; immutable non-comment token stream checked.",
        )
    if not index["available"]:
        raise ValueError("Identifier translation requires a complete local Clang index; request clarification instead.")
    # Reject collisions even in nested blocks sharing a function scope. Distinct
    # functions can use the same English local name; capture is checked below.
    selected = {r["symbol_id"]: r["english_name"] for r in renames}
    symbol_by_id = {s["id"]: s for s in index["symbols"]}
    targets = {symbol_by_id[k]["target"]: v for k, v in selected.items()}
    original: dict[tuple[str, str], set[str]] = {}
    occupied: dict[tuple[str, str], set[str]] = {}
    for d in index["declarations"]:
        original.setdefault((d["parent"], d["name"]), set()).add(d["target"])
        name = targets.get(d["target"], d["name"])
        slot = (d["parent"], name)
        occupied.setdefault(slot, set()).add(d["target"])
    for slot, values in occupied.items():
        if len(values) > 1 and not values <= original.get(slot, set()):
            raise ValueError("English identifier collision/shadowing in a shared scope: " + slot[1])
    after = analyze(candidate)
    if not after["available"]:
        raise ValueError("Candidate syntax/bindings refused: " + after["reason"])

    def original_offset(path: str, offset: int) -> int:
        delta = 0
        for edit in sorted(edits.get(path, []), key=lambda x: x["start"]):
            new_start = edit["start"] + delta
            new_end = new_start + len(edit["replacement"])
            if offset < new_start:
                break
            if offset < new_end:
                if offset == new_start:
                    return edit["start"]
                raise ValueError("Parser reference lies inside a replaced token.")
            delta += len(edit["replacement"]) - (edit["end"] - edit["start"])
        return offset - delta

    def key(value: str, remap: bool) -> str:
        if not value.startswith("project:"):
            return value
        path, offset, kind = value[len("project:") :].rsplit(":", 2)
        return "project:" + path + ":" + str(original_offset(path, int(offset)) if remap else int(offset)) + ":" + kind

    def bindings(value: dict[str, Any], remap: bool) -> dict[str, Any]:
        decls = sorted(
            (
                d["path"],
                original_offset(d["path"], d["offset"]) if remap else d["offset"],
                d["kind"],
                key(d["target"], remap),
                key(d["parent"], remap),
                d["linkage"],
            )
            for d in value["declarations"]
        )
        refs = sorted(
            (
                d["path"],
                original_offset(d["path"], d["offset"]) if remap else d["offset"],
                d["kind"],
                key(d["target"], remap),
            )
            for d in value["references"]
        )
        return dict(declarations=decls, references=refs)

    before = bindings(index, False)
    updated = bindings(after, True)
    if before != updated:
        raise ValueError(
            "Translation changed scope/reference bindings, overload selection or declarations; no proposal was accepted."
        )
    return dict(
        syntax_only=True,
        identifier_changes=len(renames),
        scope_bindings_checked=True,
        bindings_sha256=identity(before),
        parser_version=after["version"],
        parser_library_sha256=after["library_sha256"],
        code_executed=False,
        build_verified=False,
        behavior_verified=False,
    )

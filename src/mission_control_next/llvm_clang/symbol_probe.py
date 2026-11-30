"""Isolated trusted libclang reader. No linking, build scripts or code execution.

C ABI: clang.llvm.org/docs/LibClang.html and clang-c/Index.h. This module runs in
its own bounded process so a parser crash never terminates the application.
"""

from typing import Any, Optional

import ctypes as C
import json
from pathlib import Path
import sys


class Cursor(C.Structure):
    """Represent a libclang cursor for reading source declarations and references."""

    _fields_ = [("kind", C.c_uint), ("xdata", C.c_int), ("data", C.c_void_p * 3)]


class Location(C.Structure):
    """Represent a libclang source location so findings can be tied to files and offsets."""

    _fields_ = [("data", C.c_void_p * 2), ("integer", C.c_uint)]


class String(C.Structure):
    """Represent a libclang string returned by symbol and source queries."""

    _fields_ = [("data", C.c_void_p), ("flags", C.c_uint)]


def run(data: dict[str, Any]) -> dict[str, Any]:
    """Collect declarations, references, and macro uses from the supplied source with libclang."""
    lib = C.CDLL(data["library"])

    def fn(name: str, result: Any, args: list[Any]) -> Any:
        f = getattr(lib, name)
        f.restype = result
        f.argtypes = args
        return f

    string = fn("clang_getCString", C.c_char_p, [String])
    dispose = fn("clang_disposeString", None, [String])

    def text(value: String) -> str:
        try:
            return (string(value) or b"").decode("utf-8", "replace")
        finally:
            dispose(value)

    spelling = fn("clang_getCursorSpelling", String, [Cursor])
    usr = fn("clang_getCursorUSR", String, [Cursor])
    canonical = fn("clang_getCanonicalCursor", Cursor, [Cursor])
    parent = fn("clang_getCursorSemanticParent", Cursor, [Cursor])
    referenced = fn("clang_getCursorReferenced", Cursor, [Cursor])
    location = fn("clang_getCursorLocation", Location, [Cursor])
    getfile = fn("clang_getFileName", String, [C.c_void_p])
    getloc = fn(
        "clang_getSpellingLocation",
        None,
        [Location, C.POINTER(C.c_void_p), C.POINTER(C.c_uint), C.POINTER(C.c_uint), C.POINTER(C.c_uint)],
    )
    expansion = fn("clang_getExpansionLocation", None, getloc.argtypes)
    linkage = fn("clang_getCursorLinkage", C.c_uint, [Cursor])
    definition = fn("clang_isCursorDefinition", C.c_uint, [Cursor])
    create = fn("clang_createIndex", C.c_void_p, [C.c_int, C.c_int])
    destroy = fn("clang_disposeIndex", None, [C.c_void_p])
    parse = fn(
        "clang_parseTranslationUnit2",
        C.c_uint,
        [C.c_void_p, C.c_char_p, C.POINTER(C.c_char_p), C.c_int, C.c_void_p, C.c_uint, C.c_uint, C.POINTER(C.c_void_p)],
    )
    rootcursor = fn("clang_getTranslationUnitCursor", Cursor, [C.c_void_p])
    disposetu = fn("clang_disposeTranslationUnit", None, [C.c_void_p])
    ndiag = fn("clang_getNumDiagnostics", C.c_uint, [C.c_void_p])
    diag = fn("clang_getDiagnostic", C.c_void_p, [C.c_void_p, C.c_uint])
    severity = fn("clang_getDiagnosticSeverity", C.c_uint, [C.c_void_p])
    diagtext = fn("clang_getDiagnosticSpelling", String, [C.c_void_p])
    diagdispose = fn("clang_disposeDiagnostic", None, [C.c_void_p])
    visitor_type = C.CFUNCTYPE(C.c_uint, Cursor, Cursor, C.c_void_p)
    visit = fn("clang_visitChildren", C.c_uint, [Cursor, visitor_type, C.c_void_p])
    version = text(fn("clang_getClangVersion", String, [])())
    base = Path(data["root"]).resolve()
    decls = {}
    refs = {}
    macros = {}
    diagnostics = []
    nodes = 0
    overflow = False

    def loc(cursor: Cursor, expand: bool = False) -> Optional[dict[str, Any]]:
        f = C.c_void_p()
        ln = C.c_uint()
        col = C.c_uint()
        offset = C.c_uint()
        (expansion if expand else getloc)(location(cursor), C.byref(f), C.byref(ln), C.byref(col), C.byref(offset))
        if not f.value:
            return None
        path = Path(text(getfile(f))).resolve()
        try:
            name = path.relative_to(base).as_posix()  # as the project names it, on Windows too
        except ValueError:
            return None
        return dict(path=name, offset=offset.value, line=ln.value)

    def target(cursor: Cursor) -> str:
        c = canonical(cursor)
        p = loc(c)
        return (
            ("project:" + p["path"] + ":" + str(p["offset"]) + ":" + str(c.kind)) if p else "external:" + text(usr(c))
        )

    idx = create(1, 0)
    try:
        for unit in data["units"]:
            args = [
                *data["flags"],
                "-x",
                "c" if unit.endswith(".c") else "c++",
                "-std=c17" if unit.endswith(".c") else "-std=c++17",
            ]
            arr = (C.c_char_p * len(args))(*[a.encode() for a in args])
            tu = C.c_void_p()
            rc = parse(idx, str(base / unit).encode(), arr, len(args), None, 0, 1, C.byref(tu))
            if rc or not tu.value:
                raise ValueError("Clang could not parse this translation unit; code was not executed.")
            try:
                for i in range(ndiag(tu)):
                    d = diag(tu, i)
                    try:
                        if severity(d) >= 3:
                            diagnostics.append(text(diagtext(d))[:600])
                    finally:
                        diagdispose(d)
                if diagnostics:
                    continue

                @visitor_type
                def visitor(cur: Cursor, par: Cursor, _: Optional[int]) -> int:
                    nonlocal nodes, overflow
                    p = loc(cur)
                    if p is None:
                        return 1  # Do not walk dependency implementations.
                    nodes += 1
                    if nodes > 20000:
                        overflow = True
                        return 0
                    macro = loc(cur, True) != p
                    if cur.kind == 502:
                        macros[(p["path"], p["offset"])] = dict(**p, name=text(spelling(cur)))
                    if cur.kind in (8, 9, 10):
                        key = target(cur)
                        parentcur = parent(cur)
                        decls[(p["path"], p["offset"], cur.kind)] = dict(
                            **p,
                            kind=cur.kind,
                            name=text(spelling(cur)),
                            target=key,
                            parent_kind=parentcur.kind,
                            parent=target(parentcur),
                            linkage=linkage(cur),
                            definition=bool(definition(cur)),
                            macro=macro,
                        )
                    if cur.kind in (101, 102):
                        ref = referenced(cur)
                        refs[(p["path"], p["offset"], cur.kind, target(ref))] = dict(
                            **p, kind=cur.kind, name=text(spelling(cur)), target=target(ref), macro=macro
                        )
                    return 2

                visit(rootcursor(tu), visitor, None)
            finally:
                disposetu(tu)
    finally:
        destroy(idx)
    if diagnostics:
        raise ValueError("Local syntax/bindings unavailable: " + "; ".join(diagnostics[:4]))
    if overflow:
        raise ValueError("Local symbol index exceeds 20000 nodes.")
    return dict(
        version=version,
        macro_expansions=sorted(macros.values(), key=lambda x: (x["path"], x["offset"])),
        declarations=sorted(decls.values(), key=lambda x: (x["path"], x["offset"], x["kind"])),
        references=sorted(refs.values(), key=lambda x: (x["path"], x["offset"], x["kind"])),
        syntax_only=True,
        code_executed=False,
    )


if __name__ == "__main__":
    try:
        print(json.dumps(run(json.load(sys.stdin)), ensure_ascii=True))
    except Exception as error:
        print(json.dumps({"error": str(error)}))
        sys.exit(2)

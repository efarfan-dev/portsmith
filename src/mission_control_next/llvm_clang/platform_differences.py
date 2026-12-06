"""Read each file as two computers' compilers would, and report only what is new on the second.

A compiler looks at one computer at a time. On the original computer `long` holds 64 bits and the code
is fine, so it says nothing. On Windows `long` holds 32 bits, and the same line loses half of an
address. Nobody sees that until the code has been moved.

So Clang reads each file twice, once as the original computer and once as the target. A message that
appears only the second time is about the move. One that appears both times is left to the project.
The system headers of the other computer are not here, so stand_in_headers gives declarations for them.

Clang only reads. Nothing is built, linked or run.
"""

from bisect import bisect_left
from collections.abc import Callable, Iterable
from pathlib import Path
import posixpath
import re
import tempfile
import time
from typing import Any, NamedTuple, Optional

from mission_control_next.github.wire import TRIPLES, platform_id
from mission_control_next.llvm_clang import stand_in_headers as headers
from mission_control_next.llvm_clang.reported_paths import reported

SECONDS = 15  # for one reading of one file
SECONDS_FOR_ALL = 45  # no new file is started after this
OUTPUT = 1048576
MOST = 40  # findings kept
READ = 2000  # messages looked at in one reading, and as many saved values: far more than any real file gives
STAND_INS = 400  # headers a project asks for, beyond the standard ones, that get a stand-in
RECORD_LINES = 400  # lines looked at for the name after a record that has none of its own

# What Clang is asked about, and what each message means once only the target has it.
_ADDRESS = "This type is too small for an address on {target}, so part of the address is lost."
_SHORT = "This value can have 64 bits, and the type it goes into has only 32 on {target}. A large value is cut short."
_NUMBER = "This number does not fit its type on {target}."
_FORMAT = "The format and the value do not match on {target}, so the wrong data can be read or written."
_ALWAYS = "This comparison always gives the same answer on {target}."
_SHIFT = "This shifts by as many bits as the type has on {target}, or more, so the result there is undefined."
_NARROW = "This value does not fit the type in braces on {target}, so the code does not compile there."
MEANING = {
    "pointer-to-int-cast": _ADDRESS,
    "void-pointer-to-int-cast": _ADDRESS,
    "int-to-pointer-cast": _ADDRESS,
    "int-to-void-pointer-cast": _ADDRESS,
    "shorten-64-to-32": _SHORT,
    "shift-count-overflow": _SHIFT,
    "shift-overflow": _SHIFT,
    "constant-conversion": _NUMBER,
    "integer-overflow": _NUMBER,
    "format": _FORMAT,
    "format-invalid-specifier": _FORMAT,
    "format-non-iso": _FORMAT,
    "tautological-unsigned-char-zero-compare": _ALWAYS,
    "tautological-constant-out-of-range-compare": _ALWAYS,
}
_ASKED = [flag for flag in MEANING if flag != "format-non-iso"]
_SWITCHES = [
    "-Wno-everything",
    *("-W" + flag for flag in _ASKED),
    "-Wuser-defined-warnings",
    "-W#warnings",
    "-Wcompare-distinct-pointer-types",
    "-Wimplicit-function-declaration",
    "-Wc++11-narrowing",
]
_LAYOUTS = ("-Xclang", "-fdump-record-layouts-complete")
_MESSAGE = re.compile(r"^(.+?):(\d+):(\d+): (fatal error|error|warning): (.*?)(?: \[(-W[^\]]+)\])?$")
_FROM = re.compile(r"^In file included from (.+?):(\d+):$")
_SAVED = re.compile(
    r"comparison of distinct pointer types \('(?:const )?(?:struct )?%s \*' and (.+)\)$" % headers.SAVED
)
_ASSEMBLY = re.compile(r"invalid (?:input|output) constraint .* in asm|unknown register name .* in asm")
_UNDECLARED = re.compile(
    r"(?:call to undeclared (?:library )?function|use of undeclared identifier|implicit declaration of function|implicitly declaring library function) '(\w+)'"
)
_CONDITION = re.compile(r"[ \t]*#[ \t]*(ifdef|ifndef|if|elifn?def|elif|else|endif)\b(.*)")
_QUOTED = re.compile(r'[ \t]*#[ \t]*include[ \t]*"([^"\r\n]+)"')
_PROBED = re.compile(r"__has_include\s*\(\s*[<\"]([^>\"\r\n]+)[>\"]")
_BUILTIN = re.compile(r"use of unknown builtin '(__builtin_\w+)'")
_INCLUDE = re.compile(r'^[ \t]*#[ \t]*include[ \t]*([<"])([^>"\r\n]+)[>"]', re.M)
# Names by which code asks which computer it is on, or how large its types are.
_ASKS_WHERE = re.compile(
    r"_WIN32|_WIN64|WIN32|_MSC_VER|__MINGW|__CYGWIN__|__linux__|__linux\b|__unix__|__APPLE__|__MACH__|__LP64__|_LP64|"
    r"__aarch64__|__arm|__x86_64__|__amd64__|__i386__|_M_X64|_M_IX86|_M_ARM|__riscv|__SIZEOF_|SIZEOF_|"
    r"LONG_MAX|LONG_WIDTH|LONG_BIT|CHAR_MIN|CHAR_MAX|__CHAR_UNSIGNED__|WCHAR_M"
)


class Said(NamedTuple):
    """One message from one reading, at a place in the project."""

    path: str
    line: int
    column: int
    kind: str
    text: str


class Reading(NamedTuple):
    """What one reading of one file gave. `complete` is False when part of the file could not be understood."""

    said: list[Said]
    saved: list[tuple[str, int, str]]  # (file, line, type) for each value written or read as raw bytes
    complete: bool


class Around(NamedTuple):
    """What the `#if` lines around one line say."""

    condition: bool  # it is inside an `#if`, and not just inside the usual guard of a header
    asks_where: bool  # one of them asks which computer this is, or how large its types are


def around(lines: list[str], wanted: set[int]) -> dict[int, Around]:
    """What the `#if` lines around each wanted line say. The file is gone through once, however many are wanted."""
    found: dict[int, Around] = {}
    blocks: list[Around] = []
    counts = [0, 0]

    def change(block: Around, by: int) -> None:
        counts[0] += by * block.condition
        counts[1] += by * block.asks_where

    for number, text in enumerate(lines, 1):
        if number in wanted:
            found[number] = Around(counts[0] > 0, counts[1] > 0)
        directive = _CONDITION.match(text)
        if not directive:
            continue
        word, rest = directive[1], directive[2].strip()
        asks = bool(_ASKS_WHERE.search(rest))
        if word in ("if", "ifdef", "ifndef"):
            name = re.fullmatch(r"(\w+)|!\s*defined\s*\(?\s*(\w+)\s*\)?", rest)
            following = next((line for line in lines[number : number + 8] if line.strip()), "")
            guard = word != "ifdef" and name
            if guard and name and re.match(r"[ \t]*#[ \t]*define[ \t]+%s\b" % (name[1] or name[2]), following):
                blocks.append(Around(False, False))
            else:
                blocks.append(Around(True, asks))
            change(blocks[-1], 1)
        elif blocks:
            before = blocks.pop()
            change(before, -1)
            if word != "endif":
                blocks.append(Around(True, before.asks_where or asks))
                change(blocks[-1], 1)
    return found


def varying(original: dict[str, Any], target: dict[str, Any]) -> re.Pattern[str]:
    """Matches a type, as Clang writes it, whose size is not the same on these two computers."""
    kinds = [r"(?!)"]
    if _bytes("long", original) != _bytes("long", target):
        kinds.append(r"(?<!long )\blong\b(?! (?:long|double))")
    if _bytes("wchar_t", original) != _bytes("wchar_t", target):
        kinds.append(r"\bwchar_t\b")
    if _long_double(original) != _long_double(target):
        kinds.append(r"\blong double\b")
    if _pointer(original) != _pointer(target):
        # The types that are as wide as a pointer, by the names Clang prints for them.
        kinds.append(r"\b(?:s?size_t|ptrdiff_t|u?intptr_t)\b")
    return re.compile("|".join(kinds))


def _long_double(computer: dict[str, Any]) -> int:
    """How many bytes a long double takes."""
    if _os_cpu(computer) == ("linux", "i686"):
        return 12
    return 8 if computer["os"] == "windows" or (computer["os"], computer["cpu"]) == ("macos", "arm64") else 16


def _pointer(computer: dict[str, Any]) -> int:
    """How many bytes a pointer takes, and `size_t` with it."""
    return 4 if computer["cpu"] == "i686" else 8


def about_the_move(said: Said, original: dict[str, Any], target: dict[str, Any], whole: bool) -> bool:
    """Whether a new message about sizes or char comes from the move, and not from code read only in part.

    One reading can understand more of a file than the other, and then has more to say. So when either
    was read in part, the message has to name a type that really differs. A value cut short needs a
    type that got smaller: what fitted in 32 bits before still does when `long` grows to 64.
    """
    if said.kind not in MEANING:
        return True
    types = varying(original, target)
    if said.kind == "shorten-64-to-32":
        into = said.text.rpartition("' to ")[2]
        smaller = _bytes("long", target) < _bytes("long", original) or _pointer(target) < _pointer(original)
        return smaller and bool(types.search(into))
    if said.kind == "format" and "argument has type" in said.text:
        return bool(types.search(said.text))
    if re.search(r"(?<!signed )\bchar\b", said.text) and plain_char(original) != plain_char(target):
        return True
    return whole or bool(types.search(said.text))


def plain_char(computer: dict[str, Any]) -> str:
    """Whether plain char can be negative on this computer."""
    return "unsigned" if _os_cpu(computer) in (("linux", "arm64"), ("linux", "riscv64")) else "signed"


def _os_cpu(computer: dict[str, Any]) -> tuple[str, str]:
    return computer["os"], computer["cpu"]


def _place(named: str, roots: tuple[Path, Path]) -> tuple[Optional[str], Optional[str]]:
    """(project path, stand-in name) for a file Clang named. Both are None for any other file."""
    path = reported(named, roots)
    root, stand_ins = roots
    if path is None:
        return None, None
    if stand_ins in path.parents:
        return None, path.relative_to(stand_ins).as_posix()
    if root in path.parents:
        return path.relative_to(root).as_posix(), None
    return None, None


def understand(text: str, roots: tuple[Path, Path], texts: dict[str, list[str]], system: str, is_c: bool) -> Reading:
    """Sort one reading's messages. A message outside the project counts only for where it was included from."""
    said: list[Said] = []
    saved: list[tuple[str, int, str]] = []
    complete = True
    included: tuple[Optional[str], int] = (None, 0)
    for row in text.splitlines():
        if len(said) >= READ or len(saved) >= READ:
            return Reading(said, saved, False)
        above = _FROM.match(row)
        if above:
            included = (_place(above[1], roots)[0] or included[0], int(above[2]))
            continue
        found = _MESSAGE.match(row)
        if not found:
            continue
        path, stand_in = _place(found[1], roots)
        line, column, level, message, flag = int(found[2]), int(found[3]), found[4], found[5], (found[6] or "")[2:]
        flag = flag.split(",")[0]
        came_from, included = included, (None, 0)
        if stand_in:
            if message.startswith(headers.NOT_HERE) and came_from[0]:
                said.append(Said(came_from[0], came_from[1], 0, "header", stand_in))
            continue
        if not path:
            continue
        raw = _SAVED.match(message)
        if raw:
            saved.append((path, line, raw[1]))
            continue
        undeclared = _UNDECLARED.match(message)
        source = texts.get(path, [])
        here = source[line - 1] if 0 < line <= len(source) else ""
        if flag == "user-defined-warnings" and message in headers.OWN_WORDS:
            said.append(Said(path, line, column, message, ""))
        elif undeclared and headers.no_such_function(undeclared[1], system):
            if is_c or re.search(r"\b%s\s*\(" % undeclared[1], here):
                said.append(Said(path, line, column, "function", undeclared[1]))
            complete = complete and level == "warning"
        elif level != "warning" and _ASSEMBLY.search(message):
            said.append(Said(path, line, column, "assembly", message))
        elif built_in := _BUILTIN.search(message):
            said.append(Said(path, line, column, "built-in", built_in[1]))
        elif level != "warning" and re.match(r"[ \t]*#[ \t]*error\b", here):
            said.append(Said(path, line, column, "stop", message))
            complete = False
        elif flag.startswith("c++11-narrowing"):
            said.append(Said(path, line, column, "narrowing", message))
        elif flag in MEANING:
            said.append(Said(path, line, column, flag, message))
        elif level != "warning":
            complete = False
    return Reading(said, saved, complete)


# ---- Values saved as raw bytes ------------------------------------------------------------------
# {record: (its size, [(where a field starts, its type, its name)])}
Layouts = dict[str, tuple[int, list[tuple[int, str, str]]]]
# Some versions of Clang leave out the first word, and some write `(unnamed struct at ...)`.
_RECORD = re.compile(r"^\s*0 \| (?:(?:struct|class|union) )?(\S.*)$")
_UNNAMED = re.compile(r"\((?:unnamed|anonymous)(?: struct| class| union)? at (.+):(\d+):(\d+)\)$")
_FIELD = re.compile(r"^\s*(\d+)(?::\d+-\d+)? \|   (\S.*?) (\w+)$")
_SIZE = re.compile(r"\[sizeof=(\d+)")


def layouts(text: str) -> Layouts:
    """Every record's layout, from Clang's own list. Only its own fields, not those of records inside it."""
    found: Layouts = {}
    for block in text.split("*** Dumping AST Record Layout"):
        rows = [row for row in block.splitlines() if row.strip()]
        record = _RECORD.match(rows[0]) if rows else None
        size = _SIZE.search(block)
        if record and size:
            fields = [(int(f[1]), f[2], f[3]) for f in map(_FIELD.match, rows[1:]) if f]
            found.setdefault(record[1], (int(size[1]), fields))
    return found


def pointed_to(written: str) -> str:
    """The type a pointer points to, from Clang's words: `'record_t *' (aka 'struct record *')` gives `record`."""
    names = re.findall(r"'([^']*)'", written)
    name = re.sub(r"\b(?:const|volatile)\b ?", "", names[-1] if names else "")
    if not name.rstrip().endswith("*"):
        return ""
    return re.sub(r"^(?:struct|class|union) ", "", name.rstrip()[:-1].strip())


def _named_later(text: str, at: int) -> list[str]:
    """The names after the closing brace of a record: `typedef struct { ... } item;` gives item."""
    start = text.find("{", at)
    depth, end = 1, start + 1
    while start >= 0 and end < len(text) and depth:
        depth += (text[end] == "{") - (text[end] == "}")
        end += 1
    after = re.match(r"[\w\s*,]{1,200};", text[end:]) if start >= 0 and not depth else None
    return re.findall(r"[A-Za-z_]\w*", after[0]) if after else []


def with_names(found: Layouts, texts: dict[str, list[str]], roots: tuple[Path, Path]) -> Layouts:
    """The same layouts, where a record that has no name of its own can also be found by its typedef's name."""
    named = dict(found)
    unnamed = [record for record in found if _UNNAMED.match(record)]
    for record in unnamed[:STAND_INS]:
        place = _UNNAMED.match(record)
        path = _place(place[1], roots)[0] if place else None
        lines = texts.get(path or "", [])
        if place and int(place[2]) <= len(lines):
            rest = "\n".join(lines[int(place[2]) - 1 :][:RECORD_LINES])[:20000]
            for name in _named_later(rest, int(place[3]) - 1):
                named.setdefault(name, found[record])
    return named


def first_difference(
    record: str, original: Layouts, target: Layouts, types: re.Pattern[str]
) -> Optional[tuple[str, str]]:
    """(record, field) where two layouts of a record begin to differ, looking inside records it holds.

    The field is empty when only the whole differs. None when nothing that matters does.
    """
    for _ in range(8):
        (size, fields), (other_size, other_fields) = original[record], target[record]
        ends = [at for at, _, _ in fields] + [size]
        other_ends = [at for at, _, _ in other_fields] + [other_size]
        if [f[1:] for f in fields] != [f[1:] for f in other_fields] or not fields:
            return None if size == other_size else (record, "")
        if ends == other_ends:
            return None
        spans = [(b - a, d - c) for a, b, c, d in zip(ends, ends[1:], other_ends, other_ends[1:])]
        held = {field: re.sub(r"^(?:struct|class|union) ", "", field[1]) for field in fields}
        # A type that varies, or a record inside this one that differs, is the cause. A field that only
        # takes more room is often the one before it, with a gap after it.
        causes = [field for field in fields if types.search(field[1])]
        causes += [f for f, kind in held.items() if kind in original and original[kind] != target.get(kind)]
        causes += [field for field, (one, two) in zip(fields, spans) if one != two]
        if not causes:
            return record, ""
        inner = held[causes[0]]
        if inner not in original or inner not in target or original[inner] == target[inner]:
            return record, causes[0][2]
        record = inner
    return record, ""


def _field_line(lines: list[str], record: str, field: str) -> Optional[int]:
    """Where a field of a record is declared, when the plain text of the file shows it."""
    text = "\n".join(lines)
    place = _UNNAMED.search(record)
    named = r"\b(?:struct|class|union)\s+%s\b[^;{}]{0,400}\{" % re.escape(record.split("::")[-1])
    typedef = r"\}\s*%s\s*[,;]" % re.escape(record)
    if place:
        start = sum(len(line) + 1 for line in lines[: int(place[2]) - 1])
        end = text.find("}", start)
    elif opened := re.search(named, text):
        start = opened.end()
        end = text.find("}", start)
    elif closed := re.search(typedef, text):
        end = closed.start()
        start = text.rfind("{", 0, end)
    else:
        return None
    found = re.search(r"\b%s\b\s*(?:\[[^\]\n]*\]\s*)*[;,=]" % re.escape(field), text[start:end])
    return text.count("\n", 0, start + found.start()) + 1 if found else None


# ---- What can be seen in the text alone ---------------------------------------------------------
def include_names(texts: dict[str, list[str]], original: str, target: str) -> list[Said]:
    """Names in `#include "..."` that only the original system can find. Lines under a condition are left alone."""
    found: list[Said] = []
    if target == "windows":
        return found
    folded: dict[str, list[str]] = {}
    for name in texts:
        folded.setdefault(name.casefold(), []).append(name)
    for path, lines in texts.items():
        includes = {n: i[1] for n, text in enumerate(lines, 1) if (i := _QUOTED.match(text))}
        near = around(lines, set(includes))
        for number, wanted in includes.items():
            if near[number].condition:
                continue
            if "\\" in wanted and original == "windows":
                found.append(Said(path, number, 0, "backslash", wanted))
            elif target == "linux" and original != "linux":
                beside = posixpath.normpath(posixpath.join(posixpath.dirname(path), wanted))
                places = [beside, posixpath.normpath(wanted)]
                match = next((place for place in places if folded.get(place.casefold())), None)
                if match and not any(place in texts for place in places):
                    found.append(Said(path, number, 0, "capitals", folded[match.casefold()][0]))
    return found


def _describe(said: Said, original: str, target: str) -> str:
    """One finding in plain words."""
    names = dict(original=original, target=target)
    if said.kind == "header":
        return "<%s> does not exist on %s. If this file is built there, the build stops at this line." % (
            said.text,
            target,
        )
    if said.kind == "function":
        return "The standard library on %s has no '%s'." % (target, said.text)
    if said.kind == "assembly":
        return "This assembly code is not for the processor of %s. Clang says: %s." % (target, said.text)
    if said.kind == "built-in":
        return "'%s' is for another processor. Clang does not have it for %s." % (said.text, target)
    if said.kind == "stop":
        return "The project's own check stops the build on %s, unless a build setting changes that: %s" % (
            target,
            said.text,
        )
    if said.kind == "backslash":
        return 'Only Windows reads the backslash in "%s" as a folder. Use / instead.' % said.text
    if said.kind == "capitals":
        return "The file is named %s. Capital letters have to match on %s." % (said.text, target)
    if said.kind == headers.UNIX_PATH:
        return "This path starts at the top folder of Linux or macOS. %s has no such folder." % target
    if said.kind == headers.ONE_SLASH:
        return "This looks only for /. Paths on %s can also have a backslash." % target
    if said.kind == headers.TEXT_MODE:
        return (
            "This file is opened as text, and raw data goes through it on line %s. Windows changes line ends in text "
            'files, so the data changes. Add "b" to the mode.' % said.text
        )
    meaning = _NARROW if said.kind == "narrowing" else MEANING[said.kind]
    return "%s Read as %s, this line has no such message. Clang says: %s." % (
        meaning.format(**names), original, said.text.rstrip("."),
    )  # fmt: skip


class Seen:
    """What the text of each file shows around the lines that have a message. Each file is gone through once,
    however many source files include it and however many messages it has."""

    def __init__(self, texts: dict[str, list[str]], said: Iterable[Said]) -> None:
        wanted: dict[str, set[int]] = {}
        opened: set[str] = set()
        for one in said:
            wanted.setdefault(one.path, set()).add(one.line)
            if one.kind == headers.TEXT_MODE:
                opened.add(one.path)
        self.near = {path: around(texts.get(path, []), lines) for path, lines in wanted.items()}
        self.both_slashes = {path for path in wanted if any("'\\\\'" in line for line in texts.get(path, []))}
        # Where a line starts with a closing brace: a function ends there, the way most people write one.
        self.ends = {
            path: [number for number, line in enumerate(texts.get(path, []), 1) if line.startswith("}")]
            for path in opened
        }

    def raw_data_after(self, opened: Said, raw: dict[str, list[int]]) -> Optional[int]:
        """The line in the same function where data that is not plain text goes through a file, or None."""
        lines, ends = raw.get(opened.path, []), self.ends[opened.path]
        first, end = bisect_left(lines, opened.line), bisect_left(ends, opened.line)
        if first == len(lines) or end < len(ends) and ends[end] < lines[first]:
            return None
        return lines[first]


def _kept(
    said: list[Said],
    seen: Seen,
    systems: tuple[str, str],
    saved: list[tuple[str, int, str]],
    probed: set[str],
) -> Iterable[Said]:
    """The messages that belong in the report. Code that already asks which computer it is on is left alone."""
    raw: dict[str, list[int]] = {}
    for path, number, kind in sorted(saved):
        if pointed_to(kind) not in ("", "void", "char"):
            raw.setdefault(path, []).append(number)
    for one in said:
        if one.kind == "header":
            if one.text not in probed:
                yield one
            continue
        if one.kind != "stop" and one.line in seen.near[one.path] and seen.near[one.path][one.line].asks_where:
            continue
        if one.kind in (headers.UNIX_PATH, headers.ONE_SLASH) and systems[1] != "windows":
            continue
        if one.kind == headers.ONE_SLASH and one.path in seen.both_slashes:
            continue
        if one.kind == headers.TEXT_MODE:
            line = seen.raw_data_after(one, raw) if "windows" in systems else None
            if line:
                yield one._replace(text=str(line))
            continue
        yield one


def compare(
    compiler: str,
    root: Path,
    units: list[str],
    original: dict[str, Any],
    target: dict[str, Any],
    *,
    run: Callable[..., Any],
    opened: Callable[..., bytes],
    is_system: Callable[[str], bool],
    many: Callable[..., list],
    names: Iterable[str],
    search: Iterable[str] = (),
    reachable: Optional[dict[str, Any]] = None,
    only: Optional[Callable[..., list[str]]] = None,
) -> dict[str, Any]:
    """What the target's compiler would say about these files that the original's would not.

    `run`, `opened`, `is_system` and `many` are local_analysis's own: they start Clang with its time and
    output limits, throw a reading away when it opened a file it may not, tell a system's header from a
    project's, and read several files at a time. `only` gives the switches that tell Clang no folder exists
    but the ones it is given (only_these_folders).
    """
    here, there = platform_id(original), platform_id(target)
    report: dict[str, Any] = dict(
        method="Each file was read twice without being run, once as the compiler for %s would and once as the compiler "
        "for %s would. Only what is new in the second reading is listed." % (here, there),
        original=here,
        target=there,
        checked_files=[],
        part_read_files=[],
        skipped_files=[],
        findings=[],
    )
    # Split where Clang does. Python's splitlines also splits at a form feed, and the line numbers would differ.
    texts = {name: re.split(r"\r\n|\r|\n", (root / name).read_bytes().decode("utf-8", "replace")) for name in names}
    systems = (original["os"], target["os"])
    asked = {found[2].strip() for lines in texts.values() for found in _INCLUDE.finditer("\n".join(lines))}
    # A name that one of the project's own files has is never said to be missing, wherever that file is:
    # libhydrogen has its own windows.h, which includes <windows.h>. With nothing there by that name,
    # Clang would take the project's file instead, again and again.
    tails = {tail for path in texts for tail in _tails(path.casefold())}
    ours = {name for name in asked if name.casefold() in tails}
    probed = {name for lines in texts.values() for line in lines for name in _PROBED.findall(line)}
    stop_at = time.monotonic() + SECONDS_FOR_ALL
    with tempfile.TemporaryDirectory(prefix="mc-stand-in-") as temporary:
        top = Path(temporary).resolve()
        code, raw, _ = run([compiler, "-print-resource-dir"], seconds=5, limit=4096)
        own = (Path(raw.decode().strip()) / "include").resolve()
        if code or not own.is_dir():
            raise ValueError("Clang's own headers were not found.")
        for computer in (original, target):
            folder = top / platform_id(computer)
            missing = {name for name in asked if headers.missing_on(name, *_os_cpu(computer))}
            wanted = {name for name in asked if is_system(name)} | missing
            for name, text in headers.stand_ins(sorted(wanted)[:STAND_INS], *_os_cpu(computer), ours).items():
                path = folder / name
                try:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(text, encoding="utf-8")
                except OSError:
                    continue  # such as a file where another name needs a folder: reading stops at that include

        def read(name: str, computer: dict[str, Any], *more: str) -> tuple[bytes, str]:
            folder = top / platform_id(computer)
            is_c = name.endswith(".c")
            argv = [
                compiler, "--target=" + TRIPLES[platform_id(computer)], "-fsyntax-only", "-nostdinc",
                *([] if is_c else ["-nostdinc++"]), "-H", "-fno-crash-diagnostics", "-fno-modules",
                "-fno-implicit-modules", "-ferror-limit=0", "-fno-color-diagnostics", "-fno-caret-diagnostics",
                *_SWITCHES, *more, "-x", "c" if is_c else "c++", "-std=c17" if is_c else "-std=c++17",
                *(only(root, folder, own) if only else []),
                "-I", str(root), *search, "-isystem", str(folder), "-isystem", str(own), str(root / name),
            ]  # fmt: skip
            _, out, err = run(argv, seconds=SECONDS, limit=OUTPUT, cwd=root)
            allowed = reachable.get(name) if reachable is not None else None
            return out, opened(err, root, [folder, own], allowed).decode("utf-8", "replace")

        def both(name: str) -> Any:
            if time.monotonic() > stop_at:
                return name, None
            try:
                pair = []
                for computer in (original, target):
                    _, text = read(name, computer)
                    roots = (root, top / platform_id(computer))
                    pair.append(understand(text, roots, texts, computer["os"], name.endswith(".c")))
            except (ValueError, OSError):
                return name, None
            plain = ("", "void", "char", "unsigned char")
            saves_more = any(pointed_to(kind) not in plain for _, _, kind in pair[1].saved)
            return name, (pair, [sizes(name, c) if saves_more else {} for c in (original, target)])

        def sizes(name: str, computer: dict[str, Any]) -> dict[str, Any]:
            """The layout of every record in the file on this computer. Empty when the list is too long."""
            try:
                listed = layouts(read(name, computer, *_LAYOUTS)[0].decode("utf-8", "replace"))
                return with_names(listed, texts, (root, top / platform_id(computer)))
            except (ValueError, OSError):
                return {}

        results = many(both, units)
    new: list[tuple[Said, str]] = [(said, "") for said in include_names(texts, *systems)]
    looked_at: set[str] = set()
    only_there: dict[str, list[Said]] = {}
    for name, result in results:
        if result is None:
            report["skipped_files"].append(name)
            continue
        (before, after), _ = result
        report["checked_files" if before.complete and after.complete else "part_read_files"].append(name)
        # Compared without their words: the same message can name a type differently on each computer.
        already = {said[:4] if said.kind != "header" else said for said in before.said}
        # A file that stops on every computer says nothing about the move: base64 has one that only asks
        # which computer it is on.
        stopped = {said.path for said in before.said if said.kind == "stop"}
        whole = before.complete and after.complete
        only_there[name] = [
            said
            for said in after.said
            if (said.kind in headers.OWN_WORDS or (said[:4] if said.kind != "header" else said) not in already)
            and not (said.kind == "stop" and said.path in stopped)
            and about_the_move(said, original, target, whole)
        ]
    seen = Seen(texts, (said for rows in only_there.values() for said in rows))
    for name, result in results:
        if result is not None:
            (_, after), layout = result
            new.extend((said, "") for said in _kept(only_there[name], seen, systems, after.saved, probed))
            new.extend(_saved_differently(after.saved, layout, texts, original, target, looked_at))
    rows: dict[tuple, dict[str, Any]] = {}
    for said, words in new:
        row = dict(path=said.path, line=said.line, kind=said.kind, message=words or _describe(said, here, there))
        rows.setdefault(
            (said.path, said.line, said.kind, said.text if said.kind in ("header", "function") else ""), row
        )
    report["findings"] = sorted(rows.values(), key=lambda row: (row["path"], row["line"], row["kind"]))
    report["more_findings"] = max(0, len(report["findings"]) - MOST)
    del report["findings"][MOST:]
    return report


def _saved_differently(
    saved: list[tuple[str, int, str]],
    sizes: list[Layouts],
    texts: dict[str, list[str]],
    original: dict[str, Any],
    target: dict[str, Any],
    looked_at: set[str],
) -> Iterable[tuple[Said, str]]:
    """Values that are saved or read as raw bytes and do not have the same size or layout on both computers.

    Each record that differs is looked for once in the whole project, and at most as many as are listed.
    """
    here, there, types = platform_id(original), platform_id(target), varying(original, target)
    for path, line, written in saved:
        kind = pointed_to(written)
        if types.fullmatch(re.sub(r"^unsigned ", "", kind)):
            words = "'%s' is saved or read as raw bytes, and it takes %d bytes on %s and %d on %s. "
            words %= (kind, _bytes(kind, original), here, _bytes(kind, target), there)
            yield Said(path, line, 0, "layout", kind), words + "One computer cannot read what the other saved."
            continue
        if kind in looked_at or kind not in sizes[0] or kind not in sizes[1] or len(looked_at) >= MOST:
            continue
        blamed = first_difference(kind, sizes[0], sizes[1], types)
        if blamed is None:
            continue
        looked_at.add(kind)
        record, field = blamed
        where, at = path, line
        for name in [path, *texts]:
            found = _field_line(texts[name], record, field) if field else None
            if found:
                where, at = name, found
                break
        words = "'%s' is saved or read as raw bytes (%s line %d). " % (kind, path, line)
        if sizes[0][kind][0] == sizes[1][kind][0]:
            words += "Its parts are not in the same places on %s and %s" % (here, there)
        else:
            words += "It takes %d bytes on %s and %d on %s" % (sizes[0][kind][0], here, sizes[1][kind][0], there)
        words += (" because of '%s'" % field if field else "") + ", so one computer cannot read what the other saved."
        yield Said(where, at, 0, "layout", kind), words


def _tails(path: str) -> list[str]:
    """Every way an include could end in this path: `a/b/c.h` gives `a/b/c.h`, `b/c.h` and `c.h`."""
    parts = path.split("/")
    return ["/".join(parts[start:]) for start in range(len(parts))]


def _bytes(kind: str, computer: dict[str, Any]) -> int:
    """How many bytes one of the types that vary takes on this computer."""
    if kind == "long double":
        return _long_double(computer)
    if kind in ("size_t", "ssize_t", "ptrdiff_t", "intptr_t", "uintptr_t"):
        return _pointer(computer)
    windows = computer["os"] == "windows"
    return (2 if windows else 4) if kind == "wchar_t" else (4 if windows or computer["cpu"] == "i686" else 8)

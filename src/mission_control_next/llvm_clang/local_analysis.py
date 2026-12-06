"""Bounded syntax-only diagnostics. Never run submitted code or build scripts."""

from collections import namedtuple
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import os
from pathlib import Path
import posixpath
import re
import shutil
import tempfile
import sys
import struct
import time
import unicodedata

from mission_control_next.github.wire import platform_id, TRIPLES
from mission_control_next.llvm_clang import only_these_folders, platform_differences
from mission_control_next.llvm_clang.reported_paths import far, reported
from mission_control_next.llvm_clang.translation_symbols import SOURCE_SUFFIXES
from mission_control_next.llvm_clang.translation_tokens import includes_safe, project_macros
from mission_control_next.storage.identities import identity, sha256
from mission_control_next.ai.shared.process_io import capture, compiler_environment, compiler_switches


# How much source the local analysis takes on. Each translation unit is compiled a few times
# with a time limit apiece, so the number of units is what bounds the wait. A project beyond
# these is still checked on the build machines; it only goes without the local findings.
# The first two are the largest project the build helper takes (github/wire.py). At that size, made-up
# code took 13 seconds on one Mac, against 11 at the earlier limit (2000 files, 4 MiB).
LOCAL_FILES = 4000
LOCAL_BYTES = 16 * 1048576
LOCAL_UNITS = 64


# ---- Line splices -----------------------------------------------------------------------------
# Almost every C library continues long macros onto the next line with a backslash. The include
# check (includes_safe) refuses any file with such a "line splice", because a splice can hide an
# #include from a check that reads line by line. That refused 17 of 19 real libraries we tried.
# Instead the check is now shown each file the way the compiler itself sees it after joining
# spliced lines (translation phase 2), so a hidden #include becomes an ordinary one and is judged
# as such. The pattern is clang's own rule, no wider and no narrower: a backslash, then only
# spaces, tabs, form feeds or vertical tabs, then one line break (\r\n, \n\r, \n or \r). Anything
# that only looks like a splice (other white space before the line break, or a trigraph) is left
# in place, and includes_safe still refuses it as before. The compiler is given the files as
# uploaded; this joined copy is only what the check reads.
_SPLICE = re.compile(r"\\[ \t\f\v]*(?:\r\n|\n\r|\n|\r)")
# The include check reads the text line by line with Python's splitlines, which also ends a line at
# a form feed, a vertical tab and a few other characters. Clang ends a line only at \r or \n, and
# treats a form feed or vertical tab as a space, so "#<form feed>include" is a directive to clang
# that the check did not see. Those characters become plain spaces in the copy the check reads, so
# its lines are clang's lines. (Found on 2026-11-28: such an include reached the compiler, and only
# the -H check below stopped it.)
_NOT_A_LINE_END_TO_CLANG = re.compile("[\f\v\x1c\x1d\x1e\x85\u2028\u2029]")


def _as_the_compiler_reads_them(files):
    """The files as the include check should read them: spliced lines joined and line ends as clang's.

    Undecodable files are left as they are; includes_safe reads them the same way and refuses them.
    """
    joined = {}
    for name, raw in files.items():
        try:
            text = _SPLICE.sub("", raw.decode("utf-8"))
        except UnicodeError:
            joined[name] = raw
            continue
        joined[name] = _NOT_A_LINE_END_TO_CLANG.sub(" ", text).encode("utf-8")
    return joined


# ---- Which project files can a translation unit open? ------------------------------------------
# The include check refuses a whole project when any one file in it is refused: one bundled test
# framework larger than its token limit, or one "???" in a comment, used to stop every file of the
# library from being checked. Now each translation unit is checked on its own, and only when every
# project file it could possibly open has passed the same include check.
#
# "Could possibly open" is worked out generously, never narrowly. Whatever spelling an #include
# uses, the file it names ends in that file's own name, so every project file whose name appears
# anywhere in a file's text (comments and strings too, in any capitalisation, since this computer's
# disk ignores capitals) counts as reachable from it, and so on from those files. That can only
# over-count. As a check on this reasoning, the compiler's own list of files it entered (-H) must
# fall inside the set; if it ever does not, everything from that run is thrown away unread.
def _fold(path):
    return unicodedata.normalize("NFD", path).casefold()


def _reachable(units, joined):
    """{unit: set of project paths (folded) the compiler could open for it, the unit included}."""
    by_name = {}
    for name in joined:
        by_name.setdefault(_fold(posixpath.basename(name)), set()).add(name)
    plain = {n for n in by_name if not re.search(r'[\s"<>/\\]', n)}
    odd = [n for n in by_name if n not in plain]
    named = {}

    def names_in(name):
        if name not in named:
            text = _fold(joined[name].decode("utf-8", "replace"))
            found = {piece for piece in re.split(r'[\s"<>/\\]+', text) if piece in plain}
            found.update(n for n in odd if n in text)
            named[name] = {other for n in found for other in by_name[n]}
        return named[name]

    reach = {}
    for unit in units:
        seen, todo = {unit}, [unit]
        while todo:
            for other in names_in(todo.pop()):
                if other not in seen:
                    seen.add(other)
                    todo.append(other)
        reach[unit] = seen
    return reach


def _refusals(joined, reach, told=False):
    """{project file: why the include check refused it} for every file some unit can reach.

    `told` says this computer's Clang keeps to a list of folders (only_these_folders). Only then is a name
    written after #include let through, when every #define in the project shows it can be nothing but one of
    the project's own files (translation_tokens.project_macros). That reading of the project's text can miss
    a #define that Clang sees. With the list, a miss cannot reach a file outside the project; without it,
    the name is refused as it always was.
    """
    refused = {}
    macros = project_macros(joined) if told else None
    for name in sorted(set().union(*reach.values()) if reach else ()):
        # A file whose #include climbs out of its folder ("../x.h") is checked against the files it
        # may name; they are present here as empty stand-ins, which pass the check on their own.
        text = joined[name].decode("utf-8", "replace")
        company = (
            {other: b"" for other in joined if other != name and posixpath.basename(other) in text}
            if ".." in text
            else {}
        )
        try:
            includes_safe({name: joined[name], **company}, macros)
        except (ValueError, UnicodeError) as error:
            refused[name] = str(error)
    return refused


# ---- Project folders the build would search ---------------------------------------------------
# A library usually keeps its public headers in a folder such as include/ and its build adds that
# folder to the search path: "#include <termcolor/termcolor.hpp>" only works with -I include. The
# analysis has no build script to read, so an include that names a project file it cannot find
# from the including file's folder or the project root is looked up: when exactly one project
# folder would satisfy it, that folder is searched too. Several candidates are left alone (we would
# be guessing), a system header's name (<stdint.h>) is never redirected to a project file, and a
# folder that holds a file named like a system header (libhydrogen ships its own stdlib.h for
# WebAssembly) is never added, because every file would then read that stand-in instead.
LOCAL_FOLDERS = 16
_DIRECTIVE = re.compile(r'^[ \t\f\v]*#[ \t\f\v]*include[ \t\f\v]*([<"])([^>"\r\n]+)[>"]', re.M)


def _include_folders(joined):
    names = set(joined)
    found = set()
    # {the end of a project file's path: the folders it is in}. Looking through every name for every
    # include took over a minute for 4000 files and 16 MiB.
    folders_with = {}
    for n in names:
        for slash in re.finditer("/", n):
            folders_with.setdefault(n[slash.end() :], set()).add(n[: slash.start()])
    for name, raw in joined.items():
        for m in _DIRECTIVE.finditer(raw.decode("utf-8", "replace")):
            wanted = posixpath.normpath(m[2].strip())
            if wanted.startswith(("/", "../")) or wanted == ".." or wanted in names:
                continue
            if m[1] == '"' and posixpath.normpath(posixpath.join(posixpath.dirname(name), wanted)) in names:
                continue
            if _is_system_header(wanted):
                continue
            homes = folders_with.get(wanted, set())
            if len(homes) == 1:
                found.update(homes)
    shadowing = {
        folder
        for folder in found
        for n in names
        if n.startswith(folder + "/") and _is_system_header(n[len(folder) + 1 :])
    }
    return sorted(found - shadowing, key=lambda f: (f.count("/"), f))[:LOCAL_FOLDERS]


def _included_by(joined, folders):
    """{source file: [project files that #include it]}, for .c/.cpp files written to be included."""
    names = set(joined)
    found = {}
    for name, raw in joined.items():
        for m in _DIRECTIVE.finditer(raw.decode("utf-8", "replace")):
            wanted = m[2].strip()
            places = ([posixpath.dirname(name)] if m[1] == '"' else []) + [""] + list(folders)
            for place in places:
                path = posixpath.normpath(posixpath.join(place, wanted))
                if path in names:
                    if path != name and Path(path).suffix.lower() in (".c", ".cc", ".cpp", ".cxx"):
                        found.setdefault(path, []).append(name)
                    break
    return found


# ---- Missing headers --------------------------------------------------------------------------
# This computer has no system headers for the target machine (the syntax check is run with
# -nostdinc for every target), so "'stdio.h' file not found" says nothing about the project. Such
# a file is reported as not checked here, with the header that stopped it, never as a finding.
_SYSTEM_HEADERS = frozenset(
    """assert.h complex.h ctype.h errno.h fenv.h float.h inttypes.h iso646.h limits.h locale.h math.h
    setjmp.h signal.h stdalign.h stdarg.h stdatomic.h stdbit.h stdbool.h stdckdint.h stddef.h stdint.h
    stdio.h stdlib.h stdnoreturn.h string.h tgmath.h threads.h time.h uchar.h wchar.h wctype.h
    algorithm any array atomic barrier bit bitset cassert ccomplex cctype cerrno cfenv cfloat charconv
    chrono cinttypes ciso646 climits clocale cmath codecvt compare complex concepts condition_variable
    coroutine csetjmp csignal cstdalign cstdarg cstdbool cstddef cstdint cstdio cstdlib cstring ctgmath
    ctime cuchar cwchar cwctype deque exception execution expected filesystem flat_map flat_set format
    forward_list fstream functional future generator initializer_list iomanip ios iosfwd iostream
    istream iterator latch limits list locale map mdspan memory memory_resource mutex new numbers
    numeric optional ostream print queue random ranges ratio regex scoped_allocator semaphore set
    shared_mutex source_location span spanstream sstream stack stacktrace stdexcept stdfloat stop_token
    streambuf string string_view strstream syncstream system_error thread tuple type_traits typeindex
    typeinfo unordered_map unordered_set utility valarray variant vector version
    aio.h alloca.h arpa/inet.h dirent.h dlfcn.h endian.h execinfo.h fcntl.h fnmatch.h getopt.h glob.h
    grp.h iconv.h langinfo.h libgen.h malloc.h memory.h netdb.h netinet/in.h netinet/tcp.h poll.h
    pthread.h pwd.h regex.h sched.h search.h semaphore.h spawn.h strings.h syslog.h termios.h ucontext.h
    unistd.h utime.h wordexp.h byteswap.h features.h libkern/OSByteOrder.h
    windows.h winsock2.h ws2tcpip.h io.h conio.h direct.h process.h share.h tchar.h wincrypt.h bcrypt.h
    intrin.h crtdbg.h excpt.h ntsecapi.h shlwapi.h shlobj.h objbase.h winbase.h windef.h winnt.h
    immintrin.h emmintrin.h xmmintrin.h pmmintrin.h tmmintrin.h smmintrin.h nmmintrin.h wmmintrin.h
    x86intrin.h cpuid.h arm_neon.h arm_acle.h arm_sve.h altivec.h""".split()
)
_SYSTEM_FOLDERS = (
    "sys/",
    "bits/",
    "linux/",
    "asm/",
    "mach/",
    "machine/",
    "os/",
    "net/",
    "netinet/",
    "arpa/",
    "CoreFoundation/",
    "Security/",
)


def _is_system_header(header):
    return header in _SYSTEM_HEADERS or header.startswith(_SYSTEM_FOLDERS)


def _missing(header, names, target):
    """(cause, plain reason) for a header the compiler could not find."""
    platform = platform_id(target)
    if _is_system_header(header):
        return (
            "target-system-header",
            "needs <" + header + ">, a system header of " + platform + ", which this computer does not have",
        )
    if posixpath.basename(header) in {posixpath.basename(n) for n in names}:
        return (
            "project-header-not-found",
            "needs the project's own header " + header + ", which is in the upload but not where this "
            "file looks for it; the build probably adds a search folder we could not work out",
        )
    return (
        "not-in-upload",
        "needs " + header + ", which is not in the upload; it may come from a dependency or be made by the build",
    )


def _header_not_here(match, files):
    """The header a compiler message says this computer lacks, or None when the message is a finding.

    Two messages count. "'stdio.h' file not found" (fatal) for a header that is not in the upload.
    And, for Windows targets, "'windows.h' file not found with <angled> include; use \"quotes\"
    instead" for a system header's name: with no Windows headers here, clang falls back to the
    including file's own folder, finds a project file of that name (libhydrogen has
    impl/random/windows.h, which includes <windows.h>) and includes it again and again. On the real
    machine the system's header is found first. Any other name keeps the message a finding.
    """
    if not match:
        return None
    plain = re.fullmatch(r"'(.+)' file not found", match[5])
    if plain and match[4] == "fatal error" and plain[1] not in files:
        return plain[1]
    fallback = re.fullmatch(r"'(.+)' file not found with <angled> include; use \"quotes\" instead", match[5])
    if fallback and _is_system_header(fallback[1]):
        return fallback[1]
    return None


def _named_from_the_project(text, root, separator=os.sep):
    """Text with the temporary folder written as {source}, and project paths after it with forward slashes.

    Messages are read by looking for "{source}/". Windows writes those paths with backslashes, so
    there every message was passed over: a file Clang could not read was not reported, and a real
    error in one was not either. A path ends at the colon before its line number.
    """
    if separator != "\\":
        return text.replace(str(root), "{source}")
    return re.sub(
        re.escape(str(root)) + r"[^:\r\n\"'<>|]*",
        lambda found: "{source}" + found[0][len(str(root)) :].replace("\\", "/"),
        text,
    )


def _search(root, folders):
    """The -I arguments for the extra project folders."""
    return [part for folder in folders for part in ("-I", str(root / folder))]


def _checked(reachable, name):
    """The folded project paths a compile of `name` may open, or None when no limit applies.

    The char-signedness probe ("x.c.probe.c") is written by us and includes its unit, so it may
    open what the unit may, and itself.
    """
    if reachable is None:
        return None
    if name in reachable:
        return reachable[name]
    unit = name[: name.rindex(".probe")] if ".probe" in name else name
    return reachable.get(unit, set()) | {_fold(name)}


def _opened_only_project_files(stderr, root, allowed, reachable=None):
    """Second line of defence behind includes_safe: ask the compiler which files it opened.

    With -H the compiler prints one ". path" line for every file it enters, before any message
    about that file. If one of them is outside the uploaded project (or the compiler's own
    headers), everything this run printed is thrown away unread: nothing from the outside file
    is stored, shown or sent anywhere. Returns the messages with the -H lines removed.

    With `reachable` (folded project paths), a project file outside that set is treated the same
    way: it was not read by the include check, so nothing from the run is kept.
    """
    kept = []
    for line in stderr.decode("utf-8", "replace").splitlines(keepends=True):
        entered = re.match(r"^\.+ (.+?)\r?\n?$", line)
        if entered:
            opened = reported(entered[1], (root, *allowed), root)
            if opened is None or not any(base == opened or base in opened.parents for base in (root, *allowed)):
                raise ValueError(
                    "Source inspection tried to read a file outside the project; its output was discarded and nothing from that file was kept."
                )
            if (
                reachable is not None
                and root in opened.parents
                and _fold(opened.relative_to(root).as_posix()) not in reachable
            ):
                raise ValueError(
                    "Source inspection opened a project file the include check had not read; its output was discarded."
                )
            continue
        outside = re.match(r"^(?:In file included from )?((?:/|[A-Za-z]:[\\/])[^:\n]*):\d+", line)
        if outside:
            named = reported(outside[1], (root, *allowed))
            if named is None or not any(base == named or base in named.parents for base in (root, *allowed)):
                raise ValueError(
                    "Source inspection tried to read a file outside the project; its output was discarded and nothing from that file was kept."
                )
        kept.append(line)
    return "".join(kept).encode()


# ---- Does this code depend on whether plain "char" is signed? --------------------------------
# Plain char is signed on x86 (and on Apple and Windows ARM) but unsigned on ARM and RISC-V Linux.
# Code that reads a char as a number can therefore give a different answer after a move, which
# is one of the commonest porting defects and one a compiler never reports. Each file is compiled
# twice, once with -fsigned-char and once with -funsigned-char, down to the compiler's own
# intermediate form, and the two results are compared function by function. Nothing is linked or
# run. A function whose two compilations differ is one whose behaviour can depend on the platform,
# and the debug records say on which lines.
UNSIGNED_CHAR_TARGETS = {("linux", "arm64"), ("linux", "riscv64")}
_NOISE = re.compile(r",? ![A-Za-z_.]+ !\d+|#\d+\b|\b(?:signext|zeroext|noundef) ")
_DEBUG_RECORD = re.compile(r"\s*(?:#dbg_|(?:tail )?call void @llvm\.dbg\.)")
_METADATA = re.compile(r"!\d+")
_WIDENED = re.compile(r"\s*(%[\w.]+) = (?:sext|zext)(?: nneg)? i8 (%[\w.]+) to (i(?:16|32|64))")
# Library routines that take a character as an int and convert it straight back to a char, so the
# sign it was widened with cannot reach a result. {routine: which argument that is, counted from 0}
_CONVERTS_BACK = {
    "strchr": 1,
    "strrchr": 1,
    "index": 1,
    "rindex": 1,
    "memchr": 1,
    "memrchr": 1,
    "memset": 1,
    "memccpy": 2,
    "fputc": 0,
    "putc": 0,
    "putchar": 0,
    "ungetc": 0,
}


def _kept(body):
    """A function's lines without its debug records, which carry no behaviour."""
    return [line for line in body if not _DEBUG_RECORD.match(line)]


def _code(body):
    """A function's lines as they are compared: no debug records, and nothing that differs only on paper.

    The numbering of debug records shifts between the two compilations whenever the debug
    description of `char` does, so a function whose code is identical used to be reported. On a
    real library (tinyxml2) eight of ten reports were of that kind.
    """
    return [_METADATA.sub("!", _NOISE.sub("", line)) for line in _kept(body)]


def _arguments(text):
    """A call's arguments, split at the commas that are not inside brackets."""
    parts, depth, start = [], 0, 0
    for index, character in enumerate(text):
        depth += (character in "([{<") - (character in ")]}>")
        if character == "," and depth == 0:
            parts.append(text[start:index].strip())
            start = index + 1
    return parts + [text[start:].strip()]


def _same_either_way(text, name, widened, defined):
    """True when this one use of a widened char gives the same result whichever way it was widened."""
    compared = re.fullmatch(r"%[\w.]+ = icmp (?:eq|ne) i\d+ (\S+), (\S+)", text)
    if compared:
        other = compared[2] if compared[1] == name else compared[1]
        # Equal to an ASCII constant, or to another char widened the same way: the sign cannot matter.
        # (A constant of 128 or more, or a negative one such as EOF, is where the two ways disagree.)
        return (other.isdigit() and int(other) <= 127) or other in widened
    if re.fullmatch(r"%[\w.]+ = trunc(?: nuw| nsw)* i\d+ " + re.escape(name) + r" to i8", text):
        return True
    masked = re.fullmatch(r"%[\w.]+ = and i\d+ (\S+), (\S+)", text)
    if masked:
        other = masked[2] if masked[1] == name else masked[1]
        return other.isdigit() and int(other) <= 255
    called = re.search(r"\b(?:call|invoke)\b[^@]*@([\w.]+)\((.*)\)", text)
    if called and called[1] in _CONVERTS_BACK and called[1] not in defined:
        arguments = _arguments(called[2])
        position = _CONVERTS_BACK[called[1]]
        handed = [index for index, argument in enumerate(arguments) if argument.split()[-1:] == [name]]
        return handed == [position]
    return False


def _sign_cannot_reach_a_result(signed, unsigned, defined):
    """True when two compilations of a function differ only in how a char is widened to an int,
    and every use of the widened value gives the same result either way.

    The uses that do: equality with an ASCII constant, narrowing back to a char, keeping the low
    byte, and handing it to a C library routine that converts it back (`strchr`, `fputc` and the
    like), provided the project does not define that routine itself. Anything else (an ordered
    comparison, arithmetic, an array index, `tolower`, a call into the project) keeps the report.
    """
    one, other = _code(signed), _code(unsigned)
    if len(one) != len(other):
        return False
    widened = set()
    for first, second in zip(one, other):
        if first == second:
            continue
        here, there = _WIDENED.fullmatch(first), _WIDENED.fullmatch(second)
        if not (here and there and here.groups() == there.groups()):
            return False
        widened.add(here[1])
    for name in widened:
        used = re.compile(re.escape(name) + r"(?![\w.])")
        for line in one:
            text = line.strip()
            if used.search(text) and not text.startswith(name + " = "):
                if not _same_either_way(text, name, widened, defined):
                    return False
    return bool(widened)


# Following a widened char further than its first use. Last night's rule stops at the first use it
# does not know. On the trial libraries seven more reports were functions where the difference
# plainly dies: zlib's `update_keys` keeps only the low byte, picohttpparser's `decode_hex` gives
# the same answer for every byte, blast's table holds only small numbers, and `h2b` reads the char
# as a number only after checking it is a digit.
_BINARY = re.compile(
    r"(%[\w.]+) = (add|sub|mul|and|or|xor|shl|lshr|ashr)(?: nuw| nsw| exact| disjoint)* i(\d+) (\S+), (\S+)"
)
_CAST = re.compile(r"(%[\w.]+) = (trunc|zext|sext)(?: nuw| nsw| nneg)* i(\d+) (\S+) to i(\d+)")
_COMPARE = re.compile(r"(%[\w.]+) = icmp(?: samesign)? (eq|ne|ult|ule|ugt|uge|slt|sle|sgt|sge) i(\d+) (\S+), (\S+)")
_SELECT = re.compile(r"(%[\w.]+) = select i1 (\S+), i(\d+) (\S+), i\d+ (\S+)")
_PHI = re.compile(r"(%[\w.]+) = phi i(\d+) (.*)")
_INCOMING = re.compile(r"\[ (\S+), %([\w.$-]+) \]")
_LABEL = re.compile(r"([\w.$-]+):(?:\s*; preds = (.*))?")
_VALUE = re.compile(r"%[\w.]+")
_CALLED = re.compile(r"\b(?:call|invoke)\b[^@]*?(\S+) @([\w.$]+)\((.*)\)")
_FOLLOWED = 3  # how many of the project's own functions deep a char is followed
_STEPS = 4096  # how many lines of one function are worked through for one value before giving up


def _ones(width):
    return (1 << width) - 1


def _number(text, width):
    """A whole number written in the compiler's text, as `width` bits, or None when it is not one."""
    if text in ("true", "false"):
        return int(text == "true")
    return int(text) & _ones(width) if re.fullmatch(r"-?\d+", text) else None


def _as_signed(value, width):
    return value - (1 << width) if value >> (width - 1) else value


def _applied(operation, width, left, right):
    """What the operation gives for two known numbers of `width` bits, or None when it has no defined answer."""
    if operation in ("shl", "lshr", "ashr"):
        if right >= width:
            return None
        if operation == "shl":
            return (left << right) & _ones(width)
        return ((left if operation == "lshr" else _as_signed(left, width)) >> right) & _ones(width)
    if operation == "add":
        return (left + right) & _ones(width)
    if operation == "sub":
        return (left - right) & _ones(width)
    if operation == "mul":
        return (left * right) & _ones(width)
    return {"and": left & right, "or": left | right, "xor": left ^ right}[operation]


def _compared(predicate, width, left, right):
    """1 when the comparison holds for two known numbers of `width` bits, else 0."""
    if predicate[0] == "s":
        left, right = _as_signed(left, width), _as_signed(right, width)
    return int(
        {
            "eq": left == right,
            "ne": left != right,
            "lt": left < right,
            "le": left <= right,
            "gt": left > right,
            "ge": left >= right,
        }[predicate[-2:]]
    )


def _cast(kind, width, to, value):
    if kind == "sext":
        return _as_signed(value, width) & _ones(to)
    return value & _ones(to)


def _upward(bits, width):
    """Every bit from the lowest one set upward: where a sum or a product can differ when its parts differ there."""
    return _ones(width) & ~((bits & -bits) - 1) if bits else 0


def _layout(lines):
    """For a function's lines: the block each line is in, each block's predecessors, each block's last line,
    and the line that defines each value. The first block has no label and is filed under None."""
    block_of, before, last, defined, here = [], {}, {}, {}, None
    for line in lines:
        text = line.strip()
        label = _LABEL.fullmatch(text)
        if label:
            here = label[1]
            before[here] = [name.strip().lstrip("%") for name in (label[2] or "").split(",") if name.strip()]
        elif text:
            last[here] = text
            if re.match(r"%[\w.]+ = ", text):
                defined[text.split(" = ", 1)[0]] = text
        block_of.append(here)
    return block_of, before, last, defined


def _only_ascii_passes(test, source, wanted, defined):
    """True when this test on the char itself comes out as `wanted` only for an ASCII value.

    `if (c >= '0' && c <= '9') n = n * 16 + c - '0';` reads the char as a number, but only when it is
    a digit, and a digit is the same number either way. The test is tried on all 256 values.
    """
    found = _COMPARE.fullmatch(defined.get(test, ""))
    if not found or found[3] != "8":
        return False
    constant, moved_by = _number(found[5], 8), 0
    if found[4] != source:
        moved = _BINARY.fullmatch(defined.get(found[4], ""))
        if not moved or moved[2] != "add" or moved[3] != "8" or moved[4] != source:
            return False
        moved_by = _number(moved[5], 8)
    if constant is None or moved_by is None:
        return False
    return all(byte < 128 for byte in range(256) if _compared(found[2], 8, (byte + moved_by) & 255, constant) == wanted)


def _only_ascii_gets_here(label, source, before, last, defined):
    """True when this block is entered only through a branch on a test that only an ASCII value passes."""
    if label is None or len(before.get(label, [])) != 1:
        return False
    came_from = before[label][0]
    branch = last.get(came_from if came_from in before else None, "")
    taken = re.fullmatch(r"br i1 (%[\w.]+), label %([\w.$-]+), label %([\w.$-]+)", branch)
    if not taken or (taken[2] == label) == (taken[3] == label):
        return False
    return _only_ascii_passes(taken[1], source, int(taken[2] == label), defined)


def _works_out_to(lines, parameter, value):
    """What a function of one number returns for this value, worked out from its lines and never run.

    Only whole-number arithmetic, comparisons and branches are understood. Anything else (memory,
    a call, a loop that does not end in time) gives None, and the caller then clears nothing.
    """
    labels = {m[1]: index for index, line in enumerate(lines) for m in [_LABEL.fullmatch(line.strip())] if m}
    known = {parameter: value}

    def of(text, width):
        return known[text] if text in known else _number(text, width)

    def enter(label, came_from):
        """The first line after the block's opening choices, with those choices made, or None."""
        if label not in labels:
            return None
        index, chosen = labels[label] + 1, {}
        while index < len(lines):
            choice = _PHI.fullmatch(lines[index].strip())
            if not choice:
                break
            picked = [
                v
                for v, block in _INCOMING.findall(choice[3])
                if block == came_from or (came_from is None and block not in labels)
            ]
            if len(picked) != 1 or of(picked[0], int(choice[2])) is None:
                return None
            chosen[choice[1]] = of(picked[0], int(choice[2]))
            index += 1
        known.update(chosen)  # all at once: one choice may name another made in the same place
        return index

    index, here = 0, None
    for _ in range(_STEPS):
        if index is None or index >= len(lines):
            return None
        text = lines[index].strip()
        index += 1
        if not text:
            continue
        found = _BINARY.fullmatch(text)
        if found:
            width = int(found[3])
            left, right = of(found[4], width), of(found[5], width)
            answer = None if left is None or right is None else _applied(found[2], width, left, right)
            if answer is None:
                return None
            known[found[1]] = answer
            continue
        found = _CAST.fullmatch(text)
        if found:
            inner = of(found[4], int(found[3]))
            if inner is None:
                return None
            known[found[1]] = _cast(found[2], int(found[3]), int(found[5]), inner)
            continue
        found = _COMPARE.fullmatch(text)
        if found:
            width = int(found[3])
            left, right = of(found[4], width), of(found[5], width)
            if left is None or right is None:
                return None
            known[found[1]] = _compared(found[2], width, left, right)
            continue
        found = _SELECT.fullmatch(text)
        if found:
            which, width = of(found[2], 1), int(found[3])
            answer = None if which is None else of(found[4] if which else found[5], width)
            if answer is None:
                return None
            known[found[1]] = answer
            continue
        found = re.fullmatch(r"br label %([\w.$-]+)", text)
        if found:
            index, here = enter(found[1], here), found[1]
            continue
        found = re.fullmatch(r"br i1 (\S+), label %([\w.$-]+), label %([\w.$-]+)", text)
        if found:
            which = of(found[1], 1)
            if which is None:
                return None
            target = found[2] if which else found[3]
            index, here = enter(target, here), target
            continue
        found = re.fullmatch(r"ret i(\d+) (\S+)", text)
        if found:
            return of(found[2], int(found[1]))
        return "nothing" if text == "ret void" else None
    return None


def _module(signed_text, unsigned_text):
    """What following a char needs to know about the whole file: its functions both ways, the names of
    each function's parameters, and its tables of constant small numbers."""
    parameters, tables = {}, {}
    for line in signed_text.splitlines():
        start = re.match(r'define (.*?)@("[^"]+"|[\w.$]+)\(', line)
        if start and not re.search(r"\b(?:weak|linkonce|available_externally)\b", start[1]):
            depth, end = 1, start.end()
            while end < len(line) and depth:
                depth += (line[end] == "(") - (line[end] == ")")
                end += 1
            inside = line[start.end() : end - 1].strip()
            names = [part.split()[-1] for part in _arguments(inside)] if inside else []
            if all(_VALUE.fullmatch(name) for name in names):  # a function taking "..." is left out
                parameters[start[2].strip('"')] = names
        table = re.match(
            r'@([\w.$]+) = (?:private|internal)\b.*?\bconstant \[\d+ x i8\] (zeroinitializer|c"((?:[^"\\]|\\[0-9A-Fa-f]{2})*)")',
            line,
        )
        if table:
            text = table[3] or ""
            tables[table[1]] = [
                int(code, 16) if code else ord(plain) for code, plain in re.findall(r"\\([0-9A-Fa-f]{2})|(.)", text)
            ]
    return dict(
        one={name: _code(body) for name, body in _functions(signed_text).items()},
        other={name: _code(body) for name, body in _functions(unsigned_text).items()},
        parameters=parameters,
        tables=tables,
    )


def _from_a_table_of_small_numbers(source, defined, tables):
    """True when the char is read from a constant table in which every entry is below 128."""
    read = re.fullmatch(r"%[\w.]+ = load i8, ptr (%[\w.]+)(?:, align \d+)?", defined.get(source, ""))
    place = read and re.fullmatch(
        r"%[\w.]+ = getelementptr inbounds(?: nuw)? \[\d+ x i8\], ptr @([\w.$]+), i64 0, i64 \S+",
        defined.get(read[1], ""),
    )
    return bool(place) and place[1] in tables and all(entry < 128 for entry in tables[place[1]])


_Differs = namedtuple("_Differs", "bits numbers width origin chars")
# bits: the bits that can differ between the two compilations. numbers: for a value worked out from
# one char and constants alone, its number each way for every byte from 128 to 255, else None.
# origin: the char those numbers are worked out from. chars: every widened char the difference comes from.
_SAME = _Differs(0, None, 0, None, frozenset())


def _part(state, text, width):
    """An operand: how it differs between the two compilations, and its plain number when it is a constant."""
    return (state[text], None) if text in state else (_SAME, _number(text, width))


def _each_way(operation, width, left, right):
    """The numbers of an operation each way for every byte, or None when they cannot be worked out."""
    (one, plain), (other, number) = left, right
    if not (one.numbers or plain is not None) or not (other.numbers or number is not None):
        return None
    if one.numbers and other.numbers and one.origin != other.origin:
        return None  # worked out from two different chars: their bytes are not the same byte
    answers = [
        tuple(
            operation(
                width,
                one.numbers[index][way] if one.numbers else plain,
                other.numbers[index][way] if other.numbers else number,
            )
            for way in (0, 1)
        )
        for index in range(128)
    ]
    return None if any(None in pair for pair in answers) else answers


def _bits_after(kind, width, one, other, plain, number):
    """The bits of an operation's result that can differ, when its numbers cannot be worked out. None: not safe."""
    if kind in ("shl", "lshr", "ashr"):
        if other.bits:
            return None  # the amount shifted by differs
        if kind == "shl":
            known = number is not None and number < width
            return (one.bits << number) & _ones(width) if known else _upward(one.bits, width)
        if number is None or number >= width:
            return _ones(width)
        bits = one.bits >> number
        if kind == "ashr" and one.bits >> (width - 1):
            bits |= _ones(width) & ~(_ones(width) >> number)
        return bits
    if kind in ("add", "sub", "mul"):
        return _upward(one.bits | other.bits, width)
    bits = one.bits | other.bits
    for constant in (plain, number):
        if constant is not None and kind != "xor":
            bits &= constant if kind == "and" else ~constant
    return bits


_NOT_ARITHMETIC = object()


def _carried_by_arithmetic(text, state, sources, defined):
    """What a line of arithmetic, comparison or choosing passes on: a _Differs for its result,
    ("returned", bits), None when it cannot be followed, or _NOT_ARITHMETIC when it is another kind of line."""
    found = _BINARY.fullmatch(text)
    if found:
        kind, width = found[2], int(found[3])
        left, right = _part(state, found[4], width), _part(state, found[5], width)
        (one, plain), (other, number) = left, right
        numbers = _each_way(lambda w, x, y: _applied(kind, w, x, y), width, left, right)
        if numbers:
            bits = 0
            for first, second in numbers:
                bits |= first ^ second
            return _Differs(bits, numbers, width, one.origin or other.origin, one.chars | other.chars)
        bits = _bits_after(kind, width, one, other, plain, number)
        return None if bits is None else _Differs(bits, None, width, None, one.chars | other.chars)
    found = _CAST.fullmatch(text)
    if found:
        kind, width, to = found[2], int(found[3]), int(found[5])
        inner = _part(state, found[4], width)[0]
        bits, numbers = inner.bits, inner.numbers
        if numbers:
            numbers = [(_cast(kind, width, to, first), _cast(kind, width, to, second)) for first, second in numbers]
        if kind == "sext" and bits >> (width - 1):
            bits |= _ones(to) & ~_ones(width)
        return _Differs(bits & _ones(to), numbers, to, inner.origin, inner.chars)
    found = _COMPARE.fullmatch(text)
    if found:
        width = int(found[3])
        left, right = _part(state, found[4], width), _part(state, found[5], width)
        if sources and found[2] in ("eq", "ne") and found[4] in sources and found[5] in sources:
            return _SAME  # two chars widened the same way are equal or not, whichever way that is
        numbers = _each_way(lambda w, x, y: _compared(found[2], w, x, y), width, left, right)
        if not numbers:
            return None
        differs = int(any(first != second for first, second in numbers))
        return _Differs(differs, numbers, 1, left[0].origin or right[0].origin, left[0].chars | right[0].chars)
    found = _SELECT.fullmatch(text)
    if found:
        if found[2] in state:
            return None  # which value is chosen differs
        width, bits, chars = int(found[3]), 0, frozenset()
        for value, wanted in ((found[4], 1), (found[5], 0)):
            chosen = _part(state, value, width)[0]
            # Chosen only when a test that only an ASCII character passes has passed: the same either way.
            safe = bool(sources and chosen.chars) and all(
                char in sources and _only_ascii_passes(found[2], sources[char], wanted, defined)
                for char in chosen.chars
            )
            if not safe:
                bits, chars = bits | chosen.bits, chars | chosen.chars
        return _Differs(bits, None, width, None, chars)
    found = _PHI.fullmatch(text)
    if found:
        width, bits, chars = int(found[2]), 0, frozenset()
        for value, _ in _INCOMING.findall(found[3]):
            bits, chars = bits | _part(state, value, width)[0].bits, chars | _part(state, value, width)[0].chars
        return _Differs(bits, None, width, None, chars)
    found = re.fullmatch(r"ret i(\d+) (\S+)", text)
    if found:
        return "returned", _part(state, found[2], int(found[1]))[0].bits
    return _NOT_ARITHMETIC


def _carried_into_a_call(text, result, state, module, depth):
    """What a call passes on when it is handed a value that differs: _SAME, a _Differs for what it
    hands back, or None when it cannot be followed."""
    body = text.split(" = ", 1)[1] if result else text
    found = _CALLED.search(body)
    if not found:
        return None
    handed = _arguments(found[3])
    places = [index for index, given in enumerate(handed) if given.split()[-1:] and given.split()[-1] in state]
    if len(places) != sum(1 for name in _VALUE.findall(body) if name in state):
        return None  # the value is used somewhere other than as a whole argument
    name = found[2]
    if name in _CONVERTS_BACK and name not in module["one"]:
        only_low_byte = all(state[handed[place].split()[-1]].bits & 255 == 0 for place in places)
        return _SAME if places == [_CONVERTS_BACK[name]] and only_low_byte else None
    names = module["parameters"].get(name)
    if (
        names is None
        or len(names) != len(handed)
        or depth >= _FOLLOWED
        or name not in module["other"]
        or module["one"][name] != module["other"][name]
    ):
        return None
    inside, chars = {}, frozenset()
    for place in places:
        kind, value = handed[place].split()[0], handed[place].split()[-1]
        if not re.fullmatch(r"i\d+", kind) or int(kind[1:]) != state[value].width:
            return None
        inside[names[place]] = state[value]
        chars |= state[value].chars
    code = module["one"][name]
    if len(names) == 1 and inside[names[0]].numbers:
        answers = [
            (_works_out_to(code, names[0], first), _works_out_to(code, names[0], second))
            for first, second in inside[names[0]].numbers
        ]
        if all(first is not None and first == second for first, second in answers):
            return _SAME  # the function gives the same answer for every byte, either way
    back = _bits_that_reach_the_return(code, inside, module, depth + 1)
    if back is None:
        return None
    if not back or not result:
        return _SAME
    kind = found[1]
    return _Differs(back, None, int(kind[1:]), None, chars) if re.fullmatch(r"i\d+", kind) else None


def _bits_that_reach_the_return(lines, start, module, depth=0, sources=None):
    """Follow values that differ between the two compilations through a function's lines.

    `start` is {value: _Differs}. Returns the bits of the returned value that can differ (0 when
    none can), or None when the difference reaches something this cannot show to be safe: memory,
    a branch, an ordered comparison of unknown numbers, a call it cannot follow.

    Two ways of knowing are used. Where a value is worked out from one char and constants alone,
    both numbers are worked out for every byte and compared (`c - '0' < 10` is false both ways).
    Elsewhere only the bits that can differ are tracked (`(key ^ c) & 0xff` keeps none of them).
    `sources` is given for the function first looked at only: {widened value: the char it widens}.
    """
    block_of, before, last, defined = _layout(lines)
    state, returned = dict(start), 0
    for _ in range(64):  # the bits only grow, so this settles; a loop in the code can need more than one pass
        was, had = dict(state), returned
        for index, line in enumerate(lines):
            text = line.strip()
            if not text or _LABEL.fullmatch(text):
                continue
            result = text.split(" = ", 1)[0] if re.match(r"%[\w.]+ = ", text) else None
            if result in start:
                continue
            used = [name for name in _VALUE.findall(text.split(" = ", 1)[1] if result else text) if name in state]
            if not used:
                continue
            if sources and all(
                name in sources and _only_ascii_gets_here(block_of[index], sources[name], before, last, defined)
                for name in used
            ):
                continue  # reached only after a test that only an ASCII character passes
            outcome = _carried_by_arithmetic(text, state, sources, defined)
            if outcome is _NOT_ARITHMETIC:
                outcome = _carried_into_a_call(text, result, state, module, depth)
            if outcome is None:
                return None
            if isinstance(outcome, tuple) and outcome[0] == "returned":
                returned |= outcome[1]
            elif outcome.bits:
                if result is None:
                    return None
                if result in state:
                    earlier = state[result]
                    same = outcome.numbers == earlier.numbers
                    outcome = _Differs(
                        outcome.bits | earlier.bits,
                        outcome.numbers if same else None,
                        outcome.width,
                        outcome.origin if same else None,
                        outcome.chars | earlier.chars,
                    )
                state[result] = outcome
        if state == was and returned == had:
            return returned
    return None


def _difference_dies_out(signed, unsigned, module):
    """True when two compilations of a function differ only in how a char is widened, and following the
    widened value shows the difference never reaches memory, a branch, the return value or a call that
    could use it. See `_bits_that_reach_the_return` for how it is followed."""
    one, other = _code(signed), _code(unsigned)
    if len(one) != len(other):
        return False
    defined = _layout(one)[3]
    start, sources, differing = {}, {}, 0
    for first, second in zip(one, other):
        if first == second:
            continue
        here, there = _WIDENED.fullmatch(first), _WIDENED.fullmatch(second)
        if not (here and there and here.groups() == there.groups()):
            return False
        differing += 1
        name, source, width = here[1], here[2], int(here[3][1:])
        if _from_a_table_of_small_numbers(source, defined, module["tables"]):
            continue
        numbers = [((byte - 256) & _ones(width), byte) for byte in range(128, 256)]
        start[name] = _Differs(_ones(width) & ~255, numbers, width, name, frozenset([name]))
        sources[name] = source
    if not differing:
        return False
    return not start or _bits_that_reach_the_return(one, start, module, 0, sources) == 0


def _called_and_shaped_differently(bodies, module, most=32):
    """The project's own functions these bodies call, directly or through each other, that came out
    differently in the two compilations. An empty list when there are none, or more than `most`."""
    if module is None:
        return []
    found, waiting = [], [_code(body) for body in bodies]
    while waiting:
        for line in waiting.pop():
            called = _CALLED.search(line)
            name = called and called[2]
            if name and name in module["parameters"] and name in module["other"] and name not in found:
                found.append(name)
                waiting.append(module["one"][name])
    shaped = [name for name in found if module["one"][name] != module["other"][name]]
    return shaped if len(shaped) <= most else []


def _with_addresses_taken(both_ways, root, name, displays):
    """The file compiled again both ways with the address of each named function taken.

    A function only this file calls is shaped by the optimiser around how it is called: zlib's
    `update_keys` came out as `(c ^ k) & 255` one way and `(k & 255) ^ c` the other, each right
    only for its own caller. Taking the address stops that, so the function reads the same both
    ways and can be followed. Compiled, never run.
    """
    probe = root / (name + ".probe" + Path(name).suffix)
    text = ['#include "%s"' % Path(name).name]
    text += ["void *portsmith_keep_%d = (void *)%s;" % (index, display) for index, display in enumerate(displays)]
    try:
        probe.write_text("\n".join(text) + "\n", encoding="utf-8")
        return both_ways(probe.relative_to(root).as_posix(), "-O1", "-fno-inline")
    finally:
        probe.unlink(missing_ok=True)


def _followed_to_the_end(unsettled, still, optimised, programs, differing, compile_again):
    """Set aside the functions still unsettled whose difference dies when the widened char is followed.

    They are removed from `unsettled`; the number removed is returned. Nothing is set aside when the
    optimised compile failed: an unconfirmed finding stays a finding.
    """
    if len(optimised) != 2 or not any(function in still for function in unsettled):
        return 0
    module, count = _module(*optimised), 0
    for function in [f for f in unsettled if f in still]:
        if _difference_dies_out(*still[function], module):
            count += 1
            del unsettled[function]
    # What is left may call a function of the project's that the optimiser shaped differently each way.
    shaped = _called_and_shaped_differently([still[f][0] for f in unsettled if f in still], module)
    displays = [programs[called][0] for called in shaped if called in programs]
    general = compile_again(displays) if displays and len(displays) == len(shaped) else []
    if len(general) == 2:
        again, whole = differing(general), _module(*general)
        for function in [f for f in unsettled if f in again]:
            if _difference_dies_out(*again[function], whole):
                count += 1
                del unsettled[function]
    return count


def _say_what_was_set_aside(report, same_in_every_use, same_when_followed):
    """Each is written only when it set something aside, so an analysis it did not touch reads as before."""
    if same_in_every_use:
        report["same_in_every_use"] = same_in_every_use
        report["method"] += (
            " A function was also set aside when the two versions differed only in how a char is widened and "
            "every use of the widened value gives the same result either way (equality with an ASCII constant, "
            "or a C library routine that converts it back to a char)."
        )
    if same_when_followed:
        report["same_when_followed"] = same_when_followed
        report["method"] += (
            " A function was also set aside when following the widened char showed the difference cannot reach a "
            "result: every byte from 128 to 255 gives the same answer either way, only the low byte is kept, the "
            "char comes from a constant table of numbers below 128, or it is read as a number only after a test "
            "that only an ASCII character passes. The project's own functions are followed up to three deep."
        )


def _search_list(compiler):
    """The folders this computer's compiler searches for its own headers, by the names it uses for them.

    A name can go through a link: on a Mac, "MacOSX.sdk" is a link to the SDK of one version. The compiler
    looks a header up by the name here, so the list of folders it is told exist has to have this name too.
    """
    try:
        _, _, text = capture(
            [compiler, "-E", "-x", "c++", "-", "-v"], stdin=b"", seconds=5, limit=65536, env=compiler_environment()
        )
    except (ValueError, OSError):
        return []
    written, listing = [], False
    for line in text.decode("utf-8", "replace").splitlines():
        if line.startswith("#include <...> search starts here"):
            listing = True
        elif line.startswith("End of search list"):
            break
        elif listing and line.strip():
            written.append(Path(line.strip().replace(" (framework directory)", "")))
    return written


def _system_include_roots(compiler):
    """The folders this computer's compiler searches for its own headers, with every link followed."""
    return [path.resolve() for path in _search_list(compiler)]


def _functions(ir):
    """Split the compiler's intermediate text into {function: [its lines]}."""
    found, current = {}, None
    for line in ir.splitlines():
        start = re.match(r'define .*?@("[^"]+"|[\w.$]+)\(', line)
        if start:
            current = start[1].strip('"')
            found[current] = []
        elif line == "}":
            current = None
        elif current is not None:
            found[current].append(line)
    return found


def _one_integer_parameter(ir, function):
    """True when the function takes exactly one argument and it is a whole number (char, int and the like)."""
    found = re.search(r'^define [^@]*@"?' + re.escape(function) + r'"?\(([^)]*)\)', ir, re.M)
    return bool(found) and re.fullmatch(r"i(8|16|32|64)\b[^,]*", found[1].strip()) is not None


def _debug_records(ir):
    lines = {m[1]: int(m[2]) for m in re.finditer(r"^!(\d+) = !DILocation\(line: (\d+)", ir, re.M)}
    # A file inside the folder the compiler ran in is recorded by its relative name plus that folder.
    files = {}
    for m in re.finditer(r'^!(\d+) = !DIFile\(filename: "([^"]*)", directory: "([^"]*)"', ir, re.M):
        # Clang writes each backslash twice here. A name can be one that the uploaded file chose.
        name, folder = (text.replace("\\\\", "\\") for text in (m[2], m[3]))
        files[m[1]] = "" if far(name, (folder,)) else str(Path(folder) / name)
    programs = {}
    for m in re.finditer(r"^!\d+ = distinct !DISubprogram\((.*)$", ir, re.M):
        name, linkage = re.search(r'\bname: "([^"]*)"', m[1]), re.search(r'linkageName: "([^"]*)"', m[1])
        file, line = re.search(r"\bfile: !(\d+)", m[1]), re.search(r"\bline: (\d+)", m[1])
        if name and file and line:
            programs[(linkage or name)[1]] = (name[1], files.get(file[1], ""), int(line[1]))
    return lines, programs


def _side_by_side(work, names):
    """Run `work(name)` for every name, a few at a time, and return the results in the order given.

    Each piece of work starts its own compiler process, so they do not wait for each other.
    """
    names = list(names)
    if len(names) < 2:
        return [work(name) for name in names]
    with ThreadPoolExecutor(max_workers=min(4, os.cpu_count() or 2)) as pool:
        return list(pool.map(work, names))


def char_signedness(compiler, root, units, target, *, cancel=None, folders=(), reachable=None, only=None):
    """Functions in the uploaded files whose behaviour depends on whether plain char is signed.

    Each file is compiled twice, once each way, and the two results compared function by function.
    Many functions differ only on paper: `c == '#'` reads a char as a number, but gives the same
    answer either way. So a function that differs is compiled twice more with the optimiser on. The
    optimiser removes differences that cannot affect the result; a function that then comes out
    the same both ways is dropped. What remains depends on the sign for real.
    """
    report = dict(
        method="Each file was compiled twice without being run, once with plain char signed and once unsigned. "
        "The functions listed produced different code even after the compiler's optimiser had removed "
        "differences that cannot change a result, and, where a function takes a single number, after trying "
        "every value above 127.",
        target_plain_char="unsigned" if (target.get("os"), target.get("cpu")) in UNSIGNED_CHAR_TARGETS else "signed",
        checked_files=[],
        skipped_files=[],
        functions=[],
        same_after_optimising=0,
        same_for_every_value=0,
    )
    roots = _system_include_roots(compiler)
    listed = only(root, *_search_list(compiler), *roots) if only else []

    def one_way(name, flag, level):
        """The file's code compiled with this meaning of plain char, or None when it cannot be compiled."""
        argv = [
            compiler,
            "-S",
            "-emit-llvm",
            *level,
            "-g",
            "-o",
            "-",
            flag,
            "-H",
            "-w",
            "-fno-crash-diagnostics",
            "-fno-modules",
            "-fno-implicit-modules",
            "-ferror-limit=1",
            "-fno-color-diagnostics",
            "-x",
            "c" if name.endswith(".c") else "c++",
            "-std=c17" if name.endswith(".c") else "-std=c++17",
            *compiler_switches(),
            *listed,
            "-I",
            str(root),
            *_search(root, folders),
            str(root / name),
        ]
        try:
            code, out, err = capture(
                argv, seconds=20, limit=6 * 1048576, env=compiler_environment(), cwd=root, cancel=cancel
            )
            _opened_only_project_files(err, root, roots, _checked(reachable, name))
        except (ValueError, OSError):
            return None
        return None if code else out.decode("utf-8", "replace")

    def both_ways(name, *level):
        """The file's code with plain char signed, then unsigned. An empty list when it cannot be compiled.

        The two compiles do not depend on each other, so they run at the same time.
        """
        with ThreadPoolExecutor(max_workers=2) as pool:
            versions = list(pool.map(lambda flag: one_way(name, flag, level), ("-fsigned-char", "-funsigned-char")))
        return [] if None in versions else versions

    def differing(versions):
        """{function: (signed body, unsigned body)} for functions whose two bodies are not the same."""
        signed, unsigned = _functions(versions[0]), _functions(versions[1])
        found = {}
        for function, body in signed.items():
            other = unsigned.get(function)
            if other is not None and _code(body) != _code(other):
                found[function] = (body, other)
        return found

    def same_for_every_high_value(name, functions):
        """Of these one-number functions, the ones that do the same thing for every value above 127.

        Signed and unsigned char only disagree about values above 127. For each function a tiny
        caller is written per value, `f(128)` to `f(255)`, and compiled both ways with the function
        folded into it. If all 128 callers come out identical both ways, the sign changes nothing.
        The callers are compiled, never run.
        """
        if not functions:
            return []
        probe = root / (name + ".probe" + Path(name).suffix)
        text = ['#include "%s"' % Path(name).name]
        for index, display in enumerate(functions.values()):
            for value in range(128, 256):
                call = "%s(%d)" % (display, value)
                text.append("__typeof__(%s) portsmith_probe_%d_%d(void) { return %s; }" % (call, index, value, call))
        try:
            probe.write_text("\n".join(text) + "\n", encoding="utf-8")
            compiled = both_ways(probe.relative_to(root).as_posix(), "-O2", "-mllvm", "-inline-threshold=100000")
        finally:
            probe.unlink(missing_ok=True)
        if len(compiled) != 2:
            return []  # the callers did not compile (an overloaded or namespaced function): nothing is cleared
        signed, unsigned = _functions(compiled[0]), _functions(compiled[1])
        same = []
        for index, function in enumerate(functions):
            mark = "portsmith_probe_%d_" % index
            callers = [n for n in signed if mark in n]
            folded_in = not any(
                "@" + function in line or '@"' + function in line for n in callers for line in signed[n]
            )
            identical = all(n in unsigned and _code(signed[n]) == _code(unsigned[n]) for n in callers)
            if len(callers) == 128 and folded_in and identical:
                same.append(function)
        return same

    def compile_twice(name):
        return name, both_ways(name, "-O0")

    same_in_every_use = same_when_followed = 0

    for name, versions in _side_by_side(compile_twice, units):
        if len(versions) != 2:
            report["skipped_files"].append(name)  # needs headers this computer does not have
            continue
        report["checked_files"].append(name)
        line_of, programs = _debug_records(versions[0])
        candidates = {}
        for function, (body, other) in differing(versions).items():
            display, file, declared = programs.get(function, (function, "", 0))
            inside = reported(file, (root,)) if file else None
            if inside and root in inside.parents:  # only functions written in the uploaded files
                candidates[function] = (body, other, display, inside, declared)
        if not candidates:
            continue
        # Functions are kept apart (no inlining) so each one can be judged on its own. If the
        # optimised compile fails, nothing is dropped: an unconfirmed finding stays a finding.
        optimised = both_ways(name, "-O1", "-fno-inline")
        still = differing(optimised) if len(optimised) == 2 else candidates
        present = _functions(optimised[0]) if len(optimised) == 2 else candidates
        unsettled = {}
        for function, found in candidates.items():
            if function in present and function not in still:
                report["same_after_optimising"] += 1
            else:
                unsettled[function] = found
        # A char that is only handed on to something that converts it back needs no further compiling.
        if len(optimised) == 2:
            for function in [f for f in unsettled if f in still]:
                if _sign_cannot_reach_a_result(*still[function], set(present)):
                    same_in_every_use += 1
                    del unsettled[function]
        takes_one_number = {
            function: found[2] for function, found in unsettled.items() if _one_integer_parameter(versions[0], function)
        }
        for function in same_for_every_high_value(name, takes_one_number):
            report["same_for_every_value"] += 1
            del unsettled[function]
        # Last, so that whatever the steps above set aside reads as before: follow the char through what is left.
        again = partial(_with_addresses_taken, both_ways, root, name)
        same_when_followed += _followed_to_the_end(unsettled, still, optimised, programs, differing, again)
        for body, other, display, inside, declared in unsettled.values():
            plain, plain_other, body = _code(body), _code(other), _kept(body)
            where = (
                sorted(
                    {
                        line_of[m[1]]
                        for a, b, raw in zip(plain, plain_other, body)
                        if a != b
                        for m in [re.search(r"!dbg !(\d+)", raw)]
                        if m and m[1] in line_of
                    }
                )
                if len(plain) == len(plain_other)
                else []
            )
            report["functions"].append(
                dict(
                    path=inside.relative_to(root).as_posix(),
                    function=display,
                    line=where[0] if where else declared,
                    lines=where[:12],
                )
            )
    report["functions"].sort(key=lambda f: (f["path"], f["line"]))
    del report["functions"][40:]
    _say_what_was_set_aside(report, same_in_every_use, same_when_followed)
    return report


BUG_CHECKERS = "core,cplusplus,deadcode,unix,security.insecureAPI.UncheckedReturn,optin.portability"
_BUG_LINE = re.compile(
    r"^(?P<file>.+?):(?P<line>\d+):\d+: warning: (?P<text>.+?)(?: \[(?P<checker>[A-Za-z0-9_.,-]+)\])?$"
)


def _bug_check_limits(system=os.name):
    """How long the bug check may take: (seconds for one file, seconds after which no file is started).

    Visual Studio's C++ headers are large and slow to follow. On GitHub's Windows machine a file of
    our own example was not read within 20 seconds, so Windows gets longer. A file that still takes
    too long is reported as not read.
    """
    return (60, 120) if system == "nt" else (20, 45)


def bug_check(compiler, root, units, *, cancel=None, seconds=None, folders=(), reachable=None, only=None):
    """Likely bugs in the uploaded files, found by the checker built into clang. Nothing is run.

    The checker follows each function's possible paths and reports things such as reading through
    a null pointer, using a value that was never set, dividing by zero, and memory that is never
    freed. It needs this computer's own standard headers; a file it cannot read is skipped.
    """
    report = dict(
        method="Each file was read by clang's built-in bug checker (the Clang Static Analyzer). "
        "It follows the code's possible paths without running the program.",
        checkers=BUG_CHECKERS.split(","),
        checked_files=[],
        skipped_files=[],
        findings=[],
    )
    roots = _system_include_roots(compiler)
    listed = only(root, *_search_list(compiler), *roots) if only else []
    for_one_file, for_all = _bug_check_limits()
    stop_at = time.monotonic() + (for_all if seconds is None else seconds)

    def read_one(name):
        """(file, findings) for one file, or (file, None) when it could not be read in full or in time."""
        if time.monotonic() > stop_at:
            return name, None
        argv = [
            compiler,
            "--analyze",
            "-Xclang",
            "-analyzer-output=text",
            "-Xclang",
            "-analyzer-checker=" + BUG_CHECKERS,
            "-o",
            os.devnull,
            "-H",
            "-w",
            "-fno-crash-diagnostics",
            "-fno-modules",
            "-fno-implicit-modules",
            "-fno-color-diagnostics",
            "-x",
            "c" if name.endswith(".c") else "c++",
            "-std=c17" if name.endswith(".c") else "-std=c++17",
            *compiler_switches(),
            *listed,
            "-I",
            str(root),
            *_search(root, folders),
            str(root / name),
        ]
        try:
            code, _, err = capture(
                argv, seconds=for_one_file, limit=262144, env=compiler_environment(), cwd=root, cancel=cancel
            )
            _opened_only_project_files(err, root, roots, _checked(reachable, name))
        except (ValueError, OSError):
            return name, None
        if code:
            return name, None
        findings = []
        for line in err.decode("utf-8", "replace").splitlines():
            found = _BUG_LINE.match(line)
            if not found:
                continue
            inside = reported(found["file"], (root,))
            if inside is None or root not in inside.parents:
                continue  # only what is written in the uploaded files
            findings.append(
                dict(
                    path=inside.relative_to(root).as_posix(),
                    line=int(found["line"]),
                    checker=found["checker"] or "",
                    message=found["text"][:400],
                )
            )
        return name, findings

    for name, findings in _side_by_side(read_one, units):
        if findings is None:
            report["skipped_files"].append(name)
            continue
        report["checked_files"].append(name)
        report["findings"].extend(f for f in findings if f not in report["findings"])
    report["findings"].sort(key=lambda f: (f["path"], f["line"]))
    del report["findings"][40:]
    return report


def _says_the_same(earlier, row):
    """Whether a message from reading the file as the target alone is the one a new row explains."""
    words = re.sub(r" \[-W[^\]]*\]$", "", earlier["message"])
    if words and "Clang says: %s." % words.rstrip(".") in row["message"]:
        return True
    name = re.match(r"(?:use of unknown builtin|call to undeclared (?:library )?function) ('[^']+')", words)
    return bool(name) and row["kind"] in ("function", "built-in") and name[1] in row["message"]


def _each_once(earlier, rows):
    """(earlier findings, new findings), with each problem listed once.

    Reading a file as the target alone can give the same message for the same line, without saying why
    it matters, so the new one is kept. If it was an error it still is one. A message in a header
    comes once for every file that includes it, and those are the same finding.
    """
    new = {}
    for row in rows:
        new.setdefault((row["path"], row["line"]), []).append([row, "warning"])
    kept = []
    for finding in earlier:
        same = None
        if finding["id"].startswith("local-"):
            places = new.get((finding["path"], finding.get("line")), [])
            same = next((pair for pair in places if _says_the_same(finding, pair[0])), None)
        if same and "error" in finding["severity"]:
            same[1] = "error"
        if not same:
            kept.append(finding)
    listed = [
        dict(
            id="platform-" + sha256("\0".join((row["path"], str(row["line"]), row["message"])).encode())[:12],
            path=row["path"],
            line=row["line"],
            severity=severity,
            message="%s line %d: %s" % (row["path"], row["line"], row["message"]),
        )
        for pairs in new.values()
        for row, severity in pairs
    ]
    return list({identity(finding): finding for finding in kept}.values()), listed


def _read_as_both(result, compiler, root, units, files, original, target, cancel, folders, reachable, only=None):
    """Add what only the target's compiler would say about these files (see platform_differences)."""
    if not original or platform_id(original) == platform_id(target):
        return  # names of included files are compared even when the include check let no file through
    try:
        report = platform_differences.compare(
            compiler,
            root,
            units,
            original,
            target,
            run=partial(capture, env=compiler_environment(), cancel=cancel),
            opened=_opened_only_project_files,
            is_system=_is_system_header,
            many=_side_by_side,
            names=list(files),
            search=_search(root, folders),
            reachable=reachable,
            only=only,
        )
    except (ValueError, OSError) as error:
        if cancel is not None and cancel.is_set():
            raise
        # An error from the system can name a folder on this computer, so only our own words are kept.
        why = str(error) if isinstance(error, ValueError) else "Clang or its files could not be opened."
        result["limitations"].append("The files were not compared between the two computers: " + why)
        return
    result["platform_differences"] = report
    kept, listed = _each_once(result["findings"], report["findings"])
    result["findings"] = listed + kept  # what the move itself changes comes first
    unread, part = len(report["skipped_files"]), len(report["part_read_files"])
    if any(row["cause"] == "target-system-header" for row in result["not_checked"]) and not unread and not part:
        result["limitations"].append(
            "Comparing the two computers: it read on with its own short versions of system headers, and read all "
            "%d files in full." % len(units)
        )
    if unread or part:
        result["limitations"].append(
            "Comparing the two computers: %d of %d files could be read in full, %d in part and %d not at all. "
            "Nothing found in the rest does not mean there is nothing to find. The usual reason is a system or "
            "library header that this computer does not have."
            % (len(report["checked_files"]), len(units), part, unread)
        )
    if report["more_findings"]:
        result["limitations"].append(
            "Comparing the two computers: the first %d differences are listed, and %d more are not."
            % (len(report["findings"]), report["more_findings"])
        )


def _beside_the_product(name):
    """True for a file in a folder of tests, examples or benchmarks, or named as one."""
    words = ("test", "example", "sample", "bench", "demo", "fuzz")
    return any(part.lower().startswith(words) for part in Path(name).parts)


def _within_the_limit(units, result):
    """The source files that are read here: all of them, or the first LOCAL_UNITS with the rest written down.

    Each file is compiled several times, so their number is what bounds the wait. A project over the
    limit used to get no analysis at all (pugixml has 69 source files). Now the limit's worth is
    read, the project's own code before its tests and examples, and the others are listed as not
    checked here. A project within the limit is read exactly as before, in the same order.
    """
    if len(units) <= LOCAL_UNITS:
        return units
    kept = set(sorted(units, key=lambda name: (_beside_the_product(name), name))[:LOCAL_UNITS])
    for name in units:
        if name not in kept:
            result["not_checked"].append(
                dict(
                    path=name,
                    stage="all",
                    cause="over-the-limit",
                    reason="not compiled here: this computer reads at most %d source files of a project" % LOCAL_UNITS,
                )
            )
    result["limitations"].append(
        "This project has %d source files; %d were read here, its own code before its tests and examples."
        % (len(units), LOCAL_UNITS)
    )
    return [name for name in units if name in kept]


def _admit(units, joined, result, told=False):
    """(units the include check let through, {unit: folded paths it may open}); the rest go to not_checked.
    `told`: Clang keeps to a list of folders, so the include check may read a name after #include (_refusals)."""
    reach = _reachable(units, joined)
    refused = _refusals(joined, reach, told)
    admitted = []
    for name in units:
        blocked = sorted(f for f in reach[name] if f in refused)
        if not blocked:
            admitted.append(name)
            continue
        result["not_checked"].append(
            dict(
                path=name,
                stage="all",
                cause="include-check-refused",
                file=blocked[0],
                reason="not compiled here: the include check refused "
                + blocked[0]
                + " ("
                + refused[blocked[0]].rstrip(".")
                + "), and this file could open it",
            )
        )
    held = [e for e in result["not_checked"] if e["cause"] == "include-check-refused"]
    for message in sorted({refused[e["file"]] for e in held}):
        count = sum(1 for e in held if refused[e["file"]] == message)
        result["limitations"].append(message + " (%d of %d files not checked for this reason.)" % (count, len(units)))
    reachable = {name: {_fold(f) for f in reach[name]} for name in admitted}
    return admitted, reachable


def _read_syntax(result, stage, name, fragments, files, target):
    """Sort one syntax stage's messages into findings and what this computer could not check."""
    if stage["exit_code"] and name in fragments:
        # Written to be #included by another file (base64's lib/arch/*/dec_loop.c, for
        # one); on its own it lacks that file's types and macros, so its own errors say
        # nothing. It is read as part of the file that includes it.
        result["not_checked"].append(
            dict(
                path=name,
                stage="syntax",
                cause="included-file",
                included_by=sorted(fragments[name])[:4],
                reason="written to be included by "
                + ", ".join(sorted(fragments[name])[:4])
                + ", not compiled on its own; it is read as part of that file",
            )
        )
        return
    for line in stage["stderr"].splitlines():
        match = re.match(r"\{source\}/(.+?):(\d+):(\d+):\s*(fatal error|error|warning):\s*(.*)", line)
        header = _header_not_here(match, files)
        if header:
            cause, reason = _missing(header, files, target)
            entry = dict(
                path=name,
                stage="syntax",
                cause=cause,
                header=header,
                where=match[1] + ":" + match[2],
                reason="read up to " + match[1] + " line " + match[2] + ", which " + reason,
            )
            if entry not in result["not_checked"]:
                result["not_checked"].append(entry)
            continue
        if match:
            result["findings"].append(
                dict(
                    id="local-" + sha256(line.encode())[:12],
                    path=match[1],
                    line=int(match[2]),
                    severity=match[4],
                    message=match[5],
                )
            )


def _signedness_findings(signedness):
    """One warning per function whose result can depend on the sign of plain char."""
    found = []
    for function in signedness["functions"]:
        lines = ", ".join(str(n) for n in function["lines"]) or str(function["line"])
        found.append(
            dict(
                id="signedness-" + sha256((function["path"] + ":" + function["function"]).encode())[:12],
                path=function["path"],
                line=function["line"],
                severity="warning",
                message="'"
                + function["function"]
                + "' reads a plain char as a number (line "
                + lines
                + "). Plain char is signed on "
                "x86 and unsigned on ARM and RISC-V Linux, so a value of 128 or more can be read as negative on one and "
                "positive on the other. On this target plain char is " + signedness["target_plain_char"] + ".",
            )
        )
    return found


def _same_char(signedness, original, target):
    """Why the functions that read plain char as a number are not listed, or "" when they are.

    Moving code cannot change them when plain char is the same on both computers. The functions
    stay in the record. Without a known original computer they are listed, as they always were.
    """
    count = len(signedness["functions"])
    if not count or not original or platform_differences.plain_char(original) != signedness["target_plain_char"]:
        return ""
    here, there = platform_id(original), platform_id(target)
    where = "both %s and %s" % (here, there) if here != there else here + ", the original and the target"
    return "Plain char is %s on %s, so %d %s as a number %s not listed." % (
        signedness["target_plain_char"],
        where,
        count,
        "function that reads it" if count == 1 else "functions that read it",
        "is" if count == 1 else "are",
    )


def _bug_findings(bugs):
    """One warning per possible bug the checker reported."""
    found = []
    for bug in bugs["findings"]:
        found.append(
            dict(
                id="bugcheck-" + sha256((bug["path"] + ":" + str(bug["line"]) + bug["message"]).encode())[:12],
                path=bug["path"],
                line=bug["line"],
                severity="warning",
                message="Possible bug at line "
                + str(bug["line"])
                + ": "
                + bug["message"].rstrip(".")
                + ". Found by reading the code, not by running it; review it before relying on it.",
            )
        )
    return found


_CAUSES = (
    ("target-system-header", "stopped at a system header of {platform} that this computer does not have ({headers})"),
    ("not-in-upload", "need a header that is not in the upload, from a dependency or made by the build ({headers})"),
    ("project-header-not-found", "need one of the project's own headers in a folder we could not work out ({headers})"),
    ("included-file", "are written to be included by another file and are read as part of it"),
    ("include-check-refused", "could open a file the include check refused, so they were not compiled"),
    ("compiler-limit", "did not finish within the time or output limit"),
    ("over-the-limit", "are beyond the %d source files read on this computer" % LOCAL_UNITS),
)


def _not_checked_summary(result, units, target):
    """One plain sentence on what the syntax check could not read here, or None."""
    entries = result["not_checked"]
    if not entries:
        return None
    parts = []
    for cause, text in _CAUSES:
        found = [e for e in entries if e["cause"] == cause]
        if found:
            headers = sorted({e["header"] for e in found if e.get("header")})
            shown = ", ".join(headers[:6]) + (" and others" if len(headers) > 6 else "")
            count = len({e["path"] for e in found})
            parts.append("%d %s" % (count, text.format(platform=platform_id(target), headers=shown)))
    return (
        "Not checked here: %d of %d files could not be read to the end for %s. "
        % (len({e["path"] for e in entries}), units, platform_id(target))
        + "; ".join(parts)
        + ". That is a limit of this computer, not a problem found in the project; building and testing "
        "on the target machine is what checks that code."
    )


def _unread_by_the_checks(result):
    """One sentence on the files the plain char check or the bug check could not read, or None.

    These two checks use this computer's own headers. A file they cannot read was only written
    down, and with nothing found in it the result looked clean.
    """
    parts = []
    for key, check in (("char_signedness", "the plain char check"), ("bug_check", "the bug check")):
        report = result.get(key) or {}
        skipped = len(report.get("skipped_files") or ())
        if skipped:
            parts.append("%s could not read %d of %d files" % (check, skipped, skipped + len(report["checked_files"])))
    if not parts:
        return None
    text = " and ".join(parts)
    return (
        text[0].upper() + text[1:] + ". The usual reason is a header this computer does not have, or a file that "
        "takes too long. Nothing found in those files does not mean there is nothing to find in them."
    )


def _only(compiler, beside, result):
    """What gives the switches that tell Clang no folder exists but the ones it is handed (only_these_folders).
    The lists are written into `beside`. A Clang that cannot be told is used as before, and the result says so."""
    if not only_these_folders.works(compiler):
        result["limitations"].append(
            "This computer's Clang could not be told that only the project's folders exist. Other files "
            "are guarded by the include check and the check of which files were opened, as before."
        )
    return partial(only_these_folders.switches, compiler, beside)


def _syntax_command(compiler, target, name, flags, listed, root, folders):
    """The command that reads one file as the target's compiler would, without building anything.

    No SDK or compiler options from uploaded build metadata. Missing headers are limitations, not target
    compilation failures.
    """
    is_c = name.endswith(".c")
    return [
        compiler,
        "--target=" + TRIPLES[platform_id(target)],
        "-fsyntax-only",
        "-nostdinc",
        *([] if is_c else ["-nostdinc++"]),
        *flags,
        "-H",
        "-fno-crash-diagnostics",
        "-fno-modules",
        "-fno-implicit-modules",
        "-ferror-limit=5",
        "-fno-color-diagnostics",
        "-x",
        "c" if is_c else "c++",
        "-std=c17" if is_c else "-std=c++17",
        *listed,
        "-I",
        str(root),
        *_search(root, folders),
        str(root / name),
    ]


def analyze(files, target, *, cancel=None, object_blobs=None, original=None):
    """Inspect source for target portability issues without compiling or executing the program."""
    result = dict(
        profile="local-static-v2",
        target=target,
        code_executed=False,
        target_compiled=False,
        stages=[],
        findings=[],
        limitations=[],
        not_checked=[],
    )
    not_checked = result["not_checked"]
    units = whole = []
    compiler = None if os.environ.get("PORTSMITH_SOURCE_ONLY") == "1" else shutil.which("clang")
    if not compiler:
        result["limitations"].append("Local Clang is unavailable; source inspection only.")
        return result
    try:
        if len(files) > LOCAL_FILES or sum(map(len, files.values())) > LOCAL_BYTES:
            raise ValueError("Local analysis is limited to 4000 files / 16 MiB.")
        files = {name: raw for name, raw in files.items() if Path(name).suffix.lower() in SOURCE_SUFFIXES}
        joined = _as_the_compiler_reads_them(files)
        units = whole = [n for n in files if Path(n).suffix.lower() in (".c", ".cc", ".cpp", ".cxx")]
        units = _within_the_limit(whole, result)
        admitted, reachable = _admit(units, joined, result, only_these_folders.works(compiler))
        folders = _include_folders(joined)
        fragments = _included_by(joined, folders)
        # `beside` holds the lists of folders Clang is told exist (only_these_folders). It is not on any list.
        with (
            tempfile.TemporaryDirectory(prefix="mc-static-") as temporary,
            tempfile.TemporaryDirectory(prefix="mc-only-") as beside,
        ):
            root = Path(temporary).resolve()
            only = _only(compiler, beside, result)
            for name, raw in files.items():
                path = root / name
                if root not in path.resolve().parents:
                    raise ValueError("Unsafe analysis path.")
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
            flags = []
            allowed = []
            written = []
            cross = target == {"os": "linux", "cpu": "riscv64"}
            if cross:
                flags = ["-ffreestanding"]
                status, raw, _ = capture([compiler, "-print-resource-dir"], seconds=5, limit=4096)
                resource = Path(raw.decode().strip()) / "include"
                if not status and resource.is_dir():
                    flags += ["-isystem", str(resource)]
                    allowed.append(resource.resolve())
                    written.append(resource)  # the name the compiler is given, which may go through a link
            listed = only(root, *written, *allowed)
            for name in admitted:
                argv = _syntax_command(compiler, target, name, flags, listed, root, folders)
                # One file that runs out of time or prints too much is reported as not checked;
                # it no longer stops the files after it. (The output limit was 16 KB until
                # 2026-11-28; the -H list of entered files alone passed that on a real library.)
                try:
                    code, stdout, stderr = capture(
                        argv, seconds=15, limit=262144, env=compiler_environment(), cwd=root, cancel=cancel
                    )
                except ValueError as error:
                    if cancel is not None and cancel.is_set():
                        raise
                    not_checked.append(
                        dict(
                            path=name,
                            stage="syntax",
                            cause="compiler-limit",
                            reason="the syntax check did not finish: " + str(error),
                        )
                    )
                    continue
                stderr = _opened_only_project_files(stderr, root, allowed, reachable[name])
                clean = lambda value: _named_from_the_project(value.decode("utf-8", "replace"), root)
                stage = dict(
                    name="Syntax inspection: " + name,
                    argv=only_these_folders.shown(_named_from_the_project(v, root) for v in argv),
                    stdout=clean(stdout),
                    stderr=clean(stderr),
                    exit_code=code,
                    recorded=True,
                )
                result["stages"].append(stage)
                _read_syntax(result, stage, name, fragments, files, target)
                if cross and code == 0 and sys.platform.startswith("linux"):
                    output = root / "probe.o"
                    if "probe.o" in files:
                        raise ValueError("Object probe output conflicts with an input file.")
                    output.write_bytes(b"")
                    args = ["-c" if a == "-fsyntax-only" else a for a in argv] + ["-o", str(output)]
                    from mission_control_next.startup.processes import probe_command

                    launcher = probe_command(
                        "mission_control_next.llvm_clang.object_probe",
                        Path(__file__).with_name("object_probe.py"),
                        "-I",
                    )
                    rc, out, err = capture(
                        launcher + args,
                        seconds=15,
                        limit=16384,
                        cwd=root,
                        cancel=cancel,
                        env={"PATH": "/usr/bin:/bin", "LANG": "C", "TMPDIR": str(root)},
                    )
                    err = _opened_only_project_files(err, root, allowed)
                    observation = dict(
                        name="RISC-V cross-compilation: " + name,
                        argv=only_these_folders.shown(_named_from_the_project(a, root) for a in args),
                        stdout=clean(out),
                        stderr=clean(err),
                        exit_code=rc,
                        recorded=True,
                    )
                    result["stages"].append(observation)
                    if rc == 0:
                        obj = output.read_bytes()
                        if (
                            len(obj) < 64
                            or obj[:6] != b"\x7fELF\x02\x01"
                            or struct.unpack_from("<HH", obj, 16) != (1, 243)
                        ):
                            raise ValueError("Compiler output did not identify a 64-bit RISC-V ELF relocatable object.")
                        digest = sha256(obj)
                        result.setdefault("objects", []).append(
                            dict(
                                path=name,
                                sha256=digest,
                                bytes=len(obj),
                                format="ELF64 little-endian",
                                machine="RISC-V",
                                e_machine=243,
                                type="relocatable",
                                execution="cross-compiled only",
                            )
                        )
                        if object_blobs is not None:
                            object_blobs[digest] = obj
                    elif rc != 125:
                        result["findings"].append(
                            dict(
                                id="local-" + sha256((name + clean(err)).encode())[:12],
                                path=name,
                                severity="error",
                                message="Target object compilation failed. " + clean(err)[:2048],
                            )
                        )
            signedness = char_signedness(
                compiler, root, admitted, target, cancel=cancel, folders=folders, reachable=reachable, only=only
            )
            result["char_signedness"] = signedness
            same_char = _same_char(signedness, original, target)
            if same_char:
                result["limitations"].append(same_char)
            else:
                result["findings"].extend(_signedness_findings(signedness))
            bugs = bug_check(compiler, root, admitted, cancel=cancel, folders=folders, reachable=reachable, only=only)
            result["bug_check"] = bugs
            result["findings"].extend(_bug_findings(bugs))
            whole_files = [name for name in admitted if name not in fragments]
            _read_as_both(
                result, compiler, root, whole_files, files, original, target, cancel, folders, reachable, only
            )
            if cross:
                result["target_compiled"] = bool(units and len(result.get("objects", [])) == len(whole))
                result["limitations"].append(
                    "Freestanding object evidence covers only the listed translation units. Runtime tests require a matching execution environment."
                )
    except (ValueError, OSError, UnicodeError) as error:
        result["limitations"].append(str(error))
    summary = _not_checked_summary(result, len(whole), target)
    if summary:
        result["limitations"].insert(0, summary)
    unread = _unread_by_the_checks(result)
    if unread:
        result["limitations"].append(unread)
    result["limitations"].append(
        "Local syntax inspection uses no target SDK, dependency installation or uploaded build scripts. Missing headers/context are not evidence of a target defect. No application was linked or executed. Runtime behavior remains untested."
    )
    return result

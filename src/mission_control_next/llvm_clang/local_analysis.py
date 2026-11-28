"""Bounded syntax-only diagnostics. Never run submitted code or build scripts."""

from concurrent.futures import ThreadPoolExecutor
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
from mission_control_next.llvm_clang.translation_symbols import SOURCE_SUFFIXES
from mission_control_next.llvm_clang.translation_tokens import includes_safe
from mission_control_next.storage.identities import sha256
from mission_control_next.workflow.process_io import capture, provider_environment


# How much source the local analysis takes on. Each translation unit is compiled a few times
# with a time limit apiece, so the number of units is what bounds the wait. A project beyond
# these is still checked on the build machines; it only goes without the local findings.
LOCAL_FILES = 2000
LOCAL_BYTES = 4 * 1048576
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


def _refusals(joined, reach):
    """{project file: why the include check refused it} for every file some unit can reach."""
    refused = {}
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
            includes_safe({name: joined[name], **company})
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
    for name, raw in joined.items():
        for m in _DIRECTIVE.finditer(raw.decode("utf-8", "replace")):
            wanted = posixpath.normpath(m[2].strip())
            if wanted.startswith(("/", "../")) or wanted == ".." or wanted in names:
                continue
            if m[1] == '"' and posixpath.normpath(posixpath.join(posixpath.dirname(name), wanted)) in names:
                continue
            if _is_system_header(wanted):
                continue
            homes = {n[: -len(wanted) - 1] for n in names if n.endswith("/" + wanted)}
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
            opened = Path(entered[1])
            opened = (opened if opened.is_absolute() else root / opened).resolve()
            if not any(base == opened or base in opened.parents for base in (root, *allowed)):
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
            named = Path(outside[1]).resolve()
            if not any(base == named or base in named.parents for base in (root, *allowed)):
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


def _system_include_roots(compiler):
    """The folders this computer's compiler searches for its own headers."""
    try:
        _, _, text = capture(
            [compiler, "-E", "-x", "c++", "-", "-v"], stdin=b"", seconds=5, limit=65536, env=provider_environment()
        )
    except (ValueError, OSError):
        return []
    roots, listing = [], False
    for line in text.decode("utf-8", "replace").splitlines():
        if line.startswith("#include <...> search starts here"):
            listing = True
        elif line.startswith("End of search list"):
            break
        elif listing and line.strip():
            roots.append(Path(line.strip().replace(" (framework directory)", "")).resolve())
    return roots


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
    files = {
        m[1]: str(Path(m[3]) / m[2])
        for m in re.finditer(r'^!(\d+) = !DIFile\(filename: "([^"]*)", directory: "([^"]*)"', ir, re.M)
    }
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


def char_signedness(compiler, root, units, target, *, cancel=None, folders=(), reachable=None):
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
            "-I",
            str(root),
            *_search(root, folders),
            str(root / name),
        ]
        try:
            code, out, err = capture(
                argv, seconds=20, limit=6 * 1048576, env=provider_environment(), cwd=root, cancel=cancel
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
            probe.write_text("\n".join(text) + "\n")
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

    same_in_every_use = 0

    for name, versions in _side_by_side(compile_twice, units):
        if len(versions) != 2:
            report["skipped_files"].append(name)  # needs headers this computer does not have
            continue
        report["checked_files"].append(name)
        line_of, programs = _debug_records(versions[0])
        candidates = {}
        for function, (body, other) in differing(versions).items():
            display, file, declared = programs.get(function, (function, "", 0))
            inside = Path(file).resolve() if file else None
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
    if same_in_every_use:  # written only when it set something aside, so an analysis it did not touch reads as before
        report["same_in_every_use"] = same_in_every_use
        report["method"] += (
            " A function was also set aside when the two versions differed only in how a char is widened and "
            "every use of the widened value gives the same result either way (equality with an ASCII constant, "
            "or a C library routine that converts it back to a char)."
        )
    return report


BUG_CHECKERS = "core,cplusplus,deadcode,unix,security.insecureAPI.UncheckedReturn,optin.portability"
_BUG_LINE = re.compile(
    r"^(?P<file>.+?):(?P<line>\d+):\d+: warning: (?P<text>.+?)(?: \[(?P<checker>[A-Za-z0-9_.,-]+)\])?$"
)


def bug_check(compiler, root, units, *, cancel=None, seconds=45, folders=(), reachable=None):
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
    stop_at = time.monotonic() + seconds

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
            "-I",
            str(root),
            *_search(root, folders),
            str(root / name),
        ]
        try:
            code, _, err = capture(argv, seconds=20, limit=262144, env=provider_environment(), cwd=root, cancel=cancel)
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
            inside = Path(found["file"]).resolve()
            if root not in inside.parents:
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


def _admit(units, joined, result):
    """(units the include check let through, {unit: folded paths it may open}); the rest go to not_checked."""
    reach = _reachable(units, joined)
    refused = _refusals(joined, reach)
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
    for message in sorted({refused[e["file"]] for e in result["not_checked"]}):
        count = sum(1 for e in result["not_checked"] if refused[e["file"]] == message)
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


def analyze(files, target, *, cancel=None, object_blobs=None):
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
    units = []
    compiler = shutil.which("clang")
    if not compiler:
        result["limitations"].append("Local Clang is unavailable; source inspection only.")
        return result
    try:
        if len(files) > LOCAL_FILES or sum(map(len, files.values())) > LOCAL_BYTES:
            raise ValueError("Local analysis is limited to 2000 files / 4 MiB.")
        files = {name: raw for name, raw in files.items() if Path(name).suffix.lower() in SOURCE_SUFFIXES}
        joined = _as_the_compiler_reads_them(files)
        units = [n for n in files if Path(n).suffix.lower() in (".c", ".cc", ".cpp", ".cxx")]
        if len(units) > LOCAL_UNITS:
            raise ValueError("Local analysis supports at most %d translation units." % LOCAL_UNITS)
        admitted, reachable = _admit(units, joined, result)
        folders = _include_folders(joined)
        fragments = _included_by(joined, folders)
        with tempfile.TemporaryDirectory(prefix="mc-static-") as temporary:
            root = Path(temporary).resolve()
            for name, raw in files.items():
                path = root / name
                if root not in path.resolve().parents:
                    raise ValueError("Unsafe analysis path.")
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
            flags = []
            allowed = []
            cross = target == {"os": "linux", "cpu": "riscv64"}
            if cross:
                flags = ["-ffreestanding"]
                status, raw, _ = capture([compiler, "-print-resource-dir"], seconds=5, limit=4096)
                resource = Path(raw.decode().strip()) / "include"
                if not status and resource.is_dir():
                    flags += ["-isystem", str(resource)]
                    allowed.append(resource.resolve())
            for name in admitted:
                # No SDK or compiler options from uploaded build metadata. Missing
                # headers are limitations, not target compilation failures.
                is_c = name.endswith(".c")
                argv = [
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
                    "c" if name.endswith(".c") else "c++",
                    "-std=c17" if name.endswith(".c") else "-std=c++17",
                    "-I",
                    str(root),
                    *_search(root, folders),
                    str(root / name),
                ]
                # One file that runs out of time or prints too much is reported as not checked;
                # it no longer stops the files after it. (The output limit was 16 KB until
                # 2026-11-28; the -H list of entered files alone passed that on a real library.)
                try:
                    code, stdout, stderr = capture(
                        argv, seconds=15, limit=262144, env=provider_environment(), cwd=root, cancel=cancel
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
                clean = lambda value: value.decode("utf-8", "replace").replace(str(root), "{source}")
                stage = dict(
                    name="Syntax inspection: " + name,
                    argv=[v.replace(str(root), "{source}") for v in argv],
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
                    launcher = [sys.executable, "-I", str(Path(__file__).with_name("object_probe.py"))]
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
                        argv=[a.replace(str(root), "{source}") for a in args],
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
                compiler, root, admitted, target, cancel=cancel, folders=folders, reachable=reachable
            )
            result["char_signedness"] = signedness
            result["findings"].extend(_signedness_findings(signedness))
            bugs = bug_check(compiler, root, admitted, cancel=cancel, folders=folders, reachable=reachable)
            result["bug_check"] = bugs
            result["findings"].extend(_bug_findings(bugs))
            if cross:
                result["target_compiled"] = bool(units and len(result.get("objects", [])) == len(units))
                result["limitations"].append(
                    "Freestanding object evidence covers only the listed translation units. Runtime tests require a matching execution environment."
                )
    except (ValueError, OSError, UnicodeError) as error:
        result["limitations"].append(str(error))
    summary = _not_checked_summary(result, len(units), target)
    if summary:
        result["limitations"].insert(0, summary)
    result["limitations"].append(
        "Local syntax inspection uses no target SDK, dependency installation or uploaded build scripts. Missing headers/context are not evidence of a target defect. No application was linked or executed. Runtime behavior remains untested."
    )
    return result

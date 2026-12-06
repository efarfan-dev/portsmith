"""Conservative C/C++ token spans for translation-only edits (UTF-8 byte offsets)."""

from typing import Any, Optional
from bisect import bisect_right
import re
import posixpath

KEYWORDS = frozenset(
    (
        "alignas alignof and and_eq asm atomic_cancel atomic_commit atomic_noexcept auto bitand bitor bool break case catch char char8_t char16_t char32_t class compl concept const consteval constexpr constinit const_cast continue co_await co_return co_yield decltype default delete do double dynamic_cast else enum explicit export extern false float for friend goto if inline int long mutable module import namespace new noexcept not not_eq nullptr operator or or_eq private protected public reflexpr register reinterpret_cast requires return short signed sizeof static static_assert static_cast struct switch synchronized template this thread_local throw true try typedef typeid typename union unsigned using virtual void volatile wchar_t while xor xor_eq _Alignas _Alignof _Atomic _Bool _Complex _Generic _Imaginary _Noreturn _Static_assert _Thread_local"
    ).split()
)
CONTROL = re.compile(
    r"(?:\bNOLINT(?:BEGIN|END|NEXTLINE)?\b|IWYU\s+pragma|clang-format|clang-tidy|expected-(?:error|warning)|\b(?:CHECK(?:-\w+)?|RUN)\s*:|SPDX-|cppcheck-|\bfallthrough\b)",
    re.I,
)


# The reading view sends a file's tokens to a model, so it takes files of up to this many. The include
# check only reads them, so it takes far more. A file with more than that is left out and named:
# pugixml.cpp has 69,698 tokens and was refused by the reading view's limit, with 63 files behind it.
READING_VIEW_TOKENS = 20000
INCLUDE_CHECK_TOKENS = 1000000

# Each is tried at a place in the text, never on a copy of the rest of it. With copies, twice the text
# took four times as long: 8 seconds for 1 MiB of ordinary code, and 2 MiB is allowed.
_LINE_END = re.compile(r"[\r\n]")
_RAW_STRING = re.compile(r'(?:u8|u|U|L)?R"([^()\\\s]{0,16})\(')
_QUOTE = re.compile(r"(?:u8|u|U|L)?[\"\']")
_NUMBER = re.compile(r"(?:\d|\.\d)[\w.\'\u0080-\uffff]*(?:[eEpP][+-][\w.\']+)?")
_ESCAPED = re.compile(r"\\(?:u[0-9a-fA-F]{4}|U[0-9a-fA-F]{8})")
_PUNCTUATION = re.compile(
    r"(?:%:%:|<=>|>>=|<<=|->\*|\.\.\.|::|->|\.\*|\+\+|--|&&|\|\||==|!=|<=|>=|<<|>>|\+=|-=|\*=|/=|%=|&=|\|=|\^=|##|<:|:>|<%|%>|%:)"
)


def tokens(raw: Any, most: int = READING_VIEW_TOKENS) -> Any:
    """Identify C and C++ tokens and their byte spans for reviewing source edits."""
    text = raw.decode("utf-8")
    offsets = [0]
    for char in text:
        offsets.append(offsets[-1] + len(char.encode()))
    newline_ends = [m.end() for m in re.finditer(r"\r\n|\r|\n", text)]
    out = []
    i = 0

    def emit(kind: str, a: int, b: int) -> Any:
        out.append(
            dict(kind=kind, start=offsets[a], end=offsets[b], text=text[a:b], line=bisect_right(newline_ends, a) + 1)
        )

    while i < len(text):
        a = i
        if text[i].isspace():
            i += 1
            continue
        if text.startswith(("//", "/*"), i):
            if text.startswith("//", i):
                stop = _LINE_END.search(text, i)
                i = len(text) if stop is None else stop.start()
            else:
                stop = text.find("*/", i + 2)
                if stop < 0:
                    raise ValueError("Unterminated comment; translation cannot safely tokenize this source.")
                i = stop + 2
            emit("comment", a, i)
            continue
        raw_string = _RAW_STRING.match(text, i)
        if raw_string:
            stop = text.find(")" + raw_string[1] + '"', raw_string.end())
            if stop < 0:
                raise ValueError("Unterminated C++ raw literal.")
            i = stop + len(raw_string[1]) + 2
            emit("literal", a, i)
            continue
        quoted = _QUOTE.match(text, i)
        if quoted:
            quote = quoted[0][-1]
            i = quoted.end()
            while i < len(text):
                if text[i] == "\\":
                    i += 2
                elif text[i] == quote:
                    i += 1
                    break
                else:
                    i += 1
            else:
                raise ValueError("Unterminated literal.")
            emit("literal", a, i)
            continue
        # Preprocessing numbers, including C++ digit separators, are immutable.
        number = _NUMBER.match(text, i)
        if number:
            i = number.end()
            emit("number", a, i)
            continue

        def identifier_char(position: int, first: bool = False) -> Any:
            escaped = _ESCAPED.match(text, position)
            if escaped:
                return escaped.end() - position
            char = text[position]
            return 1 if (char.isidentifier() if first else ("x" + char).isidentifier()) else 0

        length = identifier_char(i, True)
        if length:
            i += length
            while i < len(text):
                length = identifier_char(i)
                if not length:
                    break
                i += length
            emit("identifier", a, i)
            continue
        punct = _PUNCTUATION.match(text, i)
        i = punct.end() if punct else i + 1
        emit("punctuation", a, i)
    if len(out) > most:
        raise ValueError("Translation token count exceeds %d." % most)
    return out


def comment_editable(token: dict) -> bool:
    """Check whether a comment can be changed without disturbing nearby code."""
    return (
        not token["text"].rstrip().endswith("\\")
        and not CONTROL.search(token["text"])
        and not re.search(r"\\[^\S\r\n]*(?:\r\n|\r|\n)", token["text"])
        and "??/" not in token["text"]
    )


# The nine three-character sequences a C compiler rewrites before it does anything else: ??= is #,
# ??/ is a backslash, and so on. One can hide an #include or a line splice from a check that reads
# the text as written, so a file with any of them is refused. Two question marks followed by
# anything else are just question marks. Refusing those too cost cglm 53 of its 54 files, over one
# comment that ends in "???", and all of utf8.h, over a test string "A???B".
TRIGRAPH = re.compile(r"\?\?[=/'()!<>-]")


def _without_comments(raw: bytes) -> str:
    """A file's text with every comment blanked out, line for line. Raises as `includes_safe` does for a file
    it cannot read this way."""
    text = raw.decode()
    if re.search(r"\\[^\S\r\n]*(?:\r\n|\r|\n)", text) or TRIGRAPH.search(text):
        raise ValueError("Line splices/trigraphs require explicit review; identifier indexing is unavailable.")
    read = tokens(raw, INCLUDE_CHECK_TOKENS)
    if any(t["text"] in ("%:", "%:%:") for t in read):
        raise ValueError("Alternative preprocessing directives require explicit review.")
    masked = list(text)
    # Preserve directive strings while removing comments, including # tokens in them.
    at = b = 0  # the same place in bytes and in characters: how far the comments have been found
    for token in read:
        if token["kind"] == "comment":
            a = b + len(raw[at : token["start"]].decode())
            b, at = a + len(raw[token["start"] : token["end"]].decode()), token["end"]
            masked[a:b] = ["\n" if c == "\n" else " " for c in text[a:b]]
    # A byte-order mark is invisible and the compiler skips it, so a directive right after
    # one is still a directive. It is removed here so the checks below see that line too.
    return "".join(masked).replace("\ufeff", "")


# ---- A name after #include ----------------------------------------------------------------------
# pugixml.hpp ends with `#define PUGIXML_SOURCE "pugixml.cpp"` and `#include PUGIXML_SOURCE`. yyjson.h and
# magic_enum.hpp have `#include SOME_HOOK`, a name the person who builds it may define and the project never
# does. fmt/core.h has `#define FMT_HAS_INCLUDE(x) __has_include(x)`. Each was refused as a "computed"
# include, and with it every file that can open that header: 63 of pugixml's 64 files, 43 of fmt's 49.
#
# A name can be let through when it can be nothing but one of the project's own files, or nothing at all.
# That is known only from every `#define` in the project, so the caller passes them in (`project_macros`).
# Without them a name is refused, as it always was.
# One line, as Clang ends lines: at \r\n, \r or \n. A form feed or a vertical tab is a space to it.
_DEFINE = re.compile(r"^[ \t\f\v]*#[ \t\f\v]*define[ \t\f\v]+([A-Za-z_][A-Za-z0-9_]*)(\(?)(.*)$")
_LINE_BREAK = re.compile(r"\r\n|\r|\n")
_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
_PIECE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_NO_FILE_NAME = ""  # given in place of a name that cannot be judged; the check of a file name refuses it
_WRAPPER = re.compile(r"\(\s*([A-Za-z_][A-Za-z0-9_]*)\s*\)\s*__has_include\s*\(\s*([A-Za-z_][A-Za-z0-9_]*)\s*\)")


def project_macros(files: dict) -> Optional[dict]:
    """{name: [what each #define of that name in the project says]}, read from every file with its comments
    blanked out. None when any file cannot be read that way: then nothing is known, and no name is let through.

    A function-like macro's text starts with its "(".
    """
    found: dict = {}
    for raw in files.values():
        try:
            visible = _without_comments(raw)
        except (ValueError, UnicodeError):
            return None
        if "\0" in visible:
            return None  # Clang reads a NUL as a space, so a "#define" after one is a line we would not see
        for line in _LINE_BREAK.split(visible):
            define = _DEFINE.match(line)
            if define:
                found.setdefault(define[1], []).append(define[2] + define[3].strip())
    return found


def _built_from_macros(value: str, macros: dict) -> bool:
    """Whether a name in brackets could become another name by the time Clang looks for the file.

    Written after `#include` or `#if __has_include(`, "<a/b.h>" is one name to Clang. Reached through a macro
    it is the pieces `<`, `a`, `/`, `b`, `.`, `h`, `>`, and a piece that is itself a macro is replaced first:
    with `#define ROOT /etc`, "<ROOT/passwd>" asks about "/etc/passwd". A quoted name is one piece always.
    """
    return value.startswith("<") and any(piece in macros or piece.startswith("_") for piece in _PIECE.findall(value))


def _has_include_wrappers(macros: Optional[dict]) -> set:
    """Names that are, in every definition the project has, exactly `NAME(x) __has_include(x)`."""
    names = set()
    for name, bodies in (macros or {}).items():
        shapes = [_WRAPPER.fullmatch(body) for body in bodies]
        if all(shape and shape[1] == shape[2] for shape in shapes):
            names.add(name)
    return names


def _named_file(value: str, macros: Optional[dict]) -> Optional[list]:
    """What a name written after #include can stand for: [] when it can be nothing, the literals it is defined
    as when every definition is one quoted or bracketed file name, and None when it could be anything else."""
    if macros is None or not _NAME.fullmatch(value):
        return None  # nothing known, or not a plain name (a leading underscore is the compiler's own)
    bodies = macros.get(value, [])
    if all(re.fullmatch(r'"[^"]+"|<[^<>]+>', body) and not _built_from_macros(body, macros) for body in bodies):
        return bodies
    return None


def _probed(line: str, wrappers: set, macros: Optional[dict] = None) -> list:
    """What a line asks `__has_include` about, directly or through one of the project's own wrappers of it.

    A wrapper's own definition asks about nothing. A wrapper named without its "(" could be handed on under
    another name, so that is given back as something no file name can be. So is a name in brackets with a
    piece that is one of the project's macros (`_built_from_macros`): through a wrapper, in the text of a
    `#define`, or as the argument of any macro, Clang replaces that piece before it asks.
    """
    define = _DEFINE.match(line)
    if define and define[1] in wrappers:
        return []
    asked = [value.strip() for value in re.findall(r"__has_include\s*\(([^)]*)\)", line)]
    for wrapper in wrappers:
        asked += [value.strip() for value in re.findall(r"\b%s\s*\(([^)]*)\)" % re.escape(wrapper), line)]
        # Named without its "(", or with a "(" that does not close on this line: not a file name we can read.
        if re.search(r"\b%s\b(?!\s*\([^)]*\))" % re.escape(wrapper), line):
            asked.append(wrapper)
    if macros is not None:
        asked = [_NO_FILE_NAME if _built_from_macros(value, macros) else value for value in asked]
    return asked


def includes_safe(files: dict, macros: Optional[dict] = None) -> Any:
    """Never let submitted preprocessing read outside project/SDK include roots.

    `macros` is `project_macros` of the whole project. With it, a name after #include is let through when it
    can only be a file of the project (see above); without it every such name is refused.
    """
    wrappers = _has_include_wrappers(macros)
    for name, raw in files.items():
        visible = _without_comments(raw)
        # The same file-loading pragmas can be reached without a "#pragma" line, through
        # _Pragma("...") or the Microsoft __pragma(...) form, also when the text is assembled by
        # a macro. With a Windows target this made the local compiler open a file outside the
        # project and quote it in its messages, so the words themselves are refused.
        if re.search(r"include_alias|__has_include_next|__has_embed|clang\s+__debug", visible):
            raise ValueError(
                "Pragma-driven file loading or file probing requires explicit review; no host file was parsed."
            )
        # __has_include tells a source file whether some path exists on this computer. Used
        # directly its operand is checked below; reached through another name ("#define HI
        # __has_include") or glued together from pieces it is not, so those forms are refused.
        # Asking whether the feature exists ("#ifdef __has_include", "defined(__has_include)") is
        # the ordinary, harmless idiom and stays allowed.
        asked = re.sub(r"(?:#\s*ifn?def\s+|\bdefined\s*\(?\s*)__has_include\b", "", visible)
        if re.search(r"__has_include\b(?!\s*\()", asked):
            raise ValueError(
                "File probing through a renamed __has_include requires explicit review; no host file was parsed."
            )
        if "##" in visible and re.search(r"__has_|has_include|has_embed|_include\b|\binclude_", visible):
            raise ValueError(
                "A file probe assembled from pasted tokens requires explicit review; no host file was parsed."
            )
        if re.search(r"\b(?:_Pragma|__pragma)\b", visible) and "##" in visible:
            raise ValueError("A pragma assembled from pasted tokens requires explicit review; no host file was parsed.")
        for line in visible.splitlines():
            if re.match(r"^\s*#\s*pragma\s+(?:include_alias|GCC\s+dependency|clang\s+(?:module|__debug))\b", line):
                raise ValueError("Pragma-driven file/module loading requires explicit review.")
            if re.match(r"^\s*#\s*(?:embed|include_next|import)\b", line):
                raise ValueError("Embedded/imported files or include_next require explicit review.")
            match = re.match(r"^\s*#\s*include\b(.*)$", line)
            operands = [match[1].strip()] if match else _probed(line, wrappers, macros)
            if match:
                stands_for = _named_file(operands[0], macros)
                if stands_for is not None:
                    operands = stands_for  # each file name the name is defined as, or nothing at all
            for value in operands:
                m = re.fullmatch(r'[<"]([^>"]+)[>"]', value)
                if (
                    not m
                    or m[1].startswith("/")
                    or any(x == "" for x in m[1].split("/"))
                    or "\\" in m[1]
                    or ":" in m[1]
                ):
                    raise ValueError("Computed, absolute or escaping includes require review; no host file was parsed.")
                if ".." in m[1].split("/"):
                    resolved = posixpath.normpath(posixpath.join(posixpath.dirname(name), m[1]))
                    if value.startswith("<") or resolved not in files:
                        raise ValueError("Include traverses outside the supplied project; no host file was parsed.")

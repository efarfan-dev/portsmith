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


def _without_comments(raw: bytes, read_into: Optional[list] = None) -> str:
    """A file's text with every comment blanked out, line for line. Raises as `includes_safe` does for a file
    it cannot read this way. `read_into`, when given, gets the file's tokens."""
    text = raw.decode()
    if re.search(r"\\[^\S\r\n]*(?:\r\n|\r|\n)", text) or TRIGRAPH.search(text):
        raise ValueError("Line splices/trigraphs require explicit review; identifier indexing is unavailable.")
    read = tokens(raw, INCLUDE_CHECK_TOKENS)
    if any(t["text"] in ("%:", "%:%:") for t in read):
        raise ValueError("Alternative preprocessing directives require explicit review.")
    if read_into is not None:
        read_into.extend(read)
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


# ---- Words that `##` could join into the name of a file probe ------------------------------------
# A file that had `##` anywhere and a word such as `__has_cpp_attribute` or `has_include` anywhere was
# refused: the two together could be `CAT(__has_, include)(<some file>)`. On 39 real libraries that one
# rule refused 19 files, none of which does that, and with them every file that can open them. robin_hood.h
# has `#define ROBIN_HOOD(x) ROBIN_HOOD_PRIVATE_DEFINITION_##x()` and asks `__has_cpp_attribute`.
#
# `##` joins whole names, and only names that are written somewhere in the project's code. So when no two
# or more names of the whole project, put end to end, spell a probe's name, no `##` can make one, however
# the macros are written and in whichever file they are. That is asked of the whole project at once.
_PROBES = ("__has_include", "__has_include_next", "__has_embed")
# The same holds for a pragma put together from pieces. A file with `_Pragma` and `##` anywhere was refused:
# `DO(CAT(include_, alias)(...))`. Seven more files of those libraries, each with a macro that only writes
# `#pragma GCC diagnostic` and an unrelated `##`. These are the words a pragma needs to load or name a file,
# or to stop the compiler, and the two names a pragma can be started by.
_PRAGMA_WORDS = ("include_alias", "__debug", "_Pragma", "__pragma")
# Clang's own names that stand for a name. On a Mac `__USER_LABEL_PREFIX__` is `_`. The others we know of
# stand for types and number endings (`long`, `UL`), which are part of no probe's name.
_STANDS_FOR = {"__USER_LABEL_PREFIX__": "_"}
_RUN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


class ProjectText(dict):
    """What `project_macros` gives back: the dictionary of names, and what the project's names could be
    joined into. Each is True when they could, and whenever that is not known."""

    probe_pieces = True  # the name of a file probe
    pragma_pieces = True  # a word a pragma needs to load a file or stop the compiler, or `_Pragma` itself


def _code_names(read: list) -> set:
    """The names in a file's code, from its tokens: what a macro can be handed, or can hold.

    Left out: the word after a line's `#` (`include`, `define`), which no macro can reach, and what is in
    comments and strings. Our reading of where a comment or a string ends can differ from Clang's in ways
    we know: a string left open at the end of a line, and a comment that seems to open on a `#` line or on
    a line with a quote in it (`#error x /*`, `__has_include(<a/*b>)`, `0'0'/*'`). So every word of a
    literal that runs over a line end, and of a comment that opens on such a line, is counted as a name
    too. That can only count too many.
    """
    names: set = set()
    start = 0
    while start < len(read):
        end = start
        while end < len(read) and read[end]["line"] == read[start]["line"]:
            end += 1
        row = read[start:end]  # the tokens that begin on one line
        start = end
        directive = row[0]["text"] == "#"
        quoted = any("'" in token["text"] or '"' in token["text"] for token in row)
        for place, token in enumerate(row):
            if token["kind"] == "identifier":
                if not (directive and place == 1):
                    names.add(token["text"])
            elif token["kind"] == "literal" and _LINE_END.search(token["text"]):
                names.update(_RUN.findall(token["text"]))
            elif token["kind"] == "comment" and token["text"].startswith("/*") and (directive or quoted):
                names.update(_RUN.findall(token["text"]))
    return names


# A file probe only works inside an `#if` or an `#elif`: anywhere else Clang calls it an error and does not
# look. What such a line works out is made of the words on the line itself and of the macros it names, and
# a macro is made of the words on its `#define` line. Code outside those lines never takes part, however
# the macros are written. So the names that could be pasted into a probe are the names on those three
# kinds of line, and not the name of every variable in every test.
#
# catch.hpp, lest and a dozen test files write `_` by itself as a name in ordinary code. Counted as a piece,
# it kept nine of 39 libraries refused: `_`, `_`, `has`, `_`, `include` spells a probe.
_TAKES_PART = ("if", "elif", "define")
# `#` lines on which Clang reads a comment as we do, when no quote or `<` comes before it.
_PLAIN_DIRECTIVES = frozenset("if elif ifdef ifndef elifdef elifndef else endif define undef".split())
_LINE = re.compile(r"\r\n|\r|\n")


def _parameters(line: list) -> set:
    """The parameter names of the macro a `#define` line makes: `a` and `b` in `#define CAT(a, b) a##b`.

    In the macro's text such a name stands for what the macro is handed, so the name itself is never one of
    the words it gives. frozen has `#define FROZEN_THROW_OR_ABORT(_) std::abort()`. Only when the `(` touches
    the macro's name: with a space or a comment between, Clang reads `(_)` as the macro's text.
    """
    if len(line) < 3 or line[2]["text"] != "(" or line[2]["start"] != line[1]["end"]:
        return set()
    found: set = set()
    for token in line[3:]:
        if token["text"] == ")":
            return found
        if token["kind"] == "identifier":
            found.add(token["text"])
    return set()  # no closing bracket: not a list of parameters we can read


def _condition_names(read: list) -> set:
    """The names in a file that can take part in what an `#if` works out: those on its `#if`, `#elif` and
    `#define` lines.

    A line is a `#` line when only comments come before the `#` on it, and it runs on through a comment
    that ends on a later line, as it does for Clang.

    Where our reading and Clang's can differ, every word is counted, because such a place could hide one
    of those lines from us: a literal that runs over a line end, and a comment that opens where Clang may
    see no comment. Those places are the ones we wrote down on 4 December: after a quote on the same line
    (`0'0'/*'`), after a `<` that may open a file's name (`__has_include(<a/*b>)`), and on a `#` line that
    is none of the plain ones (`#error x /*`).
    """
    names: set = set()
    ends = [token["line"] + len(_LINE.findall(token["text"])) for token in read]  # the line each token ends on
    place = 0
    while place < len(read):
        token = read[place]
        before = place
        while before > 0 and ends[before - 1] == token["line"] and read[before - 1]["kind"] == "comment":
            before -= 1
        first_on_line = before == 0 or ends[before - 1] < token["line"]
        if token["text"] == "#" and first_on_line:
            last = place
            while last + 1 < len(read) and read[last + 1]["line"] <= ends[last]:
                last += 1
            line = read[place + 1 : last + 1]
            if line and line[0]["text"] in _TAKES_PART:
                handed = _parameters(line) if line[0]["text"] == "define" else set()
                names.update(o["text"] for o in line[1:] if o["kind"] == "identifier" and o["text"] not in handed)
            place = last + 1
        else:
            place += 1
    start = 0
    while start < len(read):
        end = start
        while end < len(read) and read[end]["line"] == read[start]["line"]:
            end += 1
        row = read[start:end]  # the tokens that begin on one line
        start = end
        code = [token for token in row if token["kind"] != "comment"]  # a comment before the `#` is a space
        doubtful = bool(code) and code[0]["text"] == "#" and (len(code) < 2 or code[1]["text"] not in _PLAIN_DIRECTIVES)
        earlier = ""  # the last thing on the line that is not a comment
        for token in row:
            if token["kind"] == "literal" and _LINE_END.search(token["text"]):
                names.update(_RUN.findall(token["text"]))
            elif token["kind"] == "comment" and token["text"].startswith("/*") and doubtful:
                names.update(_RUN.findall(token["text"]))
            if token["kind"] != "comment":
                # A `<` opens a file's name only where Clang looks for one: after the bracket of a probe, and
                # after `#include` and its like, which are not plain `#` lines anyway. `1 << 2` is not that.
                names_a_file = token["text"] == "<" and earlier == "("
                if names_a_file or re.search(r"['\"]", token["text"]):
                    doubtful = True  # for every comment after this on the line
                earlier = token["text"]
    return names


def _spells(word: str, names: set, alone: bool) -> bool:
    """Whether `word` is some of `names` put end to end: two or more of them, or one when `alone`."""
    made = [True] + [False] * len(word)  # made[i]: the first i letters are names put end to end
    for end in range(1, len(word) + 1):
        made[end] = any(
            made[start] and word[start:end] in names and (alone or end - start < len(word)) for start in range(end)
        )
    return made[-1]


def could_paste(names: set, words: tuple) -> bool:
    """Whether these names could be joined by `##` into one of `words`.

    A name written with a `\\u` number could be any letters, so one of those is a yes. Names that come from
    the computer's own headers are not counted; Clang's list of folders is what guards those.
    """
    if any("\\" in name for name in names):
        return True
    names = set(names)
    names.update(stands for name, stands in _STANDS_FOR.items() if _spells(name, names, True))
    return any(_spells(word, names, False) for word in words)


def project_macros(files: dict) -> Optional[dict]:
    """{name: [what each #define of that name in the project says]}, read from every file with its comments
    blanked out. None when any file cannot be read that way: then nothing is known, and no name is let through.

    A function-like macro's text starts with its "(". The dictionary also says whether names in the project
    could be joined into a probe's name (`probe_pieces`, see above).
    """
    found = ProjectText()
    names: set = set()
    in_conditions: set = set()
    for raw in files.values():
        read: list = []
        try:
            visible = _without_comments(raw, read)
        except (ValueError, UnicodeError):
            return None
        names |= _code_names(read)
        in_conditions |= _condition_names(read)
        if "\0" in visible:
            return None  # Clang reads a NUL as a space, so a "#define" after one is a line we would not see
        for line in _LINE_BREAK.split(visible):
            define = _DEFINE.match(line)
            if define:
                found.setdefault(define[1], []).append(define[2] + define[3].strip())
    found.probe_pieces = could_paste(in_conditions, _PROBES)
    found.pragma_pieces = could_paste(names, _PRAGMA_WORDS)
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
        # With the whole project's names known (`macros`), and none of them pieces of a probe's name, no
        # `##` in any file can make one, and this file is not refused for the two being near each other.
        if (
            "##" in visible
            and re.search(r"__has_|has_include|has_embed|_include\b|\binclude_", visible)
            and getattr(macros, "probe_pieces", True)
        ):
            raise ValueError(
                "A file probe assembled from pasted tokens requires explicit review; no host file was parsed."
            )
        if (
            re.search(r"\b(?:_Pragma|__pragma)\b", visible)
            and "##" in visible
            and getattr(macros, "pragma_pieces", True)
        ):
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

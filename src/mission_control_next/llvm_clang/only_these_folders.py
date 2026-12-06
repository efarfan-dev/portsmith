"""Tell this computer's Clang that nothing exists but the folders it is given.

Before Clang is started, the include check reads a project's text and refuses anything that could name a file
outside the project. To do that it must agree with Clang about what is a comment, a string and a line, and it
does not always: after `#error x /*` Clang has no comment open and the check thinks it has. Clang is then
asked which files it opened, and a reading that opened one outside is thrown away. But `__has_include` opens
nothing. It only says whether a file is there, so that second check cannot see it.

Clang can be handed a list of folders and told there is nothing else on the computer (`-ivfsoverlay`, with no
fall-through). A name outside those folders is then not there for `#include`, `__has_include`, `#embed` or a
pragma, however the text asks. This does not depend on reading the text the way Clang does.

A Clang that cannot be told this is used as before, and `works` says so.
"""

from collections.abc import Iterable
import json
import os
from pathlib import Path
import tempfile
import threading
from typing import Union

from mission_control_next.ai.shared.process_io import capture, compiler_environment
from mission_control_next.storage.identities import sha256

SWITCH = "-ivfsoverlay"
# What a saved result shows in place of the list's own file, which is in a temporary folder of this computer.
SHOWN = "{only-these-folders}"

_lock = threading.Lock()
_works: dict[str, bool] = {}

Folder = Union[str, Path]


def listing(folders: Iterable[Folder]) -> str:
    """The list Clang is given: each folder stands for itself, and nothing else is there.

    A folder inside another one on the list is left out, because the outer one already holds it. Each is
    written both as it was given and with its links followed: Clang looks a header up by the name it was
    told, and that can be either.

    Clang goes on naming a file as the source did ("use-external-names" off). Left on, a file included as
    "contrib/../zconf.h" is named "zconf.h" in every message, and a new result would read differently from
    one made without the list.
    """
    names: list[str] = []
    for folder in folders:
        for name in (os.path.normpath(str(folder)), os.path.normpath(os.path.realpath(str(folder)))):
            if name not in names and os.path.isabs(name) and os.path.isdir(name):
                names.append(name)

    def inside(name: str, other: str) -> bool:
        return name != other and name.startswith(other.rstrip(os.sep) + os.sep)

    kept = [name for name in names if not any(inside(name, other) for other in names)]
    roots = [{"type": "directory-remap", "name": name, "external-contents": name} for name in sorted(kept)]
    return json.dumps({"version": 0, "fallthrough": False, "use-external-names": False, "roots": roots}, sort_keys=True)


def works(compiler: str) -> bool:
    """Whether this Clang keeps to such a list. Tried once for each compiler, with two files of our own.

    One folder is on the list and one is not. Clang must find the header in the first, and must say the file
    in the second is not there. Anything else, and the list is not used with this compiler.
    """
    with _lock:
        if compiler not in _works:
            _works[compiler] = _tried(compiler)
        return _works[compiler]


def _tried(compiler: str) -> bool:
    try:
        with tempfile.TemporaryDirectory(prefix="mc-only-") as temporary:
            top = Path(temporary).resolve()
            inside, outside = top / "inside", top / "outside"
            inside.mkdir()
            outside.mkdir()
            (inside / "there.h").write_text("#define PORTSMITH_INSIDE 1\n", encoding="utf-8")
            (outside / "hidden.h").write_text("#define PORTSMITH_OUTSIDE 1\n", encoding="utf-8")
            hidden = json.dumps(str(outside / "hidden.h"))  # a C string spells a path as JSON does
            (inside / "asks.c").write_text(
                '#include "there.h"\n'
                "#ifndef PORTSMITH_INSIDE\n#error the folder on the list was not read\n#endif\n"
                "#if __has_include(%s)\n#error a file off the list is there\n#endif\n" % hidden,
                encoding="utf-8",
            )
            (top / "only.yaml").write_text(listing([inside]), encoding="utf-8")
            argv = [compiler, "-fsyntax-only", "-nostdinc", SWITCH, str(top / "only.yaml"), "-x", "c", "asks.c"]
            code, _, _ = capture(argv, seconds=10, limit=65536, env=compiler_environment(), cwd=inside)
            opens = [compiler, "-fsyntax-only", "-nostdinc", SWITCH, str(top / "only.yaml"), "-x", "c", "opens.c"]
            (inside / "opens.c").write_text("#include %s\n" % hidden, encoding="utf-8")
            refused, _, _ = capture(opens, seconds=10, limit=65536, env=compiler_environment(), cwd=inside)
            return code == 0 and refused != 0
    except (ValueError, OSError):
        return False


def switches(compiler: str, beside: Folder, *folders: Folder) -> list[str]:
    """What to add to a Clang command so that only these folders exist for it. Nothing, when it cannot be told.

    The list is written into `beside`, a folder that is not on it.
    """
    if not works(compiler):
        return []
    text = listing(folders)
    path = Path(beside) / ("only-%s.yaml" % sha256(text.encode())[:16])
    with _lock:
        if not path.exists():
            path.write_text(text, encoding="utf-8")
    return [SWITCH, str(path)]


def shown(argv: Iterable[str]) -> list[str]:
    """A command as a saved result shows it: the list's file is in a temporary folder, so it is not named."""
    out: list[str] = []
    for value in argv:
        out.append(SHOWN if out and out[-1] == SWITCH else value)
    return out

r"""Where a file that Clang named is, without contacting another computer.

Clang's messages do not always have a file's real name: "#line" lets an uploaded file choose it. On
Windows, "\\host\share\a.c" is a file on another computer. Only working out where it is contacts
that computer, and Windows may send sign-in details along. So the name is checked as text first.
"""

from collections.abc import Iterable
import os
from pathlib import Path
from typing import Any, Optional, Union


def far(whole: str, roots: Iterable[Union[str, Path]], rules: Any = os.path) -> bool:
    r"""Whether a name may be on another computer. Reads the name only, and looks at no file.

    Windows takes "/" and "\" alike, and has three other ways to write such a name, which start
    with "\\?\", "\\.\" and "\??\". Some organisations keep a person's own folders on a server. A
    name inside one of `roots`, our own folders and Clang's, is on a computer already in use.
    """
    if not whole.replace("\\", "/").startswith(("//", "/?")):
        return False
    name = rules.normcase(rules.normpath(whole))
    for root in roots:
        folder = rules.normcase(rules.normpath(str(root)))
        if name == folder or name.startswith(folder.rstrip(rules.sep) + rules.sep):
            return False
    return True


def reported(named: str, roots: Iterable[Union[str, Path]], folder: Optional[Path] = None) -> Optional[Path]:
    """The whole path of a file that Clang named, or None when the name must not be looked for.

    A relative name is in `folder`. The path can be outside `roots`: the caller decides about that.
    """
    whole = str(folder / named) if folder else named
    return None if far(named, roots) or far(whole, roots) else Path(whole).resolve()

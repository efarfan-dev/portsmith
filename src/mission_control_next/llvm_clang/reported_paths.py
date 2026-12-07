r"""where a file Clang named is, without contacting another computer.

Clang's messages don't always have a file's real name: "#line" lets an uploaded file pick it. on
Windows "\\host\share\a.c" is on another computer; just working out where it is contacts that
computer, and Windows may send sign-in details. so check the name as text first.
"""

from collections.abc import Iterable
import os
from pathlib import Path
from typing import Any, Optional, Union


def far(whole: str, roots: Iterable[Union[str, Path]], rules: Any = os.path) -> bool:
    r"""could this name be on another computer? reads the name only, looks at no file.

    Windows takes "/" and "\" alike, and has three more ways to write such a name, starting with
    "\\?\", "\\.\" and "\??\". some places keep your own folders on a server. a name inside `roots`
    (our folders and Clang's) is on a computer already in use.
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
    """the whole path of a file Clang named, or None when we must not look for it.

    a relative name is in `folder`. the path can be outside `roots`: the caller decides.
    """
    whole = str(folder / named) if folder else named
    return None if far(named, roots) or far(whole, roots) else Path(whole).resolve()

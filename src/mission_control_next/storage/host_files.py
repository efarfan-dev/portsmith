"""check private app and account files really are private on this computer."""

from typing import Any, Iterator, TextIO, Union, cast

from contextlib import contextmanager
from functools import lru_cache
import csv
import os
from pathlib import Path
import subprocess
import stat


@lru_cache(maxsize=1)
def windows_sid() -> str:
    """the current Windows user, for file permissions."""
    whoami = Path(os.environ["SystemRoot"]) / "System32/whoami.exe"
    result = subprocess.run(
        [str(whoami), "/user", "/fo", "csv", "/nh"],
        capture_output=True,
        text=True,
        errors="replace",  # the account's number only, never its name (could be in any script)
        check=True,
        timeout=5,
    )
    return next(csv.reader(result.stdout.splitlines()))[-1]


def protect(path: Union[str, Path]) -> None:
    """lock a workspace file or folder down to the allowed local accounts."""
    path = Path(path)
    if os.name != "nt":
        path.chmod(0o700 if path.is_dir() else 0o600)
        return
    acl = Path(os.environ["SystemRoot"]) / "System32/icacls.exe"
    inheritance = "(OI)(CI)" if path.is_dir() else ""
    subprocess.run(
        [
            str(acl),
            str(path),
            "/inheritance:r",
            "/grant:r",
            "*" + windows_sid() + ":" + inheritance + "F",
            "*S-1-5-18:" + inheritance + "F",
        ],
        check=True,
        capture_output=True,
        timeout=10,
    )


def is_private(path: Path) -> bool:
    """is this path private to its owner?"""
    if os.name != "nt":
        return not bool(path.stat().st_mode & 0o077)
    # check SIDs, so display language doesn't matter. read the access list through .NET, part of
    # PowerShell itself: Get-Acl is in a module that Windows PowerShell can fail to load when it
    # inherits PSModulePath from PowerShell 7, and then a private file looks open.
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    # S-1-3-4 = "owner rights": whoever owns the file, checked on the next line, so nobody else.
    # Python 3.13 adds it to every 0o700 folder it makes, and files inside get it too.
    kind = "Directory" if path.is_dir() else "File"
    script = (
        "$ErrorActionPreference='Stop';$a=[System.IO." + kind + "]::GetAccessControl($env:MC_ACL_PATH);"
        "$t=[System.Security.Principal.SecurityIdentifier];"
        "$ok=@($env:MC_OWNER,'S-1-5-18','S-1-5-32-544');"
        "if($a.GetOwner($t).Value -notin $ok){exit 1};"
        "$ok+='S-1-3-4';"
        "foreach($r in $a.GetAccessRules($true,$true,$t)){"
        "if($r.AccessControlType -eq 'Allow' -and $r.IdentityReference.Value -notin $ok){exit 1}}"
    )
    result = subprocess.run(
        [str(shell), "-NoProfile", "-NonInteractive", "-Command", script],
        env=dict(os.environ, MC_ACL_PATH=str(path), MC_OWNER=windows_sid()),
        capture_output=True,
        timeout=10,
    )
    return result.returncode == 0


def lock_exclusive(handle: TextIO) -> None:
    """get exclusive access before changing a shared workspace file."""
    if os.name == "nt":
        import msvcrt

        handle.seek(0, os.SEEK_END)
        if handle.tell() == 0:
            handle.write(" ")
            handle.flush()
        handle.seek(0)
        cast(Any, msvcrt).locking(handle.fileno(), cast(Any, msvcrt).LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)


@contextmanager
def workspace_owner(workspace: Union[str, Path]) -> Iterator[None]:
    """one OS-held writer lease for as long as the app serves."""
    local = Path(workspace) / ".local"
    if local.is_symlink():
        raise ValueError("Choose a workspace with a regular local storage directory.")
    local.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = local / "server.lock"
    if path.is_symlink():
        raise ValueError("The workspace ownership file must be a regular file.")
    flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags, 0o600), "r+") as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            raise ValueError("The workspace ownership file must be a regular file.")
        try:
            lock_exclusive(handle)
        except (BlockingIOError, PermissionError):
            raise ValueError(
                "Another Portsmith server owns this workspace. Open that server or select a separate copy."
            ) from None
        # closing the descriptor drops the lock, even after a crash.
        # keep the file in place so every process locks the same one.
        yield

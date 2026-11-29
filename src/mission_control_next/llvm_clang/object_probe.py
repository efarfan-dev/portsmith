"""Run a freestanding Clang object probe within a restricted Linux filesystem."""

import ctypes
import os
from pathlib import Path
import platform
import resource
import sys
from typing import Any, cast


def restrict_files(directory: Path) -> None:
    """Limit the object inspection process to files it is allowed to read or write."""
    # Linux UAPI landlock.h. These syscall numbers are shared by the two release architectures.
    if platform.machine().lower() not in ("x86_64", "amd64", "aarch64", "arm64"):
        raise OSError("This host has no supported object-probe sandbox.")
    libc = ctypes.CDLL(None, use_errno=True)

    def checked(result: int) -> int:
        if result < 0:
            error = ctypes.get_errno()
            raise OSError(error, os.strerror(error))
        return result

    class Rule(ctypes.Structure):
        _pack_ = 1
        _fields_ = [("access", ctypes.c_uint64), ("parent", ctypes.c_int32)]

    abi = checked(libc.syscall(444, 0, 0, 1))
    if abi < 3:
        raise OSError("Landlock ABI 3 or later is required.")
    read = (1 << 0) | (1 << 2) | (1 << 3)
    handled = ctypes.c_uint64((1 << 15) - 1)
    ruleset = checked(libc.syscall(444, ctypes.byref(handled), ctypes.sizeof(handled), 0))
    try:
        entries = [
            (Path("/usr"), read),
            (Path("/lib"), read),
            (Path("/lib64"), read),
            (Path("/etc/ld.so.cache"), 1 << 2),
            (Path("/dev/null"), (1 << 1) | (1 << 2)),
            (directory, (1 << 2) | (1 << 3)),
        ]
        # The output is pre-created and the compiler is the only process allowed to write it.
        entries.append((directory / "probe.o", (1 << 1) | (1 << 2) | (1 << 14)))
        for path, access in entries:
            if path.exists():
                fd = os.open(path, cast(Any, os).O_PATH | os.O_CLOEXEC)
                try:
                    checked(libc.syscall(445, ruleset, 1, ctypes.byref(Rule(access, fd)), 0))
                finally:
                    os.close(fd)
        checked(libc.prctl(38, 1, 0, 0, 0))
        checked(libc.syscall(446, ruleset, 0))
    finally:
        os.close(ruleset)


if __name__ == "__main__":
    folder = Path.cwd().resolve()
    command = sys.argv[1:]
    if not command or not Path(command[0]).resolve().is_relative_to("/usr"):
        raise SystemExit("Select the packaged system Clang.")
    try:
        restrict_files(folder)
    except OSError as error:
        print("Object probe isolation unavailable:", error, file=sys.stderr)
        raise SystemExit(125) from None
    resource.setrlimit(resource.RLIMIT_FSIZE, (1048576, 1048576))
    resource.setrlimit(resource.RLIMIT_CPU, (10, 10))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    os.execv(command[0], command)

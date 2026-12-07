"""bounded IO for trusted provider CLIs only. never gets project commands."""

from typing import Any, Optional, Union
from pathlib import Path
import os
import subprocess
import tempfile
import time


def provider_environment() -> Any:
    """the host settings a provider process may inherit."""
    return {
        k: os.environ[k]
        for k in (
            "PATH",
            "HOME",
            "USER",
            "LOGNAME",
            "LANG",
            "TMPDIR",
            "SYSTEMROOT",
            "SystemRoot",
            "WINDIR",
            "USERPROFILE",
            "APPDATA",
            "LOCALAPPDATA",
            "TEMP",
            "TMP",
            "PATHEXT",
            "SSL_CERT_FILE",
            "SSL_CERT_DIR",
        )
        if k in os.environ
    }


def compiler_environment() -> Any:
    """what this computer's own Clang starts with: the same, plus the standard folders on Windows.

    Clang finds the Visual Studio and Windows headers through these. without them, every file
    that includes a standard header can't be read on Windows.
    """
    folders = (
        "ALLUSERSPROFILE",
        "ProgramData",
        "ProgramFiles",
        "ProgramFiles(x86)",
        "ProgramW6432",
        "CommonProgramFiles",
        "CommonProgramFiles(x86)",
        "SystemDrive",
    )
    found = {name: os.environ[name] for name in folders if name in os.environ} if os.name == "nt" else {}
    return dict(provider_environment(), **found)


def compiler_switches() -> list[str]:
    """what this computer's Clang must be told to read this computer's headers.

    Visual Studio's C++ headers refuse any Clang older than the one they were tested with (the newest
    want Clang 22). this is Microsoft's own switch to read them anyway. we only read with it, never
    build. a file that still can't be read is reported as not read.
    """
    return ["-D_ALLOW_COMPILER_AND_STL_VERSION_MISMATCH"] if os.name == "nt" else []


# how long a model may take on one non-repair request (explanations, test planning, translation,
# reading aids). was 120 s, which cut off slower, careful answers. repairs have no limit of their own.
MODEL_REQUEST_SECONDS = 900


def capture(
    argv: list,
    *,
    stdin: Optional[bytes] = None,
    seconds: Optional[int] = 60,
    limit: int = 8 * 1048576,
    env: Optional[dict] = None,
    cwd: Optional[Union[Path, str]] = None,
    cancel: Any = None,
    on_output: Any = None,
    on_stdout: Any = None,
) -> Any:
    """collect bounded process output, with progress and cancel."""
    with (
        tempfile.TemporaryDirectory(prefix="mc-provider-io-") as scratch,
        (Path(scratch) / "stdout").open("w+b") as out,
        (Path(scratch) / "stdout").open("rb") as reader,
        tempfile.TemporaryFile() as err,
        tempfile.TemporaryFile() as inp,
    ):

        def read_metering() -> None:
            if on_stdout and reader.tell() < limit:
                chunk = reader.read(max(0, min(os.fstat(out.fileno()).st_size, limit) - reader.tell()))
                if chunk:
                    on_stdout(chunk)

        inp.write(stdin or b"")
        inp.seek(0)
        process = subprocess.Popen(
            argv,
            stdin=inp,
            stdout=out,
            stderr=err,
            env=env or provider_environment(),
            cwd=cwd,
            start_new_session=os.name != "nt",
        )
        started = time.monotonic()
        deadline = started + seconds if seconds is not None else None
        last_status = started
        observed = 0
        try:
            while process.poll() is None:
                read_metering()
                if cancel is not None and cancel.is_set():
                    raise ValueError("Provider request canceled; preserve the exact saved attempt before new work.")
                size = os.fstat(out.fileno()).st_size
                if on_output is not None and size > observed:
                    on_output()
                    observed = size
                now = time.monotonic()
                if deadline is not None and now > deadline:
                    raise ValueError("Application timeout after " + str(seconds) + " seconds.")
                err_size = os.fstat(err.fileno()).st_size
                if max(size, err_size) > limit:
                    raise ValueError(
                        f"Application output limit {limit} bytes exceeded: stdout={size}, stderr={err_size}."
                    )
                if on_output and now - last_status >= 20:
                    on_output()
                    last_status = now
                time.sleep(0.05)
            out.seek(0)
            err.seek(0)
            raw, diagnostic = out.read(limit + 1), err.read(limit + 1)
            if len(raw) > limit or len(diagnostic) > limit:
                raise ValueError(f"Application output limit {limit} bytes exceeded after process exit.")
            return process.returncode, raw, diagnostic
        finally:
            if process.poll() is None:
                import signal

                if os.name == "nt":
                    process.kill()
                else:
                    os.killpg(process.pid, signal.SIGKILL)
            process.wait()
            read_metering()

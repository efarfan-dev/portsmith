"""Optional application-host RAM inventory; never a submitted-program estimate."""

import ctypes
import os
import platform


def local_memory(detect: bool = False) -> dict:
    """Report installed RAM on the backend host when detection is requested."""
    result = {
        "scope": "Computer running the local application backend",
        "detected": False,
        "installed_bytes": None,
        "installed_GiB": None,
        "program_peak_memory": "Not measured",
        "github_runner_memory": "Not recorded by the current execution receipt",
        "intended_target_memory": "User-declared separately; not inferred from this computer",
    }
    if not detect:
        result["state"] = "Optional detection not requested"
        return result
    try:
        if platform.system() == "Darwin":
            count = ctypes.c_uint64()
            size = ctypes.c_size_t(ctypes.sizeof(count))
            library = ctypes.CDLL("/usr/lib/libSystem.B.dylib", use_errno=True)
            if library.sysctlbyname(b"hw.memsize", ctypes.byref(count), ctypes.byref(size), None, 0) != 0:
                raise OSError("Installed RAM detection unavailable")
            total = count.value
        else:
            total = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
        if not isinstance(total, int) or total <= 0:
            raise ValueError("No installed RAM inventory returned")
        result.update(
            detected=True,
            installed_bytes=total,
            installed_GiB=round(total / 1024**3, 2),
            state="Installed RAM inventory only; no program-fit or instruction-compatibility conclusion",
        )
    except (OSError, ValueError, AttributeError):
        result["state"] = "Installed RAM detection unavailable; workflow can continue"
    return result

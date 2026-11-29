"""Start the packaged desktop app or one of its own child processes."""

import os
from pathlib import Path
import runpy
import sys

from mission_control_next.startup import launcher, processes

CHILDREN = {
    "mission_control_next": "mission_control_next.__main__",
    "mission_control_next.workflow.repairs.repair_delivery": "mission_control_next.workflow.repairs.repair_delivery",
    "mission_control_next.llvm_clang.symbol_probe": "mission_control_next.llvm_clang.symbol_probe",
    "mission_control_next.llvm_clang.object_probe": "mission_control_next.llvm_clang.object_probe",
}


def restore_streams():
    """Use redirected pipes when a windowed Windows executable has no Python streams."""
    for name, number, mode in (("stdin", -10, "r"), ("stdout", -11, "w"), ("stderr", -12, "w")):
        if getattr(sys, name) is not None:
            continue
        if os.name != "nt":
            setattr(sys, name, open(os.devnull, mode, encoding="utf-8"))
            continue
        import ctypes
        import msvcrt

        get_handle = ctypes.windll.kernel32.GetStdHandle
        get_handle.restype = ctypes.c_void_p
        handle = get_handle(number)
        if handle in (None, ctypes.c_void_p(-1).value):
            stream = open(os.devnull, mode, encoding="utf-8")
        else:
            stream = os.fdopen(msvcrt.open_osfhandle(handle, os.O_BINARY), mode, encoding="utf-8", closefd=False)
        setattr(sys, name, stream)


def verify_worker():
    """Check the shipped helper files with the packaged application's own worker reader."""
    import hashlib
    import json
    from mission_control_next.github import wire, worker

    folder = Path(worker.__file__).with_name("worker_template")
    provenance = json.loads(folder.with_name("worker_provenance.json").read_text(encoding="utf-8"))
    names = {
        wire.WORKFLOW if name == "tools/ci/project_execution.workflow.yml" else name: digest
        for name, digest in provenance.items()
    }
    if {name: hashlib.sha256((folder / name).read_bytes()).hexdigest() for name in names} != names:
        raise SystemExit("The packaged helper differs from its reviewed fingerprints.")
    for release in (None, *worker.ARCHIVES):
        files = worker.bundle("portsmith-check/stand-in", release=release)
        if set(files) != set(names):
            raise SystemExit(f"The packaged helper has the wrong files for {release}.")
    print(f"Verified {len(names)} helper fingerprints and read {len(worker.ARCHIVES)} archived helpers.")


def main():
    """Use the installed launcher's loopback and browser behavior."""
    from multiprocessing import freeze_support

    freeze_support()
    restore_streams()
    if sys.argv[1:2] == [processes.INTERNAL]:
        module = next(iter(sys.argv[2:3]), "")
        del sys.argv[1:3]
        if module == "mission_control_next.launcher":
            return launcher.main()
        if module not in CHILDREN:
            raise SystemExit("Unknown Portsmith process.")
        return runpy.run_module(CHILDREN[module], run_name="__main__", alter_sys=True)
    if sys.argv[1:] == ["--verify-worker"]:
        return verify_worker()
    if sys.argv[1:2] not in (["stop"], ["status"]):
        sys.argv[1:1] = ["start", "--desktop"]
    return launcher.main()


if __name__ == "__main__":
    main()

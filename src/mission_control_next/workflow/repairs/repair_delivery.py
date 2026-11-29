"""Collect a single reviewed request across workbench restarts."""

from typing import Any
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

from mission_control_next.workflow.records import journal
from mission_control_next.startup.processes import module_command


def marker(workspace: Path, request: Any) -> Any:
    """Locate the private delivery receipt for a saved repair request."""
    folder = Path(workspace) / ".local" / "delivery"
    folder.mkdir(mode=0o700, exist_ok=True)  # owner-only, like the rest of the workspace's private files
    return folder / (request["id"] + ".json")


def launch(workspace: Path, request: Any) -> None:
    """Start background delivery of an approved repair request once."""
    path = marker(workspace, request)
    path.touch(mode=0o600, exist_ok=False)
    process = subprocess.Popen(
        module_command(__name__, str(workspace), request["id"]),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=(os.name == "posix"),
    )
    threading.Thread(target=process.wait, daemon=True).start()


def collect(workspace: Path, request: Any, token: Any) -> Any:
    """Wait for the recorded outcome of a background repair request."""
    from mission_control_next.workflow.guided.journey import finish_proposal

    path = marker(workspace, request)
    while True:
        response = journal.child(workspace, request, "repair-response")
        if response:
            return finish_proposal(workspace, request, response)
        failure = journal.child(workspace, request, "repair-failure")
        if failure:
            raise ValueError("This request was already reserved. " + failure["document"]["message"])
        if token.is_set():
            raise ValueError("The workbench stopped monitoring this request.")
        if not path.exists() or time.time() - path.stat().st_mtime > 45:
            raise ValueError(
                "Delivery status is unavailable. The request is preserved. Reopen to collect its response."
            )
        time.sleep(1)


def run(workspace: Path, identifier: Any) -> Any:
    """Deliver a saved repair request and leave a receipt the parent process can recover."""
    from mission_control_next.workflow.guided.journey import deliver_proposal
    from mission_control_next.workflow.repairs.repair import RepairEngineer

    request = journal.get(workspace, identifier, "repair-request")
    path = marker(workspace, request)
    token = threading.Event()
    done = threading.Event()

    def monitor() -> None:
        while not done.wait(2):
            path.touch()
            if journal.child(workspace, request, "provider-cancellation"):
                token.set()

    monitor_thread = threading.Thread(target=monitor, daemon=True)
    monitor_thread.start()
    try:
        deliver_proposal(workspace, request, token, RepairEngineer(workspace))
    finally:
        done.set()
        monitor_thread.join()
        path.touch()


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2])

"""How Portsmith answers the browser: the bytes of an answer, and the words of an error.

Every answer, good or bad, is built here so that the page always receives the same shapes: JSON
with sorted keys, a download with its file name, or {"error": ..., "message": ...} where the
message is a sentence a person can act on.
"""

import json
import logging
import socket
import sqlite3

from typing import Any, Optional

from fastapi import Request, Response

from mission_control_next.web_api import public_data
from mission_control_next.file_handling.validation import UploadError
from mission_control_next.storage.project_store import IntegrityError

LOGGER = logging.getLogger("mission_control_next.api")
# Every kind of failure the server turns into a worded answer instead of a crash page.
EXPECTED_FAILURES = (PermissionError, UploadError, IntegrityError, sqlite3.Error, ValueError, TypeError, OSError)
UNEXPECTED = {
    "error": "UnexpectedError",
    "message": "Portsmith ran into a problem it did not expect, so this action was not confirmed. Refresh to check the saved status before trying again.",
}
UNKNOWN_PAGE = {
    "error": "Unknown resource",
    "message": "Portsmith does not have that page or action. Refresh the page and try again.",
}


def answer(
    status: int, value: Any, content_type: str = "application/json; charset=utf-8", filename: Optional[str] = None
) -> Response:
    """Keep the existing bytes, JSON encoding and download headers."""
    raw = value if isinstance(value, bytes) else json.dumps(public_data.external(value), sort_keys=True).encode()
    # Starlette otherwise adds a charset to static text assets. Keep the exact
    # existing media types, including the explicit charset on JSON/source text.
    headers = {"Content-Type": content_type}
    if filename:
        headers["Content-Disposition"] = 'attachment; filename="' + filename + '"'
    return Response(raw, status_code=status, media_type=content_type, headers=headers)


def error_answer(request: Request, error: BaseException) -> Response:
    """Turn a service failure into a safe HTTP status and a message the browser can show."""
    # Errors raised by the operating system or the network carry text meant for programmers
    # ("[Errno 28] No space left on device: '/private/...'"), often with a private path in it.
    # Those are logged in full and answered in plain words. Errors Portsmith raises itself have
    # no error number and already say what to do, so their own message is shown.
    if isinstance(error, TimeoutError) and not isinstance(error, ConnectionError):
        LOGGER.error("Timed out: %s %s; %s", request.method, request.url.path, error)
        return answer(
            504,
            {
                "error": "TimedOut",
                "message": "Portsmith waited too long for something it needed and stopped. Try again; if it keeps happening, check the internet connection.",
            },
        )
    if isinstance(error, (ConnectionError, socket.gaierror)):
        LOGGER.error("Network failure: %s %s; %s: %s", request.method, request.url.path, type(error).__name__, error)
        return answer(
            503,
            {
                "error": "NetworkError",
                "message": "Portsmith could not reach a service it needed. Check the internet connection, then try again. Nothing was changed by this attempt unless the page shows otherwise after a refresh.",
            },
        )
    if isinstance(error, OSError) and getattr(error, "errno", None) is not None:
        LOGGER.error("File failure: %s %s; %s: %s", request.method, request.url.path, type(error).__name__, error)
        full = error.errno == 28
        return answer(
            507 if full else 500,
            {
                "error": "StorageError",
                "message": (
                    "This computer has run out of disk space, so Portsmith could not save its work. Free some space, then try again."
                    if full
                    else "Portsmith could not read or save one of its own files. Check that the disk is available and that Portsmith may write to its folder, then try again."
                ),
            },
        )
    if isinstance(error, TypeError):
        LOGGER.error("Unreadable request: %s %s; %s", request.method, request.url.path, error)
        return answer(
            400,
            {
                "error": "RequestError",
                "message": "Portsmith could not understand that request. Refresh the page and try again.",
            },
        )
    if isinstance(error, PermissionError):
        status = 403
    elif isinstance(error, (UploadError, IntegrityError)):
        status = 422
    elif isinstance(error, sqlite3.Error):
        LOGGER.error(
            "Local storage failure: %s %s; sqlite_code=%s sqlite_name=%s",
            request.method,
            request.url.path,
            getattr(error, "sqlite_errorcode", "unavailable"),
            getattr(error, "sqlite_errorname", "unavailable"),
        )
        return answer(
            503,
            {
                "error": type(error).__name__,
                "message": "Portsmith could not access saved progress. Reopen this same project to recover its recorded attempt before deciding on another action.",
            },
        )
    else:
        status = 400
    message = public_data.safe_message(error, request.app.state.workspace)
    # A few messages from the storage layer are written for the command line ("Use the exact ID
    # from 'projects'") or in its own vocabulary ("baseline record"). In the app these are what
    # someone sees after following an old link or clearing a project, so they are said plainly.
    for internal, plain in _PLAIN_WORDS:
        if message.startswith(internal):
            message, status = plain, 404
            break
    for internal, plain in _TOO_BIG_OR_CUT:
        if message.startswith(internal):
            message = plain
            break
    return answer(status, {"error": type(error).__name__, "message": message})


_PLAIN_WORDS = (
    (
        "Saved baseline record not found",
        "That run could not be found. It may have been cleared from Projects. Open Projects to pick another.",
    ),
    (
        "Project not found in this workspace",
        "That project could not be found. It may have been removed. Open Projects to pick another.",
    ),
    ("Supply one id", "This link does not say which run to open. Open Projects to pick one."),
)
# Transport-level refusals someone can reach from the page: a very large upload, or a connection
# that dropped part-way. The status stays as it was; only the words change.
_TOO_BIG_OR_CUT = (
    (
        "Request exceeds the bounded upload/action limit",
        "That upload is too large for Portsmith. Choose a smaller file, or a ZIP of a smaller part of the project.",
    ),
    (
        "Request body exceeds its declared Content-Length",
        "The upload did not arrive whole. Nothing was added. Try again.",
    ),
    ("Incomplete request body", "The upload did not arrive whole. Nothing was added. Try again."),
)

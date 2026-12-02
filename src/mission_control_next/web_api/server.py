"""Portsmith's local web server: FastAPI on this computer only.

This file wires the server together and guards the door. The rest is in four small files:

* requests      the shape of every request, checked before any work is done
* reads         what a page can ask for (GET), one small function per address
* actions       the actions a page may send (POST /api/actions), by name
* answers       how answers and errors are worded and encoded

Nothing here decides what Portsmith does: every address hands over to the same application
services the command line uses.
"""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import asynccontextmanager, contextmanager
from email.message import Message
import inspect
import json
from pathlib import Path
import secrets
import socket
from typing import Annotated, Any, Union, cast, get_type_hints

from fastapi import Depends, FastAPI, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import State
from starlette.requests import ClientDisconnect
import uvicorn

from mission_control_next import application as app
from mission_control_next.web_api import reads as api_reads, public_data
from mission_control_next.web_api.actions import call, operations, public_result
from mission_control_next.web_api.answers import EXPECTED_FAILURES, LOGGER, UNEXPECTED, answer, error_answer
from mission_control_next.web_api.requests import Action, Upload, explain, one_value_each
from mission_control_next.web_api.voice import MAX_REQUEST, NotNow, Speech, Voice, installed
from mission_control_next.project_analysis.inspection import strict_json

__all__ = ["GET_ROUTES", "MAX_BODY", "Server", "call", "create_app", "operations", "serve"]

MAX_BODY = 17 * 1024 * 1024  # the largest upload accepted, in bytes
MAX_ACTION = 262144  # the largest action accepted, in bytes
GET_ROUTES = tuple(address for address, _ in api_reads.PAGES)
SAFETY_HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; worker-src 'none'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
}


def _trusted(request: Request) -> None:
    """Refuse anything that is not this computer's own browser page talking to this server."""
    state = request.app.state
    host = request.headers.get("host", "")
    if request.headers.getlist("host") != [host] or host not in state.allowed_hosts:
        raise PermissionError("Use the local backend's exact loopback address.")
    origins = request.headers.getlist("origin")
    if origins and origins != ["http://" + host]:
        raise PermissionError("Cross-origin access is not enabled.")
    if request.method == "POST":
        tokens = request.headers.getlist("x-mission-control-session")
        if len(tokens) != 1 or not secrets.compare_digest(tokens[0], state.session_token):
            raise PermissionError("Refresh the local application before submitting an action.")


async def _body(request: Request) -> bytes:
    """Read a request body of exactly its declared length, never more than MAX_BODY.

    FastAPI's own body reading has no size limit, so uploads and actions are read here instead.
    """
    if request.headers.getlist("transfer-encoding"):
        raise ValueError("Use a bounded Content-Length body.")
    lengths = request.headers.getlist("content-length")
    if len(lengths) != 1:
        raise ValueError("Use one bounded Content-Length body.")
    length = int(lengths[0])
    if not 0 <= length <= MAX_BODY:
        raise ValueError("Request exceeds the bounded upload/action limit.")
    chunks, received = [], 0
    try:
        async for chunk in request.stream():
            received += len(chunk)
            if received > length:
                raise ValueError("Request body exceeds its declared Content-Length.")
            chunks.append(chunk)
    except ClientDisconnect:
        raise ValueError("Incomplete request body.") from None
    if received != length:
        raise ValueError("Incomplete request body.")
    return b"".join(chunks)


async def _body_in_time(request: Request) -> bytes:
    try:
        return await asyncio.wait_for(_body(request), timeout=30)
    except asyncio.TimeoutError:
        raise ValueError("Incomplete request body.") from None


def _content_type(request: Request) -> str:
    header = Message()
    header["Content-Type"] = request.headers.get("content-type", "")
    return header.get_content_type()


@contextmanager
def _comparison_branch(request: Request) -> Iterator[None]:
    """While answering, read from the half of a side-by-side comparison the request named, if any."""
    found = cast(State, request.state).comparison_branch
    if found is None:
        yield
        return
    from mission_control_next.storage.workflow_scope import use

    with use(found):
        yield


def _page_endpoint(function: Callable[..., Any]) -> tuple[Callable[..., Response], type[BaseModel]]:
    """Wrap a function from api_reads as a FastAPI endpoint.

    The function names what it needs (`workspace`, `asked`, `request`) and returns data or a
    finished answer. FastAPI sees an endpoint whose `asked` is a query model, so it checks the
    address before the function is called.
    """
    model = get_type_hints(function)["asked"]
    wanted = tuple(inspect.signature(function).parameters)

    def endpoint(request: Request, asked: Any) -> Response:
        workspace = request.app.state.workspace
        available = {"workspace": workspace, "asked": asked, "request": request}
        with _comparison_branch(request):
            result = function(**{name: available[name] for name in wanted})
            if isinstance(result, Response):
                return result
            return answer(200, public_data.response(result, workspace))

    endpoint.__name__ = function.__name__
    endpoint.__doc__ = function.__doc__
    endpoint.__annotations__ = {"request": Request, "asked": Annotated[model, Query()]}
    return endpoint, model


async def upload(request: Request, asked: Annotated[Upload, Query()]) -> Response:
    """POST /api/import: add a project. The body is the file's own bytes."""
    raw = await _body_in_time(request)
    if _content_type(request) != "application/octet-stream":
        raise ValueError("Upload file bytes as application/octet-stream.")
    workspace = request.app.state.workspace
    value: Any = await run_in_threadpool(
        app.import_submission,
        asked.filename,
        raw,
        asked.name,
        workspace,
        draft=asked.draft == "1",
        intake_key=asked.intake,
        original=asked.original,
        target=asked.target,
    )
    return answer(200, value)


def _act(workspace: Path, raw: bytes) -> Response:
    """Carry out one action. The body must be JSON with exactly `operation` and `arguments`."""
    try:
        action = Action.model_validate(strict_json(raw.decode()))
    except ValidationError:
        raise ValueError("Supply operation and arguments.") from None
    result = call(workspace, action.operation, action.arguments)
    return answer(200, public_result(workspace, action.operation, result, action.arguments))


async def act(request: Request) -> Response:
    """POST /api/actions: carry out one named operation."""
    raw = await _body_in_time(request)
    if _content_type(request) != "application/json" or len(raw) > MAX_ACTION:
        raise ValueError("Use a bounded JSON action.")
    return await run_in_threadpool(_act, request.app.state.workspace, raw)


async def say(request: Request) -> Response:
    """POST /tts: read a sentence or two aloud. The answer is empty when there is no natural voice here."""
    raw = await _body_in_time(request)
    if _content_type(request) != "application/json" or len(raw) > MAX_REQUEST:
        raise ValueError("Send a short piece of text as JSON.")
    try:
        asked = Speech.model_validate(strict_json(raw.decode()))
    except ValidationError:
        raise ValueError("Send a short piece of text as JSON.") from None
    try:
        sound = await run_in_threadpool(request.app.state.voice.say, asked.text)
    except NotNow:
        return answer(503, {"error": "VoiceNotReady", "message": "The natural voice could not speak this time."})
    return Response(status_code=204) if sound is None else answer(200, sound, "audio/wav")


async def unknown_action(request: Request) -> Response:
    """Return the browser's standard missing-endpoint reply for an unrecognized action."""
    await _body_in_time(request)
    return answer(404, {"error": "Unknown endpoint"})


def _list_addresses(api: FastAPI) -> None:
    """Tell FastAPI every address Portsmith answers. The catch-all for page files goes last."""

    def listed(address: str, function: Callable[..., Any], **options: Any) -> None:
        endpoint, model = _page_endpoint(function)
        api.add_api_route(
            address,
            endpoint,
            methods=["GET"],
            response_class=Response,
            dependencies=[Depends(one_value_each(model))],
            **options,
        )

    for address, function in api_reads.PAGES:
        listed(address, function, name=address.rsplit("/", 1)[-1])
    api.add_api_route(
        "/api/import",
        upload,
        methods=["POST"],
        response_class=Response,
        name="import",
        dependencies=[Depends(one_value_each(Upload))],
    )
    api.add_api_route("/api/actions", act, methods=["POST"], response_class=Response, name="actions")
    api.add_api_route("/tts", say, methods=["POST"], response_class=Response, name="say")
    listed("/{asset_path:path}", api_reads.page_file, include_in_schema=False)
    api.add_api_route("/{unknown_path:path}", unknown_action, methods=["POST"], include_in_schema=False)


def create_app(workspace: Union[str, Path], port: int = 8765, *, initialize: bool = False) -> FastAPI:
    """Create the real ASGI application without initializing or changing storage."""

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        from mission_control_next.storage.database import inspect_database
        from mission_control_next.storage.host_files import workspace_owner
        from mission_control_next.workflow.guided import journey

        owned = application.state.workspace
        with workspace_owner(owned):
            if initialize or inspect_database(owned).get("schema_upgrade_required"):
                await run_in_threadpool(app.initialize, owned)
            await run_in_threadpool(journey.recover, owned)
            try:
                yield
            finally:
                try:
                    journey.shutdown(owned)
                finally:
                    application.state.voice.close()

    api = FastAPI(
        title="Portsmith",
        lifespan=lifespan,
        version=app.__version__,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        redirect_slashes=False,
    )
    api.state.workspace = Path(workspace).resolve()
    api.state.session_token = secrets.token_urlsafe(32)
    api.state.voice = Voice(installed())
    api.state.allowed_hosts = {"127.0.0.1:" + str(port), "localhost:" + str(port)}

    @api.middleware("http")
    async def local_contract(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        try:
            _trusted(request)
            response = await call_next(request)
        except EXPECTED_FAILURES as error:
            response = error_answer(request, error)
        except Exception:
            # Anything unforeseen still answers in the app's own JSON shape, so the page can say
            # what happened instead of "unreadable confirmation". The detail goes to the log only.
            LOGGER.exception("Unexpected failure: %s %s", request.method, request.url.path)
            response = answer(500, UNEXPECTED)
        response.headers.update(SAFETY_HEADERS)
        return response

    @api.exception_handler(RequestValidationError)
    async def refused_by_fastapi(request: Request, error: RequestValidationError) -> Response:
        # FastAPI's own refusal would be a 422 in its own shape. Say it the way every other
        # refusal is said, so the page has one kind of error to show.
        return error_answer(request, ValueError(explain(error)))

    _list_addresses(api)
    return api


class Server:
    """Loopback-only Uvicorn owner; retains the launcher's lifecycle contract."""

    def __init__(self, address: tuple[str, int], workspace: Union[str, Path], *, initialize: bool = False) -> None:
        if address[0] != "127.0.0.1":
            raise ValueError("The local prototype binds only to 127.0.0.1.")
        self.workspace = Path(workspace).resolve()
        self._serving = False
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.socket.bind(address)
            self.socket.listen(128)
            self.server_address = self.socket.getsockname()
            self.app = create_app(self.workspace, self.server_address[1], initialize=initialize)
            self.session_token = self.app.state.session_token
            self.engine = uvicorn.Server(
                uvicorn.Config(
                    self.app,
                    host=address[0],
                    port=self.server_address[1],
                    access_log=False,
                    log_level="warning",
                    server_header=False,
                    proxy_headers=False,
                    http="h11",
                    loop="asyncio",
                    ws="none",
                )
            )
        except BaseException:
            self.socket.close()
            raise

    def serve_forever(self) -> None:
        """Run the local web server until the host requests a shutdown."""
        self._serving = True
        try:
            self.engine.run(sockets=[self.socket])
        except KeyboardInterrupt:
            pass  # Uvicorn already completed its signal-driven shutdown.
        finally:
            self._serving = False
            self.socket.close()

    def shutdown(self) -> None:
        """Ask the running web server to finish serving and exit."""
        self.engine.should_exit = True

    def server_close(self) -> None:
        """Release the listener used by the local web server."""
        if self._serving:
            # Uvicorn must unregister its listening socket before it is closed.
            self.shutdown()
        else:
            self.socket.close()

    def __enter__(self) -> "Server":
        return self

    def __exit__(self, *_: Any) -> None:
        self.server_close()


def serve(workspace: Union[str, Path], port: int = 8765) -> None:
    """Serve Portsmith from a loopback address for the desktop browser."""
    with Server(("127.0.0.1", port), workspace) as server:
        print(
            json.dumps(
                {
                    "url": "http://127.0.0.1:" + str(server.server_address[1]),
                    "workspace": str(server.workspace),
                    "transport": "Portsmith browser and shared API",
                }
            ),
            flush=True,
        )
        server.serve_forever()

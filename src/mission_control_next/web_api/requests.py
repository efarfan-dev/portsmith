"""The shape of every request the browser may send, checked before any work is done.

Three kinds of request reach Portsmith:

* a page asks for something (GET). Each address has a small model below naming what it may be
  asked with. FastAPI fills the model from the address and refuses a request that does not fit.
* a page sends an action (POST /api/actions): an operation name and its arguments. The arguments
  are checked against the type hints of the function that carries the operation out.
* a page uploads a project (POST /api/import).
"""

from functools import lru_cache
import inspect
from typing import Any, Awaitable, Callable, Optional, cast, get_type_hints
from urllib.parse import parse_qs

from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict, ValidationError, create_model, model_validator
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import State
from starlette.requests import Request


class Asked(BaseModel):
    """What any page request may carry: which half of a side-by-side comparison it is about."""

    model_config = ConfigDict(extra="ignore")
    comparison: Optional[str] = None
    branch: Optional[str] = None

    @model_validator(mode="before")
    @classmethod
    def _a_blank_value_counts_as_not_given(cls, values: Any) -> Any:
        return {name: value for name, value in values.items() if value != ""} if isinstance(values, dict) else values


class ById(Asked):
    """Carries the saved record identifier required by a lookup."""

    id: str


class ByProject(Asked):
    """Carries a project identifier for reads that span its revisions."""

    project: str


class ByProjectRevision(Asked):
    """Lets a lookup use a particular revision or the project's current source."""

    project: str
    revision: Optional[str] = None


class Events(Asked):
    """Lets the page narrow its active-operation feed to one project."""

    project: Optional[str] = None


class ComparisonStatus(Asked):
    """Carries the page's choice to refresh provider availability before a comparison."""

    refresh: Optional[str] = None


class Explanations(Asked):
    """Scopes a request for past answers to a project, revision, or guided check."""

    project: str
    revision: Optional[str] = None
    journey: Optional[str] = None


class ProviderUsage(Asked):
    """Chooses the provider and optional check shown in the usage panel."""

    provider: str
    journey: Optional[str] = None


class BaselineKit(Asked):
    """Selects a saved check and the capture format the person wants to download."""

    id: str
    format: Optional[str] = None


class RunDownload(Asked):
    """Selects an artifact and any requested assessment version or source translation."""

    id: str
    assessment: Optional[str] = None
    translation: Optional[str] = None


class CompiledObject(Asked):
    """Identifies the retained analysis and the object file within it."""

    id: str
    unit: int


class Memory(Asked):
    """Bounds the project history selection by revision, query, and context size."""

    project: str
    revision: Optional[str] = None
    query: Optional[str] = None
    max_items: int = 6
    max_bytes: int = 12288


class MemorySource(Asked):
    """Identifies the exact source record behind a memory citation in a revision."""

    project: str
    revision: str
    record: str


class MachineDifferences(Asked):
    """Two of the platforms Portsmith knows, to be compared as the local Clang describes them."""

    original: str
    target: str


class ModelRequestContext(Asked):
    """Identifies a model request in the project and revision that own it."""

    project: str
    request: str
    revision: Optional[str] = None


class OpenProject(Asked):
    """Selects the project and optional saved revision to open."""

    id: str
    revision: Optional[str] = None


class SourceFile(Asked):
    """Selects the source path, revision, and optional translation shown in the reader."""

    translation: Optional[str] = None
    id: str
    path: str
    revision: Optional[str] = None


class ByProvider(Asked):
    """Selects the integration whose available models the page needs."""

    provider: str


class Connections(Asked):
    """Lets the settings page ask for every integration or a single provider."""

    provider: Optional[str] = None


class SystemInfo(Asked):
    """Carries the page's choice to refresh the host memory reading."""

    detect: Optional[str] = None


class Export(Asked):
    """Selects a saved source ZIP and any approved English source revision to include."""

    id: str
    translation: Optional[str] = None
    english_revision: Optional[str] = None


class Evidence(Asked):
    """Identifies the exact member to return from a saved execution archive."""

    plan: str
    member: str


class Upload(Asked):
    """POST /api/import: the file's bytes are the body, everything else is in the address."""

    filename: str
    name: Optional[str] = None
    draft: Optional[str] = None
    intake: Optional[str] = None
    original: Optional[str] = None
    target: Optional[str] = None


class Action(BaseModel):
    """POST /api/actions: exactly these two members, nothing else."""

    model_config = ConfigDict(extra="forbid")
    operation: str
    arguments: Any


def one_value_each(model: type[BaseModel]) -> Callable[[Request], Awaitable[None]]:
    """A check to run before FastAPI fills `model`: no name given twice, no half-written pair.

    FastAPI on its own would quietly take the last of two values. A link that says two things is
    a broken link, so it is refused instead. When the request names one half of a side-by-side
    comparison, that half is looked up here and kept on the request for the answer to read from.
    """
    names = tuple(model.model_fields)

    async def check(request: Request) -> None:
        text = request.scope["query_string"].decode()  # as it was sent, not from `request.url`
        given = parse_qs(text, strict_parsing=True) if text else {}
        for name in names:
            if len(given.get(name, ())) > 1:
                raise ValueError("Supply one " + name + ".")
        comparison, branch = given.get("comparison"), given.get("branch")
        cast(State, request.state).comparison_branch = None
        if comparison or branch:
            if not comparison or not branch:
                raise ValueError("Supply both comparison and provider branch.")
            from mission_control_next.workflow.workspace.comparison import scope

            found: dict[str, Any] = await run_in_threadpool(
                scope, request.app.state.workspace, comparison[0], branch[0]
            )
            found["allow_history"] = True
            cast(State, request.state).comparison_branch = found

    return check


def explain(error: RequestValidationError) -> str:
    """One plain sentence for a request FastAPI refused, in the words the older checks used."""
    first = error.errors()[0]
    name = str(first["loc"][-1]) if first.get("loc") else "value"
    if first["type"] == "missing":
        return "Supply one " + name + "."
    return "This link has a value Portsmith does not accept (" + name + "). Open Projects to pick a run."


@lru_cache(maxsize=None)
def _arguments_model(function: Callable[..., Any]) -> type[BaseModel]:
    """A model of the arguments `function` accepts, built from its own signature and type hints."""
    hints = get_type_hints(function)
    fields: dict[str, Any] = {}
    for name, parameter in inspect.signature(function).parameters.items():
        if name == "workspace":  # chosen when the server starts; a request can never name it
            continue
        if parameter.kind in (parameter.VAR_POSITIONAL, parameter.VAR_KEYWORD):
            raise TypeError(function.__name__ + " must name every argument it accepts.")
        default = ... if parameter.default is inspect.Parameter.empty else parameter.default
        fields[name] = (hints.get(name, Any), default)
    return create_model(
        "ArgumentsOf_" + function.__name__, __config__=ConfigDict(extra="forbid", strict=True), **fields
    )


def check_arguments(operation: str, function: Callable[..., Any], arguments: Any) -> None:
    """Refuse an action whose arguments do not fit, before the operation starts any work.

    Raises TypeError naming only the arguments at fault. Their values are left out on purpose: one
    of them may be a key or a token, and this text goes to the log.
    """
    try:
        _arguments_model(function).model_validate(arguments)
    except ValidationError as error:
        faults = sorted({str(e["loc"][0]) + " (" + e["type"] + ")" for e in error.errors() if e.get("loc")})
        raise TypeError(operation + " was sent arguments that do not fit: " + ", ".join(faults)) from None

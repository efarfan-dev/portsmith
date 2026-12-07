"""the shape of every request the browser may send, checked before any work.

three kinds:

* a page asks for something (GET). each address has a small model below; FastAPI fills it and
  refuses what doesn't fit.
* a page sends an action (POST /api/actions): a name and its arguments, checked against the
  type hints of the function behind it.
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
    """what any request may carry: which half of a comparison it's about."""

    model_config = ConfigDict(extra="ignore")
    comparison: Optional[str] = None
    branch: Optional[str] = None

    @model_validator(mode="before")
    @classmethod
    def _a_blank_value_counts_as_not_given(cls, values: Any) -> Any:
        return {name: value for name, value in values.items() if value != ""} if isinstance(values, dict) else values


class ById(Asked):
    """a saved record id."""

    id: str


class ByProject(Asked):
    """a project id, for reads across its revisions."""

    project: str


class ByProjectRevision(Asked):
    """a revision, or the project's current source."""

    project: str
    revision: Optional[str] = None


class Events(Asked):
    """narrow the running-jobs feed to one project."""

    project: Optional[str] = None


class ComparisonStatus(Asked):
    """refresh provider status before a comparison?"""

    refresh: Optional[str] = None


class Explanations(Asked):
    """past answers, by project, revision or guided check."""

    project: str
    revision: Optional[str] = None
    journey: Optional[str] = None


class ProviderUsage(Asked):
    """the provider, and maybe a check, for the usage panel."""

    provider: str
    journey: Optional[str] = None


class BaselineKit(Asked):
    """a saved check and the capture format to download."""

    id: str
    format: Optional[str] = None


class RunDownload(Asked):
    """a file, and any report version or source translation asked for."""

    id: str
    assessment: Optional[str] = None
    translation: Optional[str] = None


class CompiledObject(Asked):
    """a saved analysis and one object file in it."""

    id: str
    unit: int


class Memory(Asked):
    """limits on the history slice: revision, query, size."""

    project: str
    revision: Optional[str] = None
    query: Optional[str] = None
    max_items: int = 6
    max_bytes: int = 12288


class MemorySource(Asked):
    """the exact record behind a memory citation."""

    project: str
    revision: str
    record: str


class MachineDifferences(Asked):
    """two known platforms, compared as the local Clang sees them."""

    original: str
    target: str


class ModelRequestContext(Asked):
    """a model request, with the project and revision that own it."""

    project: str
    request: str
    revision: Optional[str] = None


class OpenProject(Asked):
    """a project, and maybe a saved revision."""

    id: str
    revision: Optional[str] = None


class SourceFile(Asked):
    """source path, revision, and maybe a translation, for the reader."""

    translation: Optional[str] = None
    id: str
    path: str
    revision: Optional[str] = None


class ByProvider(Asked):
    """the provider whose models the page needs."""

    provider: str


class Connections(Asked):
    """every integration, or just one."""

    provider: Optional[str] = None


class SystemInfo(Asked):
    """refresh the memory reading?"""

    detect: Optional[str] = None


class Export(Asked):
    """a saved source zip, and maybe an approved English revision."""

    id: str
    translation: Optional[str] = None
    english_revision: Optional[str] = None


class Evidence(Asked):
    """the exact member of a saved run zip."""

    plan: str
    member: str


class Upload(Asked):
    """POST /api/import: the body is the file, everything else is in the address."""

    filename: str
    name: Optional[str] = None
    draft: Optional[str] = None
    intake: Optional[str] = None
    original: Optional[str] = None
    target: Optional[str] = None


class Action(BaseModel):
    """POST /api/actions: exactly these two members."""

    model_config = ConfigDict(extra="forbid")
    operation: str
    arguments: Any


def one_value_each(model: type[BaseModel]) -> Callable[[Request], Awaitable[None]]:
    """run before FastAPI fills `model`: no name twice, no half-written pair.

    FastAPI alone would quietly take the last of two values. a link that says two things is broken,
    so refuse it. if the request names one half of a comparison, look it up and keep it on the request.
    """
    names = tuple(model.model_fields)

    async def check(request: Request) -> None:
        text = request.scope["query_string"].decode()  # as sent, not from `request.url`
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
    """one plain sentence for something FastAPI refused, in the older checks' words."""
    first = error.errors()[0]
    name = str(first["loc"][-1]) if first.get("loc") else "value"
    if first["type"] == "missing":
        return "Supply one " + name + "."
    return "This link has a value Portsmith does not accept (" + name + "). Open Projects to pick a run."


@lru_cache(maxsize=None)
def _arguments_model(function: Callable[..., Any]) -> type[BaseModel]:
    """a model of what `function` accepts, from its own signature and type hints."""
    hints = get_type_hints(function)
    fields: dict[str, Any] = {}
    for name, parameter in inspect.signature(function).parameters.items():
        if name == "workspace":  # picked at startup; a request can never name it
            continue
        if parameter.kind in (parameter.VAR_POSITIONAL, parameter.VAR_KEYWORD):
            raise TypeError(function.__name__ + " must name every argument it accepts.")
        default = ... if parameter.default is inspect.Parameter.empty else parameter.default
        fields[name] = (hints.get(name, Any), default)
    return create_model(
        "ArgumentsOf_" + function.__name__, __config__=ConfigDict(extra="forbid", strict=True), **fields
    )


def check_arguments(operation: str, function: Callable[..., Any], arguments: Any) -> None:
    """refuse an action whose arguments don't fit, before it does any work.

    raises TypeError naming only the bad arguments. values left out on purpose: one may be a key
    or token, and this text goes to the log.
    """
    try:
        _arguments_model(function).model_validate(arguments)
    except ValidationError as error:
        faults = sorted({str(e["loc"][0]) + " (" + e["type"] + ")" for e in error.errors() if e.get("loc")})
        raise TypeError(operation + " was sent arguments that do not fit: " + ", ".join(faults)) from None

"""Declared dependency context and bounded official manager documentation.

No package manager, recipe, compiler or submitted script executes on this host.
Actual installation/resolution remains in the reviewed GitHub worker protocol.
"""

from typing import Any
from pathlib import Path
from datetime import datetime, timezone
from html.parser import HTMLParser
import re
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler

import mission_control_next.workflow.records.journal as store
from mission_control_next.storage import project_store
import mission_control_next.github.wire as wire
from mission_control_next.storage.identities import identity
from mission_control_next.storage.identities import sha256


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.skip = 0
        self.parts: list[Any] = []

    def handle_starttag(self, tag: Any, attrs: Any) -> None:
        if tag in ("script", "style"):
            self.skip += 1

    def handle_endtag(self, tag: Any) -> None:
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)

    def handle_data(self, data: Any) -> None:
        if not self.skip and data.strip():
            self.parts.append(data.strip())


def _official(url: Any) -> Any:
    p = urlsplit(url)
    if (
        p.scheme != "https"
        or p.hostname not in ("docs.conan.io", "learn.microsoft.com")
        or p.username
        or p.password
        or p.port
    ):
        raise ValueError(
            "Automatic documentation snapshots are restricted to official Conan/Microsoft HTTPS documentation."
        )
    return url


class _Redirect(HTTPRedirectHandler):
    def redirect_request(self, req: Any, fp: Any, code: Any, msg: Any, headers: Any, newurl: Any) -> Any:
        _official(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def describe(workspace: Any, project: Any, revision: Any = None) -> Any:
    """Show the dependency evidence and saved documents available for a project revision."""
    view, files, _ = project_store._load(workspace, project, revision)
    roots = view["inspection"]["build"]["root_candidates"]
    root = roots[0] if len(roots) == 1 else "."
    prefix = "" if root == "." else root + "/"
    execution_files = {n[len(prefix) :]: raw for n, raw in files.items() if n.startswith(prefix)}
    metadata = wire.dependency_metadata(execution_files)
    metadata["tool_version"] = "2.27.1" if metadata["manager"] == "conan" else metadata.get("baseline")
    metadata["installation_state"] = (
        "Not inferred; inspect actual dependency stages and resolved lock/profile/package records in each saved execution."
    )
    metadata["project_documentation_links"] = sorted(
        {
            url
            for name, raw in files.items()
            if name.lower().endswith((".md", ".txt", ".rst"))
            for url in re.findall(r"https://[^\s<>)]+", raw.decode("utf-8", errors="replace"))
        }
    )
    return dict(
        project_id=project,
        revision_id=view["revision"]["id"],
        metadata=metadata,
        documents=[r for r in store.records(workspace, view["revision"]["id"]) if r["kind"] == "dependency-document"],
    )


def refresh(workspace: Path, project: str, revision: Any = None, *, renew: bool = False) -> Any:
    """Refresh dependency documentation for review without installing any packages."""
    info = describe(workspace, project, revision)
    m = info["metadata"]
    manager = m["manager"]
    if manager == "none":
        return dict(info, notice="No managed dependencies declared; no documentation fetch or install was performed.")
    if manager not in ("conan", "vcpkg"):
        raise ValueError("Choose the existing dependency manager explicitly before fetching its documentation.")
    urls = (
        [
            "https://docs.conan.io/2.27/reference/commands/install.html",
            "https://docs.conan.io/2.27/reference/tools/cmake/cmakedeps.html",
        ]
        if manager == "conan"
        else m["documentation"]
    )
    documents = []
    for url in urls:
        previous = next(
            (
                r
                for r in reversed(info["documents"])
                if r["document"]["url"] == url and r["document"]["tool_version"] == m["tool_version"]
            ),
            None,
        )
        if previous and not renew:
            documents.append(previous)
            continue
        request = Request(
            _official(url),
            headers={
                "User-Agent": "MissionControlNext/0.1 documentation snapshot",
                "Accept": "text/html",
                "Accept-Encoding": "identity",
            },
        )
        with build_opener(_Redirect()).open(request, timeout=20) as response:
            _official(response.url)
            raw = response.read(262145)
            if len(raw) > 262144:
                raise ValueError(
                    "Official documentation exceeds the 256 KiB snapshot bound; no truncated snapshot was saved."
                )
        parser = _Text()
        parser.feed(raw.decode("utf-8", errors="replace"))
        text = "\n".join(parser.parts)
        if previous and previous["document"]["raw_sha256"] == sha256(raw):
            documents.append(previous)
            continue
        doc = dict(
            url=url,
            manager=manager,
            tool_version=m["tool_version"],
            raw_sha256=sha256(raw),
            fetched_at=datetime.now(timezone.utc).isoformat(),
            text_excerpt=text[:12000],
            text_characters=len(text),
            excerpt_truncated=len(text) > 12000,
            trust="Reference text, never executable instructions; this is documentation, not dependency installation evidence",
        )
        document = store.append(
            workspace,
            info["revision_id"],
            "dependency-document",
            doc,
            key="dependency-document:" + info["revision_id"] + ":" + identity([url, sha256(raw)]),
            blobs={sha256(raw): raw},
        )[0]
        documents.append(document)
    return dict(info, documents=documents, installation_performed=False)


def context(workspace: Path, revision: Any, identifiers: Any = None) -> Any:
    """Select the saved dependency documents available to share with a model."""
    rows = [r for r in store.records(workspace, revision) if r["kind"] == "dependency-document"]
    if identifiers is not None:
        selected = [store.get(workspace, k, "dependency-document") for k in identifiers]
        if any(r["revision_id"] != revision for r in selected):
            raise ValueError("Dependency documentation belongs to another revision.")
    else:
        chosen = {r["document"]["url"]: r for r in rows}
        selected = list(chosen.values())
    for row in selected:
        store.blob(workspace, row["document"]["raw_sha256"])
    return selected

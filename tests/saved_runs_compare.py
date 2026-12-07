"""compare what trusted Portsmith source trees make of the same kept workspaces."""

import argparse
from contextlib import contextmanager
from datetime import datetime
import gc
import hashlib
from importlib import import_module
from importlib.util import find_spec
import json
import os
from pathlib import Path, PureWindowsPath
import shutil
import sys
import tempfile
import time
from unittest.mock import patch
from urllib.parse import quote


FORMAT = "portsmith-saved-runs-v1"
PLATFORMS = ("linux-arm64", "macos-arm64", "windows-x64")


class OfflineError(RuntimeError):
    """raised when something tries the network during the saved-run comparison."""

    pass


def windows_privacy_tool(args):
    """true for the three Windows tools the app uses to ask whether its own file is private.

    by the time Python reports it, a Windows command is one line of text. only a full path in the system
    folder is accepted, so a program with the same name anywhere else is still refused.
    """
    if os.name != "nt" or len(args) < 2 or args[0] is not None or not isinstance(args[1], str):
        return False
    system = PureWindowsPath(os.environ["SystemRoot"]) / "System32"
    tools = ("whoami.exe", "icacls.exe", "WindowsPowerShell/v1.0/powershell.exe")
    return PureWindowsPath(args[1].split(" ", 1)[0]) in [system / tool for tool in tools]


def refuse_online(event, args):
    """installed before the chosen app is imported, for this command's process only."""
    if event == "subprocess.Popen" and windows_privacy_tool(args):
        return
    if event.startswith(("socket.", "ctypes.")) or event in {
        "urllib.Request",
        "subprocess.Popen",
        "os.system",
        "os.exec",
        "os.posix_spawn",
        "os.fork",
        "os.forkpty",
        "os.spawn",
        "os.startfile",
        "pty.spawn",
    }:
        raise OfflineError(f"Saved-run comparisons are offline. Refused {event}.")


def key(*parts):
    """a clear comparison key from workspace record ids."""
    return "/".join(quote(str(part), safe="") for part in parts)


def encoded(value):
    """turn fingerprint input into the same bytes every time."""
    return json.dumps(value, ensure_ascii=True, sort_keys=True, allow_nan=False).encode()


def fingerprint(value, workspace):
    """digest a record, ignoring the temp workspace path it was read from."""
    raw = value if isinstance(value, bytes) else encoded(value)
    # reading a record may mention the scratch workspace in error text.
    path = encoded(str(workspace))[1:-1]
    return {"sha256": hashlib.sha256(raw.replace(path, b"<workspace>")).hexdigest()}


def selected_module(current, earlier):
    """import the same Portsmith service from either source layout."""
    name = current if find_spec("mission_control_next.web_api") is not None else earlier
    return import_module("mission_control_next." + name)


def error_fingerprint(error, workspace):
    """a stable, cleaned-up error in place of a record that can't be read."""
    safe_message = selected_module("web_api.public_data", "public_data").safe_message

    detail = {
        "type": type(error).__name__,
        "message": safe_message(error, workspace).replace(str(workspace), "<workspace>"),
    }
    return dict(fingerprint(detail, workspace), error=detail)


def capture(output, entry, workspace, read, *args):
    """record a value or its read error, so the other records can still be compared."""
    try:
        output[entry] = fingerprint(read(*args), workspace)
    except Exception as error:
        output[entry] = error_fingerprint(error, workspace)


def inventory(workspace):
    """read ids first so bad document JSON still gets its own entry."""
    from mission_control_next.storage import database

    state = database.inspect_database(workspace)
    if not state["initialized"]:
        raise ValueError("No saved Portsmith database was found.")
    if state["schema_upgrade_required"]:
        state = database.initialize_database(workspace)
    with database.database_connection(database.database_path(workspace), readonly=True) as connection:
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        projects = []
        uploads = []
        records = []
        latest = [state["created_at_utc"]]
        if "projects" in tables:
            projects = [row[0] for row in connection.execute("SELECT id FROM projects ORDER BY id")]
            uploads = connection.execute(
                "SELECT s.project_id, u.id, u.filename, u.blob_sha256 "
                "FROM uploads u JOIN source_revisions s ON s.id=u.revision_id ORDER BY s.project_id, u.id"
            ).fetchall()
            for table in ("projects", "source_revisions"):
                latest.append(connection.execute(f"SELECT max(created_at_utc) FROM {table}").fetchone()[0])
        if "baseline_records" in tables:
            records = connection.execute(
                "SELECT s.project_id, b.id, b.kind, b.parent_id, b.rowid, b.unique_key FROM baseline_records b "
                "JOIN source_revisions s ON s.id=b.revision_id "
                "WHERE b.kind IN ('journey', 'journey-analysis', 'analysis-plan', 'analysis-result', "
                "'pdf-report', 'journey-artifact') ORDER BY s.project_id, b.rowid"
            ).fetchall()
            latest.append(connection.execute("SELECT max(created_at_utc) FROM baseline_records").fetchone()[0])
    clock = max(datetime.fromisoformat(value).timestamp() for value in latest if value)
    return state["instance_id"], clock, projects, uploads, records


def page_answer(workspace, identifier):
    """read the saved status answer the guided page gets."""
    from fastapi import Request

    run = selected_module("web_api.reads", "api_reads").run
    ById = selected_module("web_api.requests", "api_requests").ById

    return run(workspace, ById(id=identifier), Request({"type": "http", "headers": []})).body


def report_paragraphs(render):
    """read the paragraphs in their real document order, then render the PDF."""
    from reportlab.platypus import Paragraph, SimpleDocTemplate

    build = SimpleDocTemplate.build
    paragraphs = []

    def observe(document, story, *args, **kwargs):
        paragraphs.extend(
            "".join("\n" if getattr(frag, "lineBreak", False) else getattr(frag, "text", "") for frag in item.frags)
            for item in story
            if isinstance(item, Paragraph)
        )
        return build(document, story, *args, **kwargs)

    with patch.object(SimpleDocTemplate, "build", observe):
        raw = render()
    if not raw.startswith(b"%PDF-") or not paragraphs:
        raise ValueError("The report did not render a PDF with paragraphs.")
    return paragraphs


def legacy_report(workspace, identifier):
    """rebuild an older saved workspace's report and return its paragraphs in order."""
    from mission_control_next.reports import pdf

    journal = selected_module("workflow.records.journal", "workflow.journal")

    pdf.read(workspace, identifier)
    snapshot = journal.get(workspace, identifier, "pdf-report")["document"]["snapshot"]
    return report_paragraphs(lambda: pdf.render(snapshot))


def journey_report(workspace, identifier, row_number):
    """rebuild the saved guided-check PDF and return its paragraphs in order."""
    from mission_control_next.reports import journey_report as report
    from mission_control_next.storage import project_store

    journal = selected_module("workflow.records.journal", "workflow.journal")
    journey = selected_module("workflow.guided.journey", "workflow.journey")

    doc, _ = report.read(workspace, identifier)
    run_id = doc["journey_id"]
    with project_store._read_connection(workspace) as connection:
        prior_ids = {
            row[0] for row in connection.execute("SELECT id FROM baseline_records WHERE rowid < ?", (row_number,))
        }
    history = journey.history
    revision_records = journal.records

    def as_saved(folder, root):
        records = history(folder, root)
        return [record for record in records if record["id"] in prior_ids]

    def revisions_as_saved(folder, revision):
        return [record for record in revision_records(folder, revision) if record["id"] in prior_ids]

    # completion and failure events point back to downloads. they're written after the PDF.
    with patch.object(journey, "history", as_saved), patch.object(journal, "records", revisions_as_saved):
        value = journey.status(workspace, run_id)
    if value["candidate_revision"] != doc["revision_id"]:
        raise ValueError("The run history did not reopen the revision bound to this PDF.")
    state = value["state"] = dict(value["state"])
    if state["stage"] == "testing":
        # failed target checks render before their failure event can point at the downloads.
        result = next(
            (
                record["document"]
                for record in reversed(value["executions"])
                if record["document"]["label"] == "Target tests"
                and record["document"]["source_revision"] == doc["revision_id"]
            ),
            None,
        )
        if result is None:
            raise ValueError("The saved PDF has no retained target result at its journal position.")
        state["test_result"] = result
    elif value["completed"]:
        # refreshing a finished report carries these details on from packaging.
        packaging = next(
            (event["document"] for event in reversed(value["events"]) if event["document"]["stage"] == "packaging"), {}
        )
        for name in ("proposal_unavailable", "verification_unavailable", "failure_message", "collection_only"):
            if name in packaging:
                state.setdefault(name, packaging[name])
    return report_paragraphs(lambda: report._generate(workspace, value["root"], value, download_kind="pdf")[1])


def record_entries(workspace, prefix, projects, uploads, records, output):
    """fingerprint the saved runs, uploads, reports, analyses and current platform plans."""
    from mission_control_next import application as app

    public_data = selected_module("web_api.public_data", "public_data")
    journal = selected_module("workflow.records.journal", "workflow.journal")
    journey = selected_module("workflow.guided.journey", "workflow.journey")

    def analysis(identifier, kind):
        if kind == "analysis-plan":
            return public_data.response(app.open_analysis(identifier, workspace), workspace)
        record = journal.get(workspace, identifier, kind)
        if kind == "journey-analysis":
            for obj in record["document"]["analysis"].get("objects", []):
                journal.blob(workspace, obj["sha256"])
        return public_data.response(record, workspace)

    def plan(project, platform):
        return public_data.response(journey.baseline_plan(workspace, project, platform), workspace)

    def upload(filename, digest):
        return app.inspect_submission(filename, journal.blob(workspace, digest))

    for project in projects:
        for platform in PLATFORMS:
            entry = prefix + "/" + key("project", project, "plan", platform)
            capture(output, entry, workspace, plan, project, platform)
    for project, identifier, filename, digest in uploads:
        entry = prefix + "/" + key("project", project, "upload", identifier)
        capture(output, entry, workspace, upload, filename, digest)
    for project, identifier, kind, parent, row_number, saved_key in records:
        base = prefix + "/" + key("project", project)
        if kind == "journey":
            capture(
                output,
                base + "/" + key("run", identifier, "status"),
                workspace,
                page_answer,
                workspace,
                identifier,
            )
        elif kind in {"journey-analysis", "analysis-plan", "analysis-result"}:
            if kind == "journey-analysis":
                base += "/" + key("run", parent)
            capture(output, base + "/" + key(kind, identifier), workspace, analysis, identifier, kind)
        elif kind == "pdf-report":
            capture(output, base + "/" + key("pdf", identifier), workspace, legacy_report, workspace, identifier)
        else:
            saved_key = saved_key or ""
            if ":zip:" in saved_key or ":logs:" in saved_key:
                continue
            try:
                artifact = journal.get(workspace, identifier, kind)["document"]["kind"]
            except Exception as error:
                label = "pdf" if ":pdf:" in saved_key else "artifact"
                output[base + "/" + key("run", parent, label, identifier)] = error_fingerprint(error, workspace)
                continue
            if artifact == "pdf":
                entry = base + "/" + key("run", parent, "pdf", identifier)
                capture(output, entry, workspace, journey_report, workspace, identifier, row_number)


def workspace_version(workspace):
    """the input files that must stay put while a workspace is copied."""
    # the database and its SQLite side files must come from the same quiet copy.
    folder = workspace / ".local"
    names = (
        "development.sqlite3",
        "development.sqlite3-wal",
        "development.sqlite3-shm",
        "development.sqlite3-journal",
        "connections.json",
    )
    version = []
    for name in names:
        try:
            stat = (folder / name).lstat()
        except FileNotFoundError:
            version.append(None)
        else:
            version.append((stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns))
    return version


@contextmanager
def private_scratch(parent, seconds=10):
    """a folder for copies of private data, always removed at the end.

    on Windows a file another program has open for a moment (a virus scanner, say) can't be removed yet,
    so we try again. if it can't be removed at all that's an error: a private copy is never left behind
    without a word.
    """
    folder = Path(tempfile.mkdtemp(prefix="portsmith-saved-runs-", dir=parent))
    try:
        yield folder
    finally:
        give_up = time.monotonic() + seconds
        while True:
            try:
                shutil.rmtree(folder)
                break
            except PermissionError:
                if time.monotonic() > give_up:
                    raise
                gc.collect()
                time.sleep(0.2)


def copy_workspace(original, copied):
    """copy a stable workspace into scratch space for reading."""
    version = workspace_version(original)
    # don't let a copied path point back outside the copy.
    shutil.copytree(original, copied, symlinks=True)
    if any(path.is_symlink() for path in copied.rglob("*")):
        raise ValueError("Workspace contains a symbolic link. Take a regular-file copy before recording.")
    if workspace_version(original) != version:
        raise ValueError("The workspace changed while being copied. Record it with the app closed.")


def within(path, directory):
    """whether an output path would write inside an input folder."""
    return path == directory or directory in path.parents


def record(source, originals, destination):
    """make an offline fingerprint file from copies of the given workspaces."""
    source = source.resolve()
    originals = [original.resolve() for original in originals]
    destination = destination.resolve()
    if any(within(destination, folder) for folder in (source, *originals)):
        raise ValueError("Choose an output file outside the source tree and all input workspaces.")
    if not (source / "mission_control_next" / "__init__.py").is_file():
        raise ValueError("Pass the source tree's src/ directory to --source.")
    if any(name == "mission_control_next" or name.startswith("mission_control_next.") for name in sys.modules):
        raise ValueError("Record in a fresh Python process so only the chosen source tree is imported.")

    # while loading, Python's ctypes opens a system library: kernel32 on Windows, the running program
    # itself on a Mac and Linux. it's loaded here first, so the rule needs no exception.
    import_module("ctypes")
    sys.addaudithook(refuse_online)
    sys.path.insert(0, str(source))
    sys.dont_write_bytecode = True
    entries = {}
    workspaces = set()
    # the output folder was already checked against every protected input.
    with private_scratch(destination.parent) as scratch:
        sys.pycache_prefix = str(scratch / "bytecode")
        for index, original in enumerate(originals):
            copied = scratch / str(index)
            prefix = key("workspace-path", original)
            try:
                copy_workspace(original, copied)
                instance, clock, projects, uploads, records = inventory(copied)
            except Exception as error:
                entries[prefix] = error_fingerprint(error, copied)
                continue
            if instance in workspaces:
                raise ValueError("Choose one input folder per workspace identity.")
            workspaces.add(instance)
            prefix = key("workspace", instance)
            with patch("time.time", return_value=clock):
                record_entries(copied, prefix, projects, uploads, records, entries)

        result = scratch / "fingerprints.json"
        result.write_text(json.dumps({"format": FORMAT, "entries": entries}, indent=2, sort_keys=True) + "\n")
        result.replace(destination)


def differences(before, after):
    """every fingerprint entry that changed, showed up or went away."""
    for entry in sorted(before.keys() | after.keys()):
        if entry not in before:
            yield "added", entry
        elif entry not in after:
            yield "removed", entry
        elif before[entry] != after[entry]:
            yield "changed", entry


def read_fingerprints(path):
    """load a comparison file after checking its format."""
    data = json.loads(path.read_bytes())
    if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("entries"), dict):
        raise ValueError(f"Unrecognized saved-run fingerprint file: {path}")
    return data["entries"]


def main(argv=None):
    """record saved-run fingerprints, or report how two recordings differ."""
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    scan = modes.add_parser("record", help="write fingerprints from copied, offline workspaces")
    scan.add_argument("--source", type=Path, required=True, help="the selected commit's src/ directory")
    scan.add_argument("--out", type=Path, required=True)
    scan.add_argument("workspaces", type=Path, nargs="+")
    comparison = modes.add_parser("compare", help="list added, removed, and changed fingerprint entries")
    comparison.add_argument("before", type=Path)
    comparison.add_argument("after", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.mode == "record":
            record(args.source, args.workspaces, args.out)
            return 0
        changes = list(differences(read_fingerprints(args.before), read_fingerprints(args.after)))
    except (OSError, ValueError) as error:
        parser.error(str(error))
    for change, entry in changes:
        print(f"{change} {entry}")
    return int(bool(changes))


if __name__ == "__main__":
    raise SystemExit(main())

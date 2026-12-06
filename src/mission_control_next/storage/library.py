"""Private drafts, explicit saved projects and durable, source-free run summaries."""

from typing import Any, Iterator, Optional
from pathlib import Path
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import re
import sqlite3
from mission_control_next.reports.outcomes import check_statuses, describe

from mission_control_next.storage.database import database_connection, database_path
from mission_control_next.storage.identities import identity
from mission_control_next.storage.project_store import _read_connection

DIGEST = re.compile(r"(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])")


@contextmanager
def _write(workspace: Path) -> Iterator[sqlite3.Connection]:
    with database_connection(database_path(workspace)) as con:
        con.execute("PRAGMA foreign_keys=ON")
        with con:
            con.execute("BEGIN IMMEDIATE")
            yield con


def _present(con: sqlite3.Connection, summary: dict[str, Any], source_available: bool) -> dict[str, Any]:
    """Project historical summaries from retained evidence without scheduling work."""
    if "matched" in summary.get("recorded_outcome", {}) or not source_available:
        return summary
    journey = summary["id"]
    row = con.execute("SELECT document_json FROM baseline_records WHERE id=? AND kind='journey'", (journey,)).fetchone()
    if not row:
        return summary
    root = json.loads(row[0])
    docs = []
    for raw, digest in con.execute(
        """SELECT document_json,document_sha256 FROM baseline_records
        WHERE kind='journey-execution-result' AND (json_extract(document_json,'$.journey_id')=? OR id IN
        (SELECT json_extract(document_json,'$.record') FROM baseline_records
         WHERE parent_id=? AND kind='journey-shared-baseline')) ORDER BY rowid""",
        (journey, journey),
    ):
        doc = json.loads(raw)
        if identity(doc) != digest:
            raise ValueError("The retained execution failed its integrity check.")
        docs.append(doc)
    imported, decision = None, None
    for (raw,) in con.execute(
        "SELECT document_json FROM baseline_records WHERE parent_id=? AND kind='journey-decision' ORDER BY rowid",
        (journey,),
    ):
        doc = json.loads(raw)
        imported = doc.get("imported_baseline") or imported
        if doc.get("source_revision") == summary["revision"] and doc.get("decision") in ("test", "skip_tests"):
            decision = doc["decision"]
    summary["recorded_outcome"] = describe(
        root,
        summary["original"],
        summary["revision"],
        docs,
        imported,
        decision,
        root["revision_id"] != summary["revision"],
    )
    summary["matched"] = summary["recorded_outcome"]["matched"]
    summary["target_status"] = summary["recorded_outcome"]["target_status"]
    return summary


def retain_result(con: sqlite3.Connection, journey_id: str, state_id: str, *, rebuild: bool = False) -> None:
    """Part of the completion transaction. No raw source, patch or archive enters history."""
    if not rebuild and con.execute("SELECT 1 FROM run_history WHERE journey_id=?", (journey_id,)).fetchone():
        return
    row = con.execute(
        "SELECT j.document_json,s.document_json,s.created_at_utc FROM baseline_records j JOIN baseline_records s "
        "ON s.parent_id=j.id WHERE j.id=? AND j.kind='journey' AND s.id=? AND s.kind='journey-state'",
        (journey_id, state_id),
    ).fetchone()
    if not row:
        return
    root, state = map(json.loads, row[:2])
    if state.get("stage") != "complete":
        return
    project = root["project_id"]
    revision = state.get("candidate_revision") or root["revision_id"]
    name, fingerprint = con.execute(
        "SELECT p.name,r.tree_sha256 FROM projects p JOIN source_revisions r ON r.project_id=p.id WHERE p.id=? AND r.id=?",
        (project, revision),
    ).fetchone()
    runs = []
    rows = con.execute(
        """
        SELECT id,document_json,document_sha256 FROM baseline_records WHERE kind='journey-execution-result'
        AND (json_extract(document_json,'$.journey_id')=? OR id IN
          (SELECT json_extract(document_json,'$.record') FROM baseline_records WHERE parent_id=? AND kind='journey-shared-baseline'))
        ORDER BY rowid""",
        (journey_id, journey_id),
    )
    for record_id, encoded, checksum in rows:
        doc = json.loads(encoded)
        if identity(doc) != checksum:
            raise ValueError("The recorded execution failed its integrity check.")
        run = doc.get("run") or {}
        runs.append(
            dict(
                receipt=record_id,
                receipt_sha256=doc.get("report_sha256"),
                revision=doc.get("source_revision"),
                label=doc["label"],
                run_id=run.get("id"),
                url=run.get("html_url"),
                attempt=run.get("run_attempt"),
                passed=bool(doc.get("passed")),
                matched=bool(doc.get("matched")),
                checks=check_statuses(doc),
            )
        )
    target = next((r for r in reversed(runs) if r["label"] == "Target tests" and r["revision"] == revision), None)
    original = root.get("original")
    imported = None
    for kind, raw in con.execute(
        "SELECT kind,document_json FROM baseline_records WHERE parent_id=? AND "
        "kind IN ('journey-plan','journey-decision') ORDER BY rowid",
        (journey_id,),
    ):
        item = json.loads(raw)
        if kind == "journey-plan":
            original = item.get("plan", {}).get("original", original)
        elif item.get("imported_baseline"):
            ref = item["imported_baseline"]
            imported = dict(
                platform=ref["platform"],
                revision=ref["original_revision"],
                sha256=ref["sha256"],
                source_sha256=ref["source_sha256"],
                origin=ref["reported_origin"],
                checks=[dict(name=c["name"], status=c["result"]) for c in ref.get("cases", [])],
            )
    summary = dict(
        imported_baseline=imported,
        id=journey_id,
        project=project,
        name=name,
        date=row[2],
        revision=revision,
        fingerprint=fingerprint,
        original=original,
        target=root.get("target"),
        provider=root.get("provider"),
        outcome=state["outcome"],
        matched=bool(state.get("verified")),
        target_status=("Passed" if target["passed"] else "Failed") if target else "Skipped",
        runs=runs,
    )
    from mission_control_next.workflow.records.run_usage import snapshot

    summary["run_metrics"] = snapshot(con, journey_id)
    _present(con, summary, True)
    accepted = state.get("difference_accepted")
    if accepted and summary.get("recorded_outcome"):
        # The run differed and a person accepted that. The runs alone do not say so, and the summary is
        # written once: it takes the heading the result has, and who accepted what. `matched` stays false.
        summary["recorded_outcome"]["heading"] = state["outcome"]
        summary["recorded_outcome"]["accepted_difference"] = accepted
    con.execute(
        "INSERT INTO run_history VALUES (?,?,?,?) ON CONFLICT(journey_id) DO UPDATE SET summary_json=excluded.summary_json",
        (journey_id, project, row[2], json.dumps(summary, ensure_ascii=False)),
    )


def footprint(workspace: Path, project: str) -> str:
    """Read the amount of saved workspace storage associated with a project."""
    with _read_connection(workspace) as con:
        row = con.execute(
            "SELECT coalesce(t.state,'saved') FROM projects p LEFT JOIN project_retention t "
            "ON t.project_id=p.id WHERE p.id=?",
            (project,),
        ).fetchone()
    if not row:
        raise ValueError("Project not found in this workspace.")
    return row[0]


def _skipped_original(con: sqlite3.Connection, journey: str) -> bool:
    row = con.execute(
        """SELECT json_extract(document_json,'$.decision') FROM baseline_records
        WHERE parent_id=? AND kind='journey-decision' AND json_extract(document_json,'$.decision')
        IN ('baseline_capture','baseline_import','baseline_skip') ORDER BY rowid DESC LIMIT 1""",
        (journey,),
    ).fetchone()
    return bool(row and row[0] == "baseline_skip")


def inventory(workspace: Path) -> dict[str, list[dict[str, Any]]]:
    """List saved projects and active drafts for the workspace library."""
    if not database_path(workspace).exists():
        return dict(projects=[], drafts=[], history=[])
    with _read_connection(workspace) as con:
        projects = list(
            con.execute(
                """
            SELECT p.id, p.name, p.current_revision, coalesce(t.state,'saved') retention,
                   coalesce(json_extract(plan.document_json,'$.plan.original'),
                            json_extract(j.document_json,'$.original'), t.original) original,
                   coalesce(json_extract(j.document_json,'$.target'), t.target) target,
                   j.id journey, json_extract(s.document_json,'$.stage') stage,
                   max(p.created_at_utc, coalesce(rev.created_at_utc,''),
                       coalesce(s.created_at_utc,''), coalesce(plan.created_at_utc,'')) updated_at
            FROM projects p
            LEFT JOIN project_retention t ON t.project_id=p.id
            LEFT JOIN source_revisions rev ON rev.id=p.current_revision
            LEFT JOIN baseline_records j ON j.id=(
                SELECT root.id FROM baseline_records root JOIN source_revisions r ON r.id=root.revision_id
                WHERE r.project_id=p.id AND root.kind='journey'
                AND json_extract(root.document_json,'$.comparison_parent') IS NULL ORDER BY root.rowid DESC LIMIT 1)
            LEFT JOIN baseline_records s ON s.rowid=(
                SELECT rowid FROM baseline_records WHERE parent_id=j.id AND kind='journey-state' ORDER BY rowid DESC LIMIT 1)
            LEFT JOIN baseline_records plan ON plan.rowid=(
                SELECT rowid FROM baseline_records WHERE parent_id=j.id AND kind='journey-plan' ORDER BY rowid DESC LIMIT 1)
            ORDER BY p.created_at_utc DESC,p.id"""
            )
        )
        history = []
        for raw, active in con.execute(
            "SELECT h.summary_json,p.id FROM run_history h LEFT JOIN projects p ON p.id=h.project_id "
            "ORDER BY h.completed_at DESC,h.journey_id"
        ):
            summary = _present(con, json.loads(raw), active is not None)
            item = {k: v for k, v in summary.items() if k != "runs"}
            runs = summary.get("runs", [])
            target = next(
                (
                    run
                    for run in reversed(runs)
                    if run["label"] == "Target tests" and run["revision"] == summary["revision"]
                ),
                None,
            )
            if target:
                item["target_count"] = len(target.get("checks", []))
            original = next((run for run in reversed(runs) if run["label"] == "Original baseline"), None)
            if not summary.get("recorded_outcome") and original:
                checks = original.get("checks", [])
                item["original_count"] = len(checks)
                item["original_passed"] = sum(check["status"] == "Passed" for check in checks)
            if active and not original and not summary.get("imported_baseline"):
                item["original_skipped"] = _skipped_original(con, summary["id"])
            history.append(item | {"source_available": active is not None})
        return dict(
            projects=[dict(p) for p in projects if p["retention"] == "saved"],
            drafts=[dict(p) for p in projects if p["retention"] == "draft"],
            history=history,
        )


def result(workspace: Path, identifier: str) -> dict[str, Any]:
    """Read the saved project result shown in the library."""
    with _read_connection(workspace) as con:
        row = con.execute(
            "SELECT h.summary_json,p.id FROM run_history h LEFT JOIN projects p ON p.id=h.project_id "
            "WHERE h.journey_id=?",
            (identifier,),
        ).fetchone()
        if not row:
            raise ValueError("Run history entry not found in this workspace.")
        summary = _present(con, json.loads(row[0]), row[1] is not None)
        if row[1] is not None:
            from mission_control_next.workflow.records.run_usage import snapshot

            summary["run_metrics"] = snapshot(con, identifier)
        return dict(summary, source_available=row[1] is not None)


def save(workspace: Path, project: str) -> dict[str, str]:
    """Mark an active project as saved so it remains in the library."""
    with _write(workspace) as con:
        if not con.execute("SELECT 1 FROM projects WHERE id=?", (project,)).fetchone():
            raise ValueError("Project not found in this workspace.")
        con.execute("UPDATE project_retention SET state='saved' WHERE project_id=? AND state='draft'", (project,))
    return dict(project=project, state="saved")


def route(workspace: Path, project: str, original: Optional[str] = "", target: Optional[str] = "") -> dict[str, str]:
    """Record a project's chosen original and target platforms for later visits."""
    from mission_control_next.github.wire import PLATFORMS

    if any(p and p not in PLATFORMS for p in (original, target)):
        raise ValueError("Choose a supported platform.")
    with _write(workspace) as con:
        if not con.execute(
            "UPDATE project_retention SET original=?,target=? WHERE project_id=? AND state='draft'",
            (original or "", target or "", project),
        ).rowcount:
            raise ValueError("Draft not found in this workspace.")
    return dict(project=project)


def release(workspace: Path, project: str) -> dict[str, str]:
    """Remove an unsaved draft while retaining its completed check history."""
    return _remove_project(workspace, project, saved=False)


def delete_saved(workspace: Path, project: str) -> dict[str, str]:
    """Remove a saved library project and the data associated with it."""
    return _remove_project(workspace, project, saved=True)


def delete_draft(workspace: Path, project: str) -> dict[str, str]:
    """Discard an unsaved project and its draft data."""
    return _remove_project(workspace, project, saved=False, discard=True)


def delete_history(workspace: Path, identifiers: object) -> dict[str, bool]:
    """Remove exactly the entries confirmed in this workspace, including on a retry."""
    if (
        not isinstance(identifiers, list)
        or not identifiers
        or not all(isinstance(item, str) and re.fullmatch(r"[0-9a-f]{32}", item) for item in identifiers)
    ):
        raise ValueError("Select the run history entries to delete.")
    with _write(workspace) as con:
        con.executemany("DELETE FROM run_history WHERE journey_id=?", ((item,) for item in set(identifiers)))
    return dict(deleted=True)


def _remove_project(workspace: Path, project: str, *, saved: bool, discard: bool = False) -> dict[str, str]:
    """Purge only this workspace's chosen project, preserving history and shared bytes."""
    result = dict(project=project, state="deleted" if saved or discard else "released")
    with _write(workspace) as con:
        if con.execute("SELECT 1 FROM released_drafts WHERE project_id=?", (project,)).fetchone():
            return result
        row = con.execute(
            """SELECT coalesce(t.state,'saved') FROM projects p LEFT JOIN project_retention t
                             ON t.project_id=p.id WHERE p.id=?""",
            (project,),
        ).fetchone()
        if saved and (not row or row[0] != "saved"):
            raise ValueError("Saved project not found in this workspace.")
        if not saved and (not row or row[0] != "draft"):
            raise ValueError("Only an unsaved draft can finish without saving.")
        con.execute("PRAGMA defer_foreign_keys=ON")
        con.execute(
            "CREATE TEMP TABLE owned_revisions AS SELECT id FROM source_revisions WHERE project_id=?", (project,)
        )
        con.execute(
            "CREATE TEMP TABLE owned_records AS SELECT id,kind,document_json,parent_id FROM baseline_records "
            "WHERE revision_id IN (SELECT id FROM owned_revisions)"
        )
        states = {}
        for (raw,) in con.execute(
            "SELECT document_json FROM baseline_records WHERE revision_id IN (SELECT id FROM owned_revisions) "
            "AND kind='journey-state' ORDER BY rowid"
        ):
            state = json.loads(raw)
            states[state["journey_id"]] = state["stage"]
        unresolved = con.execute(
            """
            SELECT 1 FROM owned_records c WHERE c.kind='journey-execution-claim' AND NOT EXISTS (
              SELECT 1 FROM owned_records r WHERE r.parent_id=c.parent_id AND r.kind IN
                ('journey-execution-result','journey-infrastructure-failure')) LIMIT 1"""
        ).fetchone()
        # Guided repairs record their response and validation against the immutable request.
        # Standalone provider operations close through their own outcome record.
        pending_model = con.execute(
            """
            SELECT 1 FROM owned_records m WHERE m.kind='model-operation' AND NOT EXISTS (
              SELECT 1 FROM owned_records o WHERE o.parent_id=m.id AND o.kind='model-operation-outcome')
              AND NOT EXISTS (
                SELECT 1 FROM owned_records q
                JOIN owned_records response ON response.parent_id=q.id AND response.kind='repair-response'
                JOIN owned_records terminal ON terminal.parent_id=q.id AND terminal.kind IN ('repair-result','repair-failure')
                WHERE q.kind='repair-request' AND q.id=m.parent_id
                  AND q.id=json_extract(m.document_json,'$.request_id')
                  AND json_extract(q.document_json,'$.journey_id')=json_extract(m.document_json,'$.journey_id'))
            LIMIT 1"""
        ).fetchone()
        if pending_model:
            raise ValueError("A provider request still needs its outcome collected before removing this project.")
        pending_execution = con.execute(
            """
            SELECT 1 FROM owned_records c WHERE c.kind IN ('claim','analysis-claim','build-claim','verification-claim')
              AND NOT EXISTS (SELECT 1 FROM owned_records r WHERE r.parent_id=c.id
                              AND r.kind=replace(c.kind,'claim','result')) LIMIT 1"""
        ).fetchone()
        idle = {"complete", "canceled", "baseline"}
        if saved or discard:
            idle.update({"changes", "tests", "attention", "paused", "provider_selection"})
        if unresolved or pending_execution or any(stage not in idle for stage in states.values()):
            raise ValueError(
                "Finish or cancel the other branch and collect any outstanding run before removing this project."
            )
        if not saved and not discard and "complete" not in states.values():
            raise ValueError("Finish the check and download any files you want to keep first.")
        # A surviving journal can cite evidence through a parent, an adopted cache,
        # a shared baseline or a nested provenance entry. Keep every such origin.
        referenced = con.execute(
            """WITH owned_ids(id) AS (
                SELECT id FROM owned_records UNION SELECT id FROM owned_revisions)
            SELECT 1 FROM baseline_records r WHERE r.id NOT IN (SELECT id FROM owned_records)
              AND (r.parent_id IN (SELECT id FROM owned_ids) OR EXISTS (
                  SELECT 1 FROM json_tree(r.document_json) j
                  WHERE j.type='text' AND j.atom IN (SELECT id FROM owned_ids))) LIMIT 1"""
        ).fetchone()
        if referenced:
            raise ValueError("Another retained project uses this project's evidence. It must stay available.")
        con.execute(
            """INSERT INTO project_retention(project_id,state) VALUES (?,'releasing')
                       ON CONFLICT(project_id) DO UPDATE SET state='releasing'""",
            (project,),
        )
        con.execute(
            """INSERT OR IGNORE INTO releasing_blobs
            SELECT blob_sha256 FROM revision_files WHERE revision_id IN (SELECT id FROM owned_revisions)
            UNION SELECT blob_sha256 FROM uploads WHERE revision_id IN (SELECT id FROM owned_revisions)
            UNION SELECT digest FROM journal_blobs WHERE record_id IN (SELECT id FROM owned_records)"""
        )
        # Only this project's source and recorded blob links are candidates for collection.
        # A draft completed by an older release can be released for the first time here.
        summaries = list(con.execute("SELECT journey_id,summary_json FROM run_history WHERE project_id=?", (project,)))
        for journey_id, raw in summaries:
            summary = _present(con, json.loads(raw), True)
            from mission_control_next.workflow.records.run_usage import snapshot

            summary["run_metrics"] = snapshot(con, journey_id)
            summary["original_skipped"] = _skipped_original(con, journey_id)
            con.execute(
                "UPDATE run_history SET summary_json=? WHERE journey_id=?",
                (json.dumps(summary, ensure_ascii=False), journey_id),
            )
        con.execute("DELETE FROM baseline_records WHERE id IN (SELECT id FROM owned_records)")
        for table in ("inspections", "uploads", "revision_files", "revision_directories"):
            con.execute(f"DELETE FROM {table} WHERE revision_id IN (SELECT id FROM owned_revisions)")
        con.execute("DELETE FROM source_revisions WHERE project_id=?", (project,))
        con.execute("DELETE FROM project_retention WHERE project_id=?", (project,))
        con.execute("DELETE FROM projects WHERE id=?", (project,))
        con.execute(
            """DELETE FROM releasing_blobs WHERE digest IN (SELECT blob_sha256 FROM uploads
            UNION SELECT blob_sha256 FROM revision_files UNION SELECT digest FROM journal_blobs)"""
        )
        # Pre-library journals have no link table. Keep bytes cited by any historical receipt.
        candidates = {r[0] for r in con.execute("SELECT digest FROM releasing_blobs")}
        protected = set()
        if candidates:
            for (raw,) in con.execute("SELECT document_json FROM baseline_records"):
                protected.update(candidates.intersection(DIGEST.findall(raw)))
        con.executemany("DELETE FROM releasing_blobs WHERE digest=?", ((v,) for v in protected))
        con.execute("DELETE FROM blobs WHERE sha256 IN (SELECT digest FROM releasing_blobs)")
        con.execute("DELETE FROM releasing_blobs")
        con.execute("INSERT INTO released_drafts VALUES (?,?)", (project, datetime.now(timezone.utc).isoformat()))
    return result

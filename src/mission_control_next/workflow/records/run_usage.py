"""Branch-scoped accounting. Read local receipts without contacting a provider."""

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any, Optional, Sequence, cast

from mission_control_next.ai.shared.pricing import token_cost
from mission_control_next.ai.shared.usage import amount, count, token_counts
from mission_control_next.storage import settings
from mission_control_next.storage.project_store import _read_connection


def _requests(con: sqlite3.Connection, identifier: str, end: Optional[str]) -> list[Sequence[Any]]:
    # Extract metering fields only. Response documents can contain source or raw model output.
    rows = con.execute(
        """
        WITH requests AS (
          SELECT id,revision_id,kind,created_at_utc,document_json FROM baseline_records
          WHERE ((kind='repair-request' AND json_extract(document_json,'$.journey_id')=?)
             OR (kind='explanation-request' AND json_extract(document_json,'$.context.journey_id')=?))
            AND (? IS NULL OR created_at_utc<=?)
        )
        SELECT q.id,q.revision_id,q.kind,
            json_extract(q.document_json,'$.codex_connection.id'),
            json_extract(q.document_json,'$.codex_connection.account_key'),
            coalesce(json_extract(r.document_json,'$.metadata.provider'),json_extract(q.document_json,'$.codex_connection.provider'),json_extract(q.document_json,'$.context.provider')),
            coalesce(json_extract(r.document_json,'$.metadata.reported_model'),json_extract(s.document_json,'$.reported_model'),json_extract(o.document_json,'$.reported_model'),json_extract(q.document_json,'$.context.model')),
            coalesce(nullif(json_extract(r.document_json,'$.metadata.usage'),'{}'),
                     nullif(json_extract(s.document_json,'$.usage'),'{}'),json_extract(o.document_json,'$.usage')),
            coalesce(json_extract(r.document_json,'$.metadata.thread_id'),json_extract(s.document_json,'$.thread_id')),
            coalesce(json_extract(m.document_json,'$.estimated_credits_micros'),json_extract(r.document_json,'$.metadata.estimated_credits_micros'),json_extract(s.document_json,'$.estimated_credits_micros')),
            coalesce(json_extract(r.document_json,'$.metadata.estimated_cost_usd'),
                     json_extract(s.document_json,'$.estimated_cost_usd'),json_extract(o.document_json,'$.estimated_cost_usd')),
            CASE WHEN nullif(json_extract(r.document_json,'$.metadata.usage'),'{}') IS NOT NULL
                 THEN coalesce(json_extract(r.document_json,'$.metadata.usage_complete'),1)
                 WHEN nullif(json_extract(s.document_json,'$.usage'),'{}') IS NOT NULL
                 THEN coalesce(json_extract(s.document_json,'$.usage_complete'),1)
                 ELSE coalesce(json_extract(o.document_json,'$.usage_complete'),0) END,
            EXISTS(SELECT 1 FROM baseline_records f WHERE f.parent_id=q.id
                   AND f.kind IN ('repair-failure','explanation-failure')),
            coalesce(json_extract(s.document_json,'$.turn_id'),json_extract(o.document_json,'$.turn_id')),
            CASE WHEN nullif(json_extract(r.document_json,'$.metadata.usage'),'{}') IS NOT NULL
                 THEN json_extract(r.document_json,'$.metadata.token_cost')
                 ELSE coalesce(json_extract(s.document_json,'$.token_cost'),json_extract(o.document_json,'$.token_cost'))
                 END
        FROM requests q
        LEFT JOIN baseline_records r ON r.parent_id=q.id AND r.kind IN ('repair-response','explanation-response')
        LEFT JOIN baseline_records s ON s.parent_id=q.id AND s.kind='provider-attempt-status'
        LEFT JOIN baseline_records o ON o.rowid=(
            SELECT x.rowid FROM baseline_records x WHERE x.parent_id=q.id AND x.kind='provider-observation'
            ORDER BY x.rowid DESC LIMIT 1)
        LEFT JOIN baseline_records m ON m.parent_id=q.id AND m.kind='provider-credit-receipt'
        ORDER BY q.created_at_utc,q.id
    """,
        (identifier, identifier, end, end),
    )
    return list(rows)


def snapshot(
    con: sqlite3.Connection,
    identifier: str,
    *,
    bindings: Optional[list[tuple[str, str, Optional[str], Optional[str], str]]] = None,
) -> dict[str, Any]:
    """Summarize the saved timing, usage, and costs attributable to a guided check."""
    root = con.execute(
        "SELECT created_at_utc,json_extract(document_json,'$.provider') "
        "FROM baseline_records WHERE id=? AND kind='journey'",
        (identifier,),
    ).fetchone()
    if not root:
        raise ValueError("Run usage is unavailable for this journey.")
    states = con.execute(
        "SELECT created_at_utc,json_extract(document_json,'$.stage') FROM baseline_records "
        "WHERE parent_id=? AND kind='journey-state' ORDER BY rowid",
        (identifier,),
    ).fetchall()
    working = {"baseline_running", "analyzing", "proposing", "inspecting_candidate", "testing", "packaging"}
    work_seconds = 0.0
    work_since = None
    for stamp, stage in states:
        if stage in working:
            work_since = work_since or stamp
        elif work_since:
            work_seconds += max(0, (datetime.fromisoformat(stamp) - datetime.fromisoformat(work_since)).total_seconds())
            work_since = None
    state = states[-1] if states else None
    latest = con.execute(
        "SELECT json_extract(document_json,'$.provider') FROM baseline_records "
        "WHERE parent_id=? AND kind='journey-model-selection' ORDER BY rowid DESC LIMIT 1",
        (identifier,),
    ).fetchone()
    selected_provider = latest[0] if latest else root[1]
    end = state[0] if state and state[1] in ("complete", "canceled") else None
    requests = []
    for (
        rid,
        rev,
        kind,
        account_id,
        key,
        provider,
        model,
        usage,
        thread,
        credits,
        cost,
        complete,
        failed,
        turn,
        saved_quote,
    ) in _requests(con, identifier, end):
        provider = provider or selected_provider
        if bindings is not None and provider == "codex" and thread and credits is None:
            bindings.append((rid, rev, account_id, key, thread))
        metering = json.loads(usage) if usage else None
        counts = token_counts(metering, provider)
        partial = bool(
            provider == "claude"
            and metering
            and (not complete or counts["input_tokens"] is None or counts["output_tokens"] is None)
        )
        if partial and counts["tokens"] is None:
            # Partial usage requires a saved metering object.
            partial_metering = cast(dict[str, Any], metering)
            parts = [
                count(partial_metering.get(k))
                for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens")
            ]
            if any(v is not None for v in parts):
                counts["tokens"] = sum(v for v in parts if v is not None)
        quote = json.loads(saved_quote) if saved_quote else {}
        if amount(quote.get("usd")) is None:
            quote = token_cost(provider, model, metering, cost, partial=partial)
        requests.append(
            dict(
                provider=provider,
                kind="repair" if kind == "repair-request" else "explanation",
                model=model,
                **counts,
                token_cost=quote,
                usage_partial=partial,
                failed=bool(failed),
                message_id=turn if provider == "claude" else None,
                estimated_credits_micros=count(credits),
                estimated_cost_usd=amount(cost),
            )
        )
    seconds = (
        None
        if end is None
        else max(0, round((datetime.fromisoformat(end) - datetime.fromisoformat(root[0])).total_seconds()))
    )
    return dict(
        provider=selected_provider,
        started_at=root[0],
        ended_at=end,
        elapsed_seconds=seconds,
        requests=requests,
        work_seconds=work_seconds,
        work_since=work_since,
        repair_attempts=sum(item["kind"] == "repair" for item in requests),
    )


def local(workspace: Path, identifier: str) -> dict[str, Any]:
    """Read locally recorded usage and timing for a guided check."""
    with _read_connection(workspace) as con:
        return snapshot(con, identifier)


def read_provider(workspace: Path, provider: str, journey_id: Optional[str] = None) -> dict[str, Any]:
    """Read provider account usage separately from the current guided check."""
    if provider not in ("codex", "claude"):
        raise ValueError("Select a supported provider.")
    selected = settings.load(workspace).get(provider) or {}
    pending: list[tuple[str, str, Optional[str], Optional[str], str]] = []
    metrics = None
    if journey_id:
        from mission_control_next.workflow.records import journal

        journal.get(workspace, journey_id, "journey")
        with _read_connection(workspace) as con:
            metrics = snapshot(con, journey_id, bindings=pending)
    result: dict[str, Any] = dict(provider=provider, allowance=None, run_metrics=metrics, checked_at=None)
    if not selected.get("active"):
        return dict(result, state="disconnected")
    try:
        if provider == "claude":
            from mission_control_next.ai.claude import cli as claude_code

            if selected.get("client") != claude_code.CLIENT:
                return dict(result, state="unreported", billing_route="api")
            if not claude_code.check(selected).get("ready"):
                return dict(result, state="disconnected")
            result["allowance"] = claude_code.account_allowance(selected)
        else:
            from mission_control_next.ai.codex.connection import codex_account, credential_home

            matches = [item for item in pending if item[2] == selected["id"] and item[3] == selected.get("account_key")]
            response = codex_account(
                credential_home(selected["home"], workspace),
                usage_threads=[item[4] for item in matches],
                expected_key=selected.get("account_key"),
            )
            if not response.get("authenticated"):
                return dict(result, state="disconnected")
            result["allowance"] = response.get("allowance")
            for rid, revision, _, _, thread in matches:
                credits = response["receipts"].get(thread)
                if credits is not None:
                    journal.append(
                        workspace,
                        revision,
                        "provider-credit-receipt",
                        dict(estimated_credits_micros=credits),
                        parent=rid,
                        key="provider-credit-receipt:" + rid,
                    )
            if matches and response["receipts"]:
                # Matches can only come from the snapshot of a selected journey.
                result["run_metrics"] = local(workspace, cast(str, journey_id))
        if settings.load(workspace).get(provider) != selected:
            return dict(result, state="disconnected", allowance=None)
    except (ValueError, OSError, TimeoutError):
        return dict(result, state="unavailable")
    return dict(result, state="checked", checked_at=datetime.now(timezone.utc).isoformat())

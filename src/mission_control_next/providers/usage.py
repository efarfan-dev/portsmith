"""Project only provider-reported accounting fields into the local workbench."""

from typing import Any, Optional
import math
from decimal import Decimal, InvalidOperation


def count(value: Optional[int]) -> Any:
    """Accept a token count only when it is a nonnegative integer."""
    return value if type(value) is int and value >= 0 else None


def amount(value: Any) -> Any:
    """Accept only finite, nonnegative usage or cost amounts."""
    return value if type(value) in (int, float) and math.isfinite(value) and value >= 0 else None


def claude_metering(usage: Any) -> Any:
    """Keep numeric usage and the longer-lived portion of an Anthropic cache write."""
    if not isinstance(usage, dict):
        return {}
    fields = {key: value for key, value in usage.items() if count(value) is not None}
    write = usage.get("cache_creation")
    if isinstance(write, dict):
        hour = count(write.get("ephemeral_1h_input_tokens"))
        if hour is not None:
            fields["long_cache_write_tokens"] = hour
    return fields


def thread_credits(response: Any, thread_id: Any) -> Any:
    """Read credit usage that belongs to the current Codex thread."""
    row = response.get("threadUsage") if isinstance(response, dict) else None
    if thread_id and isinstance(row, dict) and row.get("threadId") == thread_id:
        return count(row.get("estimatedUsageCreditsMicros"))
    return None


def allowance(response: Any) -> Any:
    """Summarize the credit and time-window evidence reported by Codex."""
    limits = (response.get("rateLimitsByLimitId") or {}).get("codex") or response.get("rateLimits") or {}
    credits = limits.get("credits") or {}
    balance = None
    try:
        number = Decimal(str(credits.get("balance")))
        if number.is_finite() and number >= 0:
            balance = str(number)
    except InvalidOperation:
        pass
    windows = []
    for label in ("primary", "secondary"):
        window = limits.get(label) or {}
        used = amount(window.get("usedPercent"))
        if used is not None and used <= 100:
            windows.append(
                dict(
                    used_percent=used,
                    minutes=count(window.get("windowDurationMins")),
                    resets_at=count(window.get("resetsAt")),
                )
            )
    return dict(
        balance=balance,
        unlimited=credits.get("unlimited") is True,
        has_credits=credits.get("hasCredits"),
        windows=windows,
    )


def token_counts(usage: Any, provider: str) -> Any:
    """Input and output are additive. A provider may report just the total."""
    usage = usage if isinstance(usage, dict) else {}
    incoming = count(usage.get("input_tokens", usage.get("inputTokens")))
    outgoing = count(usage.get("output_tokens", usage.get("outputTokens")))
    if provider == "claude" and incoming is not None:
        # Claude reports cache reads and writes separately from ordinary input.
        cache_read = count(usage.get("cache_read_input_tokens", 0))
        cache_write = count(usage.get("cache_creation_input_tokens", 0))
        incoming = None if cache_read is None or cache_write is None else incoming + cache_read + cache_write
    total = count(usage.get("totalTokens"))
    if total is None and incoming is not None and outgoing is not None:
        total = incoming + outgoing
    return dict(input_tokens=incoming, output_tokens=outgoing, tokens=total)


def tokens(usage: Any, provider: Any) -> Any:
    """Read the total reported token usage for a provider."""
    return token_counts(usage, provider)["tokens"]

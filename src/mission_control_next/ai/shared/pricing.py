"""Estimate standard API token costs from local receipts. Rates checked 2026-11-25.

https://developers.openai.com/api/docs/models/gpt-6.1-sol
https://platform.claude.com/docs/en/about-claude/pricing
"""

from typing import Any
from typing import NamedTuple

from mission_control_next.ai.shared.usage import amount, count


class Rates(NamedTuple):
    """Record price rates for the distinct categories of model token usage."""

    input: float
    output: float
    read: float
    short_write: float
    long_write: float


# USD per million tokens. Only exact model identifiers select a rate.
RATES = {
    ("codex", "gpt-6.1-sol"): Rates(2, 10, 0.10, 2.50, 5),
    ("claude", "claude-fable-5-2"): Rates(8, 40, 0.20, 10, 16),
    ("claude", "claude-mythos-5-2"): Rates(8, 40, 0.20, 10, 16),
    ("claude", "claude-sonnet-5-5"): Rates(2, 10, 0.10, 2.50, 4),
    ("claude", "claude-opus-5-5"): Rates(4, 20, 0.20, 5, 8),
}


def claude_quote(model: Any, usage: Any, provider_usd: Any, complete: Any) -> Any:
    """Estimate Claude spend and indicate when usage evidence is incomplete."""
    counts = usage if isinstance(usage, dict) else {}
    partial = not complete or any(count(counts.get(k)) is None for k in ("input_tokens", "output_tokens"))
    return token_cost("claude", model, usage, provider_usd, partial=partial)


def token_cost(provider: Any, model: Any, usage: Any, provider_usd: Any, *, partial: Any = False) -> Any:
    """Keep a provider quote intact. Otherwise price disjoint input and output counts."""
    reported = amount(provider_usd)
    if reported is not None:
        return dict(usd=reported, basis="provider")
    rates = RATES.get((provider, model))
    if not isinstance(usage, dict):
        return dict(usd=None, basis="missing_usage")
    if rates is None:
        return dict(usd=None, basis="missing_rate")
    if provider == "codex":
        incoming = count(usage.get("inputTokens", usage.get("input_tokens")))
        outgoing = count(usage.get("outputTokens", usage.get("output_tokens")))
        read = count(usage.get("cachedInputTokens", usage.get("cached_input_tokens", 0)))
        written = count(usage.get("cacheWriteInputTokens", usage.get("cache_write_input_tokens", 0)))
        long_write = count(usage.get("long_cache_write_tokens", 0))
    else:
        measured = any(
            count(usage.get(k)) is not None
            for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
        )
        missing = 0 if partial and measured else None
        incoming = count(usage.get("input_tokens", missing))
        outgoing = count(usage.get("output_tokens", missing))
        read = count(usage.get("cache_read_input_tokens", 0))
        written = count(usage.get("cache_creation_input_tokens", 0))
        long_write = count(usage.get("long_cache_write_tokens", 0))
    if None in (incoming, outgoing, read, written, long_write) or long_write > written:
        return dict(usd=None, basis="missing_usage")
    # OpenAI includes cache reads and writes in input. Claude reports them separately.
    ordinary = incoming - read - written if provider == "codex" else incoming
    if ordinary < 0:
        return dict(usd=None, basis="missing_usage")
    long_context = provider == "codex" and incoming > 272000
    input_factor = 2 if long_context else 1
    parts = [
        ("Input", ordinary, rates.input * input_factor),
        ("Cache read", read, rates.read * input_factor),
        ("Short cache write", written - long_write, rates.short_write * input_factor),
        ("Long cache write", long_write, rates.long_write * input_factor),
        ("Output", outgoing, rates.output * (1.5 if long_context else 1)),
    ]
    items = [dict(label=label, tokens=tokens, rate=rate) for label, tokens, rate in parts if tokens]
    usd = sum(item["tokens"] * item["rate"] for item in items) / 1_000_000
    return dict(
        usd=usd,
        basis="tokens",
        items=items,
        **({"partial": True} if partial else {}),
        default_write=bool(written and "long_cache_write_tokens" not in usage),
    )

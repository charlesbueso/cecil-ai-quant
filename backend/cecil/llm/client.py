"""Shared async Anthropic client and per-model request options."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

import anthropic

from cecil.config import get_settings

# Beta headers used by the main chat call:
# - server-side refusal fallback (Sonnet 5.5 / Opus 5.5)
# - thinking block binding controls, so a mismatched replayed block is dropped, not a 400
BETA_FALLBACK = "server-side-fallback-2026-07-01"
BETA_BINDING = "thinking-binding-controls-2026-08-01"

_FALLBACK_MODELS = {"claude-sonnet-5-5", "claude-opus-5-5"}  # Haiku has no server-side fallback


@lru_cache
def get_client() -> anthropic.AsyncAnthropic:
    s = get_settings()
    return anthropic.AsyncAnthropic(api_key=s.anthropic_api_key or None, max_retries=3,
                                    timeout=anthropic.Timeout(300.0, connect=10.0))


def chat_request_options(model: str) -> dict[str, Any]:
    """Extra kwargs for client.beta.messages.stream(...) that depend on the model."""
    betas = [BETA_BINDING]
    opts: dict[str, Any] = {}
    if model in _FALLBACK_MODELS:
        betas.append(BETA_FALLBACK)
        opts["fallbacks"] = "default"
    opts["betas"] = betas
    return opts


THINKING = {
    "type": "adaptive",
    "display": "summarized",  # stream readable reasoning summaries so the UI never looks idle
    "block_binding": {"prefix_mismatch_behavior": "drop_block"},
}

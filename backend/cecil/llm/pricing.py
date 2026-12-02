"""Per-token prices (USD per million tokens) and cost calculation.

Anthropic first-party API rates as of 2026-11. Update here if prices change.
Cache writes use the 5-minute TTL rate (1.25x input).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Price:
    input: float
    output: float
    cache_write: float
    cache_read: float


PRICES: dict[str, Price] = {
    "claude-opus-5-5": Price(4.00, 20.00, 5.00, 0.20),
    "claude-sonnet-5-5": Price(2.00, 10.00, 2.50, 0.10),
    "claude-sonnet-5": Price(2.00, 10.00, 2.50, 0.20),  # server-side fallback target
    "claude-haiku-5-5": Price(0.10, 0.50, 0.125, 0.01),  # prompts <= 100K tokens
}
_HAIKU_LONG = Price(0.50, 2.50, 0.625, 0.05)  # Haiku 5.5 prompts > 100K tokens

WEB_SEARCH_USD = 10.0 / 1000  # per search
GROQ_WHISPER_USD_PER_HOUR = 0.04


@dataclass
class Usage:
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_write_tokens: int = 0
    cache_read_tokens: int = 0
    web_searches: int = 0

    @property
    def cost_usd(self) -> float:
        price = PRICES.get(self.model) or PRICES["claude-sonnet-5-5"]
        prompt = self.input_tokens + self.cache_write_tokens + self.cache_read_tokens
        if self.model == "claude-haiku-5-5" and prompt > 100_000:
            price = _HAIKU_LONG
        return (
            self.input_tokens * price.input
            + self.output_tokens * price.output
            + self.cache_write_tokens * price.cache_write
            + self.cache_read_tokens * price.cache_read
        ) / 1_000_000 + self.web_searches * WEB_SEARCH_USD

    def add(self, other: Usage) -> None:
        self.input_tokens += other.input_tokens
        self.output_tokens += other.output_tokens
        self.cache_write_tokens += other.cache_write_tokens
        self.cache_read_tokens += other.cache_read_tokens
        self.web_searches += other.web_searches


def usage_from_response(model: str, usage: Any) -> Usage:
    """Build a Usage from an SDK ``response.usage`` object (fields may be None)."""
    stu = getattr(usage, "server_tool_use", None)
    return Usage(
        model=model,
        input_tokens=getattr(usage, "input_tokens", 0) or 0,
        output_tokens=getattr(usage, "output_tokens", 0) or 0,
        cache_write_tokens=getattr(usage, "cache_creation_input_tokens", 0) or 0,
        cache_read_tokens=getattr(usage, "cache_read_input_tokens", 0) or 0,
        web_searches=(getattr(stu, "web_search_requests", 0) or 0) if stu else 0,
    )

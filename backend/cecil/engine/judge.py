"""The AI judge: a fast Haiku call with structured output that picks the route."""

from __future__ import annotations

import logging
import time
from typing import Literal

from pydantic import BaseModel, Field

from cecil import budget
from cecil.config import get_settings
from cecil.engine.prompts import JUDGE_SYSTEM
from cecil.llm.client import get_client
from cecil.llm.pricing import usage_from_response

log = logging.getLogger(__name__)

Route = Literal["instant", "quick", "analysis", "clarify"]


class JudgeDecision(BaseModel):
    route: Route
    wants_picks: bool = Field(description="True when the user wants buy/sell/trade picks.")
    language: Literal["en", "es"]
    tickers: list[str] = Field(description="Upper-case ticker symbols involved, may be empty.")
    title: str = Field(description="Short conversation title, max 6 words.")
    clarify_question: str = Field(description="Only for route 'clarify', else empty string.")
    clarify_options: list[str] = Field(description="Only for route 'clarify', else empty list.")
    reason: str = Field(description="One short sentence explaining the route.")


CLARIFY_MAX_WORDS = 6  # longer messages always carry a subject worth answering

ESTIMATED_COST_USD = {"instant": 0.005, "quick": 0.03, "analysis": 0.09, "deep_dive": 0.60,
                      "clarify": 0.0}


def _transcript(recent: list[tuple[str, str]], new_message: str, attachment_note: str) -> str:
    lines = []
    for role, text in recent[-6:]:
        if text:
            lines.append(f"{'User' if role == 'user' else 'Cecil'}: {text[:600]}")
    ctx = "\n".join(lines) if lines else "(no earlier messages)"
    return (f"Recent conversation:\n{ctx}\n\nNewest user message:\n{new_message[:3000]}"
            f"{attachment_note}")


async def decide(*, user_id: int, conversation_id: int | None, recent: list[tuple[str, str]],
                 new_message: str, attachment_note: str = "",
                 fallback_lang: str = "en") -> JudgeDecision:
    s = get_settings()
    client = get_client()
    t0 = time.monotonic()
    try:
        resp = await client.messages.parse(
            model=s.model_judge,
            max_tokens=2000,
            system=JUDGE_SYSTEM,
            output_config={"effort": "low"},
            messages=[{"role": "user",
                       "content": _transcript(recent, new_message, attachment_note)}],
            output_format=JudgeDecision,
        )
        budget.record(user_id, conversation_id, "judge",
                      usage_from_response(resp.model, resp.usage),
                      ms=int((time.monotonic() - t0) * 1000))
        if resp.stop_reason == "refusal" or resp.parsed_output is None:
            raise ValueError(f"judge stop_reason={resp.stop_reason}")
        d = resp.parsed_output
        if d.route == "clarify" and (not d.clarify_question or not d.clarify_options
                                     or any(t for _, t in recent)
                                     or len(new_message.split()) > CLARIFY_MAX_WORDS):
            # a question with a subject, or mid-conversation: answer it (the judge over-asks)
            d.route = "quick"
        if d.wants_picks and d.route in ("clarify", "instant", "quick"):
            d.route = "analysis"  # picks always get the real treatment, never a question
        d.clarify_options = [o[:80] for o in d.clarify_options[:4]]
        d.tickers = [t.upper()[:12] for t in d.tickers[:6]]
        return d
    except Exception as exc:  # never block the user on the dispatcher
        log.warning("judge failed, defaulting to quick: %s", exc)
        return JudgeDecision(route="quick", wants_picks=False, language=fallback_lang,  # type: ignore[arg-type]
                             tickers=[],
                             title=new_message[:40], clarify_question="", clarify_options=[],
                             reason="dispatcher unavailable")

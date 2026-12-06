"""One chat turn: judge -> budget gate -> (clarify | streamed tool-using answer).

Yields UI events (dicts) as they happen. The SSE layer adds heartbeats.

Event types sent to the browser:
  step      {id, label, status: running|done|error, ms?}
  route     {route, label, eta_s, model}
  thinking  {delta}                 reasoning summary text, streamed
  text      {delta}                 answer text, streamed
  chart     {chart}                 chart spec for the frontend
  clarify   {question, options}
  notice    {message}               budget / refusal / fallback notes
  error     {message}
  done      {message_id, conversation_id, title, cost_usd}

History is append-only: every API message is stored verbatim (api_content) and
replayed byte-for-byte on later turns, so cached prefixes and preserved thinking hold.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

import anthropic

from cecil import alerts, budget, db, today, turnlog
from cecil.config import get_settings
from cecil.engine import judge as judge_mod
from cecil.engine.prompts import SYSTEM_PROMPT, turn_notes
from cecil.llm.client import THINKING, chat_request_options, get_client
from cecil.llm.pricing import Usage, usage_from_response
from cecil.tools.registry import ALL_TOOLS, run_tool, step_label

log = logging.getLogger(__name__)

EFFORT = {"instant": "low", "quick": "low", "analysis": "medium", "deep_dive": "high"}
ETA_S = {"instant": 6, "quick": 20, "analysis": 45, "deep_dive": 120}
ROUTE_LABEL = {
    "en": {"instant": "Quick answer", "quick": "Quick take", "analysis": "Careful analysis",
           "deep_dive": "Deep dive", "clarify": "One question first"},
    "es": {"instant": "Respuesta rápida", "quick": "Opinión rápida",
           "analysis": "Análisis cuidadoso", "deep_dive": "Análisis a fondo",
           "clarify": "Una pregunta antes"},
}
MSG = {
    "en": {
        "understanding": "Understanding your question",
        "pool": "Cecil's shared monthly budget for friends is used up. It resets on the 1st.",
        "personal": "You've reached your monthly Cecil budget. It resets on the 1st.",
        "refusal": "I can't help with that request. Try rephrasing it.",
        "max_tokens": "(My answer was cut short - ask me to continue.)",
        "error": "Something went wrong while I was working on this. Please try again.",
        "deep_owner": "Deep dives are only available to the owner, so I'll do a careful "
                      "analysis instead.",
    },
    "es": {
        "understanding": "Entendiendo tu pregunta",
        "pool": "El presupuesto mensual compartido de Cecil para amigos se agotó. Se renueva "
                "el día 1.",
        "personal": "Llegaste a tu presupuesto mensual de Cecil. Se renueva el día 1.",
        "refusal": "No puedo ayudar con esa solicitud. Intenta reformularla.",
        "max_tokens": "(Mi respuesta quedó cortada - pídeme que continúe.)",
        "error": "Algo salió mal mientras trabajaba en esto. Por favor intenta de nuevo.",
        "deep_owner": "Los análisis a fondo son solo para el dueño, así que haré un análisis "
                      "cuidadoso.",
    },
}


@dataclass
class Attachment:
    upload_id: str
    kind: str  # image
    mime: str


@dataclass
class TurnState:
    steps: list[dict[str, Any]] = field(default_factory=list)
    charts: list[dict[str, Any]] = field(default_factory=list)
    plans: list[dict[str, Any]] = field(default_factory=list)
    alerts: list[dict[str, Any]] = field(default_factory=list)
    text: list[str] = field(default_factory=list)
    cost: float = 0.0
    assistant_ids: list[int] = field(default_factory=list)  # messages saved during this turn
    problem: str = ""  # notice/error text shown if the turn produced no answer
    status: str = ""  # set to "refusal" / "error" when the turn fails
    rounds: int = 0
    tools: list[str] = field(default_factory=list)


# ── Conversation storage ─────────────────────────────────────────────


def create_conversation(user_id: int, lang: str) -> int:
    return db.execute(
        "INSERT INTO conversations (user_id, lang, system_prompt) VALUES (?,?,?)",
        (user_id, lang, SYSTEM_PROMPT),
    )


def _save(conversation_id: int, role: str, api_content: Any, display: dict[str, Any] | None = None,
          model: str | None = None) -> int:
    return db.execute(
        "INSERT INTO messages (conversation_id, role, api_content, display, model) "
        "VALUES (?,?,?,?,?)",
        (conversation_id, role, db.dumps(api_content), db.dumps(display or {}), model),
    )


def _expand_images(content: Any) -> Any:
    """Replace stored upload placeholders with base64 image blocks (deterministic)."""
    if not isinstance(content, list):
        return content
    out = []
    s = get_settings()
    for block in content:
        if isinstance(block, dict) and block.get("type") == "cecil_upload":
            path = s.uploads_dir / block["id"]
            try:
                data = base64.standard_b64encode(path.read_bytes()).decode("ascii")
                out.append({"type": "image", "source": {"type": "base64",
                                                         "media_type": block["mime"],
                                                         "data": data}})
            except FileNotFoundError:
                out.append({"type": "text", "text": "[an image the user shared earlier, no "
                                                     "longer available]"})
        else:
            out.append(block)
    return out


def load_api_history(conversation_id: int) -> list[dict[str, Any]]:
    rows = db.query("SELECT role, api_content FROM messages WHERE conversation_id = ? ORDER BY id",
                    (conversation_id,))
    return [{"role": r["role"], "content": _expand_images(json.loads(r["api_content"]))}
            for r in rows]


def _recent_for_judge(conversation_id: int) -> list[tuple[str, str]]:
    rows = db.query(
        "SELECT role, display FROM messages WHERE conversation_id = ? AND display != '{}' "
        "ORDER BY id DESC LIMIT 6", (conversation_id,))
    out = []
    for r in reversed(rows):
        d = json.loads(r["display"])
        out.append((r["role"], d.get("text", "")))
    return out


def _confirmed_facts(user_id: int) -> list[str]:
    rows = db.query("SELECT category, fact, confirmed_at FROM user_facts WHERE user_id = ? AND "
                    "status = 'confirmed' ORDER BY id LIMIT 40", (user_id,))
    return [f"[{r['category']}] {r['fact']} (confirmed {str(r['confirmed_at'])[:10]})"
            for r in rows]


def _block_dump(block: Any) -> dict[str, Any]:
    return block.model_dump(mode="json", exclude_none=True)


# ── The turn ─────────────────────────────────────────────────────────


async def run_turn(*, user: dict[str, Any], conversation_id: int | None, text: str,
                   attachments: list[Attachment], deep_dive: bool = False
                   ) -> AsyncIterator[dict[str, Any]]:
    turn = turnlog.Turn(user["id"], conversation_id, len(text), len(attachments), deep_dive)
    try:
        async for ev in _run_turn(turn=turn, user=user, conversation_id=conversation_id,
                                  text=text, attachments=attachments, deep_dive=deep_dive):
            yield ev
    finally:
        if not turn.done:
            turn.finish("error")


async def _run_turn(*, turn: turnlog.Turn, user: dict[str, Any], conversation_id: int | None,
                    text: str, attachments: list[Attachment], deep_dive: bool = False
                    ) -> AsyncIterator[dict[str, Any]]:
    lang = user.get("lang") or "en"
    state = TurnState()
    yield {"type": "step", "id": "judge", "label": MSG[lang]["understanding"],
           "status": "running"}
    t0 = time.monotonic()

    new_conversation = conversation_id is None
    recent = [] if new_conversation else _recent_for_judge(conversation_id)  # type: ignore[arg-type]
    note = f"\n[The user attached {len(attachments)} image(s).]" if attachments else ""
    decision = await judge_mod.decide(user_id=user["id"], conversation_id=conversation_id,
                                      recent=recent, new_message=text, attachment_note=note,
                                      fallback_lang=lang)
    lang = decision.language or lang
    m = MSG[lang]
    yield {"type": "step", "id": "judge", "label": m["understanding"], "status": "done",
           "ms": int((time.monotonic() - t0) * 1000)}

    route: str = decision.route
    if deep_dive:
        if user["role"] == "owner":
            route = "deep_dive"
        else:
            yield {"type": "notice", "message": m["deep_owner"]}
            route = "analysis"
    if attachments and route == "clarify":
        route = "quick"  # an image usually carries the missing context

    if new_conversation:
        conversation_id = create_conversation(user["id"], lang)
        db.execute("UPDATE conversations SET title = ? WHERE id = ?",
                   (decision.title[:80] or text[:60], conversation_id))
        turn.update(conversation_id=conversation_id)
    if conversation_id is None:
        raise RuntimeError("conversation was not created")

    # User message (stored with image placeholders, replayed as base64)
    user_content: list[dict[str, Any]] = [
        {"type": "cecil_upload", "id": a.upload_id, "mime": a.mime} for a in attachments
    ]
    user_content.append({"type": "text", "text": text})

    # ── Clarify: ask one question with tappable options; no main model call ──
    if route == "clarify":
        _save(conversation_id, "user", user_content,
              {"text": text, "attachments": [a.upload_id for a in attachments]})
        q = decision.clarify_question
        assistant_text = q + "\n" + "\n".join(f"- {o}" for o in decision.clarify_options)
        yield {"type": "route", "route": "clarify", "label": ROUTE_LABEL[lang]["clarify"],
               "eta_s": 0, "model": None}
        yield {"type": "clarify", "question": q, "options": decision.clarify_options}
        mid = _save(conversation_id, "assistant", [{"type": "text", "text": assistant_text}],
                    {"text": q, "clarify": {"question": q, "options": decision.clarify_options},
                     "route": "clarify"})
        _touch(conversation_id)
        turn.finish("clarify", conversation_id=conversation_id, message_id=mid, route="clarify",
                    wants_picks=int(decision.wants_picks))
        yield {"type": "done", "message_id": mid, "conversation_id": conversation_id,
               "title": decision.title, "cost_usd": 0}
        return

    # ── Budget gate ──
    check = budget.check(user, judge_mod.ESTIMATED_COST_USD[route])
    if not check.allowed:
        turn.finish("budget", conversation_id=conversation_id, route=route,
                    wants_picks=int(decision.wants_picks))
        yield {"type": "notice", "message": m[check.reason or "personal"]}
        yield {"type": "done", "message_id": None, "conversation_id": conversation_id,
               "title": decision.title, "cost_usd": 0}
        return

    s = get_settings()
    model = {"instant": s.model_instant, "quick": s.model_main, "analysis": s.model_main,
             "deep_dive": s.model_deep_dive}[route]
    yield {"type": "route", "route": route, "label": ROUTE_LABEL[lang][route],
           "eta_s": ETA_S[route], "model": model}

    notes = turn_notes(route=route, lang=lang, user_name=user["display_name"],
                       facts=_confirmed_facts(user["id"]), tz=s.timezone,
                       wants_picks=decision.wants_picks,
                       currency=user.get("currency") or "MXN", fx=today.usd_mxn(),
                       alerts=alerts.turn_note(user["id"]))
    history = load_api_history(conversation_id)
    _save(conversation_id, "user", user_content,
          {"text": text, "attachments": [a.upload_id for a in attachments]})
    _save(conversation_id, "system", notes)
    messages = [*history, {"role": "user", "content": _expand_images(user_content)},
                {"role": "system", "content": notes}]
    system_prompt = db.query_one("SELECT system_prompt FROM conversations WHERE id = ?",
                                 (conversation_id,))["system_prompt"]  # type: ignore[index]

    try:
        async for ev in _answer_loop(user=user, conversation_id=conversation_id, model=model,
                                     route=route, lang=lang, system_prompt=system_prompt,
                                     messages=messages, state=state):
            yield ev
    except anthropic.APIStatusError as exc:
        log.error("anthropic error %s: %s", exc.status_code, exc.message)
        state.problem = m["error"]
        state.status = "error"
        yield {"type": "error", "message": m["error"]}
    except anthropic.APIConnectionError as exc:
        log.error("anthropic connection error: %s", exc)
        state.problem = m["error"]
        state.status = "error"
        yield {"type": "error", "message": m["error"]}
    except Exception:
        # Anything else (missing API key, a bug in a tool...) must still close the turn
        # below, so the stored history stays valid for the next message.
        log.exception("turn failed")
        state.problem = m["error"]
        state.status = "error"
        yield {"type": "error", "message": m["error"]}

    if not state.assistant_ids:
        # Keep the history valid: the per-turn system message must be followed by an
        # assistant turn, so record a placeholder answer.
        state.assistant_ids.append(_save(
            conversation_id, "assistant",
            [{"type": "text", "text": "(No answer was produced for this message.)"}],
            model=model))
    final_text = "".join(state.text).strip() or state.problem
    mid = _finalize_display(state.assistant_ids[-1], final_text, state, route, model)
    _touch(conversation_id)
    answered = bool("".join(state.text).strip())
    turn.finish(state.status or ("ok" if answered else "error"), conversation_id=conversation_id,
                message_id=mid, route=route, model=model, wants_picks=int(decision.wants_picks),
                rounds=state.rounds, tools=state.tools, answer_chars=len(final_text))
    yield {"type": "done", "message_id": mid, "conversation_id": conversation_id,
           "title": decision.title, "cost_usd": round(state.cost, 5)}


def _finalize_display(message_id: int, final_text: str, state: TurnState, route: str,
                      model: str) -> int:
    """Attach the turn's display data to the last assistant message of this turn.

    Only the display column changes; api_content (what is replayed) is never edited.
    """
    db.execute("UPDATE messages SET display = ? WHERE id = ?", (db.dumps({
        "text": final_text, "charts": state.charts, "plans": state.plans, "alerts": state.alerts,
        "steps": state.steps,
        "route": route,
        "model": model, "cost_usd": round(state.cost, 5)}), message_id))
    return message_id


def _touch(conversation_id: int) -> None:
    db.execute("UPDATE conversations SET updated_at = strftime('%Y-%m-%dT%H:%M:%fZ','now') "
               "WHERE id = ?", (conversation_id,))


async def _answer_loop(*, user: dict[str, Any], conversation_id: int, model: str, route: str,
                       lang: str, system_prompt: str, messages: list[dict[str, Any]],
                       state: TurnState) -> AsyncIterator[dict[str, Any]]:
    s = get_settings()
    client = get_client()
    m = MSG[lang]
    opts = chat_request_options(model)
    max_tokens = 64000 if route == "deep_dive" else 32000

    for _round in range(s.max_tool_rounds + 1):
        turn_usage: Usage | None = None
        round_text = False  # first text of a new round starts a new paragraph
        t_round = time.monotonic()
        async with client.beta.messages.stream(
            model=model,
            max_tokens=max_tokens,
            system=[{"type": "text", "text": system_prompt}],
            messages=messages,
            tools=ALL_TOOLS,
            thinking=THINKING,
            output_config={"effort": EFFORT[route]},
            cache_control={"type": "ephemeral"},
            **opts,
        ) as stream:
            async for event in stream:
                et = event.type
                if et == "content_block_start":
                    blk = event.content_block
                    if blk.type == "server_tool_use":
                        sid = f"srv-{blk.id}"
                        state.steps.append({"id": sid, "label": step_label(blk.name, {}, lang),
                                            "status": "running"})
                        yield {"type": "step", "id": sid,
                               "label": step_label(blk.name, {}, lang), "status": "running"}
                    elif blk.type == "web_search_tool_result":
                        sid = f"srv-{blk.tool_use_id}"
                        _mark(state, sid, "done")
                        yield {"type": "step", "id": sid,
                               "label": step_label("web_search", {}, lang), "status": "done"}
                elif et == "content_block_delta":
                    d = event.delta
                    if d.type == "thinking_delta" and d.thinking:
                        yield {"type": "thinking", "delta": d.thinking}
                    elif d.type == "text_delta" and d.text:
                        delta = d.text
                        if not round_text:
                            round_text = True
                            if state.text and not "".join(state.text).endswith("\n\n"):
                                delta = "\n\n" + delta.lstrip("\n")
                        state.text.append(delta)
                        yield {"type": "text", "delta": delta}
            response = await stream.get_final_message()

        served_by = response.model or model
        turn_usage = usage_from_response(served_by, response.usage)
        thinking_chars = sum(len(getattr(b, "thinking", "") or "") for b in response.content
                             if b.type == "thinking")
        text_chars = sum(len(getattr(b, "text", "") or "") for b in response.content
                         if b.type == "text")
        state.cost += budget.record(user["id"], conversation_id,
                                    "deep_dive" if route == "deep_dive" else "chat", turn_usage,
                                    ms=int((time.monotonic() - t_round) * 1000),
                                    thinking_chars=thinking_chars, text_chars=text_chars)
        state.rounds += 1
        state.tools += [b.name for b in response.content
                        if b.type in ("tool_use", "server_tool_use")]

        content = [_block_dump(b) for b in response.content]
        messages.append({"role": "assistant", "content": content})
        state.assistant_ids.append(_save(conversation_id, "assistant", content, model=served_by))

        if any(b.get("type") == "fallback" for b in content):
            log.info("served by fallback model %s", served_by)

        stop = response.stop_reason
        if stop == "refusal":
            state.problem = m["refusal"]
            state.status = "refusal"
            yield {"type": "notice", "message": m["refusal"]}
            return
        if stop == "pause_turn":
            continue
        tool_uses = [b for b in response.content if b.type == "tool_use"]
        if stop == "max_tokens":
            if not tool_uses:
                state.text.append("\n\n" + m["max_tokens"])
                yield {"type": "text", "delta": "\n\n" + m["max_tokens"]}
                return
        if not tool_uses:
            return

        # Run client tools in parallel; one user message carries all results.
        async def run_one(tu, stop=stop):
            sid = f"tool-{tu.id}"
            label = step_label(tu.name, tu.input if isinstance(tu.input, dict) else {}, lang)
            t0 = time.monotonic()
            if stop == "max_tokens":  # truncated input - don't run it
                from cecil.tools.registry import ToolOutcome
                return tu, sid, label, ToolOutcome("Input was cut off; call again.", True), 0
            outcome = await run_tool(tu.name, tu.input)
            return tu, sid, label, outcome, int((time.monotonic() - t0) * 1000)

        for tu in tool_uses:
            sid = f"tool-{tu.id}"
            label = step_label(tu.name, tu.input if isinstance(tu.input, dict) else {}, lang)
            state.steps.append({"id": sid, "label": label, "status": "running"})
            yield {"type": "step", "id": sid, "label": label, "status": "running"}

        results = await asyncio.gather(*(run_one(tu) for tu in tool_uses))
        tool_results = []
        for tu, sid, label, outcome, ms in results:
            status = "error" if outcome.is_error else "done"
            _mark(state, sid, status, ms)
            yield {"type": "step", "id": sid, "label": label, "status": status, "ms": ms}
            for ui in outcome.ui_events:
                if ui["type"] == "chart":
                    state.charts.append(ui["chart"])
                elif ui["type"] == "plan":
                    state.plans.append(ui["plan"])
                elif ui["type"] == "alert":
                    state.alerts.append(ui["alert"])
                yield ui
            block: dict[str, Any] = {"type": "tool_result", "tool_use_id": tu.id,
                                     "content": outcome.content}
            if outcome.is_error:
                block["is_error"] = True
            tool_results.append(block)
        messages.append({"role": "user", "content": tool_results})
        _save(conversation_id, "user", tool_results)

    yield {"type": "notice", "message": m["max_tokens"]}


def _mark(state: TurnState, sid: str, status: str, ms: int | None = None) -> None:
    for st in state.steps:
        if st["id"] == sid:
            st["status"] = status
            if ms is not None:
                st["ms"] = ms


def new_upload_id() -> str:
    return uuid.uuid4().hex

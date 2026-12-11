"""The chat engine end to end, with a scripted fake Claude (no network)."""

from conftest import sse_events, text, tool

from cecil import db
from cecil.engine.turn import load_api_history


def chat(client, headers, msg, **kw):
    with client.stream(
        "POST", "/api/chat", json={"text": msg, "attachments": [], **kw}, headers=headers
    ) as r:
        assert r.status_code == 200
        return sse_events(r)


def test_simple_answer_is_logged_with_usage(client, friend, fake_claude):
    fake_claude.turns = [([text("Apple cerró en $200 USD.")], "end_turn")]
    evs = chat(client, friend, "¿A cuánto está Apple?")
    kinds = [e["type"] for e in evs]
    assert kinds[0] == "step" and "route" in kinds and kinds[-1] == "done"
    assert "".join(e["delta"] for e in evs if e["type"] == "text") == "Apple cerró en $200 USD."
    done = evs[-1]
    turn = db.query_one("SELECT * FROM turns ORDER BY id DESC LIMIT 1")
    assert turn["status"] == "ok" and turn["conversation_id"] == done["conversation_id"]
    calls = db.query("SELECT purpose, turn_id FROM usage")
    assert {c["purpose"] for c in calls} == {"judge", "chat"}
    assert all(c["turn_id"] == turn["id"] for c in calls)


def test_turn_notes_carry_pesos_and_profile(client, friend, fake_claude):
    from cecil import profile

    uid = db.query_one("SELECT id FROM users WHERE email = 'friend@test.io'")["id"]
    profile.save(uid, {"style": ["swing"], "broker": ["gbm"]})
    fake_claude.turns = [([text("ok")], "end_turn")]
    chat(client, friend, "hola")
    sent = [c for c in fake_claude.calls if c["kind"] == "chat"][0]["messages"]
    notes = sent[-1]["content"]
    assert "USD/MXN rate is 20.00" in notes and "Mexican Spanish" in notes
    assert "swing trading" in notes and "GBM+" in notes


def test_picks_request_never_clarifies(client, friend, fake_claude):
    fake_claude.judge = {
        "route": "clarify",
        "wants_picks": True,
        "clarify_question": "¿Plazo?",
        "clarify_options": ["1 sem", "1 mes"],
    }
    fake_claude.turns = [([text("Aquí van tus ideas.")], "end_turn")]
    evs = chat(client, friend, "dame una acción que suba 10% en dos semanas")
    route = next(e for e in evs if e["type"] == "route")
    assert route["route"] == "analysis"
    assert not any(e["type"] == "clarify" for e in evs)
    notes = [c for c in fake_claude.calls if c["kind"] == "chat"][0]["messages"][-1]["content"]
    assert "concrete recommendations" in notes and "trade_plan" in notes


def test_rounds_are_separated_and_plans_become_cards(client, friend, fake_claude, monkeypatch):
    from cecil import ideas
    from cecil.tools import odds

    monkeypatch.setattr(ideas, "_last_close", lambda t: 100.0)
    # 48% raw history over 10 days, average stock 20%: estimate 20 + 0.857 * 28 = 44%.
    monkeypatch.setattr(
        odds, "trade_odds", lambda *a, **k: {"estimate": odds.estimate(48.0, 20.0, 10, 0.10, 0.05)}
    )
    plan = {
        "ticker": "MU",
        "action": "buy",
        "entry": 100,
        "target": 110,
        "stop": 95,
        "horizon_days": 10,
        "conviction": "high",
        "thesis": "Rebote en chips.",
    }
    fake_claude.turns = [
        ([text("Voy a revisar MU."), tool("trade_plan", plan)], "tool_use"),
        ([text("# Plan\nCompra MU.")], "end_turn"),
    ]
    evs = chat(client, friend, "dame un plan para MU")
    answer = "".join(e["delta"] for e in evs if e["type"] == "text")
    assert "MU.\n\n# Plan" in answer  # new round starts a new paragraph
    cards = [e["plan"] for e in evs if e["type"] == "plan"]
    assert cards and cards[0]["ticker"] == "MU" and cards[0]["win_pct"] == 44.0
    rec = db.query_one("SELECT * FROM ideas WHERE kind = 'rec'")
    assert rec["odds_raw"] == 48.0  # raw history kept for audit, the estimate is what's shown
    assert rec["conversation_id"] == evs[-1]["conversation_id"]
    shown = client.get(f"/api/conversations/{evs[-1]['conversation_id']}", headers=friend).json()
    assert shown["messages"][-1]["plans"][0]["id"] == rec["id"]


def test_buy_without_an_edge_is_refused_and_not_recorded(client, friend, fake_claude, monkeypatch):
    """The AMD case: a 5-day +8%/-5% plan quoted at 32% needs 38% just to break even."""
    from cecil import ideas
    from cecil.tools import odds

    monkeypatch.setattr(ideas, "_last_close", lambda t: 100.0)
    monkeypatch.setattr(
        odds, "trade_odds", lambda *a, **k: {"estimate": odds.estimate(32.1, 15.6, 5, 0.08, 0.05)}
    )
    plan = {
        "ticker": "AMD",
        "action": "buy",
        "entry": 100,
        "target": 108,
        "stop": 95,
        "horizon_days": 5,
        "conviction": "medium",
        "thesis": "Rebote.",
    }
    fake_claude.turns = [
        ([tool("trade_plan", plan)], "tool_use"),
        ([text("Mejor esperar.")], "end_turn"),
    ]
    evs = chat(client, friend, "dame un trade de 5 dias")
    assert not [e for e in evs if e["type"] == "plan"]
    assert db.query_one("SELECT COUNT(*) n FROM ideas")["n"] == 0
    sent = [c for c in fake_claude.calls if c["kind"] == "chat"][-1]["messages"][-1]["content"]
    refusal = next(b for b in sent if b.get("type") == "tool_result")
    assert "below the 38.5% it needs to break even" in str(refusal["content"])


def test_invalid_plan_is_rejected_to_the_model(client, friend, fake_claude):
    bad = {
        "ticker": "MU",
        "action": "buy",
        "entry": 100,
        "target": 90,
        "stop": 110,
        "horizon_days": 10,
        "conviction": "low",
        "thesis": "x",
    }
    fake_claude.turns = [([tool("trade_plan", bad)], "tool_use"), ([text("Corrijo.")], "end_turn")]
    evs = chat(client, friend, "plan")
    assert not any(e["type"] == "plan" for e in evs)
    second = [c for c in fake_claude.calls if c["kind"] == "chat"][1]["messages"]
    result = second[-1]["content"][0]
    assert result["type"] == "tool_result" and result.get("is_error")


def test_crash_closes_turn_and_keeps_history_valid(client, friend, fake_claude):
    fake_claude.turns = []  # the fake raises IndexError on the first model call
    evs = chat(client, friend, "hola")
    assert any(e["type"] == "error" for e in evs) and evs[-1]["type"] == "done"
    turn = db.query_one("SELECT status FROM turns ORDER BY id DESC LIMIT 1")
    assert turn["status"] == "error"
    roles = [m["role"] for m in load_api_history(evs[-1]["conversation_id"])]
    assert roles[-1] == "assistant"


def test_friend_budget_blocks_before_calling_the_model(client, friend, fake_claude):
    uid = db.query_one("SELECT id FROM users WHERE email = 'friend@test.io'")["id"]
    db.execute("INSERT INTO usage (user_id, purpose, model, cost_usd) VALUES (?, 'chat', 'x', 99)", (uid,))
    evs = chat(client, friend, "hola")
    assert any(e["type"] == "notice" for e in evs)
    assert not [c for c in fake_claude.calls if c["kind"] == "chat"]
    assert db.query_one("SELECT status FROM turns")["status"] == "budget"


def test_friends_are_limited_per_person_not_by_a_shared_pool(client, friend, make_user, fake_claude):
    other = make_user("big@test.io", "big-password-123", "Big")
    db.execute("INSERT INTO usage (user_id, purpose, model, cost_usd) VALUES (?, 'chat', 'x', 500)", (other,))
    fake_claude.turns = [([text("hola")], "end_turn")]
    evs = chat(client, friend, "hola")
    assert not any(e["type"] == "notice" for e in evs)
    assert db.query_one("SELECT status FROM turns")["status"] != "budget"


def test_deep_dive_is_owner_only(client, friend, fake_claude):
    fake_claude.turns = [([text("ok")], "end_turn")]
    evs = chat(client, friend, "analiza a fondo", deep_dive=True)
    assert next(e for e in evs if e["type"] == "route")["route"] == "analysis"
    assert any(e["type"] == "notice" for e in evs)


def test_owner_sees_friends_full_answers_in_analytics(client, owner, friend, fake_claude):
    fake_claude.turns = [([text("Compra MU arriba de $100, objetivo $120, stop $92.")], "end_turn")]
    cid = chat(client, friend, "¿Qué compro esta semana?")[-1]["conversation_id"]
    d = client.get(f"/api/admin/analytics/conversations/{cid}", headers=owner).json()
    turn = d["turns"][0]
    assert turn["question"] == "¿Qué compro esta semana?"
    assert turn["answer"] == "Compra MU arriba de $100, objetivo $120, stop $92."
    assert turn["plans"] == []
    assert client.get(f"/api/admin/analytics/conversations/{cid}", headers=friend).status_code == 403


def test_clarify_only_for_a_bare_message(client, friend, fake_claude):
    ask = {"route": "clarify", "clarify_question": "¿Cuál?", "clarify_options": ["AAPL", "MSFT"]}
    fake_claude.judge = ask
    evs = chat(client, friend, "¿es buena?")
    assert any(e["type"] == "clarify" for e in evs)
    # a question with a subject gets answered, even if the dispatcher wanted to ask first
    fake_claude.turns = [([text("Así le fue a tu cuenta.")], "end_turn")]
    evs = chat(client, friend, "Como se vio afectada mi cuenta de Fidelity de 2024 a 2026?")
    assert not any(e["type"] == "clarify" for e in evs)
    # and so does anything mid-conversation ("avísame si llega a 69")
    conv = next(e for e in evs if e["type"] == "done")["conversation_id"]
    fake_claude.turns = [([text("Listo.")], "end_turn")]
    evs = chat(client, friend, "Avisame si llega a 69", conversation_id=conv)
    assert not any(e["type"] == "clarify" for e in evs)


def test_followed_ideas_reach_cecil_without_assuming_a_purchase(client, friend, fake_claude, monkeypatch):
    from cecil import ideas

    monkeypatch.setattr(ideas, "_last_close", lambda t: 500.0)
    monkeypatch.setattr(ideas, "monitor", lambda: 0)  # no background pricing thread
    r = client.post(
        "/api/ideas/follow",
        json={
            "ticker": "RBLX",
            "entry": 64.5,
            "target": 77.4,
            "stop": 58.05,
            "horizon_days": 60,
            "source": "today:momentum",
        },
        headers=friend,
    )
    assert r.status_code == 200, r.text
    bad = client.post(
        "/api/ideas/follow",
        json={"ticker": "MU", "entry": 1, "target": 2, "stop": 0.5, "source": "x; drop"},
        headers=friend,
    )
    assert bad.status_code == 422
    fake_claude.turns = [([text("Va bien el plan.")], "end_turn")]
    chat(client, friend, "¿Cómo va la idea de RBLX que sigo?")
    notes = [c for c in fake_claude.calls if c["kind"] == "chat"][0]["messages"][-1]["content"]
    assert "RBLX" in notes and "entry $64.50" in notes and "60 trading days" in notes
    assert "12-month momentum" in notes and "200-day average" in notes
    assert "does NOT mean the user bought" in notes

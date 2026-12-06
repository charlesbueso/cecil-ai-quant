"""Test fixtures: an isolated data dir + database per test, an API client, user
factories, and a scripted fake Claude client (no network, no cost)."""

from __future__ import annotations

import copy
import os
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any

import pytest

os.environ["CECIL_NO_BACKGROUND"] = "1"


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    monkeypatch.setenv("CECIL_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    from cecil import config, db

    config.get_settings.cache_clear()
    monkeypatch.setattr(config.get_settings(), "cecil_data_dir", tmp_path)
    db.close()
    db.connect(tmp_path / "cecil.sqlite3")
    from cecil import auth

    auth._failures.clear()
    from cecil import security

    security.reset_limits()
    yield tmp_path
    db.close()
    config.get_settings.cache_clear()


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from cecil.api.app import app

    with TestClient(app) as c:
        yield c


@pytest.fixture
def make_user():
    from cecil import auth

    def _make(
        email: str = "friend@test.io",
        password: str = "friend-password-1",  # noqa: S107
        name: str = "Friend",
        role: str = "friend",
        lang: str = "es",
    ) -> int:
        return auth.create_user(email, password, name, role, lang)

    return _make


@pytest.fixture
def login(client):
    def _login(email: str, password: str) -> dict[str, str]:
        r = client.post("/api/auth/login", json={"email": email, "password": password})
        assert r.status_code == 200, r.text
        return {"Authorization": f"Bearer {r.json()['token']}"}

    return _login


@pytest.fixture
def owner(make_user, login):
    make_user("owner@test.io", "owner-password-1", "Owner", "owner")
    return login("owner@test.io", "owner-password-1")


@pytest.fixture
def friend(make_user, login):
    make_user("friend@test.io", "friend-password-1", "Friend", "friend")
    return login("friend@test.io", "friend-password-1")


# ── Fake Claude ──────────────────────────────────────────────────────


class Block(SimpleNamespace):
    def model_dump(self, mode: str = "json", exclude_none: bool = True) -> dict[str, Any]:
        return {k: v for k, v in vars(self).items() if not (exclude_none and v is None)}


def text(t: str) -> Block:
    return Block(type="text", text=t)


def tool(name: str, args: dict[str, Any], tid: str = "toolu_1") -> Block:
    return Block(type="tool_use", id=tid, name=name, input=args)


def usage(out: int = 100) -> SimpleNamespace:
    return SimpleNamespace(
        input_tokens=10,
        output_tokens=out,
        cache_creation_input_tokens=1000,
        cache_read_input_tokens=0,
        server_tool_use=None,
    )


@dataclass
class Script:
    """Responses the fake model returns, in order, plus what it was asked."""

    judge: dict[str, Any] = field(default_factory=dict)
    turns: list[tuple[list[Block], str]] = field(default_factory=list)
    calls: list[dict[str, Any]] = field(default_factory=list)


class _Stream:
    def __init__(self, blocks: list[Block], stop: str, model: str):
        self.blocks, self.stop, self.model = blocks, stop, model

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def __aiter__(self):
        async def gen():
            for b in self.blocks:
                yield SimpleNamespace(type="content_block_start", content_block=b)
                if b.type == "text":
                    for chunk in (b.text[: len(b.text) // 2], b.text[len(b.text) // 2 :]):
                        yield SimpleNamespace(
                            type="content_block_delta", delta=SimpleNamespace(type="text_delta", text=chunk)
                        )

        return gen()

    async def get_final_message(self):
        return SimpleNamespace(model=self.model, usage=usage(), content=self.blocks, stop_reason=self.stop)


class FakeClient:
    def __init__(self, script: Script):
        self.script = script
        outer = self

        class _Messages:
            async def parse(self, **kw):
                from cecil.engine.judge import JudgeDecision

                outer.script.calls.append({"kind": "judge", **kw})
                d = {
                    "route": "quick",
                    "wants_picks": False,
                    "language": "es",
                    "tickers": [],
                    "title": "Prueba",
                    "clarify_question": "",
                    "clarify_options": [],
                    "reason": "test",
                    **outer.script.judge,
                }
                return SimpleNamespace(
                    model="claude-haiku-5-5",
                    usage=usage(20),
                    stop_reason="end_turn",
                    parsed_output=JudgeDecision(**d),
                )

        class _BetaMessages:
            def stream(self, **kw):
                outer.script.calls.append({"kind": "chat", **copy.deepcopy(kw)})
                blocks, stop = outer.script.turns.pop(0)
                return _Stream(blocks, stop, kw["model"])

        self.messages = _Messages()
        self.beta = SimpleNamespace(messages=_BetaMessages())


@pytest.fixture
def fake_claude(monkeypatch):
    script = Script()
    fake = FakeClient(script)
    from cecil.engine import judge, turn

    monkeypatch.setattr(judge, "get_client", lambda: fake)
    monkeypatch.setattr(turn, "get_client", lambda: fake)
    # no network for the FX rate inside turn notes
    from cecil import today

    monkeypatch.setattr(today, "usd_mxn", lambda: 20.0)
    return script


def sse_events(response) -> list[dict[str, Any]]:
    import json

    return [json.loads(line[5:]) for line in response.iter_lines() if line.startswith("data:")]

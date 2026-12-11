"""The "Today" screen: market pulse, movers, today's best setups, headlines and a tip.

Everything is refreshed in a background thread (fast data every 10 minutes; the market
store of ~540 stocks once a day after the US close; the featured strategy's picks daily and
every 6 hours), so the endpoint answers instantly from memory and nobody waits on yfinance.
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import UTC, date, datetime
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd

from cecil.tools import market, odds

log = logging.getLogger(__name__)
MX = ZoneInfo("America/Mexico_City")  # the strategy of the day turns over at local midnight

PULSE: list[tuple[str, str, str]] = [
    ("^GSPC", "S&P 500", "S&P 500"),
    ("^IXIC", "Nasdaq", "Nasdaq"),
    ("^DJI", "Dow Jones", "Dow Jones"),
    ("^VIX", "Fear index (VIX)", "Índice del miedo (VIX)"),
    ("MXN=X", "Dollar / peso", "Dólar / peso"),
    ("BTC-USD", "Bitcoin", "Bitcoin"),
    ("GC=F", "Gold", "Oro"),
    ("^TNX", "10-yr Treasury yield", "Bono EE.UU. 10 años"),
]
_ETFS = odds.ETFS

TIPS = {
    "en": [
        "The stock market moves money from the impatient to the patient.",
        "Know what you own, and know why you own it.",
        "A great business at a fair price beats a fair business at a great price.",
        "Decide your stop before you buy. It's much harder after.",
        "Diversification is the only free lunch in investing.",
        "Fees compound too - against you.",
        "If you wouldn't hold it for ten years, think twice about ten minutes.",
        "Big drops feel permanent. Historically, the broad market has always recovered.",
        "Never invest money you'll need in the next year or two.",
        "Size small when the odds are thin. Size is how you survive being wrong.",
        "The news explains yesterday's move. It rarely predicts tomorrow's.",
        "Time in the market tends to beat timing the market.",
        "When everyone is greedy, be careful. When everyone is scared, look closer.",
        "A plan you can stick to beats a perfect plan you abandon.",
    ],
    "es": [
        "La bolsa pasa el dinero de los impacientes a los pacientes.",
        "Sabe qué tienes, y sabe por qué lo tienes.",
        "Un gran negocio a buen precio le gana a un buen negocio a gran precio.",
        "Decide tu stop antes de comprar. Después cuesta mucho más.",
        "Diversificar es lo único gratis en las inversiones.",
        "Las comisiones también se componen, pero en tu contra.",
        "Si no lo tendrías diez años, piénsalo dos veces antes de tenerlo diez minutos.",
        "Las caídas fuertes se sienten eternas. Históricamente, el mercado amplio siempre se ha "
        "recuperado.",
        "Nunca inviertas dinero que vas a necesitar en uno o dos años.",
        "Si las probabilidades son flacas, que la posición sea chica. El tamaño es lo que te "
        "salva cuando te equivocas.",
        "Las noticias explican lo que pasó ayer. Casi nunca predicen lo de mañana.",
        "Estar en el mercado suele ganarle a querer adivinarlo.",
        "Cuando todos son codiciosos, cuidado. Cuando todos tienen miedo, mira de cerca.",
        "Un plan que sí sigues le gana a un plan perfecto que abandonas.",
    ],
}

_state: dict[str, Any] = {"pulse": [], "movers": {"up": [], "down": []}, "news": [],
                          "setups": None, "updated_at": None, "setups_at": None,
                          "setups_day": None}
_lock = threading.Lock()
_started = False
# Market data hiccups are normal (Yahoo throttles, Wi-Fi blips). A job logs ERROR - which
# becomes an owner inbox alert - only once it has failed this many times in a row (~30 min).
FAILS_BEFORE_ALERT = 3
_fails: dict[str, int] = {}
_missing_day: str | None = None


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _download(symbols: list[str]) -> pd.DataFrame:
    import yfinance as yf

    return yf.download(symbols, period="1mo", interval="1d", auto_adjust=True,
                       group_by="ticker", threads=True, progress=False)


def _series(raw: pd.DataFrame, sym: str) -> pd.Series | None:
    try:
        s = raw[sym]["Close"].dropna()
    except KeyError:
        return None
    return s if len(s) >= 2 else None


def _refresh_fast() -> None:
    syms = [p[0] for p in PULSE] + [t for t in odds.UNIVERSE if t not in _ETFS]
    raw = market._cached(("today", "1mo"), 540, lambda: _download(syms), timeout_s=120)

    pulse = []
    for sym, en, es in PULSE:
        s = _series(raw, sym)
        if s is None:
            continue
        last, prev = float(s.iloc[-1]), float(s.iloc[-2])
        pulse.append({"symbol": sym, "label_en": en, "label_es": es, "last": round(last, 2),
                      "change_pct": round((last / prev - 1) * 100, 2),
                      "month_pct": round((last / float(s.iloc[0]) - 1) * 100, 2),
                      "spark": [round(float(v), 2) for v in s.tail(22)]})

    moves = []
    for t in odds.UNIVERSE:
        if t in _ETFS:
            continue
        s = _series(raw, t)
        if s is None:
            continue
        moves.append({"ticker": t, "last": round(float(s.iloc[-1]), 2),
                      "change_pct": round((float(s.iloc[-1]) / float(s.iloc[-2]) - 1) * 100, 2)})
    _report_missing([sym for sym, *_ in PULSE if _series(raw, sym) is None]
                    + [t for t in odds.UNIVERSE if t not in _ETFS and _series(raw, t) is None])
    moves.sort(key=lambda m: m["change_pct"])
    movers = {"up": list(reversed(moves[-5:])), "down": moves[:5]}

    news, seen = [], set()
    for t in ["SPY", "QQQ"] + [m["ticker"] for m in movers["up"][:2] + movers["down"][:2]]:
        try:
            for a in market.get_news(t, 6)["articles"]:
                title = (a.get("title") or "").strip()
                if title and title.lower() not in seen and a.get("url"):
                    seen.add(title.lower())
                    news.append({**a, "ticker": None if t in ("SPY", "QQQ") else t})
        except Exception as exc:  # one bad feed shouldn't empty the screen
            log.info("news for %s failed: %s", t, exc)
    news.sort(key=lambda a: str(a.get("published") or ""), reverse=True)

    with _lock:
        _state.update(pulse=pulse, movers=movers, news=news[:8], updated_at=_now())


def _report_missing(syms: list[str]) -> None:
    """A symbol with no data for a day is usually delisted or renamed: say so once a day."""
    global _missing_day
    day = datetime.now(UTC).strftime("%Y-%m-%d")
    if syms and _missing_day != day:
        _missing_day = day
        log.warning("today: no market data for %s (delisted or renamed?)", ", ".join(syms))


def _run(name: str, fn) -> bool:
    """Run one background job; quiet about one-off failures, loud about persistent ones."""
    try:
        fn()
    except Exception as exc:
        n = _fails[name] = _fails.get(name, 0) + 1
        if n == FAILS_BEFORE_ALERT or (n > FAILS_BEFORE_ALERT and n % 18 == 0):
            log.exception("%s failed %d times in a row", name, n)
        else:
            log.warning("%s failed (attempt %d, will retry): %s: %s", name, n,
                        type(exc).__name__, exc)
        return False
    if _fails.get(name):
        log.info("%s recovered after %d failed attempts", name, _fails[name])
    _fails[name] = 0
    return True


def _monitor_ideas() -> None:
    from cecil import ideas

    ideas.monitor()


def _send_brief() -> None:
    from cecil import brief

    brief.maybe_send()


def _local_day() -> date:
    return datetime.now(MX).date()


def _refresh_setups() -> None:
    """Today's featured strategy and its picks (see cecil/strategies.py), each also recorded
    in Cecil's track record so every strategy is measured live, not just in the backtest."""
    from cecil import ideas, strategies

    day = _local_day()
    featured = strategies.today(day)
    if featured:
        ideas.record_today(featured["strategy"], featured["items"])
    with _lock:
        _state.update(setups=featured, setups_at=_now(), setups_day=day.isoformat())


def _refresh_store() -> None:
    from cecil import marketstore

    if marketstore.due() and marketstore.refresh_in_child():
        with _lock:
            _state["setups_day"] = None  # new prices: pick again


def _loop() -> None:
    if not market.wait_for_network():
        log.warning("today: no DNS after 3 minutes; starting anyway")
    last_setups = 0.0
    while True:
        _run("today: fast refresh", _refresh_fast)
        _run("ideas: monitor", _monitor_ideas)
        _run("brief", _send_brief)
        _run("market store", _refresh_store)
        stale = (time.monotonic() - last_setups > 6 * 3600 or _state["setups"] is None
                 or _state.get("setups_day") != _local_day().isoformat())
        if stale and _run("today: setups refresh", _refresh_setups):
            last_setups = time.monotonic()
        time.sleep(600)


def start_background() -> None:
    global _started
    if _started:
        return
    _started = True
    threading.Thread(target=_loop, name="today-refresh", daemon=True).start()


def snapshot(lang: str) -> dict[str, Any]:
    with _lock:
        data = {k: v for k, v in _state.items()}
    tips = TIPS["es" if lang == "es" else "en"]
    data["tip"] = tips[datetime.now(UTC).timetuple().tm_yday % len(tips)]
    data["ready"] = data["updated_at"] is not None
    data["fx_usdmxn"] = next((p["last"] for p in data["pulse"] if p["symbol"] == "MXN=X"), None)
    return data


def usd_mxn() -> float | None:
    """Latest USD/MXN rate (from the pulse refresh; fetched directly if not ready)."""
    with _lock:
        for p in _state["pulse"]:
            if p["symbol"] == "MXN=X":
                return float(p["last"])
    try:
        return round(float(market.history("MXN=X", "1mo")["Close"].iloc[-1]), 4)
    except Exception:
        return None

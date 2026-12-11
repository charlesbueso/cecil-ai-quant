"""Strategy lab: the backtest behind cecil/strategies.py (numbers in its BACKTEST table).

Run from backend/ on the PC (not the Pi: it holds ~540 stocks x 7 years in memory):

    .venv/Scripts/python scripts/strategy_lab.py [--no-pit] [--cache prices.pkl]

How it tests, so the numbers can be trusted:
- Picks are made every 5th trading day from what was known at that close, top 3 per strategy.
- Each plan enters at the close; the stop is checked before the target on the same day; a gap
  through either fills at the open (worse for stops, better for targets); otherwise it exits at
  the close on the last day.
- Point-in-time membership (default): a stock only counts once it joined the S&P 500 (the
  "added" date in cecil/data/universe.json). Without it, today's winners look like past picks.
- "edge" = the picks' average return minus "any stock, same plan" (every liquid stock entered the
  same days with the same rules), so a rising market alone doesn't count as skill. It is also
  shown per half of the period: an edge that only exists in one half is luck.
"""

from __future__ import annotations

import argparse
import json
import pickle  # noqa: S403 - our own cache file
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
UNIVERSE = Path(__file__).resolve().parents[1] / "cecil" / "data" / "universe.json"
warnings.filterwarnings("ignore")


def load(cache: Path | None) -> dict[str, pd.DataFrame]:
    if cache and cache.exists():
        return pickle.loads(cache.read_bytes())  # noqa: S301 - written by this script
    import yfinance as yf

    tickers = sorted({*json.loads(UNIVERSE.read_text(encoding="utf-8")), "SPY"})
    out: dict[str, pd.DataFrame] = {}
    for i in range(0, len(tickers), 40):
        chunk = tickers[i : i + 40]
        raw = yf.download(chunk, period="7y", interval="1d", auto_adjust=True, group_by="ticker",
                          threads=True, progress=False)
        for t in chunk:
            try:
                df = raw[t][["Open", "High", "Low", "Close", "Volume"]].dropna(how="all")
            except KeyError:
                continue
            if len(df) > 300:
                df.index = pd.to_datetime(df.index).tz_localize(None)
                out[t] = df
    if cache:
        cache.write_bytes(pickle.dumps(out))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-pit", action="store_true", help="ignore S&P join dates (biased)")
    ap.add_argument("--cache", type=Path, default=None, help="pickle of downloaded prices")
    args = ap.parse_args()
    pit = not args.no_pit

    uni = json.loads(UNIVERSE.read_text(encoding="utf-8"))
    data = load(args.cache)
    dates = data["SPY"].index
    tick = list(data)

    def col(c: str) -> np.ndarray:
        return pd.DataFrame({t: data[t][c] for t in tick}).reindex(dates).to_numpy(np.float64)

    o, h, lo, c, v = (col(x) for x in ("Open", "High", "Low", "Close", "Volume"))
    n, k = c.shape
    spy = tick.index("SPY")
    sect = np.array([uni.get(t, {}).get("sector", "Other") for t in tick])
    etf = sect == "ETF"

    def roll(x: np.ndarray, w: int, f: str) -> np.ndarray:
        return getattr(pd.DataFrame(x).rolling(w), f)().to_numpy()

    def lag(x: np.ndarray, w: int) -> np.ndarray:
        return np.vstack([np.full((w, k), np.nan), x[:-w]])

    s50, s200 = roll(c, 50, "mean"), roll(c, 200, "mean")
    pc = lag(c, 1)
    atr = roll(np.fmax(h - lo, np.fmax(np.abs(h - pc), np.abs(lo - pc))), 14, "mean") / c
    r5, r126 = c / lag(c, 5) - 1, c / lag(c, 126) - 1
    mom = lag(c, 21) / lag(c, 252) - 1
    hi252 = roll(h, 252, "max")
    dv = roll(c * v, 20, "mean") / 1e6
    added = np.array([np.searchsorted(dates, pd.Timestamp(uni[t]["added"]))
                      if uni.get(t, {}).get("added") else (n + 1 if pit else 0) for t in tick])

    def liquid(i: int) -> np.ndarray:
        return (dv[i] >= 50) & ~etf & ~np.isnan(c[i]) & ~np.isnan(atr[i]) & (added <= i)

    def up(i: int) -> np.ndarray:
        return (c[i] > s200[i]) & (s50[i] > s200[i])

    def outcomes(hz: int, stop_atr: float | None, tmult: float):
        res, code, ex = np.full((n, k), np.nan), np.full((n, k), np.nan), np.zeros((n, k), int)
        for i in range(260, n - hz):
            e = c[i]
            s = np.full(k, 0.05) if stop_atr is None else np.clip(stop_atr * atr[i], 0.02, 0.25)
            tg = np.full(k, 0.10) if stop_atr is None else tmult * s
            tp, sp, done = e * (1 + tg), e * (1 - s), np.isnan(e)
            for d in range(1, hz + 1):
                j = i + d
                hs = ~done & (lo[j] <= sp)
                ht = ~done & ~hs & (h[j] >= tp)
                res[i, hs], code[i, hs], ex[i, hs] = (np.fmin(o[j], sp) / e - 1)[hs], -1, j
                res[i, ht], code[i, ht], ex[i, ht] = (np.fmax(o[j], tp) / e - 1)[ht], 1, j
                done |= hs | ht
            rest = ~done
            res[i, rest], code[i, rest], ex[i, rest] = (c[i + hz] / e - 1)[rest], 0, i + hz
        return code, res, ex

    def past_rate(code: np.ndarray, hz: int, win: int) -> np.ndarray:
        w = np.nan_to_num((code == 1).astype(float))
        cw, cv = np.cumsum(w, 0), np.cumsum((~np.isnan(code)).astype(float), 0)
        out = np.full((n, k), np.nan)
        for i in range(win + hz + 260, n):
            a, b = i - win - hz, i - hz
            cnt = cv[b] - cv[a]
            out[i] = np.where(cnt > 30, (cw[b] - cw[a]) / np.maximum(cnt, 1), np.nan)
        return out

    def big(i: int) -> np.ndarray:
        x = np.where(liquid(i), dv[i], np.nan)
        return dv[i] >= np.nanquantile(x, 0.6)

    strats = {  # id: (horizon, stop in ATRs or None for fixed +10/-5, target x stop, signal)
        "streak": (10, None, 2.0, "hitrate"),
        "momentum": (60, 3.0, 2.0, lambda i: (liquid(i) & (c[i] > s200[i]), mom[i])),
        "highs": (20, 2.5, 2.0, lambda i: (liquid(i) & (c[i] >= 0.98 * hi252[i]) & up(i), r126[i])),
        "rebound": (10, 2.0, 1.5, lambda i: (liquid(i) & big(i) & (c[i] > s200[i]), -r5[i])),
    }
    start = 260 + 504 + 70
    mid = dates[(start + n) // 2]
    rows = []
    for name, (hz, sa, tm, sig) in strats.items():
        code, res, ex = outcomes(hz, sa, tm)
        if sig == "hitrate":
            sc = 0.5 * past_rate(code, hz, 504) + 0.5 * past_rate(code, hz, 126)
            sig = lambda i, sc=sc: (liquid(i) & ~np.isnan(sc[i]), sc[i])  # noqa: E731
        for i in range(start, n - hz, 5):
            mask, key = sig(i)
            base = np.where(liquid(i) & ~np.isnan(res[i]))[0]
            if len(base):
                rows.append((name, "any", dates[i], np.nanmean(res[i, base]),
                             np.mean(code[i, base] == 1), np.mean(code[i, base] == -1),
                             np.nanmean(c[ex[i, base], spy] / c[i, spy] - 1)))
            idx = np.where(mask & ~np.isnan(res[i]) & ~np.isnan(key))[0]
            for t in idx[np.argsort(-key[idx])][:3]:
                rows.append((name, "top3", dates[i], res[i, t], code[i, t] == 1, code[i, t] == -1,
                             c[ex[i, t], spy] / c[i, spy] - 1))
    df = pd.DataFrame(rows, columns=["s", "v", "d", "r", "w", "l", "spy"])
    print(f"weekly picks {dates[start].date()} .. {dates[-61].date()}, halves split {mid.date()}, "
          f"point-in-time={pit}")
    print(f"{'strategy':<10}{'trades':>7}{'target%':>8}{'stop%':>7}{'avg%':>7}{'any%':>7}"
          f"{'edge':>7}{'1st':>7}{'2nd':>7}")
    for name in strats:
        g, b = df[(df.s == name) & (df.v == "top3")], df[(df.s == name) & (df.v == "any")]
        edge = lambda sel, g=g, b=b: (g[sel(g)].r.mean() - b[sel(b)].r.mean()) * 100  # noqa: E731
        print(f"{name:<10}{len(g):>7}{g.w.mean() * 100:8.1f}{g.l.mean() * 100:7.1f}"
              f"{g.r.mean() * 100:7.2f}{b.r.mean() * 100:7.2f}{edge(lambda z: z.d.notna()):7.2f}"
              f"{edge(lambda z: z.d < mid):7.2f}{edge(lambda z: z.d >= mid):7.2f}")


if __name__ == "__main__":
    main()

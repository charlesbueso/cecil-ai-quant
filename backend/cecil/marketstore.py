"""Daily prices for the whole stock universe (~540 names), kept on disk, updated incrementally.

Strategies scan hundreds of stocks; downloading them all at once is what a 512 MB Pi can't
afford. So:
- prices live as float32 arrays (days x tickers) in $CECIL_DATA_DIR/cache/market.npz (~7 MB);
- updates download 20 tickers at a time, one request after another (no thread fan-out), the
  first time ~2.2 years, after that only the last month, merged in (Yahoo revises recent bars);
- the service runs a refresh in a separate, low-priority process (refresh_in_child), so
  whatever the download allocates is returned to the system when it exits, and it is skipped
  while the Pi is short of memory. Doing it in-process once froze the Zero (2026-12-11);
  it was the burst of parallel downloads that hung its Wi-Fi driver, so requests are serial;
- a refresh runs once a day after the US close; readers get the last good copy meanwhile.
"""

from __future__ import annotations

import json
import logging
import os
import subprocess  # noqa: S404 - runs our own module with our own interpreter
import sys
import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import cache
from importlib import resources
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

log = logging.getLogger(__name__)
FIELDS = ("Open", "High", "Low", "Close", "Volume")
DAYS_KEPT = 560  # ~2.2 years: the 2-year hit rates need 504 + horizon days
CHUNK = 20
MIN_FREE_MB = 150  # MemAvailable needed to start a refresh
CHILD_TIMEOUT_S = 1800
# A burst of 40 parallel downloads wedged the Zero's Wi-Fi driver (brcmfmac) on 2026-12-11.
PAUSE_S = 1.0
NY = ZoneInfo("America/New_York")


@cache
def universe() -> dict[str, dict[str, str]]:
    """S&P 500 + Cecil's hand-picked names: {ticker: {name, sector, added}}."""
    raw = resources.files("cecil.data").joinpath("universe.json").read_text(encoding="utf-8")
    return json.loads(raw)


@dataclass
class Store:
    dates: np.ndarray  # datetime64[D], ascending
    tickers: list[str]
    data: dict[str, np.ndarray]  # field -> float32 (len(dates), len(tickers))
    updated_at: float = 0.0  # unix time of the last successful refresh

    def frame(self, ticker: str) -> pd.DataFrame | None:
        """One ticker as a float64 OHLCV DataFrame without empty rows (None if unknown)."""
        try:
            k = self.tickers.index(ticker)
        except ValueError:
            return None
        df = pd.DataFrame({f: self.data[f][:, k].astype(np.float64) for f in FIELDS},
                          index=pd.DatetimeIndex(self.dates))
        return df.dropna(subset=["Close"])


_store: Store | None = None
_lock = threading.Lock()  # one refresh at a time; readers never wait on it


def _path() -> Path:
    from cecil.config import get_settings

    return get_settings().cecil_data_dir / "cache" / "market.npz"


def _save(s: Store) -> None:
    p = _path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, dates=s.dates.astype("datetime64[D]").astype(np.int64),
                        tickers=np.array(s.tickers), updated_at=np.array(s.updated_at),
                        **{f: s.data[f] for f in FIELDS})
    os.replace(tmp, p)


def _load_disk() -> Store | None:
    p = _path()
    if not p.exists():
        return None
    try:
        z = np.load(p, allow_pickle=False)
        return Store(dates=z["dates"].astype("datetime64[D]"), tickers=[str(t) for t in z["tickers"]],
                     data={f: z[f] for f in FIELDS}, updated_at=float(z["updated_at"]))
    except Exception:
        log.warning("market store on disk is unreadable; it will be rebuilt", exc_info=True)
        return None


def get() -> Store | None:
    """The latest store (memory, else disk). Never downloads."""
    global _store
    if _store is None:
        _store = _load_disk()
    return _store


def _download(tickers: list[str], period: str) -> dict[str, pd.DataFrame]:
    import yfinance as yf

    raw = yf.download(tickers, period=period, interval="1d", auto_adjust=True,
                      group_by="ticker", threads=False, progress=False)
    out = {}
    for t in tickers:
        try:
            df = raw[t][list(FIELDS)].dropna(subset=["Close"])
        except KeyError:
            continue
        if len(df):
            idx = pd.to_datetime(df.index)
            df.index = (idx.tz_localize(None) if idx.tz is not None else idx).normalize()
            out[t] = df.astype(np.float32)
    return out


def _merge(old: Store | None, tickers: list[str], frames: dict[str, pd.DataFrame]) -> Store:
    days = set(old.dates.tolist()) if old is not None else set()
    for df in frames.values():
        days.update(df.index.values.astype("datetime64[D]").tolist())
    dates = np.array(sorted(days), dtype="datetime64[D]")[-DAYS_KEPT:]
    pos = {d: i for i, d in enumerate(dates.tolist())}
    data = {f: np.full((len(dates), len(tickers)), np.nan, dtype=np.float32) for f in FIELDS}
    if old is not None:  # carry over what we had
        rows = [(i, pos[d]) for i, d in enumerate(old.dates.tolist()) if d in pos]
        src = np.array([r[0] for r in rows], dtype=int)
        dst = np.array([r[1] for r in rows], dtype=int)
        for k, t in enumerate(tickers):
            if t in old.tickers and len(src):
                j = old.tickers.index(t)
                for f in FIELDS:
                    data[f][dst, k] = old.data[f][src, j]
    for k, t in enumerate(tickers):
        df = frames.get(t)
        if df is None:
            continue
        idx = [pos.get(d) for d in df.index.values.astype("datetime64[D]").tolist()]
        keep = np.array([i is not None for i in idx])
        if not keep.any():
            continue
        rows = np.array([i for i in idx if i is not None], dtype=int)
        for f in FIELDS:
            data[f][rows, k] = df[f].to_numpy(np.float32)[keep]
    return Store(dates=dates, tickers=tickers, data=data, updated_at=time.time())


def due(now: datetime | None = None) -> bool:
    """Refresh once a day, after the US close (17:00 New York), or if it's missing/old."""
    s = get()
    if s is None or set(universe()) - set(s.tickers):
        return True
    now = now or datetime.now(UTC)
    last = datetime.fromtimestamp(s.updated_at, UTC)
    if now - last > pd.Timedelta(hours=26):
        return True
    ny = now.astimezone(NY)
    close = ny.replace(hour=17, minute=0, second=0, microsecond=0)
    return ny >= close and last.astimezone(NY) < close


def refresh(force: bool = False) -> Store:
    """Bring the store up to date (chunked download) and save it. Safe to call from a thread."""
    global _store
    with _lock:
        old = get()
        if not force and old is not None and not due():
            return old
        tickers = sorted(universe())
        missing = [t for t in tickers if old is None or t not in old.tickers]
        stale = old is None or (np.datetime64("today") - old.dates[-1]).astype(int) > 20
        frames: dict[str, Any] = {}
        failed = 0
        for full, group in ((True, tickers if stale else missing),
                            (False, [] if stale else [t for t in tickers if t not in missing])):
            for i in range(0, len(group), CHUNK):
                part = group[i:i + CHUNK]
                if i:
                    time.sleep(PAUSE_S)  # gentle on the Zero's Wi-Fi chip
                try:
                    frames.update(_download(part, "3y" if full else "1mo"))
                except Exception as exc:  # one bad chunk keeps the old data for those names
                    failed += len(part)
                    log.warning("market store: chunk %s.. failed: %s", part[0], exc)
        if not frames:
            raise RuntimeError("market store: nothing downloaded")
        store = _merge(old if not stale else None, tickers, frames)
        _save(store)
        _store = store
        from cecil.tools import market

        market.forget("universe", "odds-base")  # screens and base rates re-read the new prices
        log.info("market store: %d tickers x %d days (%d failed)", len(tickers), len(store.dates),
                 failed)
        return store


def mem_available_mb() -> int | None:
    try:
        with open("/proc/meminfo", encoding="ascii") as f:
            for line in f:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) // 1024
    except OSError:
        return None  # not Linux (dev PC): no guard
    return None


def refresh_in_child() -> bool:
    """Run refresh() in a niced child process, then load its result. False if skipped."""
    global _store
    free = mem_available_mb()
    if free is not None and free < MIN_FREE_MB:
        log.info("market store: only %d MB free, refresh postponed", free)
        return False
    nice = (lambda: os.nice(10)) if hasattr(os, "nice") else None  # noqa: E731
    r = subprocess.run([sys.executable, "-m", "cecil.marketstore"], preexec_fn=nice,  # noqa: S603, PLW1509
                       capture_output=True, text=True, timeout=CHILD_TIMEOUT_S, check=False)
    if r.returncode != 0:
        raise RuntimeError(f"market store child failed ({r.returncode}): {r.stderr[-500:]}")
    with _lock:
        _store = _load_disk()
    from cecil.tools import market

    market.forget("universe", "odds-base")
    log.info("market store: %s", (r.stdout.strip().splitlines() or ["refreshed"])[-1])
    return True


if __name__ == "__main__":  # the child of refresh_in_child
    logging.basicConfig(level=logging.WARNING)
    logging.getLogger("yfinance").setLevel(logging.CRITICAL)
    st = refresh()
    print(f"{len(st.tickers)} tickers x {len(st.dates)} days")

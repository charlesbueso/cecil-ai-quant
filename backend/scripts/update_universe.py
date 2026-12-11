"""Rebuild cecil/data/universe.json: the S&P 500 (from Wikipedia) plus Cecil's hand-picked names.

Run from backend/ on the PC every few months (index changes are slow):

    .venv/Scripts/python scripts/update_universe.py

Needs lxml (pandas.read_html). The file is committed, so the Pi never scrapes anything.
Each entry: name, GICS sector ("ETF" for funds, "Other" for non-index names) and the date it
joined the S&P 500, which the strategy lab uses to avoid survivorship bias.
"""

from __future__ import annotations

import io
import json
import sys
import urllib.request
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cecil.tools.odds import ETFS, UNIVERSE  # noqa: E402

URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
OUT = Path(__file__).resolve().parents[1] / "cecil" / "data" / "universe.json"


def main() -> None:
    req = urllib.request.Request(URL, headers={"User-Agent": "cecil-universe-updater"})
    html = urllib.request.urlopen(req, timeout=30).read().decode("utf-8")  # noqa: S310 - fixed https URL
    sp = pd.read_html(io.StringIO(html), attrs={"id": "constituents"})[0]
    uni: dict[str, dict[str, str]] = {}
    for _, r in sp.iterrows():
        added = pd.to_datetime(r.get("Date added"), errors="coerce")
        uni[str(r["Symbol"]).replace(".", "-")] = {
            "name": str(r["Security"]),
            "sector": str(r["GICS Sector"]),
            "added": added.strftime("%Y-%m-%d") if pd.notna(added) else "",
        }
    for t in UNIVERSE:
        uni.setdefault(t, {"name": t, "sector": "ETF" if t in ETFS else "Other", "added": ""})
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(dict(sorted(uni.items())), indent=0, ensure_ascii=False) + "\n",
                   encoding="utf-8", newline="\n")
    print(f"{len(uni)} tickers -> {OUT}")


if __name__ == "__main__":
    main()

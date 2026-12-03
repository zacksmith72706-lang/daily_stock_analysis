"""Calendar and DSA conditions: Fed decision days, earnings reaction days and DSA's own trend score.

Meeting and earnings dates are announced in advance, so a same-day flag is not look-ahead. The DSA score is computed
from the daily bars BEFORE the day. CPI and jobs report dates are not included: no source answered. Research only.
"""
from __future__ import annotations

import csv
import re
import urllib.request
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd

FOMC_URL = "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"
MONTHS = {m: i for i, m in enumerate(
    "jan feb mar apr may jun jul aug sep oct nov dec".split(), start=1)}


def parse_fomc(html: str) -> list[date]:
    """Decision day (last day) of each scheduled meeting on the Fed's calendar page."""
    parts = re.split(r"(\d{4}) FOMC Meetings", html)
    out = []
    for year, body in zip(parts[1::2], parts[2::2]):
        for month, days in re.findall(r'fomc-meeting__month[^>]*><strong>([^<]+)</strong>.*?'
                                      r'fomc-meeting__date[^>]*>([^<]+)<', body, re.S):
            if "(" in days:                                   # notation votes and unscheduled meetings
                continue
            numbers = re.findall(r"\d+", days)
            if numbers:
                last_month = month.split("/")[-1].strip().lower()[:3]
                out.append(date(int(year), MONTHS[last_month], int(numbers[-1])))
    return sorted(set(out))


def load_fomc(path: Path) -> set[date]:
    if not path.exists():
        req = urllib.request.Request(FOMC_URL, headers={"User-Agent": "strategy-lab"})
        with urllib.request.urlopen(req, timeout=60) as r:
            found = parse_fomc(r.read().decode("utf-8", "replace"))
        if len(found) < 30:
            raise SystemExit(f"Fed calendar page gave only {len(found)} meetings: layout changed, not using it")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("date\n" + "".join(f"{d}\n" for d in found), encoding="utf-8")
    return {date.fromisoformat(r["date"]) for r in csv.DictReader(path.open(encoding="utf-8"))}


def reaction_days(announced: list[datetime], days: list[date]) -> set[date]:
    """First session that can react: the same day for a morning report, the next session from noon ET on."""
    out = set()
    for t in announced:
        i = int(np.searchsorted(np.array(days), t.date(), side="right" if t.hour >= 12 else "left"))
        if i < len(days):
            out.add(days[i])
    return out


def load_earnings(symbol: str, path: Path) -> list[datetime] | None:
    """Announcement times (US/Eastern) from Yahoo, cached. None means unknown (ETFs, or the source failed)."""
    if not path.exists():
        import yfinance as yf
        try:
            table = yf.Ticker(symbol).get_earnings_dates(limit=60)
        except Exception as e:                                # unknown stays unknown, never "no earnings"
            print(f"{symbol}: earnings dates unavailable ({type(e).__name__})")
            return None
        if table is None or table.empty:
            return None
        path.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame({"announced": [t.isoformat() for t in table.index]}).to_csv(path, index=False)
    return sorted(datetime.fromisoformat(s) for s in pd.read_csv(path)["announced"])


def earnings_column(announced: list[datetime] | None, days: list[date]) -> list:
    """True/False per day where the history covers it, otherwise empty."""
    if not announced:
        return [None] * len(days)
    hits, first = reaction_days(announced, days), announced[0].date()
    return [d in hits if d >= first else None for d in days]


def daily_frame(days: list[date], M: np.ndarray) -> pd.DataFrame:
    return pd.DataFrame({"date": pd.to_datetime(days), "open": M[:, 0, 0], "high": M[:, :, 1].max(axis=1),
                         "low": M[:, :, 2].min(axis=1), "close": M[:, -1, 3], "volume": M[:, :, 4].sum(axis=1)})


def dsa_columns(daily: pd.DataFrame, d: int, symbol: str, analyzer) -> tuple:
    """(score 0-100, trend status) from DSA's StockTrendAnalyzer on days before d; empty under 60 days."""
    if d < 60:
        return np.nan, None
    r = analyzer.analyze(daily.iloc[max(0, d - 120):d].copy(), symbol)
    return float(r.signal_score), r.trend_status.name


def extend(table: pd.DataFrame, symbol: str, days: list, M: np.ndarray, cache: Path, fomc: set, analyzer) -> pd.DataFrame:
    """Add the calendar and DSA columns to a symbol_conditions table (its first row is days[15])."""
    t = table.copy()
    used = days[15:]
    t["fomc"] = [d in fomc if min(fomc) <= d <= max(fomc) else None for d in used]
    t["earnings"] = earnings_column(load_earnings(symbol, cache / f"earnings_{symbol}.csv"), days)[15:]
    daily = daily_frame(days, M)
    scores = [dsa_columns(daily, d, symbol, analyzer) for d in range(15, len(days))]
    t["dsa_score"], t["dsa_trend"] = [s[0] for s in scores], [s[1] for s in scores]
    return t


def dsa_lookahead_failures(days: list, M: np.ndarray, symbol: str, analyzer, sample: int = 20, seed: int = 1) -> int:
    """Scramble day d and later: the DSA columns of day d must not change."""
    rng, bad = np.random.default_rng(seed), 0
    for d in rng.choice(np.arange(60, len(M)), size=min(sample, len(M) - 60), replace=False):
        N = M.copy()
        N[d:] *= rng.uniform(0.5, 1.5, N[d:].shape)
        a = dsa_columns(daily_frame(days, M), int(d), symbol, analyzer)
        b = dsa_columns(daily_frame(days, N), int(d), symbol, analyzer)
        bad += a != b
    return int(bad)

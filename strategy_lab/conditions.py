"""Day conditions: what was knowable about each stock at 08:45 CT, the first allowed entry.

    python -m strategy_lab.conditions --bars <folder of SYMBOL_5m_iex.csv>

Uses earlier days, today's open and today's first three 5-minute bars (closed by 08:45). VIX is the last close BEFORE
the day. Research only.
"""
from __future__ import annotations

import argparse
import io
import urllib.request
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from strategy_lab import events, lab

KNOWN_BARS = lab.bar_index("08:45")               # 3 bars have closed when the first entry is allowed
VIX_URL = "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv"


def load_vix(path: Path) -> pd.Series:
    """Daily VIX closes indexed by date; downloaded once from Cboe's public file."""
    if not path.exists():
        req = urllib.request.Request(VIX_URL, headers={"User-Agent": "strategy-lab"})
        with urllib.request.urlopen(req, timeout=60) as r:
            body = r.read().decode()
        df = pd.read_csv(io.StringIO(body))
        path.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(path, index=False)
    df = pd.read_csv(path)
    return pd.Series(df["CLOSE"].to_numpy(float), index=pd.to_datetime(df["DATE"], format="%m/%d/%Y").dt.date)


def is_opex(d: date) -> bool:
    """Monthly options expiry: the third Friday (holiday shifts are ignored)."""
    return d.weekday() == 4 and 15 <= d.day <= 21


def symbol_conditions(days: list, M: np.ndarray, vix: pd.Series) -> pd.DataFrame:
    """One row per day from the 16th on. A figure without enough history is left empty, never guessed."""
    high, low, close = M[:, :, 1].max(axis=1), M[:, :, 2].min(axis=1), M[:, -1, 3]
    prev = np.r_[np.nan, close[:-1]]
    tr = np.fmax.reduce([high - low, np.abs(high - prev), np.abs(low - prev)])
    atr = pd.Series(tr).rolling(14).mean()
    early_volume = M[:, :KNOWN_BARS, 4].sum(axis=1)
    vix_days = np.array(vix.index)
    rows = []
    for d in range(15, len(M)):
        y = d - 1                                           # yesterday
        past_atr = atr.iloc[max(0, d - 100):d].dropna()
        sma20 = close[d - 20:d].mean() if d >= 20 else np.nan
        sma50 = close[d - 50:d].mean() if d >= 50 else np.nan
        base = early_volume[d - 20:d].mean() if d >= 20 else np.nan
        i = int(np.searchsorted(vix_days, days[d]))         # entries before i are strictly earlier
        level = float(vix.iloc[i - 1]) if i >= 1 else np.nan
        change = level / float(vix.iloc[i - 2]) - 1 if i >= 2 else np.nan
        trend = None
        if d >= 50:
            trend = ("up" if close[y] > sma20 > sma50 else "down" if close[y] < sma20 < sma50 else "mixed")
        rows.append({
            "date": str(days[d]),
            "gap_pct": 100 * (M[d, 0, 0] / close[y] - 1),
            "atr_pctile": 100 * float((past_atr <= atr.iloc[y]).mean()) if len(past_atr) >= 30 else np.nan,
            "trend": trend,
            "prior_range_atr": (high[y] - low[y]) / atr.iloc[y],
            "prior_close_in_range": (close[y] - low[y]) / (high[y] - low[y]) if high[y] > low[y] else np.nan,
            "rel_volume_0845": early_volume[d] / base if base > 0 else np.nan,
            "first15_pct": 100 * (M[d, KNOWN_BARS - 1, 3] / M[d, 0, 0] - 1),
            "weekday": days[d].weekday(),
            "opex": is_opex(days[d]),
            "vix_prior": level,
            "vix_change_pct": 100 * change,
        })
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ look-ahead check
def lookahead_failures(days: list, M: np.ndarray, vix: pd.Series, builder=symbol_conditions, sample: int = 25,
                       seed: int = 1) -> int:
    """Scramble everything not yet known at 08:45 on day d (and every later day). Row d must not change."""
    rng, bad = np.random.default_rng(seed), 0
    base = builder(days, M, vix).set_index("date")
    for d in rng.choice(np.arange(15, len(M)), size=min(sample, len(M) - 15), replace=False):
        N, w = M.copy(), vix.copy()
        N[d, KNOWN_BARS:] *= rng.uniform(0.5, 1.5, N[d, KNOWN_BARS:].shape)
        N[d + 1:] *= rng.uniform(0.5, 1.5, N[d + 1:].shape)
        later = np.array(w.index) >= days[d]
        w[later] = w[later] * rng.uniform(0.5, 1.5, int(later.sum()))
        a, b = base.loc[str(days[d])], builder(days, N, w).set_index("date").loc[str(days[d])]
        if not a.equals(b):
            bad += 1
    return bad


def cheat(days: list, M: np.ndarray, vix: pd.Series) -> pd.DataFrame:
    """Deliberately adds today's close. The check must catch it."""
    out = symbol_conditions(days, M, vix)
    out["today_close"] = M[15:, -1, 3]
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bars", required=True, type=Path)
    ap.add_argument("--out", type=Path, default=lab.ROOT / "research")
    a = ap.parse_args(argv)
    rules = lab.load_rules()
    vix = load_vix(a.out / "cache" / "vix.csv")
    from src.stock_analyzer import StockTrendAnalyzer      # DSA's own score; needs python-dotenv
    analyzer, fomc = StockTrendAnalyzer(), events.load_fomc(a.out / "fomc_dates.csv")
    tables = []
    for s in rules["watchlist"]:
        p = a.bars / f"{s}_5m_iex.csv"
        if not p.exists():
            print(f"{s}: no data")
            continue
        days, M = lab.to_days(pd.read_csv(p))
        if len(days) < rules["research"]["min_usable_days"]:
            print(f"{s}: skipped, only {len(days)} usable days")
            continue
        if not lookahead_failures(days, M, vix, cheat, sample=5):
            raise SystemExit("look-ahead check did not catch the deliberate cheat: table not trusted")
        leaks = lookahead_failures(days, M, vix)
        if leaks:
            raise SystemExit(f"{s}: look-ahead FAIL on {leaks} sampled days")
        if events.dsa_lookahead_failures(days, M, s, analyzer):
            raise SystemExit(f"{s}: look-ahead FAIL in the DSA score")
        t = events.extend(symbol_conditions(days, M, vix), s, days, M, a.out / "cache", fomc, analyzer)
        t.insert(0, "symbol", s)
        tables.append(t)
        print(f"{s}: {len(t)} days, look-ahead PASS", flush=True)
    if not tables:
        raise SystemExit("no usable data")
    a.out.mkdir(parents=True, exist_ok=True)
    all_rows = pd.concat(tables)
    all_rows.to_csv(a.out / "day_conditions.csv.gz", index=False)
    print(f"{len(all_rows)} rows; share filled per column:")
    print(all_rows.notna().mean().round(3).to_string())


if __name__ == "__main__":
    main()

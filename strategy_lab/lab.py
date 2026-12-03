"""Strategy Lab: textbook intraday strategies tested through one engine with Zack's rules, sizing, exits and costs.

    python -m strategy_lab.lab --bars <folder of SYMBOL_5m_iex.csv>     test cached bars
    python -m strategy_lab.lab --bars <folder> --download               fetch missing bars first (Alpaca data keys
                                                                        from ALPACA_API_KEY / ALPACA_SECRET_KEY)
Research only: no broker, no orders. Every strategy version is written to research/variant_log.csv before it runs.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import NormalDist

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parent.parent
RULES_FILE = ROOT / "config" / "zack_rules.yaml"
VARIANT_LOG = ROOT / "research" / "variant_log.csv"
BAR_MIN = 5
NBARS = 390 // BAR_MIN                       # 08:30-15:00 CT
SESSION_START = 8 * 60 + 30                  # CT


def load_rules(path: Path = RULES_FILE) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def bar_index(hhmm: str) -> int:
    h, m = map(int, hhmm.split(":"))
    return (h * 60 + m - SESSION_START) // BAR_MIN


# ------------------------------------------------------------------ data
def download(sym: str, folder: Path, start: str = "2021-01-01") -> None:
    key, secret = os.environ.get("ALPACA_API_KEY"), os.environ.get("ALPACA_SECRET_KEY")
    if not key or not secret:
        raise SystemExit("Set ALPACA_API_KEY and ALPACA_SECRET_KEY (market data only).")
    rows, lo, end = [], pd.Timestamp(start), pd.Timestamp(date.today() - timedelta(days=1))
    while lo <= end:                                           # quarterly chunks: long ranges time out
        hi = min(lo + pd.DateOffset(months=3) - pd.Timedelta(days=1), end)
        token = None
        while True:
            q = {"symbols": sym, "timeframe": f"{BAR_MIN}Min", "start": f"{lo:%Y-%m-%d}",
                 "end": f"{hi:%Y-%m-%d}T23:59:59Z", "feed": "iex", "adjustment": "split", "limit": 10000}
            if token:
                q["page_token"] = token
            req = urllib.request.Request("https://data.alpaca.markets/v2/stocks/bars?" + urllib.parse.urlencode(q),
                                         headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret})
            for attempt in range(1, 7):
                try:
                    with urllib.request.urlopen(req, timeout=60) as r:
                        js = json.loads(r.read().decode())
                    break
                except urllib.error.URLError as e:
                    code = getattr(e, "code", 500)
                    if (code != 429 and code < 500) or attempt == 6:
                        raise
                    time.sleep(5 * 2 ** (attempt - 1))
            rows += (js.get("bars") or {}).get(sym, [])
            token = js.get("next_page_token")
            if not token:
                break
        lo = hi + pd.Timedelta(days=1)
    df = pd.DataFrame(rows).rename(columns={"t": "time", "o": "open", "h": "high", "l": "low", "c": "close", "v": "volume"})
    folder.mkdir(parents=True, exist_ok=True)
    df[["time", "open", "high", "low", "close", "volume"]].to_csv(folder / f"{sym}_5m_iex.csv", index=False)


def to_days(df: pd.DataFrame) -> tuple[list, np.ndarray]:
    """(dates, matrix days x NBARS x [open, high, low, close, volume]). Thin days are dropped."""
    t = pd.to_datetime(df["time"], utc=True).dt.tz_convert("America/Chicago")
    df = df.assign(date=t.dt.date, k=(t.dt.hour * 60 + t.dt.minute - SESSION_START) // BAR_MIN)
    df = df[(df["k"] >= 0) & (df["k"] < NBARS)]
    days, mats = [], []
    for d, g in df.groupby("date", sort=True):
        if len(g) < NBARS * 0.77 or not {0, 1, 2}.issubset(set(g["k"])):
            continue
        m = np.full((NBARS, 5), np.nan)
        m[g["k"].to_numpy()] = g[["open", "high", "low", "close", "volume"]].to_numpy(float)
        for k in range(NBARS):
            if np.isnan(m[k, 0]):
                m[k] = [m[k - 1, 3]] * 4 + [0.0]
        days.append(d)
        mats.append(m)
    return days, np.array(mats) if mats else np.zeros((0, NBARS, 5))


# ------------------------------------------------------------------ what a strategy may see
@dataclass
class Day:
    o: np.ndarray
    h: np.ndarray
    l: np.ndarray
    c: np.ndarray
    v: np.ndarray
    atr: float        # mean daily true range of the 14 PRIOR days
    pdh: float        # prior day high
    pdc: float        # prior day close

    @property
    def gap(self) -> float:
        return self.o[0] / self.pdc - 1

    @property
    def vwap(self) -> np.ndarray:
        tp = (self.h + self.l + self.c) / 3
        vol = np.cumsum(self.v)
        return np.where(vol > 0, np.cumsum(tp * self.v) / np.where(vol > 0, vol, 1), self.c)

    def ema(self, n: int) -> np.ndarray:
        return pd.Series(self.c).ewm(span=n, adjust=False).mean().to_numpy()

    def rsi(self, n: int = 2) -> np.ndarray:
        d = pd.Series(self.c).diff()
        up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
        dn = (-d).clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
        return (100 * up / (up + dn).replace(0, np.nan)).fillna(50).to_numpy()


def day_at(M: np.ndarray, d: int) -> Day:
    """Day d (needs d >= 15). Prior-day figures use days before d only."""
    hi, lo, cl = M[d - 15:d, :, 1].max(axis=1), M[d - 15:d, :, 2].min(axis=1), M[d - 15:d, -1, 3]
    tr = np.maximum.reduce([hi[1:] - lo[1:], np.abs(hi[1:] - cl[:-1]), np.abs(lo[1:] - cl[:-1])])
    m = M[d]
    return Day(m[:, 0], m[:, 1], m[:, 2], m[:, 3], m[:, 4], float(tr.mean()), float(hi[-1]), float(cl[-1]))


# ------------------------------------------------------------------ strategies
# Each returns (condition at the close of bar j, stop level per bar, stop distance or None).
# Entry is the NEXT bar's open. If a distance is given the stop is entry - distance.
def orb(minutes: int):
    n = minutes // BAR_MIN

    def f(x: Day):
        return (x.c > x.h[:n].max()) & (np.arange(NBARS) >= n), np.full(NBARS, x.l[:n].min()), None
    return f


def prior_day_high(x: Day):
    return x.c > x.pdh, np.zeros(NBARS), 0.5 * x.atr


def new_high_on_volume(mult: float):
    def f(x: Day):
        before = np.r_[np.inf, np.maximum.accumulate(x.h)[:-1]]
        avg = pd.Series(x.v).shift(1).rolling(12).mean().to_numpy()
        low6 = pd.Series(x.l).rolling(6, min_periods=1).min().to_numpy()
        return (x.c > before) & (x.v > mult * np.nan_to_num(avg, nan=np.inf)) & (np.arange(NBARS) >= 24), low6, None
    return f


def gap_and_go(min_gap: float):
    def f(x: Day):
        k = np.arange(NBARS)
        return (x.gap >= min_gap) & (k >= 3) & (x.c > x.h[:3].max()), np.minimum.accumulate(x.l), None
    return f


def trend_day(top: float):
    def f(x: Day):
        hi, lo, vw = np.maximum.accumulate(x.h), np.minimum.accumulate(x.l), x.vwap
        strong = (x.c - lo) >= (1 - top) * (hi - lo)
        return (np.arange(NBARS) >= 17) & (x.c > x.o[0]) & (x.c > vw) & strong, vw, None
    return f


def vwap_fade(k_atr: float):
    def f(x: Day):
        low = np.minimum.accumulate(x.l)
        return (x.c < x.vwap - k_atr * x.atr) & (x.c > x.o), low - 0.1 * x.atr, None
    return f


def gap_fill(min_gap: float):
    def f(x: Day):
        k = np.arange(NBARS)
        return (x.gap <= -min_gap) & (k >= 1) & (x.c > x.h[0]) & (x.c < x.pdc), np.minimum.accumulate(x.l), None
    return f


def rsi2_dip(level: float):
    def f(x: Day):
        return (x.rsi(2) < level) & (x.c > x.pdc) & (np.arange(NBARS) >= 3), np.zeros(NBARS), 0.3 * x.atr
    return f


def ema_pullback(span: int):
    def f(x: Day):
        e, e9, e20 = x.ema(span), x.ema(9), x.ema(20)
        trend = (x.c > x.vwap) & (e9 > e20) & (x.c > x.o[0]) & (np.arange(NBARS) >= 12)
        return trend & (x.l <= e) & (x.c > e), x.l - 0.05 * x.atr, None
    return f


STRATEGIES = {
    # name: (family, function, fixed rules)
    "ORB5": ("opening range", orb(5), "first close above the 5-min range; stop range low"),
    "ORB15": ("opening range", orb(15), "baseline: first close above the 15-min range; stop range low"),
    "ORB30": ("opening range", orb(30), "first close above the 30-min range; stop range low"),
    "PDH": ("breakout", prior_day_high, "baseline: close above prior day high; stop 0.5 ATR"),
    "NHV2": ("breakout", new_high_on_volume(2.0), "new day high on 2x volume after 10:30 CT; stop 30-min low"),
    "NHV3": ("breakout", new_high_on_volume(3.0), "new day high on 3x volume after 10:30 CT; stop 30-min low"),
    "GAPGO2": ("momentum", gap_and_go(0.02), "gap >= 2%, close above 15-min high; stop day low"),
    "GAPGO4": ("momentum", gap_and_go(0.04), "gap >= 4%, close above 15-min high; stop day low"),
    "TREND25": ("momentum", trend_day(0.25), "after 09:55 CT, above open and VWAP, top quarter of range; stop VWAP"),
    "TREND10": ("momentum", trend_day(0.10), "after 09:55 CT, above open and VWAP, top tenth of range; stop VWAP"),
    "VWAPF50": ("mean reversion", vwap_fade(0.50), "0.5 ATR under VWAP, up bar; stop day low - 0.1 ATR"),
    "VWAPF75": ("mean reversion", vwap_fade(0.75), "0.75 ATR under VWAP, up bar; stop day low - 0.1 ATR"),
    "GAPFILL15": ("mean reversion", gap_fill(0.015), "gap down >= 1.5%, close above first bar high; stop day low"),
    "GAPFILL30": ("mean reversion", gap_fill(0.03), "gap down >= 3%, close above first bar high; stop day low"),
    "RSI2_5": ("mean reversion", rsi2_dip(5), "5-min RSI(2) < 5 while above prior close; stop 0.3 ATR"),
    "RSI2_10": ("mean reversion", rsi2_dip(10), "5-min RSI(2) < 10 while above prior close; stop 0.3 ATR"),
    "PULL9": ("pullback", ema_pullback(9), "trend day, touch and hold 9 EMA; stop bar low - 0.05 ATR"),
    "PULL20": ("pullback", ema_pullback(20), "trend day, touch and hold 20 EMA; stop bar low - 0.05 ATR"),
}


# ------------------------------------------------------------------ one engine for every strategy
def find_entry(x: Day, strategy, rules: dict) -> tuple[int, float] | None:
    """(entry bar, stop) of the day's first signal inside Zack's entry window."""
    first, last = bar_index(rules["entry_from"]), bar_index(rules["entry_until"])
    cond, level, dist = strategy(x)
    for j in np.flatnonzero(cond[:last]):
        e = int(j) + 1
        if e < first:
            continue
        stop = x.o[e] - dist if dist is not None else float(level[j])
        return (e, float(stop)) if x.o[e] - stop > 0 else None
    return None


def exit_trade(x: Day, e: int, stop: float, rules: dict) -> tuple[int, float, str]:
    """Stop is assumed before target inside a bar; stops move only after a bar has closed."""
    p, flat = rules["exits"], bar_index(rules["flat_by"])
    entry, r = x.o[e], x.o[e] - stop
    target, best = entry + p["target_r"] * r, entry
    for k in range(e, NBARS):
        if k >= flat:
            return k, float(x.o[k]), "flat"
        if x.o[k] <= stop:
            return k, float(x.o[k]), "stop"
        if x.l[k] <= stop:
            return k, float(stop), "stop"
        if x.h[k] >= target:
            return k, float(max(target, x.o[k])), "target"
        best = max(best, x.h[k])
        gain = (best - entry) / r
        if gain >= p["breakeven_at_r"]:
            stop = max(stop, entry)
        if gain >= p["trail_start_r"]:
            stop = max(stop, best - p["trail_distance_r"] * r)
    return NBARS - 1, float(x.c[-1]), "end"


def cost_per_share(entry: float, exit_: float, c: dict) -> float:
    slip = sum(max(c["slippage_min_per_share"], px * c["slippage_pct"] / 100) for px in (entry, exit_))
    return slip + c["sell_fee_per_share"] + exit_ * c["sell_fee_pct"] / 100


def run_symbol(sym: str, days: list, M: np.ndarray, name: str, rules: dict) -> list[dict]:
    rows = []
    for d in range(15, len(M)):
        x = day_at(M, d)
        hit = find_entry(x, STRATEGIES[name][1], rules)
        if not hit:
            continue
        e, stop = hit
        entry = float(x.o[e])
        r = entry - stop
        shares = min(math.floor(rules["max_risk_per_trade"] / r),
                     math.floor(rules["account_size"] * rules["max_position_pct"] / 100 / entry))
        if shares < 1:                                          # needs more than the max risk: not traded
            continue
        k, out, why = exit_trade(x, e, stop, rules)
        cost = cost_per_share(entry, out, rules["costs"])
        rows.append({"strategy": name, "symbol": sym, "date": str(days[d]), "entry_bar": e, "exit_bar": k,
                     "entry": entry, "stop": stop, "exit": out, "why": why, "shares": shares,
                     "gross_R": (out - entry) / r, "R": (out - entry - cost) / r, "R2": (out - entry - 2 * cost) / r,
                     "usd": shares * (out - entry - cost), "risk_usd": shares * r})
    return rows


def account(trades: pd.DataFrame, rules: dict) -> pd.DataFrame:
    """Apply the account-wide rules across stocks, in time order within each day."""
    keep = []
    for _, g in trades.sort_values(["date", "entry_bar", "symbol"]).groupby("date", sort=True):
        taken, best = [], 0.0
        for t in g.to_dict("records"):
            done = sum(o["usd"] for o in taken if o["exit_bar"] < t["entry_bar"])
            open_ = [o for o in taken if o["exit_bar"] >= t["entry_bar"]]
            best = max(best, done)
            lock = rules["profit_lock"]
            if len(taken) >= rules["max_trades_per_day"]:
                break
            if best >= lock["after_usd"] and done <= best * (1 - lock["giveback_pct"] / 100):
                break                                          # closed-trade approximation of the profit lock
            if done - sum(o["risk_usd"] for o in open_) - t["risk_usd"] < -rules["max_daily_loss"]:
                continue
            used = sum(o["shares"] * o["entry"] for o in open_)
            if used + t["shares"] * t["entry"] > rules["account_size"]:
                continue
            taken.append(t)
        keep += taken
    return pd.DataFrame(keep)


def stats(df: pd.DataFrame) -> dict:
    if df.empty:
        return {"trades": 0}
    R = df["R"].to_numpy()
    win, loss = R[R > 0].sum(), -R[R < 0].sum()
    t = R.mean() / (R.std(ddof=1) / math.sqrt(len(R))) if len(R) > 2 and R.std() > 0 else None
    return {"trades": len(R), "win_pct": round(float((R > 0).mean() * 100), 1), "avg_R": round(float(R.mean()), 4),
            "avg_R_before_costs": round(float(df["gross_R"].mean()), 4),
            "avg_R_double_costs": round(float(df["R2"].mean()), 4),
            "pf": round(float(win / loss), 2) if loss else None, "t": None if t is None else round(float(t), 2)}


def verdict(everything: dict, dev: dict, test: dict, bar: float, research: dict) -> str:
    both = (dev.get("avg_R") or 0) > 0 and (test.get("avg_R") or 0) > 0
    holds = (both and (everything.get("t") or 0) >= bar and (everything.get("pf") or 0) > research["min_profit_factor"]
             and test.get("trades", 0) >= research["min_test_trades"] and (everything.get("avg_R_double_costs") or 0) > 0)
    return "HOLDS UP" if holds else "PROMISING" if both else "DOES NOT HOLD UP"


# ------------------------------------------------------------------ look-ahead check
def lookahead_failures(M: np.ndarray, strategy, rules: dict, sample: int = 120, seed: int = 1) -> int:
    """Scramble everything from a cut bar on (its open is kept). An entry at or before the cut must not change."""
    rng, bad = np.random.default_rng(seed), 0
    for d in rng.choice(np.arange(15, len(M)), size=min(sample, len(M) - 15), replace=False):
        base = find_entry(day_at(M, int(d)), strategy, rules)
        for cut in (4, 12, 24, 48, 70):
            N = M[int(d) - 15:int(d) + 1].copy()
            seg = N[-1, cut:, :4] * (1 + rng.normal(0, 0.03, N[-1, cut:, :4].shape))
            seg[0, 0] = N[-1, cut, 0]
            N[-1, cut:, 0], N[-1, cut:, 3] = seg[:, 0], seg[:, 3]
            N[-1, cut:, 1], N[-1, cut:, 2] = seg.max(axis=1), seg.min(axis=1)
            N[-1, cut:, 4] = rng.permutation(N[-1, cut:, 4]) * 3
            new = find_entry(day_at(N, 15), strategy, rules)
            a = base if base and base[0] <= cut else None
            b = new if new and new[0] <= cut else None
            if (a is None) != (b is None) or (a and (a[0] != b[0] or not math.isclose(a[1], b[1]))):
                bad += 1
                break
    return bad


def cheat(x: Day):
    """Deliberately uses the day's final high. The check must catch it."""
    return x.c < x.h.max() * 0.99, np.zeros(NBARS), 0.3 * x.atr


# ------------------------------------------------------------------ registry and run
def register(names: list[str], rules: dict, path: Path = VARIANT_LOG) -> tuple[int, float]:
    """One row per strategy version, written BEFORE it runs. Returns (total versions, luck bar t)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = list(csv.DictReader(path.open(encoding="utf-8"))) if path.exists() else []
    seen = {r["version"] for r in rows}
    total = int(rows[-1]["total_versions"]) if rows else rules["research"]["versions_before_dsa"]
    with path.open("a", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        if not rows:
            w.writerow(["total_versions", "registered_at", "version", "family", "rules"])
        for n in names:
            version = f"LAB1-{n}"
            if version not in seen:
                total += 1
                w.writerow([total, datetime.now().astimezone().isoformat(timespec="seconds"), version,
                            STRATEGIES[n][0], STRATEGIES[n][2]])
    return total, NormalDist().inv_cdf(1 - 0.05 / (2 * total))


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bars", required=True, type=Path)
    ap.add_argument("--download", action="store_true")
    ap.add_argument("--out", type=Path, default=ROOT / "research")
    a = ap.parse_args(argv)
    rules = load_rules()
    research = rules["research"]
    total, bar = register(list(STRATEGIES), rules)

    data, coverage = {}, {}
    for s in rules["watchlist"]:
        p = a.bars / f"{s}_5m_iex.csv"
        if a.download and not p.exists():
            download(s, a.bars)
        if not p.exists():
            coverage[s] = "no data"
            continue
        days, M = to_days(pd.read_csv(p))
        if len(days) < research["min_usable_days"]:
            coverage[s] = f"not tested: only {len(days)} usable days"
            continue
        data[s], coverage[s] = (days, M), f"{len(days)} days, {days[0]} to {days[-1]}"
    if not data:
        raise SystemExit("no usable data")

    probe = next(iter(data.values()))[1]
    if not lookahead_failures(probe, cheat, rules):
        raise SystemExit("look-ahead check did not catch the deliberate cheat: results not trusted")

    results, every = {}, []
    all_days = len({d for days, _ in data.values() for d in days[15:]})
    for name, (family, fn, note) in STRATEGIES.items():
        leaks = sum(lookahead_failures(M, fn, rules, sample=40) for _, M in data.values())
        T = pd.DataFrame([r for s, (days, M) in data.items() for r in run_symbol(s, days, M, name, rules)])
        if T.empty:
            results[name] = {"family": family, "note": note, "verdict": "NO TRADES"}
            continue
        every.append(T)
        split = research["dev_until"]
        s_all, dev, test = stats(T), stats(T[T.date <= split]), stats(T[T.date > split])
        P = account(T, rules)
        eq = P.sort_values(["date", "exit_bar"])["usd"].cumsum()
        by_symbol = {}
        for k, g in T.groupby("symbol"):
            by_symbol[k] = {**stats(g), "verdict": verdict(stats(g), stats(g[g.date <= split]),
                                                           stats(g[g.date > split]), bar, research)}
        results[name] = {
            "family": family, "note": note, "lookahead": "PASS" if not leaks else f"FAIL ({leaks})",
            "all": s_all, "dev": dev, "test": test,
            "account": {"trades": len(P), "net_usd": round(float(eq.iloc[-1]), 0),
                        "max_drawdown_usd": round(float((eq.cummax().clip(lower=0) - eq).max()), 0),
                        "days_traded_pct": round(100 * P.date.nunique() / all_days, 1)},
            "by_symbol": by_symbol, "by_year": {k: stats(g) for k, g in T.groupby(T.date.str[:4])},
            "verdict": "LOOK-AHEAD FAIL" if leaks else verdict(s_all, dev, test, bar, research)}
        print(f"{name}: {results[name]['verdict']}", flush=True)

    report = {"made": f"{date.today()}", "versions_total": total, "luck_bar_t": round(bar, 2), "coverage": coverage,
              "lookahead_cheat_caught": True, "strategies": results}
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / f"strategy_lab_{date.today()}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (a.out / f"strategy_lab_{date.today()}.md").write_text(markdown(report), encoding="utf-8")
    pd.concat(every).to_csv(a.out / "lab_trades.csv.gz", index=False)
    print(markdown(report))


def markdown(r: dict) -> str:
    S = r["strategies"]
    count = {v: [n for n, x in S.items() if x["verdict"] == v] for v in ("HOLDS UP", "PROMISING", "DOES NOT HOLD UP")}
    L = [f"# Strategy Lab, {r['made']} (intraday, 5-minute bars)", "", "## In plain words", "",
         *[f"- {k}: {', '.join(v) or 'none'}" for k, v in count.items()], "",
         f"Versions tested so far: {r['versions_total']}, so a result needs t >= {r['luck_bar_t']} to beat luck. "
         "The look-ahead check caught the deliberate cheat.", "",
         "Not in this run: 1-minute scalping, swing and position styles (outside current rules).", "",
         "## Data", "", *[f"- {k}: {v}" for k, v in r["coverage"].items()], "",
         "## All strategies (average R per trade; dev = through 2023, test = after)", "",
         "| Strategy | Family | Trades | Win % | Before costs | After | Double costs | PF | t | Dev | Test | "
         "Account net $ | Max DD $ | Days traded % | Look-ahead | Verdict |", "|" + "---|" * 16]
    for n, x in S.items():
        if "all" not in x:
            L.append(f"| {n} | {x['family']} |" + " |" * 13 + f" {x['verdict']} |")
            continue
        a, acc = x["all"], x["account"]
        L.append(f"| {n} | {x['family']} | {a['trades']} | {a['win_pct']} | {a['avg_R_before_costs']:+.3f} | "
                 f"{a['avg_R']:+.3f} | {a['avg_R_double_costs']:+.3f} | {a['pf']} | {a['t']} | "
                 f"{x['dev'].get('avg_R', 0):+.3f} | {x['test'].get('avg_R', 0):+.3f} | {acc['net_usd']:,.0f} | "
                 f"{acc['max_drawdown_usd']:,.0f} | {acc['days_traded_pct']} | {x['lookahead']} | {x['verdict']} |")
    L += ["", "## Single stocks that passed or look promising", "",
          "Picking a stock after seeing all of them is extra luck: treat these as leads, not results.", ""]
    for n, x in S.items():
        for s, v in x.get("by_symbol", {}).items():
            if v["verdict"] != "DOES NOT HOLD UP":
                L.append(f"- {n} on {s}: {v['verdict']}, {v['trades']} trades, {v['avg_R']:+.3f}R, t {v['t']}")
    L += ["", "*Research only. Backtests describe the past; none of this is financial advice.*", ""]
    return "\n".join(L)


if __name__ == "__main__":
    main()

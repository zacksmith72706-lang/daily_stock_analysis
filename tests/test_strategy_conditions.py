"""Day conditions: only what was known at 08:45. Synthetic data, no network."""
from datetime import date, timedelta

import numpy as np
import pandas as pd

from strategy_lab import conditions, lab


def sample(n=80, seed=5):
    rng = np.random.default_rng(seed)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.003, n * lab.NBARS))).reshape(n, lab.NBARS)
    opens = np.concatenate([[100], close.ravel()[:-1]]).reshape(n, lab.NBARS)
    M = np.stack([opens, np.maximum(opens, close) * 1.001, np.minimum(opens, close) * 0.999, close,
                  rng.integers(100, 5000, close.shape)], axis=2).astype(float)
    days = [d.date() for d in pd.bdate_range("2023-01-02", periods=n)]
    cal = [date(2022, 12, 1) + timedelta(days=i) for i in range(200)]
    return days, M, pd.Series(rng.uniform(12, 30, len(cal)), index=cal)


def test_conditions_do_not_see_the_future():
    assert conditions.lookahead_failures(*sample()) == 0


def test_check_catches_the_cheat():
    assert conditions.lookahead_failures(*sample(), builder=conditions.cheat) > 0


def test_missing_history_stays_empty():
    t = conditions.symbol_conditions(*sample())
    assert pd.isna(t.iloc[0]["trend"]) and np.isnan(t.iloc[0]["rel_volume_0845"])
    assert t.iloc[-1]["trend"] in ("up", "down", "mixed")


def test_vix_is_from_an_earlier_day():
    days, M, vix = sample()
    row = conditions.symbol_conditions(days, M, vix).iloc[-1]
    assert row["vix_prior"] == vix[days[-1] - timedelta(days=1)]


def test_opex_is_third_friday():
    assert conditions.is_opex(date(2024, 3, 15)) and not conditions.is_opex(date(2024, 3, 8))

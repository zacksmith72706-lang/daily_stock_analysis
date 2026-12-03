"""Strategy Lab rules, costs, registry and look-ahead check. Synthetic bars, no network."""
import numpy as np
import pytest

from strategy_lab import lab

RULES = lab.load_rules()


def market(days=60, seed=3):
    rng = np.random.default_rng(seed)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.003, days * lab.NBARS))).reshape(days, lab.NBARS)
    opens = np.concatenate([[100], close.ravel()[:-1]]).reshape(days, lab.NBARS)
    high = np.maximum(opens, close) * (1 + np.abs(rng.normal(0, 0.001, close.shape)))
    low = np.minimum(opens, close) * (1 - np.abs(rng.normal(0, 0.001, close.shape)))
    return np.stack([opens, high, low, close, rng.integers(100, 5000, close.shape)], axis=2).astype(float)


def flat_day(price=100.0):
    a = np.full(lab.NBARS, price)
    return lab.Day(a.copy(), a.copy(), a.copy(), a.copy(), np.ones(lab.NBARS), 2.0, price, price)


def test_zack_rules_are_the_fixed_ones():
    assert (RULES["max_risk_per_trade"], RULES["max_daily_loss"], RULES["max_trades_per_day"]) == (250, 1000, 4)
    assert (RULES["entry_from"], RULES["entry_until"], RULES["flat_by"]) == ("08:45", "14:30", "14:55")
    assert RULES["long_only"] is True


@pytest.mark.parametrize("name", list(lab.STRATEGIES))
def test_no_strategy_sees_the_future(name):
    assert lab.lookahead_failures(market(), lab.STRATEGIES[name][1], RULES, sample=30) == 0


def test_lookahead_check_catches_the_cheat():
    assert lab.lookahead_failures(market(), lab.cheat, RULES) > 0


def test_entries_stay_inside_the_window():
    M = market()
    for name, (_, fn, _) in lab.STRATEGIES.items():
        for d in range(15, len(M)):
            hit = lab.find_entry(lab.day_at(M, d), fn, RULES)
            if hit:
                assert lab.bar_index("08:45") <= hit[0] <= lab.bar_index("14:30"), name


def test_stop_comes_before_target_in_one_bar():
    x = flat_day()
    x.h[5], x.l[5] = 110, 90
    assert lab.exit_trade(x, 3, 98.0, RULES)[1:] == (98.0, "stop")


def test_breakeven_then_trail_then_flat():
    x = flat_day()
    x.h[4] = 103.5                       # +1.75R with a 2-point stop: trail to 101.5
    x.o[5:], x.h[5:], x.l[5:], x.c[5:] = 102, 102, 102, 102
    x.l[8] = 101.0
    assert lab.exit_trade(x, 3, 98.0, RULES)[1:] == (101.5, "stop")
    assert lab.exit_trade(flat_day(), 3, 98.0, RULES) == (lab.bar_index("14:55"), 100.0, "flat")


def test_account_caps_trades_per_day():
    import pandas as pd
    rows = [dict(date="2024-01-02", entry_bar=5 + i, exit_bar=70, symbol=f"S{i}", usd=-10.0, risk_usd=100.0,
                 shares=10, entry=100.0) for i in range(9)]
    assert len(lab.account(pd.DataFrame(rows), RULES)) == 4


def test_every_version_is_counted_once(tmp_path):
    p = tmp_path / "v.csv"
    total, bar = lab.register(list(lab.STRATEGIES), RULES, p)
    assert total == 231 + len(lab.STRATEGIES) and bar > 3.69
    assert lab.register(list(lab.STRATEGIES), RULES, p)[0] == total

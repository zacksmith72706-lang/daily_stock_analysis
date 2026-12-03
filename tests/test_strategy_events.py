"""Calendar and DSA conditions. No network."""
from datetime import date, datetime

import numpy as np
import pytest

from strategy_lab import events
from tests.test_strategy_conditions import sample

PAGE = ('<h4>2024 FOMC Meetings</h4>'
        '<div class="fomc-meeting__month x"><strong>April/May</strong></div><div class="fomc-meeting__date y">30-1</div>'
        '<div class="fomc-meeting__month x"><strong>June</strong></div><div class="fomc-meeting__date y">11-12*</div>'
        '<div class="fomc-meeting__month x"><strong>August</strong></div>'
        '<div class="fomc-meeting__date y">22 (notation vote)</div>')


def test_fomc_decision_days():
    assert events.parse_fomc(PAGE) == [date(2024, 5, 1), date(2024, 6, 12)]


def test_after_close_report_moves_to_next_session():
    days = [date(2024, 5, 2), date(2024, 5, 3), date(2024, 5, 6)]
    assert events.reaction_days([datetime(2024, 5, 3, 16)], days) == {date(2024, 5, 6)}
    assert events.reaction_days([datetime(2024, 5, 3, 7)], days) == {date(2024, 5, 3)}


def test_unknown_earnings_stay_unknown():
    assert events.earnings_column(None, [date(2024, 5, 2)]) == [None]
    got = events.earnings_column([datetime(2024, 5, 3, 7)], [date(2024, 5, 2), date(2024, 5, 3)])
    assert got == [None, True]


def test_dsa_score_does_not_see_the_future():
    pytest.importorskip("dotenv")
    from src.stock_analyzer import StockTrendAnalyzer
    days, M, _ = sample(110)
    analyzer = StockTrendAnalyzer()
    assert events.dsa_lookahead_failures(days, M, "TEST", analyzer, sample=10) == 0
    score, trend = events.dsa_columns(events.daily_frame(days, M), 100, "TEST", analyzer)
    assert 0 <= score <= 100 and trend
    assert np.isnan(events.dsa_columns(events.daily_frame(days, M), 30, "TEST", analyzer)[0])

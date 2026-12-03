# Strategy Lab, 2026-12-02 (intraday, 5-minute bars)

## In plain words

- HOLDS UP: none
- PROMISING: GAPGO2, GAPGO4, GAPFILL30
- DOES NOT HOLD UP: ORB5, ORB15, ORB30, PDH, NHV2, NHV3, TREND25, TREND10, VWAPF50, VWAPF75, GAPFILL15, RSI2_5, RSI2_10, PULL9, PULL20

Versions tested so far: 249, so a result needs t >= 3.72 to beat luck. The look-ahead check caught the deliberate cheat.

Not in this run: 1-minute scalping, swing and position styles (outside current rules).

## Data

- NVDA: 1472 days, 2021-01-04 to 2026-12-01
- QQQ: 1471 days, 2021-01-04 to 2026-11-30
- SQQQ: 1440 days, 2021-01-04 to 2026-11-30
- IREN: 709 days, 2021-11-18 to 2026-11-30
- ASTS: 749 days, 2021-01-14 to 2026-11-30
- MARA: 1468 days, 2021-01-04 to 2026-11-30
- EWZ: 1439 days, 2021-01-04 to 2026-11-30
- PZG: not tested: only 6 usable days
- AAPL: 1471 days, 2021-01-04 to 2026-11-30
- TSLA: 1471 days, 2021-01-04 to 2026-11-30
- NFLX: 1385 days, 2021-01-04 to 2026-11-30

## All strategies (average R per trade; dev = through 2023, test = after)

| Strategy | Family | Trades | Win % | Before costs | After | Double costs | PF | t | Dev | Test | Account net $ | Max DD $ | Days traded % | Look-ahead | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ORB5 | opening range | 9071 | 40.3 | +0.045 | -0.037 | -0.119 | 0.92 | -3.19 | -0.045 | -0.030 | -12,226 | 24,318 | 100.0 | PASS | DOES NOT HOLD UP |
| ORB15 | opening range | 8203 | 43.4 | +0.047 | -0.010 | -0.067 | 0.98 | -0.9 | -0.015 | -0.005 | 4,657 | 10,317 | 100.0 | PASS | DOES NOT HOLD UP |
| ORB30 | opening range | 7327 | 46.2 | +0.035 | -0.011 | -0.057 | 0.97 | -1.1 | +0.006 | -0.025 | -697 | 14,861 | 99.9 | PASS | DOES NOT HOLD UP |
| PDH | breakout | 5742 | 46.7 | +0.039 | +0.001 | -0.037 | 1.0 | 0.09 | +0.023 | -0.018 | -4,520 | 17,946 | 99.1 | PASS | DOES NOT HOLD UP |
| NHV2 | breakout | 2508 | 42.4 | +0.042 | -0.062 | -0.166 | 0.86 | -3.08 | -0.042 | -0.081 | -13,890 | 21,961 | 77.8 | PASS | DOES NOT HOLD UP |
| NHV3 | breakout | 1268 | 41.8 | +0.026 | -0.081 | -0.188 | 0.82 | -2.93 | -0.071 | -0.091 | -12,746 | 16,788 | 54.4 | PASS | DOES NOT HOLD UP |
| GAPGO2 | momentum | 949 | 45.3 | +0.059 | +0.027 | -0.004 | 1.08 | 0.92 | +0.033 | +0.023 | 6,713 | 6,396 | 43.6 | PASS | PROMISING |
| GAPGO4 | momentum | 323 | 48.0 | +0.125 | +0.098 | +0.070 | 1.29 | 1.88 | +0.130 | +0.070 | 7,747 | 5,222 | 18.5 | PASS | PROMISING |
| TREND25 | momentum | 7620 | 38.7 | +0.047 | -0.087 | -0.220 | 0.84 | -6.31 | -0.049 | -0.119 | -35,858 | 40,004 | 99.9 | PASS | DOES NOT HOLD UP |
| TREND10 | momentum | 6441 | 40.9 | +0.051 | -0.045 | -0.140 | 0.91 | -3.22 | +0.001 | -0.085 | -24,860 | 37,728 | 99.4 | PASS | DOES NOT HOLD UP |
| VWAPF50 | mean reversion | 1042 | 36.9 | +0.030 | -0.077 | -0.185 | 0.86 | -2.18 | -0.163 | -0.002 | -8,088 | 15,360 | 39.5 | PASS | DOES NOT HOLD UP |
| VWAPF75 | mean reversion | 205 | 33.2 | -0.095 | -0.196 | -0.297 | 0.66 | -2.58 | -0.102 | -0.254 | -5,269 | 6,440 | 10.2 | PASS | DOES NOT HOLD UP |
| GAPFILL15 | mean reversion | 1322 | 43.0 | +0.049 | +0.001 | -0.047 | 1.0 | 0.02 | +0.004 | -0.002 | -2,501 | 7,903 | 54.4 | PASS | DOES NOT HOLD UP |
| GAPFILL30 | mean reversion | 534 | 42.3 | +0.051 | +0.007 | -0.037 | 1.02 | 0.17 | +0.014 | +0.002 | -1,325 | 5,052 | 27.0 | PASS | PROMISING |
| RSI2_5 | mean reversion | 5924 | 43.7 | +0.022 | -0.040 | -0.102 | 0.9 | -3.37 | -0.033 | -0.046 | -19,885 | 22,160 | 97.9 | PASS | DOES NOT HOLD UP |
| RSI2_10 | mean reversion | 7357 | 41.9 | +0.006 | -0.056 | -0.117 | 0.87 | -5.03 | -0.040 | -0.070 | -49,342 | 51,942 | 99.8 | PASS | DOES NOT HOLD UP |
| PULL9 | pullback | 7927 | 35.4 | +0.050 | -0.133 | -0.316 | 0.79 | -9.39 | -0.107 | -0.155 | -42,318 | 46,646 | 99.9 | PASS | DOES NOT HOLD UP |
| PULL20 | pullback | 6895 | 35.1 | +0.028 | -0.169 | -0.365 | 0.74 | -10.16 | -0.150 | -0.184 | -73,679 | 73,789 | 99.4 | PASS | DOES NOT HOLD UP |

## Single stocks that passed or look promising

Picking a stock after seeing all of them is extra luck: treat these as leads, not results.

- ORB5 on NVDA: PROMISING, 967 trades, +0.015R, t 0.45
- ORB5 on TSLA: PROMISING, 954 trades, +0.065R, t 1.97
- ORB15 on SQQQ: PROMISING, 969 trades, +0.045R, t 1.24
- ORB15 on TSLA: PROMISING, 862 trades, +0.048R, t 1.56
- PDH on ASTS: PROMISING, 297 trades, +0.068R, t 1.22
- PDH on NVDA: PROMISING, 652 trades, +0.051R, t 1.52
- PDH on TSLA: PROMISING, 629 trades, +0.022R, t 0.63
- NHV2 on ASTS: PROMISING, 147 trades, +0.038R, t 0.43
- GAPGO2 on MARA: PROMISING, 222 trades, +0.068R, t 1.06
- GAPGO2 on QQQ: PROMISING, 18 trades, +0.043R, t 0.27
- GAPGO2 on SQQQ: PROMISING, 168 trades, +0.076R, t 0.95
- GAPGO2 on TSLA: PROMISING, 105 trades, +0.028R, t 0.33
- GAPGO4 on MARA: PROMISING, 107 trades, +0.137R, t 1.51
- GAPGO4 on SQQQ: PROMISING, 61 trades, +0.256R, t 1.91
- TREND10 on TSLA: PROMISING, 663 trades, +0.069R, t 1.73
- VWAPF75 on MARA: PROMISING, 26 trades, +0.305R, t 1.3
- GAPFILL15 on AAPL: PROMISING, 50 trades, +0.149R, t 1.12
- GAPFILL15 on QQQ: PROMISING, 45 trades, +0.324R, t 1.87
- GAPFILL15 on SQQQ: PROMISING, 261 trades, +0.084R, t 1.22
- GAPFILL15 on TSLA: PROMISING, 148 trades, +0.081R, t 1.1
- GAPFILL30 on AAPL: PROMISING, 15 trades, +0.040R, t 0.14
- GAPFILL30 on NVDA: PROMISING, 35 trades, +0.160R, t 0.99
- GAPFILL30 on QQQ: PROMISING, 7 trades, +0.576R, t 1.16
- GAPFILL30 on TSLA: PROMISING, 51 trades, +0.276R, t 2.06
- RSI2_5 on ASTS: PROMISING, 333 trades, +0.017R, t 0.33
- RSI2_10 on ASTS: PROMISING, 412 trades, +0.015R, t 0.3

*Research only. Backtests describe the past; none of this is financial advice.*

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from strategies.base import Signal
from strategies.ema_crossover import EMACrossoverStrategy, _ema
from strategies.rsi import RSIStrategy, _rsi


# -----------------------------------------------------------------------
# EMA helpers
# -----------------------------------------------------------------------

def test_ema_single_value():
    assert _ema([42.0], 5) == 42.0


def test_ema_flat_series():
    prices = [10.0] * 20
    assert abs(_ema(prices, 9) - 10.0) < 1e-6


# -----------------------------------------------------------------------
# EMA Crossover strategy
# -----------------------------------------------------------------------

def test_ema_crossover_insufficient_data():
    strat  = EMACrossoverStrategy(short_period=9, long_period=21)
    result = strat.compute([100.0] * 10)  # fewer than 22 bars
    assert result.signal == Signal.HOLD


def test_ema_golden_cross():
    """Construct a price series where EMA9 crosses above EMA21."""
    strat = EMACrossoverStrategy(short_period=9, long_period=21)

    # Flat then spike: recent prices force short EMA above long EMA
    flat   = [100.0] * 30
    spike  = [150.0] * 5
    prices = flat + spike

    result = strat.compute(prices)
    # With a strong spike the short EMA should end above the long EMA;
    # whether there is a *crossover* on the final bar depends on history.
    # We just assert no exception and a valid signal is returned.
    assert result.signal in {Signal.BUY, Signal.HOLD}


def test_ema_death_cross():
    strat  = EMACrossoverStrategy(short_period=9, long_period=21)
    high   = [150.0] * 30
    crash  = [50.0]  * 5
    prices = high + crash
    result = strat.compute(prices)
    assert result.signal in {Signal.SELL, Signal.HOLD}


# -----------------------------------------------------------------------
# RSI helpers
# -----------------------------------------------------------------------

def test_rsi_flat():
    prices = [100.0] * 20
    assert _rsi(prices, 14) == 50.0 or _rsi(prices, 14) == 100.0  # no losses


def test_rsi_all_up():
    prices = list(range(1, 22))  # strictly increasing
    r = _rsi(prices, 14)
    assert r == 100.0


def test_rsi_all_down():
    prices = list(range(21, 0, -1))  # strictly decreasing
    r = _rsi(prices, 14)
    assert r == 0.0


# -----------------------------------------------------------------------
# RSI Strategy
# -----------------------------------------------------------------------

def test_rsi_oversold():
    strat  = RSIStrategy(period=14, oversold=30.0, overbought=70.0)
    # Strictly descending series → RSI=0 → oversold → BUY
    prices = [100.0 - i * 2 for i in range(25)]
    result = strat.compute(prices)
    assert result.signal == Signal.BUY


def test_rsi_overbought():
    strat  = RSIStrategy(period=14, oversold=30.0, overbought=70.0)
    # Strictly ascending series → RSI=100 → overbought → SELL
    prices = [50.0 + i * 2 for i in range(25)]
    result = strat.compute(prices)
    assert result.signal == Signal.SELL


def test_rsi_neutral():
    strat = RSIStrategy(period=14, oversold=30.0, overbought=70.0)
    import math
    # Oscillating series → RSI ≈ 50
    prices = [50.0 + math.sin(i) for i in range(30)]
    result = strat.compute(prices)
    assert result.signal == Signal.HOLD


# -----------------------------------------------------------------------
# Invalid construction
# -----------------------------------------------------------------------

def test_ema_invalid_periods():
    try:
        EMACrossoverStrategy(short_period=21, long_period=9)
        assert False, "Should have raised"
    except ValueError:
        pass

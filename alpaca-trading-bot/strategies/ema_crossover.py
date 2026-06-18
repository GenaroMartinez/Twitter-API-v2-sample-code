from typing import List

from .base import BaseStrategy, Signal, StrategyResult


def _ema(prices: List[float], period: int) -> float:
    """Exponential moving average of the last `period` values."""
    if len(prices) < 2:
        return prices[-1]
    k = 2.0 / (period + 1)
    value = prices[0]
    for price in prices[1:]:
        value = price * k + value * (1 - k)
    return value


class EMACrossoverStrategy(BaseStrategy):
    """
    Golden-cross / death-cross using two EMAs.
    A BUY fires when the short EMA crosses above the long EMA;
    a SELL fires on the reverse crossover.
    """

    def __init__(self, short_period: int = 9, long_period: int = 21):
        if short_period >= long_period:
            raise ValueError("short_period must be less than long_period")
        self.short_period = short_period
        self.long_period = long_period

    def compute(self, prices: List[float]) -> StrategyResult:
        min_len = self.long_period + 1
        if len(prices) < min_len:
            return StrategyResult(Signal.HOLD, 0.0, f"Need >= {min_len} bars, got {len(prices)}")

        short_now  = _ema(prices,      self.short_period)
        long_now   = _ema(prices,      self.long_period)
        short_prev = _ema(prices[:-1], self.short_period)
        long_prev  = _ema(prices[:-1], self.long_period)

        label = f"EMA{self.short_period}={short_now:.4f} / EMA{self.long_period}={long_now:.4f}"

        # Golden cross
        if short_prev <= long_prev and short_now > long_now:
            conf = min(1.0, abs(short_now - long_now) / long_now * 100)
            return StrategyResult(Signal.BUY, conf, f"Golden cross: {label}")

        # Death cross
        if short_prev >= long_prev and short_now < long_now:
            conf = min(1.0, abs(long_now - short_now) / long_now * 100)
            return StrategyResult(Signal.SELL, conf, f"Death cross: {label}")

        return StrategyResult(Signal.HOLD, 0.0, f"No crossover: {label}")

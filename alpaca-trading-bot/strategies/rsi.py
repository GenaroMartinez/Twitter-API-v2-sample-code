from typing import List

from .base import BaseStrategy, Signal, StrategyResult


def _rsi(prices: List[float], period: int) -> float:
    """Wilder RSI over the last `period+1` prices."""
    window = prices[-(period + 1):]
    if len(window) < period + 1:
        return 50.0

    gains, losses = [], []
    for i in range(1, len(window)):
        delta = window[i] - window[i - 1]
        gains.append(max(delta, 0.0))
        losses.append(max(-delta, 0.0))

    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period

    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


class RSIStrategy(BaseStrategy):
    """
    Oversold / overbought RSI signals.
    BUY when RSI < oversold threshold; SELL when RSI > overbought threshold.
    """

    def __init__(self, period: int = 14, oversold: float = 30.0, overbought: float = 70.0):
        self.period = period
        self.oversold = oversold
        self.overbought = overbought

    def compute(self, prices: List[float]) -> StrategyResult:
        if len(prices) < self.period + 1:
            return StrategyResult(Signal.HOLD, 0.0, f"Need >= {self.period + 1} bars, got {len(prices)}")

        rsi = _rsi(prices, self.period)

        if rsi < self.oversold:
            conf = min(1.0, (self.oversold - rsi) / self.oversold)
            return StrategyResult(Signal.BUY, conf, f"RSI oversold: {rsi:.1f}")

        if rsi > self.overbought:
            conf = min(1.0, (rsi - self.overbought) / (100.0 - self.overbought))
            return StrategyResult(Signal.SELL, conf, f"RSI overbought: {rsi:.1f}")

        return StrategyResult(Signal.HOLD, 0.0, f"RSI neutral: {rsi:.1f}")

from typing import List, Tuple

import pandas as pd


def _ema(prices: List[float], period: int) -> List[float]:
    return pd.Series(prices).ewm(span=period, adjust=False).mean().tolist()


def _rsi(prices: List[float], period: int) -> List[float]:
    s = pd.Series(prices)
    delta = s.diff()
    gain = delta.clip(lower=0).ewm(com=period - 1, min_periods=period).mean()
    loss = (-delta.clip(upper=0)).ewm(com=period - 1, min_periods=period).mean()
    rs = gain / loss
    return (100 - 100 / (1 + rs)).tolist()


class Signal:
    BUY = "buy"
    SELL = "sell"
    HOLD = "hold"


def generate_signal(
    prices: List[float],
    fast_period: int = 9,
    slow_period: int = 21,
    rsi_period: int = 14,
    rsi_oversold: float = 30.0,
    rsi_overbought: float = 70.0,
) -> Tuple[str, dict]:
    """
    EMA crossover with RSI confirmation.

    BUY:  fast EMA crosses above slow EMA and RSI is not yet overbought
    SELL: fast EMA crosses below slow EMA and RSI is not yet oversold
    """
    min_bars = slow_period + rsi_period + 5
    if len(prices) < min_bars:
        return Signal.HOLD, {"reason": "insufficient_data", "bars": len(prices), "need": min_bars}

    fast = _ema(prices, fast_period)
    slow = _ema(prices, slow_period)
    rsi = _rsi(prices, rsi_period)

    indicators = {
        "fast_ema": round(fast[-1], 4),
        "slow_ema": round(slow[-1], 4),
        "rsi": round(rsi[-1], 2),
    }

    bullish_cross = fast[-2] <= slow[-2] and fast[-1] > slow[-1]
    bearish_cross = fast[-2] >= slow[-2] and fast[-1] < slow[-1]

    if bullish_cross and rsi[-1] < rsi_overbought:
        return Signal.BUY, indicators
    if bearish_cross and rsi[-1] > rsi_oversold:
        return Signal.SELL, indicators

    return Signal.HOLD, indicators

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from typing import List


class Signal(Enum):
    BUY = "buy"
    SELL = "sell"
    HOLD = "hold"


@dataclass
class StrategyResult:
    signal: Signal
    confidence: float  # 0.0 – 1.0
    reason: str


class BaseStrategy(ABC):
    @abstractmethod
    def compute(self, prices: List[float]) -> StrategyResult:
        """Return a trading signal from a list of closing prices (oldest → newest)."""

import os
from dataclasses import dataclass, field
from typing import List

from dotenv import load_dotenv

load_dotenv()


@dataclass
class TradingConfig:
    api_key: str = field(default_factory=lambda: os.getenv("ALPACA_API_KEY", ""))
    api_secret: str = field(default_factory=lambda: os.getenv("ALPACA_API_SECRET", ""))
    paper: bool = field(
        default_factory=lambda: os.getenv("ALPACA_PAPER", "true").lower() == "true"
    )

    instruments: List[str] = field(
        default_factory=lambda: ["SPY", "QQQ", "BTC/USD", "GLD", "USO"]
    )

    # Strategy parameters
    fast_ema_period: int = 9
    slow_ema_period: int = 21
    rsi_period: int = 14
    rsi_oversold: float = 30.0
    rsi_overbought: float = 70.0

    # Risk management
    position_size_pct: float = 0.05   # 5% of equity per position
    stop_loss_pct: float = 0.02       # exit at -2%
    take_profit_pct: float = 0.04     # exit at +4%
    max_open_positions: int = 5

    poll_interval_seconds: int = 300  # 5 minutes between cycles

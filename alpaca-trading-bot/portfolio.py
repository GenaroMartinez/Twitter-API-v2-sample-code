import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List

logger = logging.getLogger(__name__)


@dataclass
class Position:
    symbol: str
    qty: float
    avg_entry_price: float
    current_price: float = 0.0
    stop_loss: float = 0.0
    take_profit: float = 0.0
    opened_at: datetime = field(default_factory=datetime.utcnow)

    @property
    def unrealized_pnl(self) -> float:
        return (self.current_price - self.avg_entry_price) * self.qty

    @property
    def unrealized_pnl_pct(self) -> float:
        if self.avg_entry_price == 0:
            return 0.0
        return (self.current_price - self.avg_entry_price) / self.avg_entry_price


@dataclass
class TradeRecord:
    timestamp: str
    symbol: str
    side: str
    qty: float
    price: float
    reason: str


class PortfolioManager:
    def __init__(self):
        self.positions: Dict[str, Position] = {}
        self.trade_log: List[TradeRecord] = []

    def update_position(
        self,
        symbol: str,
        qty: float,
        avg_price: float,
        current_price: float,
        stop_loss: float = 0.0,
        take_profit: float = 0.0,
    ):
        if qty == 0:
            self.positions.pop(symbol, None)
            return
        self.positions[symbol] = Position(
            symbol=symbol,
            qty=qty,
            avg_entry_price=avg_price,
            current_price=current_price,
            stop_loss=stop_loss,
            take_profit=take_profit,
        )

    def log_trade(self, symbol: str, side: str, qty: float, price: float, reason: str):
        record = TradeRecord(
            timestamp=datetime.utcnow().isoformat(),
            symbol=symbol,
            side=side,
            qty=qty,
            price=price,
            reason=reason,
        )
        self.trade_log.append(record)
        logger.info(
            f"TRADE | {side.upper():4s} {qty:>10.4f} {symbol:<8s} "
            f"@ ${price:>12.4f} | {reason}"
        )

    def print_summary(self, portfolio_value: float):
        logger.info(f"Portfolio value: ${portfolio_value:,.2f} | Open positions: {len(self.positions)}")
        for sym, pos in self.positions.items():
            pnl_pct = pos.unrealized_pnl_pct * 100
            logger.info(
                f"  {sym:<8s} qty={pos.qty:.4f}  entry=${pos.avg_entry_price:.4f}  "
                f"current=${pos.current_price:.4f}  PnL={pnl_pct:+.2f}%  "
                f"SL=${pos.stop_loss:.4f}  TP=${pos.take_profit:.4f}"
            )

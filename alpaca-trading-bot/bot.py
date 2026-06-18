"""Alpaca trading bot — trades SPY, QQQ, BTC/USD, GLD, USO simultaneously."""

import asyncio
import logging
import signal
import sys
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Tuple

from alpaca.data.historical import CryptoHistoricalDataClient, StockHistoricalDataClient
from alpaca.data.requests import CryptoBarsRequest, StockBarsRequest
from alpaca.data.timeframe import TimeFrame
from alpaca.trading.client import TradingClient
from alpaca.trading.enums import OrderSide, TimeInForce
from alpaca.trading.requests import MarketOrderRequest

from config import (
    ALPACA_API_KEY,
    ALPACA_BASE_URL,
    ALPACA_SECRET_KEY,
    EMA_LONG,
    EMA_SHORT,
    MAX_POSITION_PCT,
    RSI_OVERBOUGHT,
    RSI_OVERSOLD,
    RSI_PERIOD,
    STOP_LOSS_PCT,
    TAKE_PROFIT_PCT,
    TRADE_INTERVAL_SECONDS,
)
from instruments import INSTRUMENTS, AssetClass, Instrument
from portfolio import PortfolioManager
from strategies import EMACrossoverStrategy, RSIStrategy, Signal

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("trading_bot.log"),
    ],
)
logger = logging.getLogger("alpaca_bot")

_MARKET_OPEN_UTC  = (14, 30)   # 9:30 AM ET
_MARKET_CLOSE_UTC = (21,  0)   # 4:00 PM ET


def _market_is_open() -> bool:
    now = datetime.now(timezone.utc)
    if now.weekday() >= 5:          # Saturday / Sunday
        return False
    t = (now.hour, now.minute)
    return _MARKET_OPEN_UTC <= t < _MARKET_CLOSE_UTC


class AlpacaTradingBot:
    def __init__(self):
        is_paper = "paper" in ALPACA_BASE_URL
        self.trading  = TradingClient(
            api_key=ALPACA_API_KEY, secret_key=ALPACA_SECRET_KEY, paper=is_paper
        )
        self.stock_data  = StockHistoricalDataClient(
            api_key=ALPACA_API_KEY, secret_key=ALPACA_SECRET_KEY
        )
        self.crypto_data = CryptoHistoricalDataClient(
            api_key=ALPACA_API_KEY, secret_key=ALPACA_SECRET_KEY
        )
        self.portfolio = PortfolioManager()
        self.ema = EMACrossoverStrategy(short_period=EMA_SHORT, long_period=EMA_LONG)
        self.rsi = RSIStrategy(period=RSI_PERIOD, oversold=RSI_OVERSOLD, overbought=RSI_OVERBOUGHT)
        self.running = False

    # ------------------------------------------------------------------
    # Data helpers
    # ------------------------------------------------------------------

    def _fetch_prices(self, instrument: Instrument, limit: int = 100) -> List[float]:
        end   = datetime.now(timezone.utc)
        start = end - timedelta(days=5)
        try:
            if instrument.asset_class == AssetClass.STOCK:
                req  = StockBarsRequest(
                    symbol_or_symbols=instrument.symbol,
                    timeframe=TimeFrame.Minute,
                    start=start,
                    end=end,
                    limit=limit,
                )
                bars = self.stock_data.get_stock_bars(req)[instrument.symbol]
            else:
                req  = CryptoBarsRequest(
                    symbol_or_symbols=instrument.symbol,
                    timeframe=TimeFrame.Minute,
                    start=start,
                    end=end,
                    limit=limit,
                )
                bars = self.crypto_data.get_crypto_bars(req)[instrument.symbol]

            return [float(b.close) for b in bars]
        except Exception as exc:
            logger.error(f"[{instrument.symbol}] Failed to fetch bars: {exc}")
            return []

    # ------------------------------------------------------------------
    # Signal logic
    # ------------------------------------------------------------------

    def _combined_signal(self, prices: List[float]) -> Tuple[Signal, str]:
        ema_r = self.ema.compute(prices)
        rsi_r = self.rsi.compute(prices)

        reason = f"EMA→{ema_r.signal.value}({ema_r.reason}) | RSI→{rsi_r.signal.value}({rsi_r.reason})"

        # Both agree on BUY
        if ema_r.signal == Signal.BUY and rsi_r.signal == Signal.BUY:
            return Signal.BUY, reason
        # Both agree on SELL
        if ema_r.signal == Signal.SELL and rsi_r.signal == Signal.SELL:
            return Signal.SELL, reason
        # EMA fires, RSI doesn't contradict
        if ema_r.signal != Signal.HOLD and rsi_r.signal == Signal.HOLD:
            return ema_r.signal, reason
        # RSI fires, EMA doesn't contradict
        if rsi_r.signal != Signal.HOLD and ema_r.signal == Signal.HOLD:
            return rsi_r.signal, reason

        return Signal.HOLD, reason

    # ------------------------------------------------------------------
    # Order helpers
    # ------------------------------------------------------------------

    def _qty_for(self, instrument: Instrument, price: float, portfolio_value: float) -> float:
        budget = portfolio_value * MAX_POSITION_PCT
        if instrument.asset_class == AssetClass.CRYPTO:
            return round(budget / price, 6)
        qty = int(budget / price)
        return float(max(qty, 1))

    def _submit_order(
        self,
        instrument: Instrument,
        side: OrderSide,
        qty: float,
    ) -> bool:
        tif = (
            TimeInForce.GTC
            if instrument.asset_class == AssetClass.CRYPTO
            else TimeInForce.DAY
        )
        try:
            req = MarketOrderRequest(
                symbol=instrument.order_symbol,
                qty=qty,
                side=side,
                time_in_force=tif,
            )
            order = self.trading.submit_order(req)
            logger.info(
                f"[{instrument.symbol}] Order submitted: "
                f"{side.value.upper()} {qty} | id={order.id}"
            )
            return True
        except Exception as exc:
            logger.error(f"[{instrument.symbol}] Order failed: {exc}")
            return False

    # ------------------------------------------------------------------
    # Per-instrument logic
    # ------------------------------------------------------------------

    async def _process(self, instrument: Instrument, portfolio_value: float, live_positions: Dict):
        sym    = instrument.symbol
        prices = self._fetch_prices(instrument)

        if len(prices) < EMA_LONG + 2:
            logger.warning(f"[{sym}] Not enough bars ({len(prices)}), skipping.")
            return

        current_price = prices[-1]
        signal, reason = self._combined_signal(prices)

        pos_key    = instrument.order_symbol
        has_pos    = pos_key in live_positions

        if has_pos:
            pos       = live_positions[pos_key]
            avg_price = float(pos.avg_entry_price)
            qty       = float(pos.qty)
            pnl_pct   = (current_price - avg_price) / avg_price if avg_price else 0.0

            self.portfolio.update_position(
                sym, qty, avg_price, current_price,
                stop_loss=avg_price  * (1 - STOP_LOSS_PCT),
                take_profit=avg_price * (1 + TAKE_PROFIT_PCT),
            )

            # ---- Stop-loss -------------------------------------------
            if pnl_pct <= -STOP_LOSS_PCT:
                logger.info(f"[{sym}] Stop-loss hit: {pnl_pct:.2%}")
                if self._submit_order(instrument, OrderSide.SELL, qty):
                    self.portfolio.log_trade(sym, "sell", qty, current_price,
                                             f"Stop-loss at {pnl_pct:.2%}")
                    self.portfolio.update_position(sym, 0, 0, 0)
                return

            # ---- Take-profit -----------------------------------------
            if pnl_pct >= TAKE_PROFIT_PCT:
                logger.info(f"[{sym}] Take-profit hit: {pnl_pct:.2%}")
                if self._submit_order(instrument, OrderSide.SELL, qty):
                    self.portfolio.log_trade(sym, "sell", qty, current_price,
                                             f"Take-profit at {pnl_pct:.2%}")
                    self.portfolio.update_position(sym, 0, 0, 0)
                return

            # ---- Strategy SELL signal --------------------------------
            if signal == Signal.SELL:
                logger.info(f"[{sym}] SELL signal. {reason}")
                if self._submit_order(instrument, OrderSide.SELL, qty):
                    self.portfolio.log_trade(sym, "sell", qty, current_price, reason)
                    self.portfolio.update_position(sym, 0, 0, 0)

            else:
                logger.info(f"[{sym}] Holding. PnL={pnl_pct:+.2%} | {reason}")

        else:
            # ---- No position — check for BUY -------------------------
            if instrument.asset_class == AssetClass.STOCK and not _market_is_open():
                logger.info(f"[{sym}] Market closed, skipping new entry.")
                return

            if signal == Signal.BUY:
                qty = self._qty_for(instrument, current_price, portfolio_value)
                logger.info(f"[{sym}] BUY signal. qty={qty} price=${current_price:.4f} | {reason}")
                if self._submit_order(instrument, OrderSide.BUY, qty):
                    self.portfolio.log_trade(sym, "buy", qty, current_price, reason)
                    self.portfolio.update_position(
                        sym, qty, current_price, current_price,
                        stop_loss=current_price  * (1 - STOP_LOSS_PCT),
                        take_profit=current_price * (1 + TAKE_PROFIT_PCT),
                    )
            else:
                logger.info(f"[{sym}] No entry. price=${current_price:.4f} | {reason}")

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------

    async def _cycle(self):
        logger.info("=== Trading cycle start ===")
        try:
            account        = self.trading.get_account()
            portfolio_val  = float(account.portfolio_value)
            live_positions = {p.symbol: p for p in self.trading.get_all_positions()}

            await asyncio.gather(
                *[self._process(inst, portfolio_val, live_positions) for inst in INSTRUMENTS]
            )

            self.portfolio.print_summary(portfolio_val)
        except Exception as exc:
            logger.error(f"Cycle error: {exc}", exc_info=True)

    async def run(self):
        self.running = True
        syms = [i.symbol for i in INSTRUMENTS]
        logger.info(f"Alpaca Trading Bot starting | instruments={syms}")
        logger.info(
            f"Config: interval={TRADE_INTERVAL_SECONDS}s  max_pos={MAX_POSITION_PCT:.0%}  "
            f"sl={STOP_LOSS_PCT:.0%}  tp={TAKE_PROFIT_PCT:.0%}"
        )

        while self.running:
            await self._cycle()
            logger.info(f"Sleeping {TRADE_INTERVAL_SECONDS}s ...")
            await asyncio.sleep(TRADE_INTERVAL_SECONDS)

    def stop(self):
        logger.info("Shutdown requested.")
        self.running = False


# ----------------------------------------------------------------------

async def _main():
    bot = AlpacaTradingBot()

    def _handle_signal(sig, _frame):
        bot.stop()

    signal.signal(signal.SIGINT,  _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    await bot.run()


if __name__ == "__main__":
    asyncio.run(_main())

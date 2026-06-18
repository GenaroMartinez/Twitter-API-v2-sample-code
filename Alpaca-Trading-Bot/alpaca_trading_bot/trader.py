import logging
from datetime import datetime, timedelta, timezone

import pandas as pd
from alpaca.data.historical import CryptoHistoricalDataClient, StockHistoricalDataClient
from alpaca.data.requests import CryptoBarsRequest, StockBarsRequest
from alpaca.data.timeframe import TimeFrame
from alpaca.trading.client import TradingClient
from alpaca.trading.enums import OrderSide, TimeInForce
from alpaca.trading.requests import MarketOrderRequest

from .config import TradingConfig
from .strategy import Signal, generate_signal

logger = logging.getLogger(__name__)

CRYPTO_SYMBOLS = {"BTC/USD", "ETH/USD", "LTC/USD", "BCH/USD"}


class InstrumentTrader:
    """Manages strategy execution and order lifecycle for a single instrument."""

    def __init__(
        self,
        symbol: str,
        trading_client: TradingClient,
        stock_data_client: StockHistoricalDataClient,
        crypto_data_client: CryptoHistoricalDataClient,
        config: TradingConfig,
    ):
        self.symbol = symbol
        self.is_crypto = symbol in CRYPTO_SYMBOLS
        self.order_symbol = symbol.replace("/", "")  # BTCUSD for order API
        self.trading_client = trading_client
        self.stock_data_client = stock_data_client
        self.crypto_data_client = crypto_data_client
        self.config = config

    # ------------------------------------------------------------------
    # Market state
    # ------------------------------------------------------------------

    def _is_tradeable(self) -> bool:
        if self.is_crypto:
            return True
        clock = self.trading_client.get_clock()
        return clock.is_open

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------

    def _fetch_prices(self) -> list:
        end = datetime.now(timezone.utc)
        start = end - timedelta(days=60)

        if self.is_crypto:
            req = CryptoBarsRequest(
                symbol_or_symbols=self.symbol,
                timeframe=TimeFrame.Hour,
                start=start,
                end=end,
            )
            df = self.crypto_data_client.get_crypto_bars(req).df
        else:
            req = StockBarsRequest(
                symbol_or_symbols=self.symbol,
                timeframe=TimeFrame.Hour,
                start=start,
                end=end,
            )
            df = self.stock_data_client.get_stock_bars(req).df

        if df.empty:
            return []
        if isinstance(df.index, pd.MultiIndex):
            df = df.reset_index(level=0, drop=True)
        return df["close"].tolist()

    # ------------------------------------------------------------------
    # Position helpers
    # ------------------------------------------------------------------

    def _get_position(self):
        try:
            return self.trading_client.get_open_position(self.order_symbol)
        except Exception:
            return None

    def _calculate_qty(self, price: float):
        equity = float(self.trading_client.get_account().equity)
        allocation = equity * self.config.position_size_pct
        qty = allocation / price
        return round(qty, 6) if self.is_crypto else max(1, int(qty))

    # ------------------------------------------------------------------
    # Orders
    # ------------------------------------------------------------------

    def _tif(self) -> TimeInForce:
        return TimeInForce.GTC if self.is_crypto else TimeInForce.DAY

    def _buy(self, price: float):
        qty = self._calculate_qty(price)
        order = self.trading_client.submit_order(
            MarketOrderRequest(
                symbol=self.order_symbol,
                qty=qty,
                side=OrderSide.BUY,
                time_in_force=self._tif(),
            )
        )
        logger.info(f"[{self.symbol}] BUY  qty={qty}  price≈{price:.4f}  id={order.id}")

    def _sell(self, position):
        qty = abs(float(position.qty))
        order = self.trading_client.submit_order(
            MarketOrderRequest(
                symbol=self.order_symbol,
                qty=qty,
                side=OrderSide.SELL,
                time_in_force=self._tif(),
            )
        )
        logger.info(f"[{self.symbol}] SELL qty={qty}  id={order.id}")

    # ------------------------------------------------------------------
    # Risk management
    # ------------------------------------------------------------------

    def _check_exit_conditions(self, position) -> bool:
        pl_pct = float(position.unrealized_plpc)
        if pl_pct <= -self.config.stop_loss_pct:
            logger.info(f"[{self.symbol}] Stop loss hit ({pl_pct:.2%}). Closing position.")
            self._sell(position)
            return True
        if pl_pct >= self.config.take_profit_pct:
            logger.info(f"[{self.symbol}] Take profit hit ({pl_pct:.2%}). Closing position.")
            self._sell(position)
            return True
        return False

    # ------------------------------------------------------------------
    # Main cycle
    # ------------------------------------------------------------------

    def run_cycle(self):
        try:
            if not self._is_tradeable():
                logger.debug(f"[{self.symbol}] Market closed, skipping.")
                return

            position = self._get_position()

            if position and self._check_exit_conditions(position):
                return

            prices = self._fetch_prices()
            if not prices:
                logger.warning(f"[{self.symbol}] No price data returned.")
                return

            signal, indicators = generate_signal(
                prices,
                fast_period=self.config.fast_ema_period,
                slow_period=self.config.slow_ema_period,
                rsi_period=self.config.rsi_period,
                rsi_oversold=self.config.rsi_oversold,
                rsi_overbought=self.config.rsi_overbought,
            )
            logger.info(
                f"[{self.symbol}] {signal.upper():4s}  "
                + "  ".join(f"{k}={v}" for k, v in indicators.items())
            )

            if signal == Signal.BUY and not position:
                self._buy(prices[-1])
            elif signal == Signal.SELL and position:
                self._sell(position)

        except Exception:
            logger.exception(f"[{self.symbol}] Unhandled error in cycle.")

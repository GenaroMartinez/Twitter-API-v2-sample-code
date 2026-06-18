import asyncio
import logging
import signal as sys_signal

from alpaca.data.historical import CryptoHistoricalDataClient, StockHistoricalDataClient
from alpaca.trading.client import TradingClient

from .config import TradingConfig
from .trader import InstrumentTrader

logger = logging.getLogger(__name__)


class TradingBot:
    """Orchestrates concurrent strategy execution across all configured instruments."""

    def __init__(self, config: TradingConfig):
        self.config = config
        self._running = False

        self.trading_client = TradingClient(
            api_key=config.api_key,
            secret_key=config.api_secret,
            paper=config.paper,
        )
        self.stock_data_client = StockHistoricalDataClient(
            api_key=config.api_key,
            secret_key=config.api_secret,
        )
        # Crypto market data is unauthenticated
        self.crypto_data_client = CryptoHistoricalDataClient()

        self.traders = [
            InstrumentTrader(
                symbol=sym,
                trading_client=self.trading_client,
                stock_data_client=self.stock_data_client,
                crypto_data_client=self.crypto_data_client,
                config=config,
            )
            for sym in config.instruments
        ]

    def _log_status(self):
        account = self.trading_client.get_account()
        positions = self.trading_client.get_all_positions()
        logger.info(
            f"Account: equity=${float(account.equity):,.2f}  "
            f"cash=${float(account.cash):,.2f}  "
            f"open_positions={len(positions)}/{self.config.max_open_positions}"
        )

    async def _run_cycle(self):
        results = await asyncio.gather(
            *[asyncio.to_thread(t.run_cycle) for t in self.traders],
            return_exceptions=True,
        )
        for sym, result in zip(self.config.instruments, results):
            if isinstance(result, Exception):
                logger.error(f"[{sym}] Cycle raised unhandled exception: {result}")

    def _stop(self):
        logger.info("Shutdown signal received — stopping after current cycle.")
        self._running = False

    async def run(self):
        self._running = True
        loop = asyncio.get_running_loop()
        for sig in (sys_signal.SIGINT, sys_signal.SIGTERM):
            loop.add_signal_handler(sig, self._stop)

        logger.info(
            f"Trading bot started  paper={self.config.paper}  "
            f"symbols={self.config.instruments}"
        )
        self._log_status()

        while self._running:
            await self._run_cycle()
            if self._running:
                logger.info(
                    f"Cycle complete. Next cycle in {self.config.poll_interval_seconds}s."
                )
                await asyncio.sleep(self.config.poll_interval_seconds)

        logger.info("Bot stopped cleanly.")

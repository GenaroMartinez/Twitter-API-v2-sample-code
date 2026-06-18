import asyncio
import logging
import sys

from alpaca_trading_bot.bot import TradingBot
from alpaca_trading_bot.config import TradingConfig


def _setup_logging():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler("trading_bot.log"),
        ],
    )


def main():
    _setup_logging()
    config = TradingConfig()

    if not config.api_key or not config.api_secret:
        logging.critical(
            "ALPACA_API_KEY and ALPACA_API_SECRET must be set in .env or environment."
        )
        sys.exit(1)

    asyncio.run(TradingBot(config).run())


if __name__ == "__main__":
    main()

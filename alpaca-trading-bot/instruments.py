from dataclasses import dataclass
from enum import Enum


class AssetClass(Enum):
    STOCK = "us_equity"
    CRYPTO = "crypto"


@dataclass
class Instrument:
    symbol: str
    asset_class: AssetClass
    name: str
    order_symbol: str = ""  # symbol used in order submissions (no slash for crypto)

    def __post_init__(self):
        if not self.order_symbol:
            self.order_symbol = self.symbol.replace("/", "")


INSTRUMENTS = [
    Instrument("SPY",     AssetClass.STOCK,  "SPDR S&P 500 ETF Trust"),
    Instrument("QQQ",     AssetClass.STOCK,  "Invesco QQQ Trust"),
    Instrument("BTC/USD", AssetClass.CRYPTO, "Bitcoin / US Dollar"),
    Instrument("GLD",     AssetClass.STOCK,  "SPDR Gold Shares"),
    Instrument("USO",     AssetClass.STOCK,  "United States Oil Fund"),
]

import math
import random
from dataclasses import dataclass
from typing import Dict, Iterable, List

from models import Asset


DEFAULT_ASSETS = (
    Asset("GOV01", "Government Bond", "GOVERNMENT_BOND", "Republic", 100.0, 0.00008, 0.002, 0.98),
    Asset("GOV02", "Short Treasury", "GOVERNMENT_BOND", "Republic", 100.0, 0.00006, 0.0015, 0.99),
    Asset("CORP01", "Investment Grade Bond", "CORPORATE_BOND", "Alpha Credit", 100.0, 0.00010, 0.003, 0.88),
    Asset("CORP02", "Corporate Bond Fund", "CORPORATE_BOND", "Beta Credit", 100.0, 0.00011, 0.0035, 0.84),
    Asset("EQ01", "Large Cap ETF", "EQUITY", "IndexCo", 100.0, 0.00025, 0.012, 0.96),
    Asset("EQ02", "Dividend ETF", "EQUITY", "IndexCo", 100.0, 0.00018, 0.009, 0.94),
    Asset("EQ03", "Global Equity ETF", "EQUITY", "GlobalCo", 100.0, 0.00028, 0.014, 0.90),
    Asset("EQ04", "Small Cap ETF", "EQUITY", "SmallCo", 100.0, 0.00032, 0.018, 0.80),
    Asset("GOLD", "Gold ETF", "GOLD", "MetalCo", 100.0, 0.00012, 0.008, 0.91),
    Asset("REIT", "Property Fund", "REAL_ASSET", "PropertyCo", 100.0, 0.00016, 0.010, 0.78),
    Asset("CASH_EQ", "Money Market Fund", "CASH_EQUIVALENT", "CashCo", 100.0, 0.00005, 0.0004, 0.99),
    Asset("INTL_BOND", "International Bond", "CORPORATE_BOND", "WorldCredit", 100.0, 0.00009, 0.004, 0.82),
)


@dataclass(frozen=True)
class MarketSnapshot:
    day: int
    prices: Dict[str, float]
    returns: Dict[str, float]
    volatility: Dict[str, float]
    regime: str


class MarketIntelligenceAgent:
    def __init__(self, assets: Iterable[Asset] = DEFAULT_ASSETS, seed: int = 7, scenario: str = "baseline"):
        self.assets = tuple(assets)
        self.rng = random.Random(seed)
        self.scenario = scenario
        self.prices = {a.asset_id: a.base_price for a in self.assets}
        self.history: Dict[str, List[float]] = {a.asset_id: [] for a in self.assets}

    def snapshot(self, day: int) -> MarketSnapshot:
        if day == 0:
            returns = {a.asset_id: 0.0 for a in self.assets}
            return MarketSnapshot(day, dict(self.prices), returns, {a.asset_id: a.volatility for a in self.assets}, "baseline")
        regime = "normal"
        shock = 1.0
        if day == 252:
            regime, shock = "market_shock", -2.5
        elif 160 <= day < 190:
            regime = "high_volatility"
            shock = 1.6
        returns = {}
        for asset in self.assets:
            noise = self.rng.gauss(0.0, asset.volatility * shock)
            ret = asset.drift + noise
            if self.scenario == "equity_crash" and day == 252 and asset.asset_class == "EQUITY":
                ret -= 0.08
            elif self.scenario == "interest_rate_shock" and day == 180 and asset.asset_class in ("GOVERNMENT_BOND", "CORPORATE_BOND"):
                ret -= 0.025
            elif self.scenario == "credit_downgrade" and day == 180 and asset.asset_class == "CORPORATE_BOND":
                ret -= 0.045
            elif self.scenario == "liquidity_crisis" and day == 220 and asset.liquidity < 0.90:
                ret -= 0.03
            if asset.asset_class == "GOVERNMENT_BOND" and regime == "market_shock":
                ret = abs(ret) + 0.001
            self.prices[asset.asset_id] = max(0.01, self.prices[asset.asset_id] * (1.0 + ret))
            returns[asset.asset_id] = ret
            self.history[asset.asset_id].append(ret)
        vol = {a.asset_id: (sum(x * x for x in self.history[a.asset_id][-30:]) / max(1, len(self.history[a.asset_id][-30:]))) ** 0.5 for a in self.assets}
        return MarketSnapshot(day, dict(self.prices), returns, vol, regime)

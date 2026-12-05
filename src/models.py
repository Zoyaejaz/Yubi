from dataclasses import dataclass, field
from typing import Dict, List, Tuple


@dataclass(frozen=True)
class Asset:
    asset_id: str
    name: str
    asset_class: str
    issuer: str
    base_price: float
    drift: float
    volatility: float
    liquidity: float


@dataclass(frozen=True)
class Policy:
    permitted_asset_classes: Tuple[str, ...]
    restricted_assets: Tuple[str, ...] = ()
    max_equity_weight: float = 1.0
    min_cash_weight: float = 0.05
    max_single_asset_weight: float = 0.25
    max_issuer_weight: float = 0.40
    rebalance_band: float = 0.05
    allow_leverage: bool = False
    allow_short_selling: bool = False
    transaction_cost_bps: float = 5.0
    max_order_notional_weight: float = 0.20


@dataclass(frozen=True)
class ClientProfile:
    client_id: str
    objective: str
    risk_tolerance: str
    risk_capacity: str
    horizon_days: int
    starting_capital: float
    policy: Policy


@dataclass
class Holding:
    quantity: float = 0.0
    average_cost: float = 0.0


@dataclass
class Portfolio:
    client_id: str
    cash: float
    holdings: Dict[str, Holding] = field(default_factory=dict)
    nav_history: List[float] = field(default_factory=list)
    high_water_mark: float = 0.0
    total_fees: float = 0.0
    total_turnover: float = 0.0
    cash_flow_history: List[float] = field(default_factory=list)

    def value(self, prices: Dict[str, float]) -> float:
        return self.cash + sum(h.quantity * prices.get(aid, 0.0) for aid, h in self.holdings.items())


@dataclass(frozen=True)
class Order:
    order_id: str
    client_id: str
    asset_id: str
    quantity: float
    price: float
    day: int
    reason: str


@dataclass(frozen=True)
class ComplianceResult:
    approved: bool
    reasons: Tuple[str, ...] = ()
    reason_codes: Tuple[str, ...] = ()


@dataclass(frozen=True)
class AuditEvent:
    day: int
    client_id: str
    event_type: str
    message: str
    order_id: str = ""
    reason_code: str = ""

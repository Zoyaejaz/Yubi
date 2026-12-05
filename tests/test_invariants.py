import unittest
from dataclasses import replace
from audit import independent_post_trade_audit
from compliance import ComplianceAgent
from market import DEFAULT_ASSETS
from models import Holding, Order, Portfolio
from simulation import run_simulation
from profiles import generate_profiles


class InvestFlowTests(unittest.TestCase):
    def test_full_simulation_has_isolated_accounts_and_no_negative_balances(self):
        result = run_simulation(days=30, seed=7, client_count=50)
        self.assertEqual(len(result.portfolios), 50)
        for portfolio in result.portfolios.values():
            self.assertGreaterEqual(portfolio.cash, -1e-7)
            self.assertTrue(all(h.quantity >= -1e-7 for h in portfolio.holdings.values()))

    def test_replay_is_deterministic(self):
        first = run_simulation(days=20, seed=11, client_count=5)
        second = run_simulation(days=20, seed=11, client_count=5)
        self.assertEqual(first.audits, second.audits)
        self.assertEqual([p.nav_history for p in first.portfolios.values()], [p.nav_history for p in second.portfolios.values()])

    def test_restricted_and_overconcentrated_orders_are_rejected(self):
        profile = generate_profiles(1)[0]
        asset = DEFAULT_ASSETS[0]
        portfolio = Portfolio(profile.client_id, 1000.0, {asset.asset_id: Holding(9.0, 100.0)})
        prices = {a.asset_id: 100.0 for a in DEFAULT_ASSETS}
        order = Order("bad", profile.client_id, asset.asset_id, 2.0, 100.0, 1, "test")
        result = ComplianceAgent().validate(profile, portfolio, order, prices, {a.asset_id: a for a in DEFAULT_ASSETS})
        self.assertFalse(result.approved)

    def test_duplicate_order_is_rejected(self):
        from execution import ExecutionAgent
        profile = generate_profiles(1)[0]
        asset = DEFAULT_ASSETS[0]
        portfolio = Portfolio(profile.client_id, 10000.0)
        prices = {a.asset_id: 100.0 for a in DEFAULT_ASSETS}
        order = Order("same", profile.client_id, asset.asset_id, 1.0, 100.0, 1, "test")
        executor = ExecutionAgent(list(DEFAULT_ASSETS))
        self.assertTrue(executor.execute(profile, portfolio, order, prices)[0])
        self.assertFalse(executor.execute(profile, portfolio, order, prices)[0])

    def test_fee_is_reserved_and_average_cost_is_weighted(self):
        from execution import ExecutionAgent
        profile = generate_profiles(1)[0]
        asset = DEFAULT_ASSETS[0]
        portfolio = Portfolio(profile.client_id, 10000.0)
        prices = {a.asset_id: 100.0 for a in DEFAULT_ASSETS}
        executor = ExecutionAgent(list(DEFAULT_ASSETS))
        first = Order("one", profile.client_id, asset.asset_id, 5.0, 100.0, 1, "test")
        second = Order("two", profile.client_id, asset.asset_id, 5.0, 110.0, 2, "test")
        prices[asset.asset_id] = 110.0
        self.assertTrue(executor.execute(profile, portfolio, first, {**prices, asset.asset_id: 100.0})[0])
        self.assertTrue(executor.execute(profile, portfolio, second, prices)[0])
        self.assertAlmostEqual(portfolio.holdings[asset.asset_id].average_cost, 105.0, places=6)
        self.assertGreater(portfolio.total_fees, 0.0)

    def test_restricted_asset_and_missing_policy_fail_closed(self):
        profile = generate_profiles(1)[0]
        prices = {a.asset_id: 100.0 for a in DEFAULT_ASSETS}
        order = Order("restricted", profile.client_id, "EQ01", 1.0, 100.0, 1, "test")
        portfolio = Portfolio(profile.client_id, 10000.0)
        self.assertFalse(ComplianceAgent().validate(profile, portfolio, order, prices, {a.asset_id: a for a in DEFAULT_ASSETS}).approved)
        incomplete = replace(profile, policy=replace(profile.policy, permitted_asset_classes=()))
        self.assertFalse(ComplianceAgent().validate(incomplete, portfolio, order, prices, {a.asset_id: a for a in DEFAULT_ASSETS}).approved)

    def test_equity_issuer_and_stale_price_limits_fail_closed(self):
        profile = generate_profiles(1)[0]
        policy = replace(profile.policy, permitted_asset_classes=("EQUITY",), max_equity_weight=0.10, max_issuer_weight=0.45)
        profile = replace(profile, policy=policy)
        prices = {a.asset_id: 100.0 for a in DEFAULT_ASSETS}
        assets = {a.asset_id: a for a in DEFAULT_ASSETS}
        portfolio = Portfolio(profile.client_id, 100000.0, {"EQ01": Holding(240.0, 100.0)})
        equity_order = Order("equity", profile.client_id, "EQ02", 150.0, 100.0, 1, "test")
        issuer_order = Order("issuer", profile.client_id, "EQ02", 240.0, 100.0, 1, "test")
        stale_order = Order("stale", profile.client_id, "EQ02", 1.0, 99.0, 1, "test")
        self.assertFalse(ComplianceAgent().validate(profile, portfolio, equity_order, prices, assets).approved)
        self.assertFalse(ComplianceAgent().validate(profile, portfolio, issuer_order, prices, assets).approved)
        self.assertFalse(ComplianceAgent().validate(profile, portfolio, stale_order, prices, assets).approved)

    def test_compliance_service_failure_blocks_execution(self):
        from execution import ExecutionAgent
        class Unavailable:
            def validate(self, *args, **kwargs):
                raise RuntimeError("unavailable")
        profile = generate_profiles(1)[0]
        order = Order("service-down", profile.client_id, "GOV01", 1.0, 100.0, 1, "test")
        prices = {a.asset_id: 100.0 for a in DEFAULT_ASSETS}
        ok, event = ExecutionAgent(list(DEFAULT_ASSETS), Unavailable()).execute(profile, Portfolio(profile.client_id, 10000.0), order, prices)
        self.assertFalse(ok)
        self.assertEqual(event.reason_code, "COMPLIANCE_SERVICE_UNAVAILABLE")

    def test_market_shocks_preserve_post_trade_invariants(self):
        for scenario in ("equity_crash", "interest_rate_shock", "credit_downgrade", "liquidity_crisis", "sudden_withdrawal"):
            result = run_simulation(days=504, seed=7, client_count=5, scenario=scenario)
            audit = independent_post_trade_audit(result)
            self.assertEqual(audit.breach_count, 0, scenario)
            self.assertTrue(audit.ledger_matches, scenario)


if __name__ == "__main__":
    unittest.main()

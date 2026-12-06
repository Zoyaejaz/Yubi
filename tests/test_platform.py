"""Tests for the service layer, fuzzer, hash-chain, constraint overrides and HTTP API."""
import json
import threading
import unittest
import urllib.error
import urllib.request
from compliance import ComplianceAgent
from fuzz import run_fuzz
from models import AuditEvent, ComplianceResult
from profiles import apply_overrides, generate_profiles
from auditchain import build_chain, verify_chain
from service import ParamError, RunParams, SimulationService
from server import make_server
from simulation import run_simulation


class AlwaysApprove(ComplianceAgent):
    def validate(self, *a, **k):
        return ComplianceResult(True)


class FuzzerTests(unittest.TestCase):
    def test_real_gate_survives_hostile_orders(self):
        r = run_fuzz(2000, seed=3)
        self.assertEqual(r["violations"], 0)
        self.assertGreater(r["fills"], 50)
        self.assertGreater(r["rejections"], 500)

    def test_fuzzer_detects_a_broken_gate(self):
        """Mutation check: a gate that approves everything must be caught."""
        r = run_fuzz(2000, seed=3, compliance=AlwaysApprove())
        self.assertGreater(r["violations"], 0)

    def test_fuzz_is_deterministic(self):
        a, b = run_fuzz(500, 9), run_fuzz(500, 9)
        a.pop("runtime_seconds"), b.pop("runtime_seconds")
        self.assertEqual(a, b)


class AuditChainTests(unittest.TestCase):
    def setUp(self):
        self.events = [AuditEvent(i, "C1", "filled", f"m{i}", f"o{i}", "FILLED") for i in range(6)]
        self.chain = build_chain(self.events)

    def test_intact(self):
        self.assertEqual(verify_chain(self.events, self.chain), (True, None))

    def test_edit_insert_delete_reorder_detected(self):
        edited = list(self.events); edited[3] = AuditEvent(3, "C1", "filled", "CHANGED", "o3", "FILLED")
        self.assertEqual(verify_chain(edited, self.chain), (False, 3))
        self.assertFalse(verify_chain(self.events[:-1], self.chain)[0])
        swapped = list(self.events); swapped[1], swapped[2] = swapped[2], swapped[1]
        self.assertEqual(verify_chain(swapped, self.chain), (False, 1))


class OverrideTests(unittest.TestCase):
    def test_overrides_only_tighten(self):
        base = generate_profiles(6)
        out = apply_overrides(base, min_cash=0.02, equity_cap=0.99)
        for b, o in zip(base, out):
            self.assertGreaterEqual(o.policy.min_cash_weight, b.policy.min_cash_weight)
            self.assertLessEqual(o.policy.max_equity_weight, b.policy.max_equity_weight)

    def test_tightened_run_stays_clean(self):
        svc = SimulationService()
        b = svc.bundle(RunParams(days=120, clients=12, equity_cap=0.10, min_cash=0.12))
        self.assertEqual(b.post_trade.breach_count, 0)
        self.assertTrue(b.post_trade.ledger_matches)


class ServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.svc = SimulationService()
        cls.p = RunParams(days=90, clients=9, seed=5)

    def test_overview_shape_and_determinism(self):
        o1 = self.svc.overview(self.p)
        o2 = SimulationService().overview(self.p)
        o1["headline"].pop("runtime_seconds"); o2["headline"].pop("runtime_seconds")
        self.assertEqual(o1["headline"], o2["headline"])
        self.assertEqual(len(o1["accounts"]), 9)
        self.assertEqual(len(o1["series"]["benchmark"]), 90)
        self.assertEqual(o1["headline"]["post_trade_breaches"], 0)

    def test_whatif_never_mutates_state(self):
        r = self.svc.bundle(self.p).result
        before = {c: (p.cash, {a: h.quantity for a, h in p.holdings.items()}) for c, p in r.portfolios.items()}
        out = self.svc.whatif(self.p, {"client_id": "CLIENT_002", "asset_id": "GOV01", "side": "buy", "notional": 1000})
        self.assertIn("approved", out)
        after = {c: (p.cash, {a: h.quantity for a, h in p.holdings.items()}) for c, p in r.portfolios.items()}
        self.assertEqual(before, after)

    def test_whatif_restrict_override_flips_verdict(self):
        body = {"client_id": "CLIENT_002", "asset_id": "GOV01", "side": "buy", "notional": 100}
        base = self.svc.whatif(self.p, body)
        restricted = self.svc.whatif(self.p, {**body, "restrict_asset": "GOV01"})
        self.assertFalse(restricted["approved"])
        self.assertIn("RESTRICTED_ASSET", restricted["codes"])
        self.assertIn("approved", base)

    def test_whatif_validation(self):
        for bad in ({"client_id": "NOPE", "asset_id": "GOV01", "notional": 1}, {"client_id": "CLIENT_001", "asset_id": "XX", "notional": 1},
                    {"client_id": "CLIENT_001", "asset_id": "GOV01", "notional": -5}, {"client_id": "CLIENT_001", "asset_id": "GOV01", "notional": 5, "overrides": {"evil": 1}}):
            with self.assertRaises(ParamError):
                self.svc.whatif(self.p, bad)

    def test_verify_detects_tamper(self):
        self.assertTrue(self.svc.verify(self.p)["ok"])
        t = self.svc.verify(self.p, tamper=3)
        self.assertFalse(t["ok"]); self.assertEqual(t["first_broken_index"], 3)

    def test_account_limits_and_stress(self):
        a = self.svc.account(self.p, "CLIENT_001")
        self.assertEqual(len(a["growth"]), 90)
        self.assertAlmostEqual(sum(a["allocation"]["classes"].values()), 1.0, places=6)
        s = self.svc.stress(self.p)
        self.assertTrue(all(x["avg_loss_pct"] <= 0.02 for x in s["scenarios"]))
        with self.assertRaises(KeyError):
            self.svc.account(self.p, "CLIENT_999")

    def test_param_validation(self):
        for q in ({"days": "5"}, {"clients": "9999"}, {"scenario": "nope"}, {"seed": "x"}, {"min_cash": "0.9"}):
            with self.assertRaises(ParamError):
                RunParams.from_query(q)


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = make_server("127.0.0.1", 0)
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close()

    def get(self, path):
        try:
            with urllib.request.urlopen(self.base + path) as r:
                return r.status, r.read(), r.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.headers

    def test_static_ui_served(self):
        s, body, h = self.get("/")
        self.assertEqual(s, 200); self.assertIn(b"InvestFlow", body)
        self.assertIn("javascript", self.get("/app.js")[2]["Content-Type"])

    def test_path_traversal_blocked(self):
        for p in ("/../server.py", "/..%2fserver.py", "/%2e%2e/server.py"):
            self.assertEqual(self.get(p)[0], 404, p)

    def test_api_roundtrip_and_errors(self):
        s, body, _ = self.get("/api/overview?days=40&clients=6")
        self.assertEqual(s, 200)
        self.assertEqual(json.loads(body)["headline"]["post_trade_breaches"], 0)
        self.assertEqual(self.get("/api/overview?days=1")[0], 400)
        self.assertEqual(self.get("/api/account/NOPE?days=40&clients=6")[0], 404)
        self.assertEqual(self.get("/api/nothing")[0], 404)

    def test_post_whatif_and_bad_body(self):
        def post(body, raw=None):
            req = urllib.request.Request(self.base + "/api/whatif?days=40&clients=6", data=raw or json.dumps(body).encode(), headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req) as r:
                    return r.status, json.loads(r.read())
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read())
        s, out = post({"client_id": "CLIENT_001", "asset_id": "GOV01", "side": "buy", "notional": 100})
        self.assertEqual(s, 200); self.assertIn("approved", out)
        self.assertEqual(post(None, raw=b"not json")[0], 400)
        self.assertEqual(post({"client_id": "x"})[0], 400)


if __name__ == "__main__":
    unittest.main()

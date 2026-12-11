from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from core_microgrid.db import Database, verify_password, password_hash
from core_microgrid.patterns import analyze_patterns
from core_microgrid.simulation import Scenario, simulate_day
from core_microgrid.community import CommunityScenario, load_archetypes, simulate_community
from core_microgrid.agent import ModelRegistry, MicrogridAgent, community_from_prompt
from core_microgrid.llm import LocalLLM


class PhysicsTests(unittest.TestCase):
    def test_energy_balance_and_nonnegative(self):
        r = simulate_day(Scenario(daily_load_kwh=850, pv_capacity_kw=260, battery_capacity_kwh=420, grid_limit_kw=75))
        t = r["timeseries"]
        balance = t.load_kw + t.battery_charge_kw - t.pv_kw - t.battery_discharge_kw - t.grid_import_kw + t.grid_export_kw + t.curtailment_kw - t.unserved_kw
        self.assertLess(float(np.abs(balance).max()), 1e-8)
        self.assertTrue((t[["grid_import_kw", "grid_export_kw", "curtailment_kw", "unserved_kw"]] >= 0).all().all())
        self.assertTrue(((t.soc >= 0.1 - 1e-10) & (t.soc <= 0.9 + 1e-10)).all())

    def test_zero_assets(self):
        r = simulate_day(Scenario(pv_capacity_kw=0, battery_capacity_kwh=0, grid_limit_kw=10000))["summary"]
        self.assertAlmostEqual(r["daily_grid_import_kwh"], r["load_energy_kwh"], places=6)
        self.assertEqual(r["renewable_fraction"], 0)


class PatternTests(unittest.TestCase):
    def test_pattern_fields(self):
        ts = pd.date_range("2026-01-01", periods=24 * 14, freq="h")
        df = pd.DataFrame({"timestamp": ts, "load_kw": 50 + 30 * ((ts.hour >= 17) & (ts.hour <= 21)), "temperature_c": 20 + np.sin(np.arange(len(ts)))})
        p = analyze_patterns(df)
        for key in ("base_load_kw", "peak_hours", "load_factor", "weekend_difference_percent", "temperature_sensitivity", "ev_or_night_charging", "anomaly_periods"):
            self.assertIn(key, p)


class CommunityPhysicsTests(unittest.TestCase):
    def test_prompt_parser_binds_numbers_to_units_and_assets(self):
        s = community_from_prompt(
            "运行社区物理仿真：12户，90 kW PV，180 kWh 电池，25 kW 燃料电池，"
            "45 kW 柴油机，17点停电5小时"
        )
        self.assertEqual(s.houses, 12)
        self.assertEqual(s.pv_capacity_kw, 90)
        self.assertEqual(s.battery_capacity_kwh, 180)
        self.assertEqual(s.fuel_cell_capacity_kw, 25)
        self.assertEqual(s.diesel_capacity_kw, 45)
        self.assertEqual(s.outage_start_hour, 17)
        self.assertEqual(s.outage_duration_h, 5)
        self.assertEqual(s.control_mode, "resilience")

    def test_community_energy_balance_with_outage(self):
        s = CommunityScenario(outage_start_hour=16, outage_duration_h=6, grid_limit_kw=35,
                              pv_capacity_kw=110, battery_capacity_kwh=200,
                              fuel_cell_capacity_kw=30, diesel_capacity_kw=40,
                              control_mode="resilience")
        result = simulate_community(s, load_archetypes())
        t = result["timeseries"]
        balance = (t.load_kw + t.battery_charge_kw + t.grid_export_kw + t.curtailment_kw
                   - t.pv_kw - t.battery_discharge_kw - t.fuel_cell_kw - t.diesel_kw
                   - t.grid_import_kw - t.unserved_kw)
        self.assertLess(float(np.abs(balance).max()), 1e-7)
        self.assertEqual(result["summary"]["result_source"], "DETERMINISTIC_PHYSICS_SIMULATION_15MIN_V2")

    def test_grid_outage_blocks_import(self):
        t = simulate_community(CommunityScenario(outage_start_hour=10, outage_duration_h=4))["timeseries"]
        self.assertAlmostEqual(float(t.loc[t.outage.eq(1), "grid_import_kw"].sum()), 0.0, places=8)


class SecurityTests(unittest.TestCase):
    def test_pbkdf2_and_setup_lock(self):
        encoded = password_hash("ExtremelyStrong!Pass2026")
        self.assertTrue(verify_password("ExtremelyStrong!Pass2026", encoded))
        self.assertFalse(verify_password("wrong", encoded))
        with tempfile.TemporaryDirectory() as d:
            db = Database(Path(d) / "app.db")
            self.assertTrue(db.needs_setup())
            db.bootstrap_admin("coreadmin", "ExtremelyStrong!Pass2026")
            self.assertFalse(db.needs_setup())
            with self.assertRaises(RuntimeError):
                db.bootstrap_admin("otheradmin", "AnotherStrong!Pass2026")


class AgentEvidenceTests(unittest.TestCase):
    def test_actual_simulink_policy_evidence_is_routed_and_labeled(self):
        root = Path(__file__).resolve().parents[1]
        registry = ModelRegistry(root)
        self.assertIsNotNone(registry.simulink_policy_evidence)
        agent = MicrogridAgent(registry, LocalLLM({"llm_host": "127.0.0.1", "llm_port": 1, "llm_model_name": "unused"}))
        answer, tool = agent.respond("请总结 Simulink 协调策略的峰值和成本初步结果", [])
        self.assertEqual(tool["tool"], "simulink_policy_evidence")
        self.assertEqual(tool["result_source"], "ACTUAL_SIMULINK_EXECUTION_R2026A")
        self.assertIn("不是神经网络近似", answer)
        self.assertIn("13.3%", answer)


if __name__ == "__main__":
    unittest.main()


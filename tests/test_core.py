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


if __name__ == "__main__":
    unittest.main()


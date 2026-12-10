from __future__ import annotations

import unittest
from pathlib import Path

import numpy as np

from core_microgrid.ml import load_surrogate, predict
from core_microgrid.simulation import Scenario, TARGETS


ROOT = Path(__file__).resolve().parents[1]


class ModelTests(unittest.TestCase):
    def test_artifact_and_metrics(self):
        bundle = load_surrogate(ROOT / "artifacts/surrogate.joblib")
        self.assertEqual(bundle["metadata"]["targets"], TARGETS)
        self.assertGreaterEqual(bundle["metadata"]["test_rows"], 1000)
        for target, m in bundle["metadata"]["metrics"].items():
            self.assertTrue(np.isfinite(m["mae"]))
            self.assertTrue(np.isfinite(m["rmse"]))
            self.assertGreater(m["r2"], 0.55, target)
        p = predict(bundle, Scenario())
        self.assertEqual(p["result_source"], "neural_network_surrogate_approximation")


if __name__ == "__main__":
    unittest.main()

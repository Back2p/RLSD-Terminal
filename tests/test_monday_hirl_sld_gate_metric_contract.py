from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


def _load_module():
    path = Path(__file__).resolve().parents[1] / "scripts" / "turn_credit_pilot_train.py"
    spec = importlib.util.spec_from_file_location("turn_credit_pilot_hirl_sld_gate", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class HindsightRlsdGateMetricContractTests(unittest.TestCase):
    def test_accepts_worker_metric_and_driver_a_turn_provenance(self):
        module = _load_module()
        self.assertIsNone(
            module._require_hindsight_rlsd_token_gate(
                worker_result={
                    "terminal_rlsd/nontrivial_token_advantage_variation": True,
                },
                turn_credit_diagnostics={"token_sign_source": "A_turn"},
            )
        )

    def test_rejects_missing_zero_or_nonfinite_variation(self):
        module = _load_module()
        for value in (None, False, 0.0, float("nan")):
            with self.subTest(value=value):
                with self.assertRaisesRegex(RuntimeError, "worker|variation"):
                    module._require_hindsight_rlsd_token_gate(
                        worker_result={
                            "terminal_rlsd/nontrivial_token_advantage_variation": value,
                        },
                        turn_credit_diagnostics={"token_sign_source": "A_turn"},
                    )

    def test_does_not_accept_stale_metric_aliases(self):
        module = _load_module()
        with self.assertRaisesRegex(RuntimeError, "worker omitted"):
            module._require_hindsight_rlsd_token_gate(
                worker_result={
                    "terminal_rlsd/nontrivial_token_variation": True,
                    "terminal_rlsd/sign_source_A_turn": 1.0,
                },
                turn_credit_diagnostics={"token_sign_source": "A_turn"},
            )

    def test_requires_actual_a_turn_provenance(self):
        module = _load_module()
        with self.assertRaisesRegex(RuntimeError, "not verified as A_turn"):
            module._require_hindsight_rlsd_token_gate(
                worker_result={
                    "terminal_rlsd/nontrivial_token_advantage_variation": True,
                },
                turn_credit_diagnostics={},
            )


if __name__ == "__main__":
    unittest.main()

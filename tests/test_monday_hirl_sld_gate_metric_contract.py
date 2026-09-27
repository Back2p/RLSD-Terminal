from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest


def _load_module():
    path = Path(__file__).resolve().parents[1] / "scripts" / "turn_credit_pilot_train.py"
    spec = importlib.util.spec_from_file_location("turn_credit_pilot_hirl_sld_gate", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_hirl_sld_gate_accepts_worker_metric_and_driver_a_turn_provenance():
    module = _load_module()
    module._require_hindsight_rlsd_token_gate(
        worker_result={
            "terminal_rlsd/nontrivial_token_advantage_variation": True,
        },
        turn_credit_diagnostics={"token_sign_source": "A_turn"},
    )


@pytest.mark.parametrize("bad_value", [None, False, 0.0, float("nan")])
def test_hirl_sld_gate_rejects_missing_zero_or_nonfinite_variation(bad_value):
    module = _load_module()
    with pytest.raises(RuntimeError, match="worker|variation"):
        module._require_hindsight_rlsd_token_gate(
            worker_result={
                "terminal_rlsd/nontrivial_token_advantage_variation": bad_value,
            },
            turn_credit_diagnostics={"token_sign_source": "A_turn"},
        )


def test_hirl_sld_gate_does_not_accept_stale_key_or_missing_sign_source():
    module = _load_module()
    with pytest.raises(RuntimeError, match="worker omitted"):
        module._require_hindsight_rlsd_token_gate(
            worker_result={
                "terminal_rlsd/nontrivial_token_variation": True,
                "terminal_rlsd/sign_source_A_turn": 1.0,
            },
            turn_credit_diagnostics={"token_sign_source": "A_turn"},
        )

    with pytest.raises(RuntimeError, match="not verified as A_turn"):
        module._require_hindsight_rlsd_token_gate(
            worker_result={
                "terminal_rlsd/nontrivial_token_advantage_variation": True,
            },
            turn_credit_diagnostics={},
        )

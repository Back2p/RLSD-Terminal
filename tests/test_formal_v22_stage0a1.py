from __future__ import annotations

import json
from pathlib import Path
import sys
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from formal_v22_stage0a1_thinking_ablation import (  # noqa: E402
    GENERATION_BUDGET,
    MAX_INPUT_LENGTH,
    MODES,
    PAIRED_SEEDS,
    cell_gate,
    mode_config,
    paired_seed,
    register_stage0a1_environment,
)


def test_frozen_context_formula_and_modes():
    assert GENERATION_BUDGET == 4096
    assert MAX_INPUT_LENGTH == 36608
    assert MODES == ("thinking_on", "thinking_off")
    assert PAIRED_SEEDS == (42, 43, 44, 45)
    assert mode_config("thinking_on")["native_enable_thinking"] is True
    assert mode_config("thinking_off")["native_enable_thinking"] is False


def test_paired_seed_is_same_between_modes():
    assert [paired_seed(3, slot) for slot in range(1, 5)] == [42, 43, 44, 45]


def test_cell_gate_counts_only_completed_rows_and_never_uses_reward():
    rows = []
    for index in range(48):
        rows.append(
            {
                "thinking_mode": "thinking_on",
                "fully_parser_valid": True,
                "command_timeout_seen": False,
                "unexplained_lifecycle_or_teardown_failures": 0,
                "reward": 1.0 if index == 0 else 0.0,
                "turns": [
                    {
                        "parser_class": "valid_done",
                        "near_cap": False,
                        "raw_engine_finish_reason": "stop",
                        "structured_generation_stop_cause": "stop_string_done",
                        "think_open": True,
                        "think_closed": True,
                    }
                ],
            }
        )
    result = cell_gate(rows, "thinking_on")
    assert result["pass"] is True
    assert result["reward_used_for_selection"] is False
    assert result["reward_summary"]["nonzero_rollouts"] == 1


def test_cell_gate_rejects_invalid_format_without_resampling():
    rows = []
    for index in range(48):
        invalid = index < 12
        rows.append(
            {
                "thinking_mode": "thinking_off",
                "fully_parser_valid": not invalid,
                "command_timeout_seen": False,
                "unexplained_lifecycle_or_teardown_failures": 0,
                "reward": 0.0,
                "turns": [
                    {
                        "parser_class": "parser_invalid" if invalid else "valid_done",
                        "near_cap": False,
                        "raw_engine_finish_reason": "length" if invalid else "stop",
                        "structured_generation_stop_cause": "generation_max_tokens" if invalid else "stop_string_done",
                        "think_open": True,
                        "think_closed": not invalid,
                    }
                ],
            }
        )
    result = cell_gate(rows, "thinking_off")
    assert result["pass"] is False
    assert result["parser_invalid_turns"] == 12
    assert result["unfinished_thinking_turns"] == 12


def test_environment_registration_is_idempotent_for_arm_transition():
    registry = {}
    calls = []

    def fake_register(**kwargs):
        calls.append(kwargs)
        registry[kwargs["id"]] = SimpleNamespace(entry_point=kwargs["entry_point"])

    assert register_stage0a1_environment(registry, fake_register) == "registered"
    assert register_stage0a1_environment(registry, fake_register) == "reused"
    assert len(calls) == 1


def test_environment_registration_fails_closed_on_conflicting_binding():
    registry = {"termigen_stage0a1": SimpleNamespace(entry_point="other:Env")}
    try:
        register_stage0a1_environment(registry, lambda **_: None)
    except RuntimeError as exc:
        assert "different entry point" in str(exc)
    else:
        raise AssertionError("conflicting environment binding must fail closed")

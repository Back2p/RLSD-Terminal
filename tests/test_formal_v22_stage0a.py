from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from formal_v22_stage0a_action_format import (  # noqa: E402
    CONTEXT_LIMIT,
    GENERATION_BUDGETS,
    budget_gate,
    effective_seed,
    generation_input_budget,
    near_generation_cap,
    parser_class,
    sampling_params,
    structured_generation_stop_cause,
)


def test_context_ladder_and_seed_formula_are_frozen():
    assert [generation_input_budget(item) for item in GENERATION_BUDGETS] == [40448, 40192, 39680, 38656]
    assert CONTEXT_LIMIT == 40960
    assert effective_seed(0, 0, 1) == 42
    assert effective_seed(0, 1, 1) == 46
    assert effective_seed(11, 3, 4) == 233
    assert len({effective_seed(i, b, s) for i in range(12) for b in range(4) for s in range(1, 5)}) == 192


def test_dual_stop_and_canonical_parser_taxonomy():
    assert parser_class("<think>x</think><command>printf ok</command>") == "valid_command"
    assert parser_class("<think>x</think><action>done</action>") == "valid_done"
    assert parser_class("plain text without an action") == "parser_invalid"
    assert structured_generation_stop_cause("<command>printf ok</command>", "stop") == "stop_string_command"
    assert structured_generation_stop_cause("<action>done</action>", "stop") == "stop_string_done"
    assert structured_generation_stop_cause("<think>unfinished", "length") == "generation_max_tokens"
    assert sampling_params(47, 512)["stop"] == ["</command>", "</action>"]
    assert sampling_params(47, 512)["include_stop_str_in_output"] is True


def test_near_cap_uses_actual_engine_count():
    assert near_generation_cap(244, 256) is True
    assert near_generation_cap(243, 256) is False
    assert near_generation_cap(487, 512) is True


def test_budget_gate_is_mechanical_and_reward_independent():
    rows = []
    for index in range(48):
        rows.append(
            {
                "generation_budget": 512,
                "fully_parser_valid": True,
                "command_timeout_seen": False,
                "unexplained_lifecycle_or_teardown_failures": 0,
                "reward": float(index % 2),
                "turns": [
                    {"parser_class": "valid_command", "near_cap": False},
                    {"parser_class": "valid_done", "near_cap": False},
                ],
            }
        )
    result = budget_gate(rows, 512)
    assert result["pass"] is True
    assert result["reward_used_for_selection"] is False
    rows[0]["fully_parser_valid"] = False
    rows[0]["turns"][0]["parser_class"] = "parser_invalid"
    assert budget_gate(rows, 512)["pass"] is True
    for index in range(20):
        rows[index]["turns"][0]["near_cap"] = True
    assert budget_gate(rows, 512)["pass"] is False

from __future__ import annotations

import hashlib
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from turn_credit_pilot_train import (
    HINDSIGHT_CRITIC_BASE_MAX_INPUT_TOKENS,
    HINDSIGHT_CRITIC_MAX_GENERATE_TOKENS,
    _hindsight_critic_input_capacity,
    _hindsight_critic_preparse_evidence,
    _hindsight_critic_sampling_params,
    _hindsight_critic_schema,
    _hindsight_critic_schema_sha256,
)
from terminal_rlsd.hindsight_credit import HindsightCreditConfig, parse_hindsight_credit


def _complete_response(turn_count: int) -> str:
    return json.dumps(
        [
            {"turn_index": index, "credit_score": 0.0, "uncertainty": 0.0}
            for index in range(turn_count)
        ],
        separators=(",", ":"),
    )


class MondayHindsightCriticBudgetEvidenceTests(unittest.TestCase):
    def test_fixed_1024_output_capacity_and_frozen_sampling_semantics(self) -> None:
        sentinel_schema = {"type": "array"}
        params = _hindsight_critic_sampling_params(sentinel_schema)
        self.assertEqual(HINDSIGHT_CRITIC_MAX_GENERATE_TOKENS, 1024)
        self.assertEqual(params["max_tokens"], 1024)
        self.assertEqual(params["temperature"], 0.0)
        self.assertEqual(params["top_p"], 1.0)
        self.assertEqual(params["top_k"], -1)
        self.assertEqual(params["min_p"], 0.0)
        self.assertIs(params["guided_decoding"], sentinel_schema)

    def test_input_capacity_defaults_to_8192_and_grows_only_to_fit_real_prompt(self) -> None:
        self.assertEqual(
            _hindsight_critic_input_capacity([100, 8192], 40960),
            (HINDSIGHT_CRITIC_BASE_MAX_INPUT_TOKENS, 8192),
        )
        self.assertEqual(_hindsight_critic_input_capacity([9200], 40960), (9200, 9200))

    def test_input_capacity_fails_closed_instead_of_truncating(self) -> None:
        with self.assertRaisesRegex(ValueError, "context is too small"):
            _hindsight_critic_input_capacity([8192], 9215)
        with self.assertRaisesRegex(RuntimeError, "refusing|exceeds"):
            _hindsight_critic_input_capacity([39937], 40960)

    def test_strict_parser_accepts_complete_json_for_all_turn_counts_and_rejects_truncation(self) -> None:
        config = HindsightCreditConfig(beta=0.5, criticality_clip=1.0)
        for turn_count in range(1, 9):
            schema = _hindsight_critic_schema(turn_count)
            self.assertEqual(schema["minItems"], turn_count)
            self.assertEqual(schema["maxItems"], turn_count)
            self.assertEqual(schema["items"]["properties"]["turn_index"]["maximum"], turn_count - 1)
            self.assertEqual(
                schema["items"]["required"],
                ["turn_index", "credit_score", "uncertainty"],
            )
            complete = _complete_response(turn_count)
            parsed = parse_hindsight_credit(complete, turn_count, config)
            self.assertEqual(len(parsed), turn_count)
            with self.assertRaises(Exception):
                parse_hindsight_credit(complete[:-1], turn_count, config)

    def test_preparse_record_preserves_raw_bytes_hash_and_engine_metadata(self) -> None:
        raw = '[{"turn_index":0,"credit_score":0.1,"uncertainty":0.2}] 中文'
        raw_bytes = raw.encode("utf-8")
        schema = {"type": "array", "maxItems": 1}
        event = _hindsight_critic_preparse_evidence(
            row={"task_id": "task-x", "rollout_id": "rollout-y"},
            turn_count=1,
            raw_response=raw,
            generated_token_count=31,
            request_max_tokens=1024,
            finish_reason="stop",
            engine_stop_details={"finish_reason": "stop", "stop_reason": None},
            schema_sha256=_hindsight_critic_schema_sha256(schema),
        )
        self.assertEqual(event["raw_critic_response"], raw)
        self.assertEqual(event["raw_response_sha256"], hashlib.sha256(raw_bytes).hexdigest())
        self.assertEqual(event["raw_response_byte_length"], len(raw_bytes))
        self.assertEqual(event["generated_token_count"], 31)
        self.assertEqual(event["request_max_tokens"], 1024)
        self.assertEqual(event["finish_reason"], "stop")
        self.assertEqual(event["guided_decoding_schema_sha256"], _hindsight_critic_schema_sha256(schema))
        self.assertTrue(event["generation_metadata_complete"])

    def test_preparse_record_marks_missing_engine_metadata_without_discarding_raw_output(self) -> None:
        raw = '{"partial":'
        event = _hindsight_critic_preparse_evidence(
            row={"task_id": "task-x", "rollout_id": "rollout-z"},
            turn_count=8,
            raw_response=raw,
            generated_token_count=None,
            request_max_tokens=1024,
            finish_reason=None,
            engine_stop_details=None,
            schema_sha256="schema-sha",
            metadata_missing_fields=["generated_token_counts", "stop_reasons"],
        )
        self.assertEqual(event["raw_critic_response"], raw)
        self.assertIsNone(event["generated_token_count"])
        self.assertIsNone(event["finish_reason"])
        self.assertFalse(event["generation_metadata_complete"])
        self.assertEqual(
            event["generation_metadata_missing_fields"],
            ["generated_token_counts", "stop_reasons"],
        )


if __name__ == "__main__":
    unittest.main()

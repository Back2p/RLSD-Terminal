from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from summarize_monday_hindsight_critic_evidence import aggregate, expected_schema_sha256


class MondayHindsightCriticSummaryTests(unittest.TestCase):
    def _accounting(self, raw: str, schema_sha: str) -> list[dict[str, object]]:
        raw_sha = hashlib.sha256(raw.encode("utf-8")).hexdigest()
        return [
            {
                "event": "hindsight_critic_generation_request_attempt",
                "prompt_count": 1,
                "turn_count": 2,
            },
            {
                "event": "hindsight_critic_output_before_parse",
                "task_id": "task-a",
                "rollout_id": "rollout-a",
                "turn_count": 2,
                "raw_critic_response": raw,
                "raw_response_sha256": raw_sha,
                "raw_response_byte_length": len(raw.encode("utf-8")),
                "generated_token_count": 64,
                "request_max_tokens": 1024,
                "finish_reason": "stop",
                "engine_stop_details": {"finish_reason": "stop"},
                "guided_decoding_schema_sha256": schema_sha,
                "generation_metadata_complete": True,
                "generation_metadata_missing_fields": [],
            },
            {
                "event": "hindsight_critic_parse_completed",
                "task_id": "task-a",
                "rollout_id": "rollout-a",
                "turn_count": 2,
                "parse_valid": True,
                "parse_error": None,
                "expected_record_count": 2,
                "actual_record_count": 2,
                "raw_response_sha256": raw_sha,
            },
        ]

    def test_exact_complete_critic_evidence_passes_and_aggregates(self) -> None:
        raw = '[{"turn_index":0,"credit_score":0.2,"uncertainty":0.1},{"turn_index":1,"credit_score":-0.2,"uncertainty":0.2}]'
        events = self._accounting(raw, expected_schema_sha256(2))
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "accounting.jsonl"
            path.write_text("".join(json.dumps(event) + "\n" for event in events), encoding="utf-8")
            summary = aggregate(path, expected_rollouts=1)
        self.assertTrue(summary["evidence_complete"])
        self.assertTrue(summary["gate_critic_validity_pass"])
        self.assertEqual(summary["critic_valid_trajectories"], 1)
        self.assertEqual(summary["validity_by_turn_count"]["2"]["generated_token_count_max"], 64)

    def test_schema_hash_mismatch_is_not_counted_as_evidence_complete(self) -> None:
        events = self._accounting("[]", "wrong-schema-hash")
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "accounting.jsonl"
            path.write_text("".join(json.dumps(event) + "\n" for event in events), encoding="utf-8")
            summary = aggregate(path, expected_rollouts=1)
        self.assertFalse(summary["evidence_complete"])
        self.assertTrue(any("schema hash mismatch" in item for item in summary["evidence_issues"]))


if __name__ == "__main__":
    unittest.main()

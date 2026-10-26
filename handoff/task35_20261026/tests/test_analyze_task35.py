import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path


HERE = Path(__file__).resolve()
TASK35 = HERE.parents[1]
sys.path.insert(0, str(TASK35 / "scripts"))

from analyze_task35 import analyze  # noqa: E402


RAW = TASK35 / "evidence" / "raw"


class Task35EvidenceAnalysisTests(unittest.TestCase):
    def test_observed_three_updates_and_separate_zero_batch(self):
        result = analyze(RAW)
        total = result["u1_to_u3_total"]
        self.assertEqual(total["episodes"], 48)
        self.assertEqual(total["successes"], 31)
        self.assertEqual(total["turns"], 272)
        self.assertEqual(total["nonzero_turn_advantages"], 118)
        self.assertEqual(total["action_tokens"], 430085)
        self.assertEqual(total["nonzero_episode_advantages"], 24)
        self.assertEqual(total["nonzero_turn_advantage_tokens"], 199929)
        self.assertEqual(total["critic_valid_episodes"], 48)
        self.assertEqual(total["critic_fallback_episodes"], 0)
        self.assertEqual(result["metrics_rows"][3]["optimizer_update_committed"], False)
        self.assertEqual(result["metrics_rows"][3]["reward_mean"], 0.0)
        self.assertEqual(result["metrics_rows"][3]["nonzero_episode_advantages"], 0)
        self.assertEqual(result["metrics_rows"][1]["failed_negative_advantage_positive_score_positive_z_turns"], 0)
        self.assertEqual(result["metrics_rows"][1]["failed_negative_advantage_neutral_score_positive_z_turns"], 3)

    def test_negative_control_rejects_action_identity_mismatch(self):
        with tempfile.TemporaryDirectory(prefix="task35-negative-") as tmp:
            copied = Path(tmp) / "raw"
            copied.mkdir()
            for source in RAW.iterdir():
                shutil.copy2(source, copied / source.name)
            path = copied / "v12_provenance.jsonl"
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            rows[0]["episodes"][0]["turns"][0]["sampled_action_token_ids_sha256"] = "0" * 64
            path.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in rows))
            with self.assertRaisesRegex(ValueError, "action-token SHA mismatch"):
                analyze(copied)

    def test_negative_control_rejects_raw_critic_hash_mismatch(self):
        with tempfile.TemporaryDirectory(prefix="task35-critic-negative-") as tmp:
            copied = Path(tmp) / "raw"
            copied.mkdir()
            for source in RAW.iterdir():
                shutil.copy2(source, copied / source.name)
            path = copied / "v12_critic_response_diagnostics.jsonl"
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            rows[0]["raw_response"] += " "
            path.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in rows))
            with self.assertRaisesRegex(ValueError, "Critic raw response hash mismatch"):
                analyze(copied)

    def test_negative_control_rejects_turn_advantage_formula_mismatch(self):
        with tempfile.TemporaryDirectory(prefix="task35-formula-negative-") as tmp:
            copied = Path(tmp) / "raw"
            copied.mkdir()
            for source in RAW.iterdir():
                shutil.copy2(source, copied / source.name)
            path = copied / "v12_turn_credit_diagnostics.jsonl"
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            rows[0]["episodes"][0]["turns"][0]["turn_advantage"] += 0.1
            path.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in rows))
            with self.assertRaisesRegex(ValueError, "Turn advantage does not match"):
                analyze(copied)


if __name__ == "__main__":
    unittest.main()

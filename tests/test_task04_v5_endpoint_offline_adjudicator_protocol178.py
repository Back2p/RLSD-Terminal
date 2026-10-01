import copy
import json
import pathlib
import unittest

from scripts.formal_v23.task04_v5_endpoint_offline_adjudicator_protocol178 import (
    CONDITION,
    MANIFEST_SHA256,
    TRAINING_PARQUET_SHA256,
    AdjudicationError,
    adjudicate_payloads,
    audit_repository,
    sha256_bytes,
)


def jsonl(rows):
    return "".join(json.dumps(row, sort_keys=True) + "\n" for row in rows)


def make_fixture():
    manifest_entries, canonical, generation_events, output_rows = [], [], [], []
    for order in range(1, 21):
        for slot in (0, 1):
            task_id = f"task_{order:06d}_fixture"
            turn_count = 6 if order <= 10 else 7
            row = {
                "task_id": task_id, "eval_slot": slot, "condition": CONDITION,
                "n20_task_order": order, "primary_family": "TEXT_PROCESSING",
                "eval_seed": 170000 + order * 10 + slot,
                "source_tree_sha256": f"src-{order}-{slot}", "sif_sha256": f"sif-{order}-{slot}",
                "student_prompt_sha256": f"prompt-{order}-{slot}", "reward": int((order + slot) % 2 == 1),
                "runtime_failure_count": 0, "turn_count": turn_count,
                "target_model_generation_requests": turn_count, "parser_failure_count": 0, "timeout_count": 0,
            }
            canonical.append(row)
            manifest_entries.append({k: row[k] for k in (
                "task_id", "eval_slot", "n20_task_order", "primary_family", "eval_seed",
                "source_tree_sha256", "sif_sha256", "student_prompt_sha256",
            )})
            for turn in range(turn_count):
                generation_events.append({
                    "condition": CONDITION, "eval_seed": row["eval_seed"], "eval_slot": slot,
                    "event": "target_model_generation_request_attempt", "model_calls": len(generation_events) + 1,
                    "task_id": task_id, "turn_index": turn,
                })
                raw = f"response {order}/{slot}/{turn}"
                output_rows.append({
                    "eval_seed": row["eval_seed"], "eval_slot": slot, "finish_reason": "stop",
                    "generated_token_count": 3, "raw_assistant_sha256": sha256_bytes(raw.encode()),
                    "raw_assistant_text": raw, "task_id": task_id, "turn_index": turn,
                })
    success_count = sum(row["reward"] for row in canonical)
    summary = {
        "blind_evaluation_trajectories": 0, "completed_trajectories": 40, "condition": CONDITION,
        "critic_calls": 0, "evaluation_manifest_sha256": MANIFEST_SHA256,
        "formal_evaluation_trajectories": 0, "mean_turns": 6.5, "model_calls": 260,
        "optimizer_updates": 0, "parser_failure_count": 0, "runtime_failure_count": 0,
        "status": "TASK04_GRPO_LR_LOW_U10_EVAL_COMPLETE", "success_count": success_count,
        "success_rate": success_count / 40, "target_trajectories": 40,
        "teacher_forwards": 0, "terminal_bench_trajectories": 0, "timeout_count": 0,
        "training_parquet_sha256": TRAINING_PARQUET_SHA256,
    }
    marker = {"event": "file_created"}
    canonical_events = [
        {"completed": i + 1, "eval_slot": row["eval_slot"], "event": "trajectory_canonical_result",
         "reward": row["reward"], "target": 40, "task_id": row["task_id"]}
        for i, row in enumerate(canonical)
    ]
    events = [marker, {"event": "model_engine_initialized", "model_calls": 0}]
    event_pos = output_pos = 0
    for row, canonical_event in zip(canonical, canonical_events, strict=True):
        n = row["target_model_generation_requests"]
        events.extend(generation_events[event_pos:event_pos + n])
        events.append(canonical_event)
        event_pos += n
    events.append({**summary, "event": "run_complete"})
    return {
        "manifest": {"entries": manifest_entries, "evaluation": {"trajectory_count": 40, "horizon_turns": 8}},
        "canonical": canonical, "summary": summary,
        "trajectories": jsonl([marker] + canonical),
        "events": jsonl(events), "outputs": jsonl([marker] + output_rows),
    }


def adjudicate(data):
    return adjudicate_payloads(data["manifest"], data["trajectories"], data["summary"], data["events"], data["outputs"])


class Protocol178Tests(unittest.TestCase):
    def setUp(self):
        self.data = make_fixture()

    def assert_rejected(self):
        with self.assertRaises(AdjudicationError):
            adjudicate(self.data)

    def test_exact_metadata_plus_40_trajectories_passes(self):
        result = adjudicate(self.data)
        self.assertEqual(result["raw_trajectory_rows"], 41)
        self.assertEqual(result["canonical_trajectory_rows"], 40)

    def test_actual_protocol175_artifact_fixture_passes(self):
        root = pathlib.Path(__file__).resolve().parents[1]
        result = audit_repository(root)
        self.assertEqual(result["accepted_endpoint"], {"success_count": 18, "total": 40, "success_rate": 0.45})
        self.assertEqual(result["protocol175_artifact_sha256"]["events"], "f27bffa7e9c1122bcf7cb9b39f202d144819daf974b072baa775632176e70a7e")

    def test_41_canonical_rows_fail(self):
        self.data["trajectories"] = jsonl([{"event": "file_created"}] + self.data["canonical"] + [self.data["canonical"][-1]])
        self.assert_rejected()

    def test_40_rows_without_metadata_fail(self):
        self.data["trajectories"] = jsonl(self.data["canonical"])
        self.assert_rejected()

    def test_two_metadata_markers_fail(self):
        self.data["trajectories"] = jsonl([{"event": "file_created"}, {"event": "file_created"}] + self.data["canonical"])
        self.assert_rejected()

    def test_marker_not_first_fails(self):
        self.data["trajectories"] = jsonl(self.data["canonical"][:1] + [{"event": "file_created"}] + self.data["canonical"][1:])
        self.assert_rejected()

    def test_marker_with_extra_key_fails(self):
        self.data["trajectories"] = jsonl([{"event": "file_created", "extra": 1}] + self.data["canonical"])
        self.assert_rejected()

    def test_39_canonical_rows_fail(self):
        self.data["trajectories"] = jsonl([{"event": "file_created"}] + self.data["canonical"][:-1])
        self.assert_rejected()

    def test_duplicate_identity_fails(self):
        rows = copy.deepcopy(self.data["canonical"])
        rows[1] = copy.deepcopy(rows[0])
        self.data["trajectories"] = jsonl([{"event": "file_created"}] + rows)
        self.assert_rejected()

    def test_missing_identity_fails(self):
        rows = copy.deepcopy(self.data["canonical"])
        rows[0]["eval_seed"] += 1
        self.data["trajectories"] = jsonl([{"event": "file_created"}] + rows)
        self.assert_rejected()

    def test_unexpected_identity_fails(self):
        rows = copy.deepcopy(self.data["canonical"])
        rows[0]["task_id"] = "unexpected"
        self.data["trajectories"] = jsonl([{"event": "file_created"}] + rows)
        self.assert_rejected()

    def test_manifest_order_mismatch_fails(self):
        rows = copy.deepcopy(self.data["canonical"])
        rows[0], rows[1] = rows[1], rows[0]
        self.data["trajectories"] = jsonl([{"event": "file_created"}] + rows)
        self.assert_rejected()

    def test_reward_summary_mismatch_fails(self):
        self.data["summary"]["success_count"] += 1
        self.assert_rejected()

    def test_model_calls_summary_mismatch_fails(self):
        self.data["summary"]["model_calls"] += 1
        self.assert_rejected()

    def test_parser_aggregate_mismatch_fails(self):
        rows = copy.deepcopy(self.data["canonical"])
        rows[0]["parser_failure_count"] = 1
        self.data["trajectories"] = jsonl([{"event": "file_created"}] + rows)
        self.assert_rejected()

    def test_timeout_aggregate_mismatch_fails(self):
        rows = copy.deepcopy(self.data["canonical"])
        rows[0]["timeout_count"] = 1
        self.data["trajectories"] = jsonl([{"event": "file_created"}] + rows)
        self.assert_rejected()

    def test_canonical_event_mismatch_fails(self):
        rows = [json.loads(line) for line in self.data["events"].splitlines()]
        for row in rows:
            if row.get("event") == "trajectory_canonical_result":
                row["reward"] = 1 - row["reward"]
                break
        self.data["events"] = jsonl(rows)
        self.assert_rejected()

    def test_run_complete_aggregate_mismatch_fails(self):
        rows = [json.loads(line) for line in self.data["events"].splitlines()]
        rows[-1]["success_count"] += 1
        self.data["events"] = jsonl(rows)
        self.assert_rejected()

    def test_assistant_output_count_mismatch_fails(self):
        rows = [json.loads(line) for line in self.data["outputs"].splitlines()]
        self.data["outputs"] = jsonl(rows[:-1])
        self.assert_rejected()

    def test_assistant_output_raw_hash_mismatch_fails(self):
        rows = [json.loads(line) for line in self.data["outputs"].splitlines()]
        rows[1]["raw_assistant_sha256"] = "0" * 64
        self.data["outputs"] = jsonl(rows)
        self.assert_rejected()


if __name__ == "__main__":
    unittest.main()

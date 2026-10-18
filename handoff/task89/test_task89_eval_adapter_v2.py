from __future__ import annotations

import hashlib
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


SOURCE = Path(__file__).with_name("task89_eval_adapter_v2.py")
SPEC = importlib.util.spec_from_file_location("task89_eval_adapter_test_subject", SOURCE)
assert SPEC is not None and SPEC.loader is not None
ADAPTER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ADAPTER)


def schedule_fixture():
    groups = []
    rollouts = []
    for update in range(1, 6):
        group = [{"schedule_update": update, "task_id": f"task-{update}-{slot}"} for slot in range(4)]
        groups.append(group)
        for task in group:
            for sample in range(4):
                rollouts.append({
                    "rollout_id": f"rollout-{update}-{task['task_id']}-{sample}",
                    "schedule_update": update,
                    "task_id": task["task_id"],
                    "sample_index": sample,
                })
    return groups, rollouts


class Task89EvalAdapterTests(unittest.TestCase):
    def test_training_rollout_slots_match_five_update_schedule(self):
        groups, rollouts = schedule_fixture()
        ADAPTER.validate_task89_rollout_events(rollouts, groups)

    def test_duplicate_rollout_uid_fails_closed(self):
        groups, rollouts = schedule_fixture()
        rollouts[-1]["rollout_id"] = rollouts[0]["rollout_id"]
        with self.assertRaises(ADAPTER.M3EvalError):
            ADAPTER.validate_task89_rollout_events(rollouts, groups)

    def test_missing_or_reused_schedule_slot_fails_closed(self):
        groups, rollouts = schedule_fixture()
        rollouts.pop()
        with self.assertRaises(ADAPTER.M3EvalError):
            ADAPTER.validate_task89_rollout_events(rollouts, groups)

    def test_extra_training_task_in_update_fails_closed(self):
        groups, rollouts = schedule_fixture()
        groups[0][0]["task_id"] = "not-in-the-frozen-loader-group"
        with self.assertRaises(ADAPTER.M3EvalError):
            ADAPTER.validate_task89_rollout_events(rollouts, groups)

    def test_only_fsdps_architecture_label_may_differ(self):
        base = {"model_type": "qwen3", "architectures": ["Qwen3ForCausalLM"], "hidden_size": 4096}
        candidate = {"model_type": "qwen3", "architectures": ["FSDPQwen3ForCausalLM"], "hidden_size": 4096}
        differences = ADAPTER.validate_config_pair(base, candidate)
        self.assertEqual(set(differences), {"architectures"})

    def test_scientific_config_difference_fails_closed(self):
        base = {"model_type": "qwen3", "architectures": ["Qwen3ForCausalLM"], "hidden_size": 4096}
        candidate = {"model_type": "qwen3", "architectures": ["FSDPQwen3ForCausalLM"], "hidden_size": 2048}
        with self.assertRaises(ADAPTER.M3EvalError):
            ADAPTER.validate_config_pair(base, candidate)

    def test_frozen_eval_paths_are_task89_only(self):
        self.assertIn("task89_m3_lr3e7_20261019", str(ADAPTER.STATUS_ROOT))
        self.assertIn("task89_m3_lr3e7_20261019", str(ADAPTER.RUN_ROOT))
        self.assertIn("eval_v2", str(ADAPTER.STATUS_ROOT))
        self.assertIn("TASK89_EVAL_CLAIM.json", str(ADAPTER.CLAIM_PATH))
        self.assertEqual(ADAPTER.EXPECTED_FROZEN_EVAL_MANIFEST_SHA256,
                         "abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4")
        self.assertEqual(ADAPTER.MAX_TRAJECTORIES, 40)
        self.assertEqual(ADAPTER.MAX_MODEL_CALLS, 320)

    def _metadata_view_fixture(self, root: Path):
        source = root / "source"
        view = root / "view"
        source.mkdir()
        view.mkdir()
        rows = []
        for name in ["config.json", *(f"asset-{i:02d}.bin" for i in range(1, 17))]:
            body = b'{"architectures":["FSDPQwen3ForCausalLM"]}' if name == "config.json" else f"payload:{name}".encode()
            path = source / name
            path.write_bytes(body)
            rows.append({"path": name, "size_bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()})
            if name == "config.json":
                target = b'{"architectures":["Qwen3ForCausalLM"]}'
                (view / name).write_bytes(target)
                view_sha = hashlib.sha256(target).hexdigest()
            else:
                os.symlink(path, view / name)
        tree_sha = "a" * 64
        attestation = {
            "status": "TASK88_M3_METADATA_VIEW_PASS_NO_MODEL_LOAD",
            "source_root": str(source),
            "target_root": str(view),
            "source_tree_sha256": tree_sha,
            "target_config_sha256": view_sha,
            "changed_config_fields": ["architectures"],
            "target_architectures": ["Qwen3ForCausalLM"],
            "model_loads": 0,
            "forward_calls": 0,
            "generation_requests": 0,
            "optimizer_updates": 0,
            "cuda_initialized": False,
            "source_file_inventory": rows,
        }
        return source, view, attestation, rows, tree_sha, rows[0]["sha256"], view_sha

    def test_exact_attested_metadata_view_symlinks_pass(self):
        with tempfile.TemporaryDirectory() as directory:
            source, view, attestation, rows, tree_sha, source_config_sha, view_config_sha = self._metadata_view_fixture(Path(directory))
            with patch.object(ADAPTER, "TASK89_BASE_M3_SOURCE_CONFIG_SHA256", source_config_sha):
                result = ADAPTER.validate_task89_m3_metadata_view(
                    source_root=source, view_root=view, attestation=attestation,
                    source_rows=rows, source_tree_sha256=tree_sha,
                    expected_source_tree_sha256=tree_sha,
                    expected_view_config_sha256=view_config_sha,
                )
            self.assertEqual(result["verified_exact_source_symlinks"], 16)
            self.assertEqual(result["source_file_count"], 17)

    def test_symlink_to_same_bytes_at_unapproved_path_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, view, attestation, rows, tree_sha, source_config_sha, view_config_sha = self._metadata_view_fixture(root)
            first = view / "asset-01.bin"
            first.unlink()
            external = root / "same-bytes.bin"
            external.write_bytes((source / "asset-01.bin").read_bytes())
            os.symlink(external, first)
            with patch.object(ADAPTER, "TASK89_BASE_M3_SOURCE_CONFIG_SHA256", source_config_sha):
                with self.assertRaises(ADAPTER.M3EvalError):
                    ADAPTER.validate_task89_m3_metadata_view(
                        source_root=source, view_root=view, attestation=attestation,
                        source_rows=rows, source_tree_sha256=tree_sha,
                        expected_source_tree_sha256=tree_sha,
                        expected_view_config_sha256=view_config_sha,
                    )

    def test_non_architecture_view_config_change_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            source, view, attestation, rows, tree_sha, source_config_sha, _ = self._metadata_view_fixture(Path(directory))
            attestation["target_config_sha256"] = "0" * 64
            with patch.object(ADAPTER, "TASK89_BASE_M3_SOURCE_CONFIG_SHA256", source_config_sha):
                with self.assertRaises(ADAPTER.M3EvalError):
                    ADAPTER.validate_task89_m3_metadata_view(
                        source_root=source, view_root=view, attestation=attestation,
                        source_rows=rows, source_tree_sha256=tree_sha,
                        expected_source_tree_sha256=tree_sha,
                        expected_view_config_sha256="0" * 64,
                    )


if __name__ == "__main__":
    unittest.main()

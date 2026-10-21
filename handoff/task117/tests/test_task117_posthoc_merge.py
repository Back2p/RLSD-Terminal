from __future__ import annotations

import json
import hashlib
import os
from pathlib import Path
import tempfile
import unittest

from handoff.task117.runtime import task117_posthoc_merge as merge


class Task117PosthocMergeTests(unittest.TestCase):
    def test_inventory_uses_frozen_canonical_sorted_json_identity(self):
        with tempfile.TemporaryDirectory(prefix="task117-tree-identity-") as temporary:
            root = Path(temporary)
            (root / "b.txt").write_bytes(b"second")
            (root / "a.txt").write_bytes(b"first")
            tree_sha, rows = merge.inventory(root)
            canonical = json.dumps(
                rows, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
            ).encode("utf-8")
            self.assertEqual(tree_sha, hashlib.sha256(canonical).hexdigest())
            self.assertEqual([row["path"] for row in rows], ["a.txt", "b.txt"])

    def test_posthoc_contract_accepts_only_task116_candidate_without_old_success(self):
        record = {
            "schema": "TASK116_POSTHOC_ADAPTER_VERDICT_V1",
            "verdict": "ARTIFACT_CANDIDATE_VERIFIED",
            "task115_status": "FAILED / ONE_SHOT_CONSUMED",
            "checks": {"original_sft_only_completion_receipt": "ABSENT"},
            "downstream_authorized": {
                "merge": False, "grpo": False, "dev40_or_other_evaluation": False,
            },
            "artifact": {
                "tree_sha256": merge.ADAPTER_TREE_SHA256,
                "safetensors_sha256": merge.ADAPTER_WEIGHTS_SHA256,
            },
        }
        merge.validate_posthoc_verdict_record(record)

        bad = json.loads(json.dumps(record))
        bad["task115_status"] = "SFT_ONLY_COMPLETE"
        with self.assertRaisesRegex(RuntimeError, "preserve Task115's failed"):
            merge.validate_posthoc_verdict_record(bad)

        bad = json.loads(json.dumps(record))
        bad["downstream_authorized"]["merge"] = True
        with self.assertRaisesRegex(RuntimeError, "must not be treated as downstream authorization"):
            merge.validate_posthoc_verdict_record(bad)

    def test_existing_output_paths_are_rejected_without_overwrite(self):
        with tempfile.TemporaryDirectory(prefix="task117-existing-path-") as temporary:
            occupied = Path(temporary) / "output"
            occupied.mkdir()
            sentinel = occupied / "keep.txt"
            sentinel.write_text("preserve", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                merge.require_absent_paths((occupied,))
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "preserve")

    def test_actual_peft_safe_merge_saves_and_reloads_tiny_qwen3_on_cpu(self):
        import torch
        from peft import LoraConfig, get_peft_model
        from transformers import AutoModelForCausalLM, Qwen3Config, Qwen3ForCausalLM

        if os.environ.get("CUDA_VISIBLE_DEVICES") != "":
            self.skipTest("run this CPU-only test with CUDA_VISIBLE_DEVICES empty")
        self.assertFalse(torch.cuda.is_initialized())
        self.assertFalse(torch.cuda.is_available())

        with tempfile.TemporaryDirectory(prefix="task117-tiny-qwen3-merge-") as temporary:
            root = Path(temporary)
            base_root = root / "base"
            adapter_root = root / "adapter"
            merged_root = root / "merged"
            base_root.mkdir()
            adapter_root.mkdir()

            config = Qwen3Config(
                vocab_size=64,
                hidden_size=32,
                intermediate_size=64,
                num_hidden_layers=2,
                num_attention_heads=4,
                num_key_value_heads=2,
                head_dim=8,
                max_position_embeddings=128,
                use_cache=False,
            )
            torch.manual_seed(117)
            base = Qwen3ForCausalLM(config).to("cpu")
            base.save_pretrained(base_root, safe_serialization=True)
            base_before_sha, _ = merge.inventory(base_root)

            peft_model = get_peft_model(base, LoraConfig(
                r=2,
                lora_alpha=4,
                lora_dropout=0.0,
                target_modules=list(merge.LORA_TARGETS),
                task_type="CAUSAL_LM",
                bias="none",
            ))
            peft_model.peft_config["default"].base_model_name_or_path = str(base_root)
            with torch.no_grad():
                for name, parameter in peft_model.named_parameters():
                    if "lora_B" in name:
                        parameter.fill_(0.02)
            peft_model.save_pretrained(adapter_root, safe_serialization=True)
            adapter_before_sha, _ = merge.inventory(adapter_root)
            del peft_model, base

            base_for_merge = AutoModelForCausalLM.from_pretrained(
                str(base_root), local_files_only=True, trust_remote_code=False,
                torch_dtype=torch.float32, device_map={"": "cpu"},
            )
            merged, delta = merge.merge_loaded_model_cpu(base_for_merge, adapter_root)
            self.assertEqual(delta["target_weight_tensors_checked"], 8)
            self.assertGreater(delta["target_weight_tensors_changed"], 0)
            self.assertGreater(delta["target_weight_elements_changed"], 0)
            self.assertTrue(all(parameter.device.type == "cpu" for parameter in merged.parameters()))

            merged.save_pretrained(merged_root, safe_serialization=True)
            tensor_audit = merge.validate_safetensors_tree(merged_root)
            self.assertEqual(tensor_audit["status"], "PASS")
            reloaded = AutoModelForCausalLM.from_pretrained(
                str(merged_root), local_files_only=True, trust_remote_code=False,
                torch_dtype=torch.float32, device_map={"": "cpu"},
            )
            self.assertEqual(reloaded.config.model_type, "qwen3")
            self.assertTrue(all(parameter.device.type == "cpu" for parameter in reloaded.parameters()))
            self.assertFalse(torch.cuda.is_initialized())
            self.assertFalse(torch.cuda.is_available())

            base_after_sha, _ = merge.inventory(base_root)
            adapter_after_sha, _ = merge.inventory(adapter_root)
            merged_sha, _ = merge.inventory(merged_root)
            self.assertEqual(base_before_sha, base_after_sha)
            self.assertEqual(adapter_before_sha, adapter_after_sha)
            self.assertNotEqual(merged_sha, base_before_sha)
            # Intentionally no model forward, generation, or evaluation call.


if __name__ == "__main__":
    unittest.main()

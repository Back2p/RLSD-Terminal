from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import task04_v5_endpoint_recovery_launcher as launcher
import task04_v5_build_compatibility_copy as compatibility_builder


class RecoveryLauncherTests(unittest.TestCase):
    def test_runtime_builder_uses_the_frozen_bundle_script_path(self) -> None:
        self.assertEqual(
            launcher.RUNTIME_ENV_SOURCE.relative_to(launcher.BUNDLE_ROOT),
            Path("scripts/formal_v23/task04_lr_low_recovery171_runtime_env.py"),
        )
        self.assertEqual(
            launcher.RUNTIME_ENV_CONTRACT.relative_to(launcher.BUNDLE_ROOT),
            Path("docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/manifests/task04_lr_low_recovery171_runtime_environment_diff.json"),
        )

    def test_config_compatibility_changes_only_architecture(self) -> None:
        source = {"model_type": "qwen3", "architectures": ["FSDPQwen3ForCausalLM"], "vocab_size": 151936}
        target = {"model_type": "qwen3", "architectures": ["Qwen3ForCausalLM"], "vocab_size": 151936}
        launcher.verify_config_architecture_only(source, target)

    def test_config_compatibility_rejects_other_change(self) -> None:
        source = {"model_type": "qwen3", "architectures": ["FSDPQwen3ForCausalLM"], "vocab_size": 151936}
        target = {"model_type": "qwen3", "architectures": ["Qwen3ForCausalLM"], "vocab_size": 151935}
        with self.assertRaisesRegex(RuntimeError, "beyond the allowlisted architectures"):
            launcher.verify_config_architecture_only(source, target)

    def test_copy_builder_changes_only_architecture(self) -> None:
        source = {"model_type": "qwen3", "architectures": ["FSDPQwen3ForCausalLM"], "vocab_size": 151936}
        self.assertEqual(
            compatibility_builder.transform_config(source),
            {"model_type": "qwen3", "architectures": ["Qwen3ForCausalLM"], "vocab_size": 151936},
        )
        self.assertEqual(source["architectures"], ["FSDPQwen3ForCausalLM"])

    def test_only_preflight_and_one_low_endpoint_command_exist(self) -> None:
        self.assertEqual(
            launcher.command("preflight"),
            [str(launcher.PINNED_PYTHON), str(launcher.RECOVERY_WRAPPER), "--condition", launcher.CONDITION, "--preflight-only"],
        )
        self.assertEqual(
            launcher.command("run-eval"),
            [str(launcher.PINNED_PYTHON), str(launcher.RECOVERY_WRAPPER), "--condition", launcher.CONDITION, "--run-eval"],
        )
        with self.assertRaises(ValueError):
            launcher.command("train")
        with self.assertRaises(ValueError):
            launcher.command("high")

    def test_exclusive_json_write_refuses_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "claim.json"
            launcher.write_exclusive_json(path, {"status": "ENDPOINT_EVAL_CLAIM"})
            self.assertEqual(json.loads(path.read_text()), {"status": "ENDPOINT_EVAL_CLAIM"})
            with self.assertRaises(FileExistsError):
                launcher.write_exclusive_json(path, {"status": "second"})

    def test_auth_contract_rejects_training_or_high_scope(self) -> None:
        inputs = {"binding_hashes": {"input_manifest_sha256": "input", "preflight_attestation_sha256": "preflight"}}
        flags = {
            "training": False, "training_rollouts": False, "optimizer_updates": False,
            "critic": False, "teacher": False, "resume": False, "training_dispatch": False,
            "high": False, "retry": False, "blind": False, "terminal_bench": False,
        }
        auth = {
            "schema": "TASK04_V5_U10_ENDPOINT_RECOVERY_AUTH_V1",
            "status": "TASK04_V5_U10_ENDPOINT_RECOVERY_AUTHORIZED",
            "condition": launcher.CONDITION,
            "scope": "one_frozen_endpoint_evaluation_only",
            "forbidden_or_zero": flags,
            "budget": {"canonical_trajectories": 40, "horizon_turns": 8, "endpoint_evaluations": 1},
            "paths": {"model": str(launcher.COMPAT_POLICY), "endpoint_root": str(launcher.ENDPOINT_ROOT)},
            "binding_hashes": {"input_manifest_sha256": "input", "preflight_attestation_sha256": "preflight"},
        }
        launcher.validate_authorization(
            auth, raw_sha="raw", canonical_sha="canonical", inputs=inputs,
            input_manifest_sha256="input", preflight_attestation_sha256="preflight",
        )
        auth["forbidden_or_zero"]["training"] = True
        with self.assertRaisesRegex(RuntimeError, "widens endpoint-only scope"):
            launcher.validate_authorization(
                auth, raw_sha="raw", canonical_sha="canonical", inputs=inputs,
                input_manifest_sha256="input", preflight_attestation_sha256="preflight",
            )

    def test_canonical_digest_is_order_independent(self) -> None:
        self.assertEqual(launcher.canonical_sha256({"a": 1, "b": 2}), launcher.canonical_sha256({"b": 2, "a": 1}))

    def test_inventory_rejects_unexpected_files_and_symlinks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source"
            target = Path(tmp) / "target"
            source.mkdir()
            target.mkdir()
            rows = []
            for i in range(17):
                name = f"f{i:02d}"
                data = f"data-{i}".encode()
                (source / name).write_bytes(data)
                (target / name).write_bytes(data)
                rows.append({"path": name, "bytes": len(data), "sha256": launcher.sha256_bytes(data)})
            inventory = {"files": rows}
            self.assertEqual(launcher.verify_file_inventory(inventory, source, target, "unused")["file_count"], 17)
            (target / "extra").write_text("unexpected")
            with self.assertRaisesRegex(RuntimeError, "file set differs"):
                launcher.verify_file_inventory(inventory, source, target, "unused")

    def test_inventory_rejects_symlinked_export_entry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source"
            target = Path(tmp) / "target"
            source.mkdir()
            target.mkdir()
            rows = []
            for i in range(17):
                name = f"f{i:02d}"
                data = f"data-{i}".encode()
                (source / name).write_bytes(data)
                if i == 0:
                    link_target = Path(tmp) / "outside"
                    link_target.write_bytes(data)
                    os.symlink(link_target, target / name)
                else:
                    (target / name).write_bytes(data)
                rows.append({"path": name, "bytes": len(data), "sha256": launcher.sha256_bytes(data)})
            with self.assertRaisesRegex(RuntimeError, "symlinks are forbidden"):
                launcher.verify_file_inventory({"files": rows}, source, target, "unused")


if __name__ == "__main__":
    unittest.main()

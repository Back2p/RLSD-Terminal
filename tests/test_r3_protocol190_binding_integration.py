from __future__ import annotations

from contextlib import ExitStack, contextmanager
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
DATA_EVIDENCE = ROOT / "docs/evidence/r3_text_reconstructed_20261002"
EXPECTED_SOURCE_KEYS = {
    "materializer",
    "selective_logits",
    "run_root_claim",
    "trainer",
    "serializer",
    "provenance_validator",
    "endpoint_wrapper",
    "job_supervisor",
    "protocol190_document",
    "protocol190_executor",
}


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load module: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_json(path: Path, value: dict) -> bytes:
    raw = (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
    path.write_bytes(raw)
    return raw


@contextmanager
def frozen_fixture():
    scripts = ROOT / "scripts"
    source_paths = (scripts, ROOT / "src")
    for path in reversed(source_paths):
        sys.path.insert(0, str(path))
    try:
        trainer = load_module("r3_train_sft_binding_integration", scripts / "r3_train_sft.py")
        executor = load_module("r3_protocol190_executor_binding_integration", scripts / "r3_protocol190_executor.py")
    finally:
        for path in source_paths:
            sys.path.remove(str(path))

    temporary = tempfile.TemporaryDirectory()
    root = Path(temporary.name)
    data = root / "data"
    status = root / "status"
    data.mkdir()
    status.mkdir()

    copied = {
        "training_manifest.json": DATA_EVIDENCE / "training_data/data/training_manifest.json",
        "selected19_sft.jsonl": DATA_EVIDENCE / "training_data/data/selected19_sft.jsonl",
        "model_inventory.json": DATA_EVIDENCE / "manifests/qwen3_8b_model_inventory.json",
        "endpoint_manifest.json": DATA_EVIDENCE / "manifests/paired_n20_endpoint_manifest.json",
    }
    for name, source in copied.items():
        (data / name).write_bytes(source.read_bytes())
    manifest = json.loads((data / "training_manifest.json").read_text(encoding="utf-8"))
    actual_training_manifest_sha = hashlib.sha256((data / "training_manifest.json").read_bytes()).hexdigest()
    actual_jsonl_sha = hashlib.sha256((data / "selected19_sft.jsonl").read_bytes()).hexdigest()
    actual_inventory_sha = hashlib.sha256((data / "model_inventory.json").read_bytes()).hexdigest()
    actual_endpoint_manifest_sha = hashlib.sha256((data / "endpoint_manifest.json").read_bytes()).hexdigest()
    legacy = data / "legacy_protocol187.json"
    legacy.write_bytes(b"immutable Protocol187 fixture\n")
    legacy_sha = hashlib.sha256(legacy.read_bytes()).hexdigest()

    run_root = root / "training-run"
    endpoint_root = root / "endpoint-run"
    auth_path = status / "authorization.json"
    binding_path = status / "execution-binding.json"
    sidecar_path = data / "execution_manifest_protocol190.json"
    runtime = {
        "python_executable": "/frozen/python",
        "python_prefix": "/frozen/prefix",
        "python_version": "3.12.14",
        "packages": {"torch": "pinned-fixture"},
    }
    patch_stack = ExitStack()

    trainer_patches = {
        "PROJECT_ROOT": ROOT,
        "DATA_DIR": data,
        "MODEL_DIR": Path("/frozen/Qwen3-8B"),
        "RUN_DIR": run_root,
        "MANIFEST": data / "training_manifest.json",
        "JSONL": data / "selected19_sft.jsonl",
        "MODEL_INVENTORY": data / "model_inventory.json",
        "LEGACY_PROTOCOL187_EXECUTION_MANIFEST": legacy,
        "PROTOCOL190_EXECUTION_MANIFEST": sidecar_path,
        "PROTOCOL190_AUTHORIZATION": auth_path,
        "PREFLIGHT": status / "training_preflight.json",
        "SFT_ENDPOINT_RUN": endpoint_root,
        "ENDPOINT_MANIFEST": data / "endpoint_manifest.json",
    }
    for name, value in trainer_patches.items():
        patch_stack.enter_context(patch.object(trainer, name, value))
    patch_stack.enter_context(patch.object(trainer, "EXPECTED_PROTOCOL187_EXECUTION_MANIFEST_SHA256", legacy_sha))
    patch_stack.enter_context(patch.object(trainer, "runtime_identity", lambda: runtime))

    executor_patches = {
        "REPO_ROOT": ROOT,
        "DATA_DIR": data,
        "STATUS_ROOT": status,
        "RUN_ROOT": run_root,
        "ENDPOINT_ROOT": endpoint_root,
        "EXECUTION_BINDING": binding_path,
        "AUTHORIZATION": auth_path,
        "BASE_COMMIT": manifest["r3_execution_commit"],
        "EXPECTED_TRAIN_MANIFEST": actual_training_manifest_sha,
        "EXPECTED_TRAIN_JSONL": actual_jsonl_sha,
        "EXPECTED_MODEL_INVENTORY": actual_inventory_sha,
        "EXPECTED_ENDPOINT_MANIFEST": actual_endpoint_manifest_sha,
        "EXPECTED_PROTOCOL187_BINDING": legacy_sha,
    }
    for name, value in executor_patches.items():
        patch_stack.enter_context(patch.object(executor, name, value))

    sources = trainer.execution_source_hashes()
    if set(sources) != EXPECTED_SOURCE_KEYS:
        patch_stack.close()
        temporary.cleanup()
        raise AssertionError(f"canonical source map keys differ: {sorted(sources)}")
    if any(len(value) != 64 for value in sources.values()):
        patch_stack.close()
        temporary.cleanup()
        raise AssertionError("source map contains a non-SHA256 digest")

    auth = {
        "status": "R3_PROTOCOL190_MODEL_CALL_AUTHORIZED",
        "protocol": "Protocol190",
        "scope": "one_fresh_selected19_sft_and_one_frozen_40_key_endpoint",
        "base_commit": manifest["r3_execution_commit"],
        "training_config": trainer.TRAINING_CONFIG,
        "training_manifest_sha256": actual_training_manifest_sha,
        "training_jsonl_sha256": actual_jsonl_sha,
        "model_inventory_sha256": actual_inventory_sha,
        "model_config_sha256": trainer.EXPECTED_MODEL_CONFIG_SHA256,
        "endpoint_manifest_sha256": actual_endpoint_manifest_sha,
        "legacy_protocol187_execution_manifest_sha256": legacy_sha,
        "base_endpoint_evidence_sha256": trainer.EXPECTED_BASE_ENDPOINT_EVIDENCE_SHA256,
        "runtime_identity": runtime,
        "source_bindings": sources,
        "training_run_root": str(run_root),
        "endpoint_run_root": str(endpoint_root),
        "status_root": str(status),
        "one_shot": {"training_dispatches": 1, "endpoint_dispatches": 1, "resume": False, "retry": False},
        "forbidden": ["TASK04", "R4", "extra_seed", "blind", "Terminal-Bench", "credit_experiments", "cleanup"],
    }
    auth_bytes = write_json(auth_path, auth)
    binding = {
        "status": "R3_PROTOCOL190_EXECUTION_BINDING_FROZEN",
        "protocol": "Protocol190",
        "base_commit": manifest["r3_execution_commit"],
        "r3_execution_commit": manifest["r3_execution_commit"],
        "legacy_protocol187_execution_manifest_sha256": legacy_sha,
        "original_training_manifest_sha256": actual_training_manifest_sha,
        "training_jsonl_sha256": actual_jsonl_sha,
        "model_inventory_sha256": actual_inventory_sha,
        "model_config_sha256": trainer.EXPECTED_MODEL_CONFIG_SHA256,
        "endpoint_manifest_sha256": actual_endpoint_manifest_sha,
        "base_endpoint_evidence_sha256": trainer.EXPECTED_BASE_ENDPOINT_EVIDENCE_SHA256,
        "training_run_root": str(run_root),
        "endpoint_run_root": str(endpoint_root),
        "status_root": str(status),
        "model_path": str(trainer.MODEL_DIR),
        "training_config": trainer.TRAINING_CONFIG,
        "runtime_identity": runtime,
        "execution_source_sha256": sources,
        "authorization_sha256": hashlib.sha256(auth_bytes).hexdigest(),
    }
    binding_bytes = write_json(binding_path, binding)
    sidecar_path.write_bytes(binding_bytes)

    try:
        yield types.SimpleNamespace(
            trainer=trainer,
            executor=executor,
            binding=binding,
            authorization=auth,
            binding_path=binding_path,
            auth_path=auth_path,
            sidecar_path=sidecar_path,
            data=data,
            status=status,
            manifest=manifest,
            actual_training_manifest_sha=actual_training_manifest_sha,
        )
    finally:
        patch_stack.close()
        temporary.cleanup()


class Protocol190BindingIntegrationTests(unittest.TestCase):
    def test_consumed_binding_authorization_match_immutable_execution_revision(self):
        with frozen_fixture() as fixture:
            status = DATA_EVIDENCE / "status/protocol190_20261005"
            binding_path = status / "execution_manifest_protocol190.json"
            authorization_path = status / "R3_PROTOCOL190_MODEL_CALL_AUTHORIZED.json"
            binding = json.loads(binding_path.read_text(encoding="utf-8"))
            authorization = json.loads(authorization_path.read_text(encoding="utf-8"))
            # The consumed authorization stays immutable when repair candidates
            # change current source. Verify every bound byte at its executed seal.
            executed_revision = "2d1ec91a6582a3bdf1fd969f475325e598ace7f7"
            source_paths = {
                "materializer": "scripts/r3_materialize_sft_data.py",
                "selective_logits": "scripts/r3_sft_selective_logits.py",
                "run_root_claim": "scripts/r3_sft_run_root.py",
                "trainer": "scripts/r3_train_sft.py",
                "serializer": "src/terminal_rlsd/r3_sft.py",
                "provenance_validator": "src/terminal_rlsd/provenance.py",
                "endpoint_wrapper": "scripts/r3_eval_endpoint.py",
                "job_supervisor": "scripts/r3_sft_job_supervisor.py",
                "protocol190_document": "docs/190_R3_SELECTED19_SFT_AND_PAIRED_ENDPOINT.md",
                "protocol190_executor": "scripts/r3_protocol190_executor.py",
            }
            expected_sources = {
                key: hashlib.sha256(subprocess.run(
                    ["git", "show", f"{executed_revision}:{path}"],
                    cwd=ROOT, check=True, capture_output=True,
                ).stdout).hexdigest()
                for key, path in source_paths.items()
            }
            manifest_path = DATA_EVIDENCE / "training_data/data/training_manifest.json"
            actual_manifest_sha = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
            actual_auth_sha = hashlib.sha256(authorization_path.read_bytes()).hexdigest()

            self.assertEqual(len(actual_manifest_sha), 64)
            self.assertEqual(binding["original_training_manifest_sha256"], actual_manifest_sha)
            self.assertEqual(authorization["training_manifest_sha256"], actual_manifest_sha)
            self.assertEqual(binding["execution_source_sha256"], expected_sources)
            self.assertEqual(authorization["source_bindings"], expected_sources)
            self.assertEqual(binding["authorization_sha256"], actual_auth_sha)

    def test_executor_and_trainer_accept_same_real_ten_source_binding(self):
        with frozen_fixture() as fixture:
            self.assertEqual(fixture.binding["original_training_manifest_sha256"], fixture.actual_training_manifest_sha)
            self.assertEqual(fixture.executor.source_bindings(fixture.trainer), fixture.trainer.execution_source_hashes())
            loaded = fixture.trainer.load_protocol190_execution_binding(fixture.manifest)
            validated, auth = fixture.executor.validate_binding_and_authorization(fixture.trainer)
            self.assertEqual(loaded, fixture.binding)
            self.assertEqual(validated, fixture.binding)
            self.assertEqual(auth, fixture.authorization)

    def test_trainer_loader_rejects_manifest_digest_typo(self):
        with frozen_fixture() as fixture:
            corrupted = dict(fixture.binding)
            corrupted["original_training_manifest_sha256"] = corrupted["original_training_manifest_sha256"][:-1] + "0"
            raw = write_json(fixture.binding_path, corrupted)
            fixture.sidecar_path.write_bytes(raw)
            with self.assertRaisesRegex(RuntimeError, "execution binding differs"):
                fixture.trainer.load_protocol190_execution_binding(fixture.manifest)

    def test_trainer_loader_rejects_extra_source_binding(self):
        with frozen_fixture() as fixture:
            corrupted = dict(fixture.binding)
            corrupted["execution_source_sha256"] = dict(corrupted["execution_source_sha256"], unrecognized="f" * 64)
            raw = write_json(fixture.binding_path, corrupted)
            fixture.sidecar_path.write_bytes(raw)
            with self.assertRaisesRegex(RuntimeError, "execution binding differs"):
                fixture.trainer.load_protocol190_execution_binding(fixture.manifest)

    def test_executor_validator_rejects_source_map_divergence(self):
        with frozen_fixture() as fixture:
            corrupted_auth = dict(fixture.authorization)
            corrupted_auth["source_bindings"] = dict(corrupted_auth["source_bindings"], stale="e" * 64)
            auth_bytes = write_json(fixture.auth_path, corrupted_auth)
            corrupted_binding = dict(fixture.binding)
            corrupted_binding["execution_source_sha256"] = corrupted_auth["source_bindings"]
            corrupted_binding["authorization_sha256"] = hashlib.sha256(auth_bytes).hexdigest()
            binding_bytes = write_json(fixture.binding_path, corrupted_binding)
            fixture.sidecar_path.write_bytes(binding_bytes)
            with self.assertRaisesRegex(RuntimeError, "execution binding differs"):
                fixture.executor.validate_binding_and_authorization(fixture.trainer)


if __name__ == "__main__":
    unittest.main()

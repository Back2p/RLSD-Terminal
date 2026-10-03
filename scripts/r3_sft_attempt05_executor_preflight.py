#!/usr/bin/env python3
"""CPU-only regression checks for Protocol187 dispatch/runtime boundaries."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys
import tempfile
from typing import Any


ROOT = Path(__file__).resolve().parents[1]


def load_module(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot import test target: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check_wrapped_classmethod(*, inherited: bool, callback_raises: bool) -> dict[str, Any]:
    class BaseLoader:
        call_log: list[tuple[str, str]] = []

        @classmethod
        def from_pretrained(cls, token: str) -> tuple[str, str]:
            result = (cls.__name__, token)
            cls.call_log.append(result)
            return result

    class LocalLoader(BaseLoader):
        pass

    if inherited:
        owner = LocalLoader
        had_local_before = "from_pretrained" in owner.__dict__
        if had_local_before:
            raise AssertionError("counterexample unexpectedly has a local descriptor")
    else:
        owner = BaseLoader
        had_local_before = "from_pretrained" in owner.__dict__
        if not had_local_before:
            raise AssertionError("local descriptor case lacks its original classmethod")

    executor = load_module("r3_attempt05_executor_under_test", ROOT / "scripts/r3_sft_attempt05_executor.py")
    wrapped_calls = 0

    def factory(captured_original: Any) -> Any:
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            nonlocal wrapped_calls
            wrapped_calls += 1
            return captured_original(*args, **kwargs)

        return wrapper

    def callback() -> Any:
        if callback_raises:
            owner.from_pretrained("synthetic")
            raise LookupError("synthetic callback failure")
        return owner.from_pretrained("synthetic")

    if callback_raises:
        try:
            executor.call_with_wrapped_static_method(owner, "from_pretrained", factory, callback)
        except LookupError:
            pass
        else:
            raise AssertionError("callback exception was not preserved")
        observed = None
    else:
        observed = executor.call_with_wrapped_static_method(owner, "from_pretrained", factory, callback)

    calls_during_callback = len(BaseLoader.call_log)
    if wrapped_calls != 1:
        raise AssertionError("captured loader wrapper was not invoked exactly once")
    if calls_during_callback != 1:
        raise AssertionError("captured original classmethod was not invoked exactly once")
    if ("from_pretrained" in owner.__dict__) != had_local_before:
        raise AssertionError("temporary override did not restore local/inherited descriptor state")
    after = owner.from_pretrained("after-restore")
    if after != (owner.__name__, "after-restore"):
        raise AssertionError("restored classmethod does not bind the requested subclass")

    return {
        "inherited_descriptor": inherited,
        "callback_raises": callback_raises,
        "wrapped_calls_during_callback": wrapped_calls,
        "captured_loader_calls_during_callback": calls_during_callback,
        "restored_descriptor_verified": True,
        "callback_result": observed,
    }


def check_supervisor_rejects_symlink_before_resolve() -> dict[str, Any]:
    supervisor = load_module("r3_attempt05_job_supervisor_under_test", ROOT / "scripts/r3_sft_job_supervisor.py")
    with tempfile.TemporaryDirectory(prefix="r3_attempt05_symlink_preflight_") as temp:
        root = Path(temp)
        real_claim = root / "real-claim.json"
        real_claim.write_text("{}\n", encoding="utf-8")
        symlink_claim = root / "claim-link.json"
        symlink_claim.symlink_to(real_claim)
        real_dir = root / "real-dir"
        real_dir.mkdir()
        (real_dir / "claim.json").write_text("{}\n", encoding="utf-8")
        symlink_dir = root / "dir-link"
        symlink_dir.symlink_to(real_dir, target_is_directory=True)
        rejected_paths = 0
        try:
            supervisor.run_claimed_job(symlink_claim, ROOT / "scripts/r3_sft_job_supervisor.py")
        except RuntimeError as exc:
            if "must not be a symlink" not in str(exc):
                raise
            rejected_paths += 1
        else:
            raise AssertionError("supervisor accepted a symlink claim path")
        try:
            supervisor.run_claimed_job(symlink_dir / "claim.json", ROOT / "scripts/r3_sft_job_supervisor.py")
        except RuntimeError as exc:
            if "must not be a symlink" not in str(exc):
                raise
            rejected_paths += 1
        else:
            raise AssertionError("supervisor accepted a claim under a symlink directory")
    if rejected_paths != 2:
        raise AssertionError(f"expected both symlink claims to be rejected, got {rejected_paths}")
    return {
        "claim_symlink_and_parent_symlink_rejected_before_resolve": True,
        "rejected_paths": rejected_paths,
        "child_process_started": False,
    }


def check_protocol187_frozen_input_binding() -> dict[str, Any]:
    generator = load_module(
        "r3_attempt05_manifest_under_test", ROOT / "scripts/r3_sft_attempt05_manifest.py"
    )
    binding = generator.build_binding()
    if (
        binding.get("status") != "R3_PROTOCOL187_EXECUTION_BINDING_FROZEN"
        or binding.get("original_training_manifest_sha256")
        != generator.EXPECTED_ORIGINAL_MANIFEST_SHA256
        or binding.get("training_jsonl_sha256") != generator.EXPECTED_JSONL_SHA256
        or binding.get("model_inventory_sha256") != generator.EXPECTED_MODEL_INVENTORY_SHA256
        or binding.get("endpoint_manifest_sha256") != generator.EXPECTED_ENDPOINT_MANIFEST_SHA256
        or binding.get("base_endpoint_evidence_sha256")
        != generator.EXPECTED_BASE_ENDPOINT_EVIDENCE_SHA256
        or binding.get("generation_calls") != 0
        or binding.get("optimizer_updates") != 0
        or binding.get("endpoint_trajectories") != 0
    ):
        raise AssertionError("Protocol187 execution binding differs from the frozen identities")

    original_manifest = generator.SOURCE_MANIFEST
    with tempfile.TemporaryDirectory(prefix="r3_attempt05_manifest_symlink_") as temp:
        root = Path(temp)
        actual = root / "actual.json"
        actual.write_text("{}\n", encoding="utf-8")
        alias = root / "manifest-link.json"
        alias.symlink_to(actual)
        generator.SOURCE_MANIFEST = alias
        try:
            generator.build_binding()
        except RuntimeError as exc:
            if "regular non-symlink file" not in str(exc):
                raise
        else:
            raise AssertionError("Protocol187 binding generator accepted a symlinked frozen input")
        finally:
            generator.SOURCE_MANIFEST = original_manifest
    return {
        "status": "R3_PROTOCOL187_INPUT_BINDING_PASS",
        "frozen_input_hashes_verified": 8,
        "base_endpoint_result": "22/40",
        "symlinked_frozen_input_rejected": True,
        "generation_calls": 0,
        "optimizer_updates": 0,
        "endpoint_trajectories": 0,
    }


def check_executor_base_endpoint_binding_is_defined_and_exercised() -> dict[str, Any]:
    executor = load_module(
        "r3_attempt05_base_endpoint_binding_under_test",
        ROOT / "scripts/r3_sft_attempt05_executor.py",
    )
    manifest = load_module(
        "r3_attempt05_base_endpoint_manifest_under_test",
        ROOT / "scripts/r3_sft_attempt05_manifest.py",
    )
    expected = manifest.EXPECTED_BASE_ENDPOINT_EVIDENCE_SHA256
    if executor.EXPECTED_BASE_ENDPOINT_EVIDENCE_SHA256 != expected:
        raise AssertionError("executor BASE endpoint evidence hashes differ from the frozen manifest contract")
    if set(expected) != {"summary", "seal", "trajectories", "assistant_outputs"}:
        raise AssertionError("executor BASE endpoint binding does not cover the four frozen evidence artifacts")

    old_status_dir = executor.STATUS_DIR
    old_sha256_file = executor.sha256_file
    old_verify_frozen_inputs = executor.verify_frozen_inputs
    old_ensure_roots_absent = executor.ensure_attempt05_roots_absent
    with tempfile.TemporaryDirectory(prefix="r3_attempt05_base_binding_") as temp:
        status_dir = Path(temp)
        executor.STATUS_DIR = status_dir
        fake_hashes = {
            "executor": "a" * 64,
            "supervisor": "b" * 64,
            "execution_manifest": "c" * 64,
            "training_manifest": "d" * 64,
            "training_jsonl": "e" * 64,
            "endpoint_manifest": "f" * 64,
            "model_inventory": "0" * 64,
        }

        def fake_sha256_file(path: Path) -> str:
            path = Path(path)
            if path == Path(executor.__file__).resolve():
                return fake_hashes["executor"]
            if path == executor.JOB_SUPERVISOR:
                return fake_hashes["supervisor"]
            if path == executor.EXECUTION_MANIFEST:
                return fake_hashes["execution_manifest"]
            if path == executor.TRAINING_MANIFEST:
                return fake_hashes["training_manifest"]
            if path == executor.TRAINING_JSONL:
                return fake_hashes["training_jsonl"]
            if path == executor.ENDPOINT_MANIFEST:
                return fake_hashes["endpoint_manifest"]
            if path == executor.MODEL_INVENTORY:
                return fake_hashes["model_inventory"]
            return old_sha256_file(path)

        execution_binding = {"synthetic": "protocol187-binding"}
        execution_sources = {"trainer": "synthetic-source-hash"}
        training_config = {"seed": 17, "optimizer": "AdamW"}

        class FakeTrainer:
            TRAINING_CONFIG = training_config

            @staticmethod
            def execution_source_hashes() -> dict[str, str]:
                return execution_sources

        binding = {
            "status": "R3_SFT_ATTEMPT05_PROTOCOL187_MODEL_FREE_PREFLIGHT_PASS",
            "executor_sha256": fake_hashes["executor"],
            "job_supervisor_sha256": fake_hashes["supervisor"],
            "protocol187_execution_manifest_sha256": fake_hashes["execution_manifest"],
            "protocol187_execution_manifest_canonical_sha256": executor.canonical_sha(execution_binding),
            "original_training_manifest_sha256": fake_hashes["training_manifest"],
            "training_jsonl_sha256": fake_hashes["training_jsonl"],
            "endpoint_manifest_sha256": fake_hashes["endpoint_manifest"],
            "base_endpoint_evidence_sha256": expected,
            "model_inventory_sha256": fake_hashes["model_inventory"],
            "execution_source_sha256": execution_sources,
            "training_config": training_config,
            "training_root_absent": True,
            "endpoint_root_absent": True,
        }
        executor.write_new_json(status_dir / "attempt_binding.json", binding)
        executor.sha256_file = fake_sha256_file
        executor.verify_frozen_inputs = lambda _trainer: ({}, [], execution_binding)
        executor.ensure_attempt05_roots_absent = lambda: None
        try:
            _, observed = executor.verify_binding(FakeTrainer())
        finally:
            executor.STATUS_DIR = old_status_dir
            executor.sha256_file = old_sha256_file
            executor.verify_frozen_inputs = old_verify_frozen_inputs
            executor.ensure_attempt05_roots_absent = old_ensure_roots_absent
    if observed.get("base_endpoint_evidence_sha256") != expected:
        raise AssertionError("real verify_binding path did not validate frozen BASE endpoint hashes")
    if executor.STATUS_DIR.name != "status_sft_attempt05_selective_logits_qualification02":
        raise AssertionError("fresh qualification evidence is not isolated from the preserved first preflight")
    return {
        "status": "R3_ATTEMPT05_BASE_ENDPOINT_BINDING_REGRESSION_PASS",
        "verify_binding_path_executed": True,
        "frozen_base_endpoint_artifacts_bound": sorted(expected),
        "prior_qualification_evidence_overwritten": False,
        "model_loads": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
    }


def check_endpoint_completion_seal_binding() -> dict[str, Any]:
    executor = load_module("r3_attempt05_endpoint_seal_under_test", ROOT / "scripts/r3_sft_attempt05_executor.py")
    with tempfile.TemporaryDirectory(prefix="r3_attempt05_endpoint_seal_") as temp:
        root = Path(temp)
        summary_path = root / "summary.json"
        trajectories_path = root / "trajectories.jsonl"
        outputs_path = root / "assistant_outputs.jsonl"
        seal_path = root / "R3_ENDPOINT_SEAL.json"
        trajectories_path.write_bytes(b'{"synthetic": "trajectory"}\n')
        outputs_path.write_bytes(b'{"synthetic": "assistant_output"}\n')
        summary = {
            "status": "R3_SFT_SEED17_FINAL_U15_EVAL_COMPLETE",
            "condition": "R3_SFT_SEED17_FINAL_U15",
            "scope": "R3_TEXT_RECONSTRUCTED_N20_IN_POOL_PAIRED_ENDPOINT",
            "evaluation_manifest_sha256": executor.EXPECTED_ENDPOINT_MANIFEST_SHA256,
            "completed_trajectories": 40,
            "target_trajectories": 40,
            "success_count": 22,
            "success_rate": 0.55,
            "model_calls": 270,
            "parser_failure_count": 20,
            "runtime_failure_count": 0,
            "timeout_count": 0,
            "mean_turns": 2.5,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "blind_evaluation_trajectories": 0,
            "formal_evaluation_trajectories": 0,
            "terminal_bench_trajectories": 0,
        }
        summary_path.write_text(json.dumps(summary, sort_keys=True) + "\n", encoding="utf-8")
        seal = {
            "status": "R3_PAIRED_ENDPOINT_40_OF_40_VALIDATED",
            "condition": summary["condition"],
            "paired_manifest_sha256": executor.EXPECTED_ENDPOINT_MANIFEST_SHA256,
            "summary_sha256": executor.sha256_file(summary_path),
            "trajectories_sha256": executor.sha256_file(trajectories_path),
            "assistant_outputs_sha256": executor.sha256_file(outputs_path),
            "success_count": 22,
            "target_trajectories": 40,
            "model_calls": 270,
            "parser_failure_count": 20,
            "runtime_failure_count": 0,
            "timeout_count": 0,
            "mean_turns": 2.5,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "blind_evaluation_trajectories": 0,
            "formal_evaluation_trajectories": 0,
            "terminal_bench_trajectories": 0,
        }
        seal_path.write_text(json.dumps(seal, sort_keys=True) + "\n", encoding="utf-8")
        observed_seal, observed_summary = executor.validate_endpoint_completion_artifacts(root)
        if observed_seal != seal or observed_summary != summary:
            raise AssertionError("valid synthetic endpoint completion evidence did not round-trip")

        trajectories_path.write_bytes(b'{"synthetic": "tampered"}\n')
        try:
            executor.validate_endpoint_completion_artifacts(root)
        except RuntimeError as exc:
            if "does not bind the exact" not in str(exc):
                raise
        else:
            raise AssertionError("endpoint seal accepted changed trajectory bytes")
        trajectories_path.write_bytes(b'{"synthetic": "trajectory"}\n')

        summary["success_count"] = 23
        summary["success_rate"] = 23 / 40
        summary_path.write_text(json.dumps(summary, sort_keys=True) + "\n", encoding="utf-8")
        try:
            executor.validate_endpoint_completion_artifacts(root)
        except RuntimeError as exc:
            if "does not bind the exact" not in str(exc):
                raise
        else:
            raise AssertionError("endpoint seal accepted a changed summary hash")

        seal["summary_sha256"] = executor.sha256_file(summary_path)
        seal_path.write_text(json.dumps(seal, sort_keys=True) + "\n", encoding="utf-8")
        try:
            executor.validate_endpoint_completion_artifacts(root)
        except RuntimeError as exc:
            if "counts/identity do not agree" not in str(exc):
                raise
        else:
            raise AssertionError("endpoint seal accepted inconsistent summary/seal success counts")

    return {
        "status": "R3_ATTEMPT05_ENDPOINT_COMPLETION_SEAL_BINDING_PASS",
        "valid_synthetic_completion_accepted": True,
        "trajectory_tamper_rejected": True,
        "summary_hash_tamper_rejected": True,
        "summary_seal_count_mismatch_rejected": True,
        "target_model_loaded": False,
        "generation": False,
        "optimizer_updates": 0,
    }


def check_runtime_source_and_evidence_allowlists() -> dict[str, Any]:
    executor = load_module("r3_attempt05_runtime_allowlist_under_test", ROOT / "scripts/r3_sft_attempt05_executor.py")
    expected_status = {
        **executor.APPROVED_RUNTIME_SOURCE_STATUS,
        executor.FROZEN_ENDPOINT_MANIFEST_RELATIVE_PATH: "??",
    }
    with tempfile.TemporaryDirectory(prefix="r3_attempt05_runtime_allowlist_") as temp:
        root = Path(temp)
        manifest_path = root / executor.FROZEN_ENDPOINT_MANIFEST_RELATIVE_PATH
        manifest_path.parent.mkdir(parents=True)
        frozen_bytes = (
            ROOT / executor.FROZEN_ENDPOINT_MANIFEST_RELATIVE_PATH
        ).read_bytes()
        manifest_path.write_bytes(frozen_bytes)
        status_lines = [f"{state} {path}" for path, state in expected_status.items()]
        observed = executor.validate_runtime_worktree_status(root, status_lines)
        if (
            observed.get("status") != "R3_PROTOCOL187_RUNTIME_AND_FROZEN_EVIDENCE_ALLOWLIST_PASS"
            or observed.get("frozen_evidence_sha256") != executor.EXPECTED_FROZEN_ENDPOINT_MANIFEST_SHA256
            or len(observed.get("runtime_source_overlay_paths", [])) != 4
        ):
            raise AssertionError("exact Protocol187 source/evidence allowlist did not pass")

        try:
            executor.validate_runtime_worktree_status(root, status_lines + ["?? scripts/unexpected.py"])
        except RuntimeError as exc:
            if "exact runtime/evidence allowlists" not in str(exc):
                raise
        else:
            raise AssertionError("Protocol187 allowlist accepted an unexpected source path")

        manifest_path.write_bytes(b"tampered\n")
        try:
            executor.validate_runtime_worktree_status(root, status_lines)
        except RuntimeError as exc:
            if "SHA256 mismatch" not in str(exc):
                raise
        else:
            raise AssertionError("Protocol187 evidence allowlist accepted changed manifest bytes")

        manifest_path.unlink()
        manifest_path.symlink_to(ROOT / executor.FROZEN_ENDPOINT_MANIFEST_RELATIVE_PATH)
        try:
            executor.validate_runtime_worktree_status(root, status_lines)
        except RuntimeError as exc:
            if "missing or unsafe" not in str(exc):
                raise
        else:
            raise AssertionError("Protocol187 evidence allowlist accepted a symlinked manifest")

    return {
        "status": "R3_ATTEMPT05_RUNTIME_EVIDENCE_ALLOWLIST_PASS",
        "runtime_source_overlay_count": 4,
        "frozen_evidence_materialization_count": 1,
        "unexpected_path_rejected": True,
        "wrong_hash_rejected": True,
        "symlink_rejected": True,
        "target_model_loaded": False,
        "optimizer_updates": 0,
    }


def main() -> None:
    cases = [
        check_wrapped_classmethod(inherited=False, callback_raises=False),
        check_wrapped_classmethod(inherited=True, callback_raises=False),
        check_wrapped_classmethod(inherited=False, callback_raises=True),
    ]
    symlink = check_supervisor_rejects_symlink_before_resolve()
    input_binding = check_protocol187_frozen_input_binding()
    base_endpoint_binding = check_executor_base_endpoint_binding_is_defined_and_exercised()
    endpoint_seal = check_endpoint_completion_seal_binding()
    allowlists = check_runtime_source_and_evidence_allowlists()
    heavyweight_imports = {
        name: name in sys.modules for name in ("torch", "ray", "vllm", "transformers")
    }
    if any(heavyweight_imports.values()):
        raise RuntimeError(f"model-free executor regression imported model/runtime packages: {heavyweight_imports}")
    print(
        {
            "status": "R3_ATTEMPT05_EXECUTOR_MODEL_FREE_REGRESSION_PASS",
            "cases": cases,
            "supervisor_symlink_case": symlink,
            "input_binding_case": input_binding,
            "base_endpoint_binding_case": base_endpoint_binding,
            "endpoint_completion_seal_case": endpoint_seal,
            "runtime_evidence_allowlist_case": allowlists,
            "heavyweight_imports_after_model_free_tests": heavyweight_imports,
            "target_model_loaded": False,
            "training": False,
            "generation": False,
            "optimizer_updates": 0,
            "endpoint_trajectories": 0,
        }
    )


if __name__ == "__main__":
    main()

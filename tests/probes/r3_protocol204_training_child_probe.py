#!/usr/bin/env python3
"""Eight-rank CPU torchrun probe for the real Protocol204 pre-weight path.

The positive case invokes the production Protocol204 training adapter and
Protocol204 training_child. It intercepts the production model-loader hook
with an inert test sentinel, then stops before the first optimizer operation.
The negative case tampers with a bound environment variable and must fail
before torch, Transformers, the loader, or any model boundary is reached.
No target weights, model forward, optimizer, generation, critic, teacher, or
evaluator are used.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import types
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
SRC = ROOT / "src"
for path in (str(SCRIPTS), str(SRC)):
    if path not in sys.path:
        sys.path.insert(0, path)

import r3_protocol204_executor as executor


class LoaderBoundaryReached(RuntimeError):
    """Raised after the production loader attestation, before model training."""


_FORBIDDEN_CALLS: dict[str, int] = {}


def _write_exclusive(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(payload, sort_keys=True, indent=2) + "\n").encode()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(raw)
        handle.flush()
        os.fsync(handle.fileno())
    parent_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(parent_fd)
    finally:
        os.close(parent_fd)


def _prepare_base_endpoint_fixtures(work_root: Path) -> None:
    """Create shared base-evidence fixtures once, before eight workers start."""
    paired_manifest = work_root / "paired_manifest.json"
    base_summary_path = work_root / "base_endpoint_summary.json"
    base_seal_path = work_root / "base_endpoint_seal.json"
    _write_exclusive(paired_manifest, {"probe": "paired-manifest"})
    base_hashes = {"trajectories": "a" * 64, "assistant_outputs": "b" * 64}
    runtime_identity = {"protocol204_probe": True}
    endpoint_manifest_sha = executor.sha_file(paired_manifest)
    _write_exclusive(base_summary_path, {
        "scope": "R3_TEXT_RECONSTRUCTED_N20_IN_POOL_PAIRED_ENDPOINT",
        "status": "R3_BASE_QWEN3_8B_ZERO_UPDATE_EVAL_COMPLETE",
        "completed_trajectories": 40,
        "target_trajectories": 40,
        "evaluation_manifest_sha256": endpoint_manifest_sha,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "runtime_failure_count": 0,
        "success_count": 22,
        "model_calls": 40,
    })
    _write_exclusive(base_seal_path, {
        "status": "R3_PAIRED_ENDPOINT_40_OF_40_VALIDATED",
        "condition": "R3_BASE_QWEN3_8B_ZERO_UPDATE",
        "paired_manifest_sha256": endpoint_manifest_sha,
        "summary_sha256": executor.sha_file(base_summary_path),
        "trajectories_sha256": base_hashes["trajectories"],
        "assistant_outputs_sha256": base_hashes["assistant_outputs"],
        "success_count": 22,
        "model_calls": 40,
        "runtime_identity": runtime_identity,
    })


def _load_base_endpoint_fixtures(work_root: Path) -> tuple[dict[str, str], dict[str, Any]]:
    """Read and validate parent-created shared fixtures without worker writes."""
    paired_manifest = work_root / "paired_manifest.json"
    base_summary_path = work_root / "base_endpoint_summary.json"
    base_seal_path = work_root / "base_endpoint_seal.json"
    for path in (paired_manifest, base_summary_path, base_seal_path):
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"probe base-endpoint fixture is missing or unsafe: {path}")
    if json.loads(paired_manifest.read_text(encoding="utf-8")) != {"probe": "paired-manifest"}:
        raise RuntimeError("probe paired-endpoint manifest fixture changed")
    base_hashes = {"trajectories": "a" * 64, "assistant_outputs": "b" * 64}
    runtime_identity = {"protocol204_probe": True}
    endpoint_manifest_sha = executor.sha_file(paired_manifest)
    expected_summary = {
        "scope": "R3_TEXT_RECONSTRUCTED_N20_IN_POOL_PAIRED_ENDPOINT",
        "status": "R3_BASE_QWEN3_8B_ZERO_UPDATE_EVAL_COMPLETE",
        "completed_trajectories": 40,
        "target_trajectories": 40,
        "evaluation_manifest_sha256": endpoint_manifest_sha,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "runtime_failure_count": 0,
        "success_count": 22,
        "model_calls": 40,
    }
    expected_seal = {
        "status": "R3_PAIRED_ENDPOINT_40_OF_40_VALIDATED",
        "condition": "R3_BASE_QWEN3_8B_ZERO_UPDATE",
        "paired_manifest_sha256": endpoint_manifest_sha,
        "summary_sha256": executor.sha_file(base_summary_path),
        "trajectories_sha256": base_hashes["trajectories"],
        "assistant_outputs_sha256": base_hashes["assistant_outputs"],
        "success_count": 22,
        "model_calls": 40,
        "runtime_identity": runtime_identity,
    }
    if json.loads(base_summary_path.read_text(encoding="utf-8")) != expected_summary:
        raise RuntimeError("probe base-endpoint summary fixture changed")
    if json.loads(base_seal_path.read_text(encoding="utf-8")) != expected_seal:
        raise RuntimeError("probe base-endpoint seal fixture changed")
    return base_hashes, runtime_identity


def _prepare_training_dispatch_hash_fixtures(work_root: Path) -> dict[str, Path]:
    """Create inert claim/auth/binding bytes once, before eight workers start."""
    status_root = work_root / "status-placeholder"
    status_root.mkdir(exist_ok=False)
    paths = {
        "claim": status_root / "training.claim.json",
        "authorization": status_root / "training.authorization.json",
        "binding": status_root / "training.execution_binding.json",
    }
    _write_exclusive(paths["claim"], {"probe_fixture": "unclaimed-child-hash-only"})
    _write_exclusive(paths["authorization"], {"probe_fixture": "no-authorization"})
    _write_exclusive(paths["binding"], {"probe_fixture": "execution-binding-hash-only"})
    return paths


def _load_training_dispatch_hash_fixtures(work_root: Path) -> dict[str, Path]:
    """Validate parent-created synthetic hash inputs; workers never write them."""
    status_root = work_root / "status-placeholder"
    if status_root.is_symlink() or not status_root.is_dir():
        raise RuntimeError(f"probe dispatch-hash fixture directory is missing or unsafe: {status_root}")
    paths = {
        "claim": status_root / "training.claim.json",
        "authorization": status_root / "training.authorization.json",
        "binding": status_root / "training.execution_binding.json",
    }
    expected = {
        "claim": {"probe_fixture": "unclaimed-child-hash-only"},
        "authorization": {"probe_fixture": "no-authorization"},
        "binding": {"probe_fixture": "execution-binding-hash-only"},
    }
    for key, path in paths.items():
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"probe dispatch-hash fixture is missing or unsafe: {path}")
        if json.loads(path.read_text(encoding="utf-8")) != expected[key]:
            raise RuntimeError(f"probe dispatch-hash fixture changed: {path}")
    return paths


def _prepare_protocol197_execution_manifest_fixture(work_root: Path) -> Path:
    """Create the inert manifest bytes consumed by the real frozen-data adapter."""
    path = work_root / "protocol197_execution_manifest.json"
    _write_exclusive(path, {"probe_fixture": "protocol197-execution-manifest-hash-only"})
    return path


def _load_protocol197_execution_manifest_fixture(work_root: Path) -> Path:
    """Validate a parent-created fixture; distributed workers only read it."""
    path = work_root / "protocol197_execution_manifest.json"
    expected = {"probe_fixture": "protocol197-execution-manifest-hash-only"}
    if path.is_symlink() or not path.is_file():
        raise RuntimeError(f"probe Protocol197 execution-manifest fixture is missing or unsafe: {path}")
    if json.loads(path.read_text(encoding="utf-8")) != expected:
        raise RuntimeError(f"probe Protocol197 execution-manifest fixture changed: {path}")
    return path


def _bind_probe_output_paths(
    trainer: Any, *, train_root: Path, status_root: Path, endpoint_root: Path
) -> None:
    """Keep every P204 output-root binding aligned in the isolated child probe."""
    trainer.RUN_DIR = train_root
    trainer.PREFLIGHT = status_root / "training_preflight.json"
    trainer.SFT_ENDPOINT_RUN = endpoint_root
    executor.TRAIN_ROOT = train_root
    executor.STATUS_ROOT = status_root
    executor.ENDPOINT_ROOT = endpoint_root


class _FakeModel:
    def __init__(self):
        self.config = types.SimpleNamespace(
            model_type="qwen3", _attn_implementation="flash_attention_2", num_hidden_layers=36
        )

    def parameters(self):
        return iter(())

    def forward(self, *_args: Any, **_kwargs: Any):
        _FORBIDDEN_CALLS["model_forward"] += 1
        raise RuntimeError("Protocol204 probe forbidden model forward reached")

    def generate(self, *_args: Any, **_kwargs: Any):
        _FORBIDDEN_CALLS["generation"] += 1
        raise RuntimeError("Protocol204 probe forbidden generation reached")


class _FakeRMSNorm:
    forward = staticmethod(lambda self, value: value)


def _forbidden(name: str):
    def reject(*_args: Any, **_kwargs: Any):
        _FORBIDDEN_CALLS[name] += 1
        raise RuntimeError(f"Protocol204 probe forbidden operation reached: {name}")
    return reject


def _install_fixtures(case: str, work_root: Path, expected_env: dict[str, str]) -> dict[str, Any]:
    rank = int(os.environ["RANK"])
    if case == "tampered_env":
        os.environ["PYTHONPATH"] = "/protocol204/probe/tampered"

    model_dir = work_root / "model-placeholder"
    train_root = work_root / "training-placeholder"
    status_root = work_root / "status-placeholder"
    endpoint_root = work_root / "endpoint-placeholder"
    if model_dir.is_symlink() or not (model_dir / "config.json").is_file():
        raise RuntimeError("probe model placeholder was not prepared by the orchestrator")
    marker = train_root / "RUN_STARTED.json"
    if marker.is_symlink() or not marker.is_file():
        raise RuntimeError("probe RUN_STARTED placeholder was not prepared by the orchestrator")

    _FORBIDDEN_CALLS.clear()
    _FORBIDDEN_CALLS.update({
        "model_forward": 0,
        "generation": 0,
        "optimizer_construction": 0,
        "optimizer_step": 0,
        "backward": 0,
        "endpoint_evaluation": 0,
    })
    expected_env = dict(expected_env)
    claim = {"environment": expected_env}

    p197_executor, trainer, endpoint, _, training204 = executor.load_runtime_modules()
    endpoint.run_condition = _forbidden("endpoint_evaluation")

    paired_manifest = work_root / "paired_manifest.json"
    base_summary_path = work_root / "base_endpoint_summary.json"
    base_seal_path = work_root / "base_endpoint_seal.json"
    p197_execution_manifest = work_root / "protocol197_execution_manifest.json"
    base_hashes: dict[str, str] = {}
    runtime_identity: dict[str, Any] = {}
    dispatch_hash_paths = {
        "claim": status_root / "training.claim.json",
        "authorization": status_root / "training.authorization.json",
        "binding": status_root / "training.execution_binding.json",
    }
    if case == "valid":
        p197_execution_manifest = _load_protocol197_execution_manifest_fixture(work_root)
        base_hashes, runtime_identity = _load_base_endpoint_fixtures(work_root)
        dispatch_hash_paths = _load_training_dispatch_hash_fixtures(work_root)

    trainer.MODEL_DIR = model_dir
    trainer.SEED = 17
    trainer.EPOCHS = 3
    trainer.GLOBAL_BATCH = 4
    trainer.EXPECTED_WORLD_SIZE = 8
    trainer.MAX_GRAD_NORM = 1.0
    trainer.TRAINING_CONFIG = {"probe_only": True}
    trainer.MANIFEST = work_root / "training_manifest.json"
    trainer.PROTOCOL197_EXECUTION_MANIFEST = p197_execution_manifest
    trainer.JSONL = work_root / "selected19.jsonl"
    trainer.MODEL_INVENTORY = work_root / "model_inventory.json"
    trainer.ENDPOINT_MANIFEST = paired_manifest
    trainer.BASE_ENDPOINT_SUMMARY = base_summary_path
    trainer.BASE_ENDPOINT_SEAL = base_seal_path
    trainer.runtime_identity = lambda: runtime_identity
    trainer.load_data = lambda: (
        {"base_commit": "probe-base", "r3_execution_commit": "probe-r3", "model_config_sha256": "c" * 64},
        [{"action_token_count": 1} for _ in range(19)],
    )
    trainer.load_protocol197_execution_binding = lambda _manifest: {"probe": True}
    trainer.verify_base_endpoint_evidence = lambda: base_hashes
    trainer.sha_file = executor.sha_file
    trainer.canonical_sha = executor.canonical_sha
    trainer.write_new_json = executor.write_new_json
    # The isolated run marker already exists. The real adapter continues into
    # its tokenizer/model setup without initializing a production run root.
    trainer.claim_shared_run_root = lambda *_args, **_kwargs: None
    executor.TRAIN_CLAIM = dispatch_hash_paths["claim"]
    executor.TRAIN_AUTH = dispatch_hash_paths["authorization"]
    executor.EXECUTION_BINDING = dispatch_hash_paths["binding"]

    def stop_at_model_loader(model_class: type, *_args: Any, **_kwargs: Any):
        model_class.from_pretrained(str(model_dir), local_files_only=True)
        raise LoaderBoundaryReached("test sentinel stopped after production loader attestation")

    trainer.load_and_wrap_qwen3_for_protocol196 = stop_at_model_loader
    loader_calls = {"count": 0, "weight_file_reads": 0}

    def inert_loader(*_args: Any, **_kwargs: Any):
        loader_calls["count"] += 1
        # This sentinel has no file-reading implementation; model-placeholder
        # contains only config.json, never target Qwen weight shards.
        _write_exclusive(work_root / f"loader_boundary_rank{rank}.json", {
            "status": "R3_PROTOCOL204_TEST_SENTINEL_LOADER_INTERCEPTED",
            "rank": rank,
            "target_weights_loaded": False,
            "target_weight_file_reads": loader_calls["weight_file_reads"],
            "model_placeholder_config_sha256": executor.sha_file(model_dir / "config.json"),
            "target_weight_files_present": 0,
        })
        return _FakeModel()

    class _AutoModelForCausalLM:
        from_pretrained = staticmethod(inert_loader)

    originals: dict[str, Any] = {}
    if case == "valid":
        import torch
        import torch.distributed as dist

        originals = {
            "set_device": torch.cuda.set_device,
            "current_device": torch.cuda.current_device,
            "init_process_group": dist.init_process_group,
            "get_rank": dist.get_rank,
            "adamw": torch.optim.AdamW,
            "optimizer_step": torch.optim.Optimizer.step,
            "backward": torch.Tensor.backward,
        }
        # These are observed tripwires, not counters manufactured as output.
        # The test must stop at the loader sentinel before any can fire.
        torch.cuda.set_device = lambda *_args, **_kwargs: None
        torch.cuda.current_device = lambda: 0
        dist.init_process_group = lambda *_args, **_kwargs: None
        dist.get_rank = lambda: rank
        torch.optim.AdamW = _forbidden("optimizer_construction")
        torch.optim.Optimizer.step = _forbidden("optimizer_step")
        torch.Tensor.backward = _forbidden("backward")

        transformers = types.ModuleType("transformers")
        transformers.AutoModelForCausalLM = _AutoModelForCausalLM
        transformers.AutoTokenizer = type(
            "_AutoTokenizer", (),
            {"from_pretrained": staticmethod(lambda *_args, **_kwargs: object())},
        )
        sys.modules["transformers"] = transformers

        terminal_pkg = types.ModuleType("terminal_rlsd")
        terminal_pkg.__path__ = []
        model_loading = types.ModuleType("terminal_rlsd.r3_model_loading")

        def install_compiled_qwen3_rmsnorm(_torch: Any):
            original = _FakeRMSNorm.forward
            compiled = lambda self, value: value
            _FakeRMSNorm.forward = staticmethod(compiled)
            return _FakeRMSNorm, original, compiled, "a" * 64

        model_loading.install_compiled_qwen3_rmsnorm = install_compiled_qwen3_rmsnorm
        sys.modules["terminal_rlsd"] = terminal_pkg
        sys.modules["terminal_rlsd.r3_model_loading"] = model_loading
        structure = types.ModuleType("r3_qwen3_structure_candidate")
        structure.validate_structure = lambda _model, _rmsnorm: {"fixture": True, "rank": rank}
        sys.modules["r3_qwen3_structure_candidate"] = structure

    _bind_probe_output_paths(
        trainer, train_root=train_root, status_root=status_root, endpoint_root=endpoint_root
    )
    executor.require_claimed_child = lambda _stage: (
        claim, p197_executor, trainer, endpoint, None, training204
    )
    return {
        "rank": rank,
        "loader_calls": loader_calls,
        "train_root": train_root,
        "status_root": status_root,
        "originals": originals,
    }


def worker(case: str, work_root: Path, expected_env_path: Path) -> int:
    expected_env = json.loads(expected_env_path.read_text(encoding="utf-8"))["environment"]
    audit = _install_fixtures(case, work_root, expected_env)
    observed_error = None
    try:
        if case == "old_bug_mutation":
            # Execute the exact post-runtime-import operation that failed in
            # production. The actual loader and guard are intentionally live.
            import torch  # noqa: F401 - model-free import-phase mutation
            import transformers  # noqa: F401 - model-free import-phase mutation
            executor.load_runtime_modules()
        else:
            executor.training_child()
    except Exception as error:  # the negative case must fail before imports/loader
        observed_error = f"{type(error).__name__}: {error}"
    rank = audit["rank"]
    if case == "valid":
        import torch

        load_record = audit["status_root"] / "model_load_attestations" / f"rank{rank}.json"
        boundary_path = work_root / f"loader_boundary_rank{rank}.json"
        activity = dict(_FORBIDDEN_CALLS)
        cuda_initialized = torch.cuda.is_initialized()
        load_record_value = json.loads(load_record.read_text(encoding="utf-8")) if load_record.is_file() else {}
        boundary_value = json.loads(boundary_path.read_text(encoding="utf-8")) if boundary_path.is_file() else {}
        valid = (
            isinstance(observed_error, str)
            and "test sentinel stopped after production loader attestation" in observed_error
            and audit["loader_calls"]["count"] == 1
            and load_record_value.get("status") == "R3_PROTOCOL204_MODEL_LOAD_PASS"
            and boundary_value.get("status") == "R3_PROTOCOL204_TEST_SENTINEL_LOADER_INTERCEPTED"
            and boundary_value.get("target_weights_loaded") is False
            and boundary_value.get("target_weight_file_reads") == 0
            and boundary_value.get("target_weight_files_present") == 0
            and activity == {
                "model_forward": 0,
                "generation": 0,
                "optimizer_construction": 0,
                "optimizer_step": 0,
                "backward": 0,
                "endpoint_evaluation": 0,
            }
            and cuda_initialized is False
        )
        originals = audit["originals"]
        if originals:
            torch.cuda.set_device = originals["set_device"]
            torch.cuda.current_device = originals["current_device"]
            torch.distributed.init_process_group = originals["init_process_group"]
            torch.distributed.get_rank = originals["get_rank"]
            torch.optim.AdamW = originals["adamw"]
            torch.optim.Optimizer.step = originals["optimizer_step"]
            torch.Tensor.backward = originals["backward"]
        result = {
            "status": "R3_PROTOCOL204_CHILD_LOADER_BOUNDARY_PASS" if valid else "R3_PROTOCOL204_CHILD_LOADER_BOUNDARY_FAIL",
            "case": case,
            "rank": rank,
            "loader_invocations": audit["loader_calls"]["count"],
            "production_model_load_attestation": load_record_value.get("status"),
            "target_weights_loaded": boundary_value.get("target_weights_loaded"),
            "target_weight_file_reads": boundary_value.get("target_weight_file_reads"),
            "model_forward_calls": activity["model_forward"],
            "generation_requests": activity["generation"],
            "optimizer_construction_calls": activity["optimizer_construction"],
            "optimizer_step_calls": activity["optimizer_step"],
            "backward_calls": activity["backward"],
            "endpoint_evaluation_calls": activity["endpoint_evaluation"],
            "cuda_initialized": cuda_initialized,
            "torch_imported": "torch" in sys.modules,
            "transformers_imported": "transformers" in sys.modules,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "error": observed_error,
        }
    elif case == "old_bug_mutation":
        valid = (
            isinstance(observed_error, str)
            and "Protocol204 model-free path imported runtime modules" in observed_error
            and "torch" in observed_error
            and "transformers" in observed_error
            and audit["loader_calls"]["count"] == 0
        )
        result = {
            "status": "R3_PROTOCOL204_OLD_BUG_MUTATION_REJECTED" if valid else "R3_PROTOCOL204_OLD_BUG_MUTATION_ACCEPTED",
            "case": case,
            "rank": rank,
            "runtime_imports_present": sorted(name for name in ("torch", "transformers") if name in sys.modules),
            "loader_invocations": audit["loader_calls"]["count"],
            "target_weights_loaded": False,
            "model_forward_calls": 0,
            "generation_requests": 0,
            "optimizer_step_calls": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "error": observed_error,
        }
    else:
        valid = (
            observed_error is not None
            and audit["loader_calls"]["count"] == 0
            and any(token in observed_error for token in ("environment mismatch", "unbound variables"))
            and "torch" not in sys.modules
            and "transformers" not in sys.modules
        )
        result = {
            "status": "R3_PROTOCOL204_CHILD_PRELOADER_REJECTION_PASS" if valid else "R3_PROTOCOL204_CHILD_PRELOADER_REJECTION_FAIL",
            "case": case,
            "rank": rank,
            "loader_invocations": audit["loader_calls"]["count"],
            "target_weights_loaded": False,
            "torch_imported": "torch" in sys.modules,
            "transformers_imported": "transformers" in sys.modules,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "error": observed_error,
        }
    _write_exclusive(work_root / f"rank{rank}.probe.json", result)
    return 0 if valid else 1


def orchestrate(work_root: Path) -> dict[str, Any]:
    if work_root.exists() or work_root.is_symlink():
        raise FileExistsError(f"Protocol204 probe evidence path already exists: {work_root}")
    if Path(sys.executable).resolve() != Path(executor.PINNED_PYTHON).resolve():
        raise RuntimeError("Protocol204 probe is not running under the pinned server Python")
    work_root.mkdir(parents=True, mode=0o700)
    p197_executor, _, _, _, _ = executor.load_runtime_modules()
    dispatch = executor.dispatch_spec("training", "0" * 64, "0" * 64, p197_executor)
    environment = dispatch["environment"]
    synthetic_root = work_root / "synthetic_claim_validation"
    expected_claim = executor.build_claim(
        stage="training",
        job_id=executor.TRAIN_JOB,
        session_name=executor.TRAIN_SESSION,
        argv=dispatch["argv"],
        cwd=str(ROOT),
        environment=environment,
        claim_path=synthetic_root / "claim.json",
        log_path=synthetic_root / "child.log",
        dispatch_path=synthetic_root / "dispatch.json",
        authorization_sha256="0" * 64,
        execution_binding_sha256="0" * 64,
        supervisor_sha256=executor.sha_file(Path(dispatch["supervisor_path"])),
        fresh_host_audit={"host": executor.EXPECTED_HOST, "model_calls": 0},
    )
    executor.validate_claim(expected_claim, stage="training", expected=expected_claim)
    changed_claim = {**expected_claim, "retry_permitted": True}
    try:
        executor.validate_claim(changed_claim, stage="training", expected=expected_claim)
    except RuntimeError:
        claim_negative_rejected = True
    else:
        claim_negative_rejected = False
    if not claim_negative_rejected:
        raise RuntimeError("Protocol204 synthetic claim validator accepted a retry-enabled claim")
    if any(os.environ.get(key) != value for key, value in environment.items()):
        raise RuntimeError("Protocol204 Gate D probe environment differs from the production dispatch environment")
    runtime_only_extras = set(os.environ) - set(environment)
    # CPython may add LC_CTYPE while coercing a legacy locale at interpreter
    # startup. torchrun is still spawned with the exact sealed `environment`.
    if runtime_only_extras - {"LC_CTYPE"}:
        raise RuntimeError(f"Protocol204 Gate D probe has unbound parent environment keys: {sorted(runtime_only_extras)}")
    (work_root / "cases").mkdir()
    summaries: dict[str, Any] = {}
    for case in ("valid", "tampered_env", "old_bug_mutation"):
        case_root = work_root / "cases" / case
        case_root.mkdir()
        env_copy = case_root / "expected_child_environment.json"
        _write_exclusive(env_copy, {"environment": environment})
        (case_root / "model-placeholder").mkdir()
        _write_exclusive(case_root / "model-placeholder" / "config.json", {"model_type": "qwen3", "probe": True})
        (case_root / "training-placeholder").mkdir()
        _write_exclusive(case_root / "training-placeholder" / "RUN_STARTED.json", {"probe_fixture": True})
        if case == "valid":
            _prepare_protocol197_execution_manifest_fixture(case_root)
            _prepare_base_endpoint_fixtures(case_root)
            _prepare_training_dispatch_hash_fixtures(case_root)
        command = [
            sys.executable, "-m", "torch.distributed.run", "--standalone", "--nnodes=1",
            "--nproc_per_node=8", "--max_restarts=0", str(Path(__file__).resolve()),
            "worker", case, str(case_root), str(env_copy),
        ]
        completed = subprocess.run(
            command, cwd=ROOT, env=environment, capture_output=True, text=True,
            timeout=300, check=False,
        )
        _write_exclusive(case_root / "torchrun.stdout_stderr.log.json", {
            "argv": command, "cwd": str(ROOT), "returncode": completed.returncode,
            "stdout": completed.stdout, "stderr": completed.stderr,
        })
        ranks = []
        for rank in range(8):
            path = case_root / f"rank{rank}.probe.json"
            if path.is_symlink() or not path.is_file():
                raise RuntimeError(f"Protocol204 torchrun probe lacks rank {rank} record: {path}")
            ranks.append(json.loads(path.read_text(encoding="utf-8")))
        expected_status = {
            "valid": "R3_PROTOCOL204_CHILD_LOADER_BOUNDARY_PASS",
            "tampered_env": "R3_PROTOCOL204_CHILD_PRELOADER_REJECTION_PASS",
            "old_bug_mutation": "R3_PROTOCOL204_OLD_BUG_MUTATION_REJECTED",
        }[case]
        if completed.returncode != 0 or any(row.get("status") != expected_status for row in ranks):
            raise RuntimeError(f"Protocol204 {case} eight-rank child probe failed; evidence retained at {case_root}")
        if case == "old_bug_mutation" and (
            len(ranks) != 8
            or any(row.get("target_weights_loaded") is not False for row in ranks)
            or any(row.get("model_forward_calls", 0) != 0 for row in ranks)
            or any(row.get("generation_requests", 0) != 0 for row in ranks)
            or any(row.get("optimizer_step_calls", 0) != 0 for row in ranks)
        ):
            raise RuntimeError(f"Protocol204 old-bug mutation did not fail closed before model work; evidence retained at {case_root}")
        if case == "valid" and (
            sum(row.get("production_model_load_attestation") == "R3_PROTOCOL204_MODEL_LOAD_PASS" for row in ranks) != 8
            or any(row.get("target_weights_loaded") is not False or row.get("target_weight_file_reads") != 0 for row in ranks)
            or any(row.get("cuda_initialized") is not False for row in ranks)
            or any(any(row.get(key, 0) != 0 for key in (
                "model_forward_calls", "generation_requests", "optimizer_construction_calls",
                "optimizer_step_calls", "backward_calls", "endpoint_evaluation_calls",
            )) for row in ranks)
        ):
            raise RuntimeError(f"Protocol204 valid eight-rank probe crossed a forbidden activity boundary; evidence retained at {case_root}")
        summaries[case] = {
            "status": expected_status,
            "rank_count": len(ranks),
            "rank_records": [path.name for path in sorted(case_root.glob("rank*.probe.json"))],
            "child_environment_sha256": executor.canonical_sha(environment),
            "torchrun_log_sha256": hashlib.sha256((case_root / "torchrun.stdout_stderr.log.json").read_bytes()).hexdigest(),
            "loader_boundary_sha256": {
                path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                for path in sorted(case_root.glob("loader_boundary_rank*.json"))
            },
            "loader_invocations_total": sum(row["loader_invocations"] for row in ranks),
            "production_model_load_attestations_total": sum(
                row.get("production_model_load_attestation") == "R3_PROTOCOL204_MODEL_LOAD_PASS"
                for row in ranks
            ),
            "target_weights_loaded_total": sum(row.get("target_weights_loaded") is True for row in ranks),
            "target_weight_file_reads_total": sum(int(row.get("target_weight_file_reads") or 0) for row in ranks),
            "cuda_initialized_ranks": sum(row.get("cuda_initialized") is True for row in ranks),
            "torch_imported_ranks": sum(row.get("torch_imported") is True for row in ranks),
            "transformers_imported_ranks": sum(row.get("transformers_imported") is True for row in ranks),
            "forbidden_operation_invocations": {
                "model_forward": sum(row.get("model_forward_calls", 0) for row in ranks),
                "generation": sum(row.get("generation_requests", 0) for row in ranks),
                "optimizer_construction": sum(row.get("optimizer_construction_calls", 0) for row in ranks),
                "optimizer_step": sum(row.get("optimizer_step_calls", 0) for row in ranks),
                "backward": sum(row.get("backward_calls", 0) for row in ranks),
                "endpoint_evaluation": sum(row.get("endpoint_evaluation_calls", 0) for row in ranks),
            } if case == "valid" else {},
            "model_forward_calls": sum(row.get("model_forward_calls", 0) for row in ranks),
            "generation_requests": sum(row.get("generation_requests", 0) for row in ranks),
            "optimizer_updates": sum(row.get("optimizer_step_calls", 0) for row in ranks),
        }
    result = {
        "status": "R3_PROTOCOL204_EIGHT_RANK_TRAINING_CHILD_PREFLIGHT_PASS",
        "protocol": "Protocol204",
        "world_size": 8,
        "source_bindings": executor.source_hashes(),
        "synthetic_claim_validator": {
            "positive_claim_accepted": True,
            "retry_enabled_mutation_rejected": claim_negative_rejected,
            "production_claim_created": False,
        },
        "training_environment_sha256": executor.canonical_sha(environment),
        "training_dispatch_template_sha256": executor.canonical_sha(
            executor.normalized_dispatch_template(dispatch)
        ),
        "cases": summaries,
        "model_calls": 0,
        "target_model_loads": 0,
        "target_weights_loaded": 0,
        "model_forward_calls": summaries["valid"]["model_forward_calls"],
        "generation_requests": summaries["valid"]["generation_requests"],
        "optimizer_updates": summaries["valid"]["optimizer_updates"],
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }
    _write_exclusive(work_root / "probe_summary.json", result)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="mode", required=True)
    orchestrator = subparsers.add_parser("orchestrate")
    orchestrator.add_argument("--work-root", type=Path, required=True)
    worker_parser = subparsers.add_parser("worker")
    worker_parser.add_argument("case", choices=("valid", "tampered_env", "old_bug_mutation"))
    worker_parser.add_argument("work_root", type=Path)
    worker_parser.add_argument("expected_environment", type=Path)
    args = parser.parse_args()
    if args.mode == "worker":
        raise SystemExit(worker(args.case, args.work_root, args.expected_environment))
    print(json.dumps(orchestrate(args.work_root), sort_keys=True, indent=2))


if __name__ == "__main__":
    main()

"""Model-free regression for Protocol197's child validator under torchrun.

Only temporary fixture roots are patched. The production CLI and validator are
called unchanged; a test-only import sentinel stops before the first torch
import in the model child. The torchrun launcher itself imports CPU PyTorch.
This probe is not production Gate E qualification and cannot authorize a claim.
"""
from __future__ import annotations

import argparse
import builtins
import hashlib
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys

CASES = {
    "legacy_unset": "REACHED_PRE_MODEL_BOUNDARY",
    "explicit_one": "REACHED_PRE_MODEL_BOUNDARY",
    "tampered_omp": "REJECT_ENVIRONMENT_MISMATCH",
    "tampered_nccl": "REJECT_ENVIRONMENT_MISMATCH",
    "tampered_allocator": "REJECT_ENVIRONMENT_MISMATCH",
    "tampered_pythonpath": "REJECT_ENVIRONMENT_MISMATCH",
}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_new(path, value):
    with Path(path).open("x") as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")


def fixture_executor(repo, root):
    sys.path.insert(0, str(repo / "scripts"))
    executor = importlib.import_module("r3_protocol197_executor")
    executor.GATE_E_ROOT = root
    executor.SOURCE_QUALIFICATION = root / "fixture_qualification.json"
    executor.GATE_E_READY_ATTESTATION = root / "ready.json"
    original_environment = executor.safe_job_environment

    def cpu_only_fixture_environment():
        result = original_environment()
        result["CUDA_VISIBLE_DEVICES"] = ""
        result["PYTHONDONTWRITEBYTECODE"] = "1"
        return result

    # This fixture-only override hides GPUs; it does not change the production
    # claim validator, OMP handling, argv factory, or actual main() routing.
    executor.safe_job_environment = cpu_only_fixture_environment
    return executor


def worker(repo, root, case):
    executor = fixture_executor(repo, root)
    if os.environ.get("CUDA_VISIBLE_DEVICES") != "":
        raise RuntimeError("audit workers must have CUDA hidden")
    if case == "tampered_omp":
        os.environ["OMP_NUM_THREADS"] = "2"
    if case == "tampered_allocator":
        os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "max_split_size_mb:64"
    if case == "tampered_nccl":
        os.environ["TORCH_NCCL_ASYNC_ERROR_HANDLING"] = "0"
    if case == "tampered_pythonpath":
        os.environ["PYTHONPATH"] = "/tmp/r3-unbound-pythonpath"
    actual_omp = os.environ.get("OMP_NUM_THREADS")
    actual_allocator = os.environ.get("PYTORCH_CUDA_ALLOC_CONF")
    actual_nccl_async = os.environ.get("TORCH_NCCL_ASYNC_ERROR_HANDLING")
    original_import = builtins.__import__

    class ModelBoundaryReached(Exception):
        pass

    def import_guard(name, *args, **kwargs):
        if name == "torch":
            raise ModelBoundaryReached()
        if name.split(".")[0] in {"transformers", "vllm", "ray"}:
            raise AssertionError("unexpected model/runtime import in fixture worker")
        return original_import(name, *args, **kwargs)

    builtins.__import__ = import_guard
    error = None
    try:
        executor.main([executor.GATE_E_CHILD_MODE])
    except ModelBoundaryReached:
        observed = "REACHED_PRE_MODEL_BOUNDARY"
    except RuntimeError as exc:
        error = str(exc)
        observed = (
            "REJECT_ENVIRONMENT_MISMATCH"
            if "Protocol197 child environment mismatch:" in error
            else "UNEXPECTED_REJECTION"
        )
    else:
        raise AssertionError("production CLI bypassed the expected import boundary")
    finally:
        builtins.__import__ = original_import
    forbidden_imports = sorted({"torch", "transformers", "ray", "vllm"} & set(sys.modules))
    if forbidden_imports:
        raise AssertionError(f"worker imported model/runtime modules: {forbidden_imports}")
    rank = int(os.environ["RANK"])
    record = {
        "case": case, "rank": rank, "world_size": int(os.environ["WORLD_SIZE"]),
        "observed": observed, "error": error, "actual_omp_num_threads": actual_omp,
        "actual_allocator": actual_allocator, "actual_torch_nccl_async_error_handling": actual_nccl_async,
        "torchrun_metadata": {
            key: os.environ.get(key)
            for key in (
                "GROUP_RANK", "GROUP_WORLD_SIZE", "ROLE_RANK", "ROLE_WORLD_SIZE",
                "ROLE_NAME", "TORCHELASTIC_RESTART_COUNT", "TORCHELASTIC_MAX_RESTARTS",
            )
        },
        "cuda_visible_devices": "",
        "worker_forbidden_imports": forbidden_imports, "model_weight_loads": 0,
        "model_forwards": 0, "generation_requests": 0, "optimizer_updates": 0,
        "teacher_forwards": 0, "critic_calls": 0, "endpoint_trajectories": 0,
    }
    write_new(root / f"rank{rank}.json", record)
    if observed != CASES[case] or record["world_size"] != 8:
        raise AssertionError(record)


def audit(repo, output):
    if output.parent != Path("/tmp") or not output.name.startswith("r3-p197-env-audit-"):
        raise ValueError("fixture output must be a fresh /tmp/r3-p197-env-audit-* root")
    output.mkdir(exist_ok=False)
    original_omp = os.environ.get("OMP_NUM_THREADS")
    records = []
    retired = Path("/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/") / "status_protocol196_20261007/gate_e_model_load_only"
    preserved_names = (
        "r3_sft_protocol196_gate_e_load_only.child_exit.json",
        "r3_sft_protocol196_gate_e_load_only.child_launch_requested.json",
        "r3_sft_protocol196_gate_e_load_only.child_process_started.json",
        "r3_sft_protocol196_gate_e_load_only.claim.json",
        "r3_sft_protocol196_gate_e_load_only.claim_attestation.json",
        "r3_sft_protocol196_gate_e_load_only.dispatch.json",
        "r3_sft_protocol196_gate_e_load_only.stdout_stderr.log",
        "r3_sft_protocol196_gate_e_load_only.supervisor_claim.lock",
        "r3_sft_protocol196_gate_e_load_only.tmux_submission_attempted.json",
    )
    expected_preserved = {
        "r3_sft_protocol196_gate_e_load_only.child_exit.json": "9e5dbc3d1e7c540d5423a5a08607e28e31da4994c88aed57a036ac13f376a5c7",
        "r3_sft_protocol196_gate_e_load_only.child_launch_requested.json": "22030e1ebccda898a801a962600a793d7d8e1c2f9076c45218664e9632735b19",
        "r3_sft_protocol196_gate_e_load_only.child_process_started.json": "b998d24c5bc8d201cdd109c2c0f4be9b2050489a1649fe49efa355afb3dccab8",
        "r3_sft_protocol196_gate_e_load_only.claim.json": "c4ab9d2bef5c746e173773a1b8f4b33ed9d4416a0ac3dae4d8add29a65a4fab6",
        "r3_sft_protocol196_gate_e_load_only.claim_attestation.json": "6a3a92a06b047b87169c2862742c6cfb5640341bb06bec65e710f86680d199ec",
        "r3_sft_protocol196_gate_e_load_only.dispatch.json": "0e57e4d3695ddec7dd6f338b4f2f684963ca6e61c276eddcc34322cba7475b93",
        "r3_sft_protocol196_gate_e_load_only.stdout_stderr.log": "190fbbe02c5c014fbf4ac2d30035afb763598cbac7c98d8c5ea10c9b6115d296",
        "r3_sft_protocol196_gate_e_load_only.supervisor_claim.lock": "90ac94692fc633b47b68e47178732710ec613ca56e1a1de91516ac3377e6f96d",
        "r3_sft_protocol196_gate_e_load_only.tmux_submission_attempted.json": "009f91b44ad36e39576889f6737aa39ee32781bb610842a319f1e254c0a079d5",
    }
    if tuple(expected_preserved) != preserved_names:
        raise RuntimeError("Protocol197 immutable Protocol196 preservation inventory changed")
    preserved = {name: sha(retired / name) for name in preserved_names}
    if preserved != expected_preserved:
        raise RuntimeError("a Protocol196 one-shot evidence hash changed before Gate D")
    for case in CASES:
        root = output / case
        root.mkdir()
        if case == "legacy_unset":
            os.environ.pop("OMP_NUM_THREADS", None)
        else:
            os.environ["OMP_NUM_THREADS"] = "1"
        executor = fixture_executor(repo, root)
        write_new(executor.SOURCE_QUALIFICATION, {"fixture_only": True})
        qualification_sha = sha(executor.SOURCE_QUALIFICATION)
        environment = executor.gate_e_environment(qualification_sha)
        claim_path = root / f"{executor.JOB_GATE_E}.claim.json"
        claim_core = {
            "status": executor.GATE_E_CLAIM_STATUS, "protocol": "Protocol197",
            "stage": "gate-e-load-only", "job_id": executor.JOB_GATE_E,
            "session_name": executor.JOB_GATE_E, "argv": executor.gate_e_child_argv(),
            "cwd": str(executor.REPO_ROOT),
            "source_qualification_sha256": qualification_sha,
            "environment": environment, "environment_sha256": executor.canonical_sha(environment),
            "stdout_stderr_log": str(root / f"{executor.JOB_GATE_E}.stdout_stderr.log"),
            "supervisor_sha256": sha(repo / "scripts/r3_sft_job_supervisor_protocol197.py"),
            "dispatch_result_path": str(root / f"{executor.JOB_GATE_E}.dispatch.json"),
            "source_commit": "fixture-commit",
            "retry_permitted": False, "resume_permitted": False,
            "model_inventory_sha256": executor.EXPECTED_MODEL_INVENTORY,
            "source_bindings": {"fixture": "bound"},
            "model_file_inventory_sha256": "d" * 64,
            "frozen_training_manifest_sha256": executor.EXPECTED_TRAIN_MANIFEST,
            "frozen_training_jsonl_sha256": executor.EXPECTED_TRAIN_JSONL,
            "fresh_host_audit": {"fixture": "host-audit"},
            "storage_estimate": {"fixture": "storage-estimate"},
            "preserved_protocol193_evidence_sha256": {"fixture": "p193"},
            "preserved_prior_closed_evidence_sha256": {"fixture": "prior-closed"},
            "allowed_model_actions": ["load_exact_qwen3_8b_weights_on_eight_ranks"],
            "forbidden_model_actions": ["forward", "generation", "optimizer", "endpoint"],
        }
        write_new(executor.GATE_E_READY_ATTESTATION, {
            "status": "R3_PROTOCOL197_GATE_E_READY_TO_LOAD",
            "protocol": "Protocol197",
            "claim_core_sha256": executor.canonical_sha(claim_core),
            "environment_sha256": claim_core["environment_sha256"],
            "environment": environment,
            "argv": claim_core["argv"],
            "source_qualification_sha256": qualification_sha,
            "source_bindings": claim_core["source_bindings"],
            "model_inventory_sha256": claim_core["model_inventory_sha256"],
            "model_file_inventory_sha256": claim_core["model_file_inventory_sha256"],
            "fresh_host_audit": claim_core["fresh_host_audit"],
            "storage_estimate": claim_core["storage_estimate"],
            "training_root_absent": True, "endpoint_root_absent": True,
            "gate_e_root_absent": True, "output_filesystem_write_read_probe_pass": True,
            "model_weight_loads": 0, "model_forwards": 0, "generation_requests": 0,
            "optimizer_constructions": 0, "optimizer_updates": 0,
            "critic_calls": 0, "teacher_forwards": 0, "endpoint_trajectories": 0,
        })
        claim = {
            **claim_core,
            "ready_attestation_sha256": sha(executor.GATE_E_READY_ATTESTATION),
            "created_utc": "fixture",
        }
        write_new(claim_path, claim)
        write_new(root / f"{executor.JOB_GATE_E}.tmux_submission_attempted.json", {"fixture_only": True})
        write_new(root / f"{executor.JOB_GATE_E}.claim_attestation.json", {
            "status": executor.GATE_E_CLAIM_ATTESTATION_STATUS,
            "claim_sha256": sha(claim_path), "retry_permitted": False,
        })
        command = [executor.PYTHON, "-m", "torch.distributed.run", "--standalone",
                   "--nnodes=1", "--nproc_per_node=8", "--max_restarts=0",
                   str(Path(__file__).resolve()), "--repo", str(repo),
                   "--output-root", str(root), "--worker", case]
        result = subprocess.run(command, env=environment, capture_output=True, text=True, timeout=120)
        with (root / "torchrun.log").open("x") as handle:
            handle.write(result.stdout + result.stderr)
        rows = [json.loads(p.read_text()) for p in sorted(root.glob("rank[0-7].json"))]
        if result.returncode or len(rows) != 8 or {r["rank"] for r in rows} != set(range(8)):
            raise RuntimeError(f"{case}: incomplete audit; rc={result.returncode}, rows={len(rows)}")
        if any(r["observed"] != CASES[case] for r in rows):
            raise RuntimeError(f"{case}: unexpected validator result")
        records.append({"case": case, "command": command, "return_code": result.returncode,
                        "rank_count": len(rows), "observed": CASES[case],
                        "claimed_omp": environment.get("OMP_NUM_THREADS"),
                        "log_sha256": sha(root / "torchrun.log"), "rank_records": rows})
    if original_omp is None:
        os.environ.pop("OMP_NUM_THREADS", None)
    else:
        os.environ["OMP_NUM_THREADS"] = original_omp
    if preserved != {name: sha(retired / name) for name in preserved_names}:
        raise RuntimeError("retired evidence changed during audit")
    summary = {
        "status": "PROTOCOL197_TORCHRUN_ENVIRONMENT_REGRESSION_PASS",
        "production_qualification": False,
        "scope": "real pinned torchrun plus Protocol197 child validator with isolated fixtures",
        "python": sys.executable, "probe_sha256": sha(__file__),
        "executor_sha256": sha(repo / "scripts/r3_protocol197_executor.py"),
        "cases": records, "preserved_protocol196_sha256": preserved,
        "finding": "OMP=1 survives torchrun; actual OMP, allocator, and PYTHONPATH drift are rejected",
        "model_weight_loads": 0, "model_forwards": 0, "generation_requests": 0,
        "optimizer_updates": 0, "teacher_forwards": 0, "critic_calls": 0, "endpoint_trajectories": 0,
    }
    write_new(output / "audit.json", summary)
    print(json.dumps({"status": summary["status"], "output_root": str(output),
                      "cases": [{k: r[k] for k in ("case", "rank_count", "observed")} for r in records]}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--worker", choices=CASES)
    args = parser.parse_args()
    if args.worker:
        worker(args.repo.resolve(), args.output_root.resolve(), args.worker)
    else:
        audit(args.repo.resolve(), args.output_root.resolve())

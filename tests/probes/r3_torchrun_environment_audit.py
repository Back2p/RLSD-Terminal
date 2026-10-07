"""Model-free audit of the retired P196 validator through real eight-worker torchrun.

Only temporary fixture roots are patched. The production CLI and validator are
called unchanged; a test-only import sentinel stops before the first torch
import in the model child. The torchrun launcher itself imports CPU PyTorch.
This audit is not production Gate E qualification and cannot authorize a claim.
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
    "legacy_unset": "REJECT_OMP_MISMATCH",
    "explicit_one": "REACHED_PRE_MODEL_BOUNDARY",
    "tampered_omp": "REJECT_OMP_MISMATCH",
    "tampered_allocator": "REACHED_PRE_MODEL_BOUNDARY",
}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_new(path, value):
    with Path(path).open("x") as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")


def fixture_executor(repo, root):
    sys.path.insert(0, str(repo / "scripts"))
    executor = importlib.import_module("r3_protocol196_executor")
    executor.GATE_E_ROOT = root
    executor.SOURCE_QUALIFICATION = root / "fixture_qualification.json"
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
    actual_omp = os.environ.get("OMP_NUM_THREADS")
    actual_allocator = os.environ.get("PYTORCH_CUDA_ALLOC_CONF")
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
        observed = "REJECT_OMP_MISMATCH" if error.endswith(
            "environment mismatch: OMP_NUM_THREADS"
        ) else "UNEXPECTED_REJECTION"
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
        "actual_allocator": actual_allocator, "cuda_visible_devices": "",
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
    preserved = {p.name: sha(p) for p in retired.iterdir() if p.is_file()}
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
        claim = {
            "status": executor.GATE_E_CLAIM_STATUS, "protocol": "Protocol196",
            "stage": "gate-e-load-only", "job_id": executor.JOB_GATE_E,
            "session_name": executor.JOB_GATE_E, "argv": executor.gate_e_child_argv(),
            "source_qualification_sha256": qualification_sha,
            "environment": environment, "environment_sha256": executor.canonical_sha(environment),
            "retry_permitted": False, "resume_permitted": False,
            "model_inventory_sha256": executor.EXPECTED_MODEL_INVENTORY,
        }
        write_new(claim_path, claim)
        write_new(root / f"{executor.JOB_GATE_E}.tmux_submission_attempted.json", {"fixture_only": True})
        write_new(root / f"{executor.JOB_GATE_E}.claim_attestation.json", {
            "status": executor.GATE_E_CLAIM_ATTESTATION_STATUS,
            "claim_sha256": sha(claim_path), "retry_permitted": False,
        })
        command = [sys.executable, "-m", "torch.distributed.run", "--standalone",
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
    if preserved != {p.name: sha(p) for p in retired.iterdir() if p.is_file()}:
        raise RuntimeError("retired evidence changed during audit")
    summary = {
        "status": "PROTOCOL197_REVIEW_TORCHRUN_ENVIRONMENT_AUDIT_COMPLETE",
        "production_qualification": False,
        "scope": "real torchrun plus retired production CLI/validator with isolated test fixtures",
        "python": sys.executable, "probe_sha256": sha(__file__),
        "executor_sha256": sha(repo / "scripts/r3_protocol196_executor.py"),
        "cases": records, "preserved_protocol196_sha256": preserved,
        "finding": "explicit OMP=1 fixes default injection; allocator drift is falsely accepted by retired validator",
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

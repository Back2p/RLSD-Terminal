"""Scratch-only producer/consumer + four-rank pre-model rehearsal and seal gate."""
from __future__ import annotations

import argparse
import contextlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/evidence/r3_text_reconstructed_20261002/status"
SCRATCH_PARENT = Path("/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/protocol192_rehearsals")


def modules(scratch=None):
    import r3_protocol192_executor as ex
    trainer, endpoint, supervisor = ex.import_runtime_modules()
    if scratch is not None:
        original = ex.configure_modules
        ex.DATA_DIR = scratch / "data"
        ex.STATUS_ROOT = scratch / "status"
        ex.RUN_ROOT = scratch / "scratch-run"
        ex.ENDPOINT_ROOT = scratch / "unused-endpoint"
        ex.AUTHORIZATION = scratch / "fixture-authorization.json"
        ex.EXECUTION_BINDING = scratch / "fixture-binding.json"

        def configure(t, e):
            original(t, e)
            t.PROTOCOL192_AUTHORIZATION = ex.AUTHORIZATION

        ex.configure_modules = configure
        configure(trainer, endpoint)
    return ex, trainer, supervisor


def payloads(ex, trainer):
    old = EVIDENCE / "protocol190_20261005"
    auth = json.loads((old / "R3_PROTOCOL190_MODEL_CALL_AUTHORIZED.json").read_text())
    binding = json.loads((old / "execution_manifest_protocol190.json").read_text())
    def translate(value):
        return json.loads(json.dumps(value).replace("Protocol190", "Protocol192")
                          .replace("PROTOCOL190", "PROTOCOL192")
                          .replace("protocol190", "protocol192")
                          .replace("protocol192_20261005", "protocol192_20261006"))
    auth, binding = translate(auth), translate(binding)
    sources = trainer.execution_source_hashes()
    for item in (auth, binding):
        item.update(training_run_root=str(ex.RUN_ROOT), endpoint_run_root=str(ex.ENDPOINT_ROOT),
                    status_root=str(ex.STATUS_ROOT))
        if item["training_config"] != trainer.TRAINING_CONFIG:
            raise RuntimeError("scientific configuration drift")
    auth["source_bindings"] = sources
    binding["execution_source_sha256"] = sources
    raw = (json.dumps(auth, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
    binding["authorization_sha256"] = ex.sha_bytes(raw)
    return auth, binding


def guard_scratch(path):
    path = path.resolve()
    if path.parent != SCRATCH_PARENT or path.is_symlink():
        raise RuntimeError("rehearsal must use an immediate isolated scratch child")
    return path


def coordinate(scratch):
    scratch = guard_scratch(scratch)
    scratch.mkdir(parents=True, exist_ok=False)
    ex, trainer, supervisor = modules(scratch)
    ex.DATA_DIR.mkdir()
    for name in ("training_manifest.json", "selected19_sft.jsonl"):
        shutil.copyfile(trainer.DATA_DIR / name, ex.DATA_DIR / name)
    auth, binding = payloads(ex, trainer)
    ex.write_new_json(ex.AUTHORIZATION, auth)
    ex.write_new_json(ex.EXECUTION_BINDING, binding)
    shutil.copyfile(ex.EXECUTION_BINDING, trainer.PROTOCOL192_EXECUTION_MANIFEST)
    ex.training_preflight()
    real_run = subprocess.run
    transported = []

    def transport(argv, **kwargs):
        if argv[:2] != ["tmux", "new-session"]:
            return real_run(argv, **kwargs)
        if transported:
            raise RuntimeError("rehearsal transport duplicated")
        transported.append(argv)
        claim = ex.read_json(ex.STATUS_ROOT / f"{ex.JOB_TRAIN}.claim.json")
        worker_argv = [ex.PYTHON, "-m", "torch.distributed.run", "--standalone",
                       "--nnodes=1", "--nproc_per_node=4", "--max_restarts=0",
                       str(Path(__file__).resolve()), "worker", "--scratch", str(scratch)]
        with (scratch / "workers.log").open("xb") as log:
            result = real_run(worker_argv, cwd=ROOT, env=claim["environment"],
                              stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                              timeout=600, check=False)
        return subprocess.CompletedProcess(argv, result.returncode, "CPU rehearsal transport", "")

    subprocess.run = transport
    try:
        ex.dispatch("training")
    finally:
        subprocess.run = real_run
    ranks = [ex.read_json(scratch / f"rank{i}.json") for i in range(4)]
    if any(r["status"] != "PREMODEL_BOUNDARY_REACHED" or r["cuda_initialized"]
           or any(r["loader_calls"].values()) for r in ranks):
        raise RuntimeError("one or more rehearsal ranks failed")
    production_roots = [ex.R3_ROOT / "runs/sft_protocol192_selected19_seed17_3epoch",
                        ex.R3_ROOT / "runs/endpoint_sft_protocol192_u15_seed17_eval40",
                        ex.R3_ROOT / "status_protocol192_20261006"]
    ex.require_absent(*production_roots)
    attestation = {
        "status": "R3_PROTOCOL192_INTEGRATED_PREMODEL_PASS",
        "source_bindings": trainer.execution_source_hashes(),
        "ranks": ranks, "transport_substituted": True,
        "transport_description": "real marker writer; tmux replaced by synchronous four-worker CPU launch",
        "production_roots_absent": True, "model_loads": 0, "optimizer_updates": 0,
        "generation_requests": 0, "endpoint_trajectories": 0,
        "worker_log_sha256": ex.sha_file(scratch / "workers.log"),
        "scratch_root": str(scratch), "fixture_authorization_not_for_production": True,
    }
    ex.write_new_json(scratch / "attestation.json", attestation)
    print(json.dumps(attestation, sort_keys=True))


def worker(scratch):
    scratch = guard_scratch(scratch)
    ex, trainer, _ = modules(scratch)
    import torch
    import torch.distributed as dist
    import transformers
    from r3_sft_protocol189_premodel_worker import first_model_loader_line, PremodelBoundaryReached
    if torch.cuda.is_initialized():
        raise RuntimeError("CUDA initialized before rehearsal")
    original_init = dist.init_process_group
    backend_calls = []
    def init(*args, **kwargs):
        if kwargs.get("backend") != "nccl":
            raise RuntimeError("unexpected trainer backend")
        backend_calls.append("nccl->gloo")
        kwargs["backend"] = "gloo"
        return original_init(*args, **kwargs)
    dist.init_process_group = init
    torch.cuda.set_device = lambda index: None
    calls = {"tokenizer": 0, "model": 0}
    def deny(kind):
        def loader(*args, **kwargs):
            calls[kind] += 1
            raise RuntimeError("loader reached during model-free rehearsal")
        return loader
    transformers.AutoTokenizer.from_pretrained = staticmethod(deny("tokenizer"))
    transformers.AutoModelForCausalLM.from_pretrained = staticmethod(deny("model"))
    original_write = trainer.write_new_json
    def write(path, record):
        if path != trainer.RUN_DIR / "RUN_STARTED.json":
            raise RuntimeError("unexpected pre-model write")
        original_write(trainer.RUN_DIR / "REHEARSAL_ROOT_CLAIMED.json",
                       {**record, "status": "SCRATCH_REHEARSAL_ONLY"})
    trainer.write_new_json = write
    boundary, _ = first_model_loader_line(trainer.train)
    def trace(frame, event, arg):
        if frame.f_code is trainer.train.__code__ and event == "line" and frame.f_lineno == boundary:
            raise PremodelBoundaryReached
        return trace
    rank = int(os.environ["RANK"])
    try:
        sys.settrace(trace)
        try:
            ex.training_child()
        except PremodelBoundaryReached:
            record = {"status": "PREMODEL_BOUNDARY_REACHED", "rank": rank,
                      "loader_calls": calls, "cuda_initialized": torch.cuda.is_initialized(),
                      "backend_calls": backend_calls,
                      "dispatch_evidence": trainer.require_protocol192_training_dispatch()}
        else:
            raise RuntimeError("trainer returned before expected boundary")
    finally:
        sys.settrace(None)
        if dist.is_initialized():
            dist.destroy_process_group()
    if backend_calls != ["nccl->gloo"] or (trainer.RUN_DIR / "RUN_STARTED.json").exists():
        raise RuntimeError("rehearsal root/backend contract failed")
    ex.write_new_json(scratch / f"rank{rank}.json", record)


def seal(attestation_path):
    raise RuntimeError("Protocol192 is model-free candidate only; production authorization prohibited")
    ex, trainer, _ = modules()
    attestation = ex.read_json(attestation_path)
    if (attestation.get("status") != "R3_PROTOCOL192_INTEGRATED_PREMODEL_PASS"
            or attestation.get("source_bindings") != trainer.execution_source_hashes()
            or len(attestation.get("ranks", [])) != 4
            or {r.get("rank") for r in attestation.get("ranks", [])} != {0, 1, 2, 3}
            or any(r.get("status") != "PREMODEL_BOUNDARY_REACHED"
                   or r.get("cuda_initialized") is not False
                   or r.get("loader_calls") != {"tokenizer": 0, "model": 0}
                   or r.get("backend_calls") != ["nccl->gloo"]
                   for r in attestation.get("ranks", []))
            or any(attestation.get(key) != 0 for key in
                   ("model_loads", "optimizer_updates", "generation_requests", "endpoint_trajectories"))
            or attestation.get("production_roots_absent") is not True):
        raise RuntimeError("exact candidate has no integrated pre-model qualification")
    auth, binding = payloads(ex, trainer)
    ex.require_absent(ex.AUTHORIZATION, ex.EXECUTION_BINDING)
    ex.write_new_json(ex.AUTHORIZATION, auth)
    ex.write_new_json(ex.EXECUTION_BINDING, binding)
    print(json.dumps({"authorization_sha256": ex.sha_file(ex.AUTHORIZATION),
                      "binding_sha256": ex.sha_file(ex.EXECUTION_BINDING)}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("coordinate", "worker", "seal"))
    parser.add_argument("--scratch", type=Path)
    parser.add_argument("--attestation", type=Path)
    args = parser.parse_args()
    if args.mode == "seal":
        seal(args.attestation)
    elif args.mode == "worker":
        worker(args.scratch)
    else:
        coordinate(args.scratch)

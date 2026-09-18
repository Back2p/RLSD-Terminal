#!/usr/bin/env python3
"""Run one model-free Formal v2.1 training-window candidate end to end."""

from __future__ import annotations

import argparse
import json
import shlex
import subprocess
import sys
from pathlib import Path


def run(cmd: list[str], *, capture: bool = True, timeout: int | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, text=True, capture_output=capture, timeout=timeout, check=False)


def fail_record(index: int, task_id: str, stage: str, cls: str, detail: str) -> dict:
    return {
        "schema_version": "formal_v21_training_screen_attempt_v1",
        "ordered_index": index,
        "task_id": task_id,
        "status": "ATTEMPT_FAILED_NEEDS_REVIEW",
        "failure_stage": stage,
        "failure_class": cls,
        "detail": detail[-4000:],
        "model_calls": 0,
        "target_model_reward_rollouts": 0,
        "optimizer_updates": 0,
        "formal_evaluation_trajectories": 0,
    }


def append_jsonl(path: Path, record: dict) -> None:
    with path.open("a") as f:
        f.write(json.dumps(record, sort_keys=True, ensure_ascii=False) + "\n")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", type=int, required=True)
    ap.add_argument("--repo-root", type=Path, required=True)
    ap.add_argument("--source-root", type=Path, required=True)
    ap.add_argument("--ordered-universe", type=Path, required=True)
    ap.add_argument("--server", default="ywj@120.221.130.26")
    ap.add_argument("--ssh-port", default="56015")
    ap.add_argument("--server-root", default="/mnt/data/ywj/formal_v21_materialization")
    ap.add_argument("--attempt-log", type=Path, required=True)
    ap.add_argument("--server-result-dir", type=Path, required=True)
    ap.add_argument("--server-log-dir", type=Path, required=True)
    ap.add_argument("--work-root", type=Path, default=Path("/tmp/formal_v21_materialization"))
    ap.add_argument(
        "--build-network",
        choices=("default", "host"),
        default="default",
        help="Generic Docker build network mode authorized by the current recovery task.",
    )
    ap.add_argument(
        "--proxy-mode",
        choices=("default", "pypi-bypass"),
        default="default",
        help="Generic per-build proxy mode authorized by the current recovery task.",
    )
    args = ap.parse_args()

    universe = json.loads(args.ordered_universe.read_text())
    candidate = next(x for x in universe["ordered_candidates"] if x["ordered_index"] == args.index)
    task_id = candidate["task_id"]
    name = f"{args.index:04d}_{task_id}"
    relay_dir = args.work_root / "relay" / name
    relay_dir.mkdir(parents=True, exist_ok=True)
    build_log = relay_dir / "local_build.log"
    source_task = args.source_root / candidate["source_relative_task_path"]

    preflight = run(["docker", "buildx", "inspect", "desktop-linux", "--bootstrap"], timeout=120)
    preflight_text = (preflight.stdout or "") + (preflight.stderr or "")
    if preflight.returncode != 0 or "linux/amd64" not in preflight_text or "Status:           running" not in preflight_text:
        record = fail_record(args.index, task_id, "builder_preflight", "INFRA_BUILDER_UNHEALTHY", preflight_text)
        record["infrastructure_retry_required"] = True
        append_jsonl(args.attempt_log, record)
        print(json.dumps(record, ensure_ascii=False))
        return 75

    sparse = run(["git", "-C", str(args.source_root), "sparse-checkout", "set", candidate["source_relative_task_path"]], timeout=120)
    if sparse.returncode != 0:
        record = fail_record(args.index, task_id, "source_sparse_checkout", "INFRA_SOURCE_SYNC", sparse.stderr or sparse.stdout)
        record["infrastructure_retry_required"] = True
        append_jsonl(args.attempt_log, record)
        print(json.dumps(record, ensure_ascii=False))
        return 75

    build = run([
        sys.executable,
        str(args.repo_root / "scripts/formal_v21_build_candidate.py"),
        "--source-root", str(args.source_root),
        "--ordered-universe", str(args.ordered_universe),
        "--ordered-index", str(args.index),
        "--output-dir", str(relay_dir),
        "--network", args.build_network,
        "--proxy-mode", args.proxy_mode,
    ], timeout=3600)
    build_text = (build.stdout or "") + (build.stderr or "")
    build_log.write_text(build_text)
    if build.returncode != 0:
        record = fail_record(args.index, task_id, "local_build", "BUILD_FAILED_UNCLASSIFIED", build_text)
        record["infrastructure_retry_required"] = True
        record["build_log"] = str(build_log)
        append_jsonl(args.attempt_log, record)
        print(json.dumps(record, ensure_ascii=False))
        return 75

    build_records = []
    for line in build_text.splitlines():
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict) and value.get("archive"):
            build_records.append(value)
    if not build_records:
        record = fail_record(args.index, task_id, "local_build_manifest", "BUILD_MANIFEST_MISSING", build_text)
        record["infrastructure_retry_required"] = True
        append_jsonl(args.attempt_log, record)
        print(json.dumps(record, ensure_ascii=False))
        return 75
    manifest = build_records[-1]
    archive = Path(manifest["archive"])
    relay_manifest = Path(manifest["manifest"])
    remote_archive = f"{args.server_root}/relay/{archive.name}"
    remote_manifest = f"{args.server_root}/relay/{relay_manifest.name}"
    scp_base = ["scp", "-P", args.ssh_port, "-o", "ConnectTimeout=30"]
    for local_path in (archive, relay_manifest):
        copied = run(scp_base + [str(local_path), f"{args.server}:{args.server_root}/relay/"], timeout=3600)
        if copied.returncode != 0:
            record = fail_record(args.index, task_id, "relay", "INFRA_RELAY_FAILED", copied.stderr or copied.stdout)
            record["infrastructure_retry_required"] = True
            append_jsonl(args.attempt_log, record)
            print(json.dumps(record, ensure_ascii=False))
            return 75

    sif = f"{args.server_root}/sif/{name}.sif"
    result_path = f"{args.server_root}/results/{name}.json"
    runtime_root = f"{args.server_root}/runtime/{name}"
    qualify = " ".join([
        "set -e;",
        f"R={shlex.quote(args.server_root)};",
        f"A={shlex.quote(remote_archive)};",
        f"M={shlex.quote(remote_manifest)};",
        f"S={shlex.quote(sif)};",
        f"O={shlex.quote(result_path)};",
        f"PYTHONPATH=$R/repo_ordered_universe/src /mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python",
        "$R/repo_ordered_universe/scripts/formal_v21_import_and_qualify.py",
        "--archive \"$A\" --relay-manifest \"$M\"",
        "--source-root /mnt/data/ywj/formal_v21_source/termigen_terminal_bench_env_from_local",
        "--project-root \"$R\" --sif \"$S\"",
        f"--runtime-root {shlex.quote(runtime_root)}",
        "--apptainer /mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/apptainer-1.5.3/bin/apptainer",
        "--output \"$O\"",
    ])
    qualified = run(["ssh", "-p", args.ssh_port, "-o", "ConnectTimeout=30", args.server, qualify], timeout=3600)
    qualified_text = (qualified.stdout or "") + (qualified.stderr or "")
    if qualified.returncode != 0:
        record = fail_record(args.index, task_id, "server_import_or_qualification", "INFRA_OR_GENERIC_QUALIFICATION_FAILURE", qualified_text)
        record["infrastructure_retry_required"] = True
        append_jsonl(args.attempt_log, record)
        print(json.dumps(record, ensure_ascii=False))
        return 75

    local_result = args.server_result_dir / f"{name}.json"
    local_log = args.server_log_dir / f"{name}.qualification.log"
    fetched_result = run(scp_base + [f"{args.server}:{result_path}", str(local_result)], timeout=600)
    if fetched_result.returncode != 0:
        record = fail_record(args.index, task_id, "evidence_retrieval", "INFRA_EVIDENCE_RETRIEVAL_FAILED", fetched_result.stderr or fetched_result.stdout)
        record["infrastructure_retry_required"] = True
        append_jsonl(args.attempt_log, record)
        print(json.dumps(record, ensure_ascii=False))
        return 75
    try:
        result = json.loads(local_result.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        record = fail_record(args.index, task_id, "server_result", "QUALIFICATION_RESULT_INVALID", str(exc))
        record["infrastructure_retry_required"] = True
        append_jsonl(args.attempt_log, record)
        print(json.dumps(record, ensure_ascii=False))
        return 75
    fetched_log = run(scp_base + [f"{args.server}:{args.server_root}/logs/{name}.qualification.log", str(local_log)], timeout=600)
    if fetched_log.returncode != 0:
        record = fail_record(args.index, task_id, "evidence_retrieval", "INFRA_EVIDENCE_RETRIEVAL_FAILED", fetched_log.stderr or fetched_log.stdout)
        record["infrastructure_retry_required"] = True
        append_jsonl(args.attempt_log, record)
        print(json.dumps(record, ensure_ascii=False))
        return 75
    if result.get("ordered_index") != args.index or result.get("task_id") != task_id:
        record = fail_record(args.index, task_id, "server_result", "QUALIFICATION_RESULT_IDENTITY_MISMATCH", json.dumps(result))
        record["infrastructure_retry_required"] = True
        append_jsonl(args.attempt_log, record)
        print(json.dumps(record, ensure_ascii=False))
        return 75

    result["local_build_log"] = str(build_log)
    result["local_build_log_sha256"] = __import__("hashlib").sha256(build_log.read_bytes()).hexdigest()
    result["screening_status"] = "MODEL_FREE_STRUCTURAL_ONLY"
    append_jsonl(args.attempt_log, result)

    cleanup = run(["ssh", "-p", args.ssh_port, "-o", "ConnectTimeout=30", args.server, "rm", "--", remote_archive, remote_manifest], timeout=120)
    if cleanup.returncode != 0:
        print(json.dumps({"warning": "relay_cleanup_failed", "detail": cleanup.stderr or cleanup.stdout}, ensure_ascii=False))
    tag = f"termigen/{task_id.lower()}:03bddac-linux-amd64"
    run(["docker", "rmi", tag], timeout=120)
    try:
        archive.unlink()
        relay_manifest.unlink()
    except FileNotFoundError:
        pass
    print(json.dumps({"status": result["status"], "ordered_index": args.index, "task_id": task_id, "result": str(local_result)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

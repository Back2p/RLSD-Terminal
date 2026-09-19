#!/usr/bin/env python3
"""Materialize one frozen Formal v2.2 DEV task without model execution.

The task source is staged locally only for the networked Docker build. The
server already contains the pinned source tree and performs the independent
source/hash check, offline Apptainer import, and model-free qualification.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess


SOURCE_COMMIT = "03bddac74ada2fa344df0e93b4a3ace2034294d1"
PLATFORM = "linux/amd64"


def digest_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def digest_tree(root: Path) -> str:
    h = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = path.relative_to(root).as_posix().encode()
        h.update(len(rel).to_bytes(8, "big"))
        h.update(rel)
        h.update(path.stat().st_size.to_bytes(8, "big"))
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                h.update(chunk)
    return h.hexdigest()


def run(cmd: list[str], *, timeout: int | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, text=True, capture_output=True, check=False, timeout=timeout)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-id", required=True)
    ap.add_argument("--source-root", type=Path, required=True)
    ap.add_argument("--frozen-manifest", type=Path, required=True)
    ap.add_argument("--output-root", type=Path, required=True)
    ap.add_argument("--server", default="ywj@120.221.130.26")
    ap.add_argument("--ssh-port", default="56015")
    ap.add_argument("--server-root", default="/mnt/data/ywj/formal_v22_stage0a_dev_materialization")
    ap.add_argument("--builder", default="desktop-linux")
    ap.add_argument("--network", choices=("default", "host"), default="host")
    ap.add_argument("--proxy-mode", choices=("default", "pypi-bypass"), default="pypi-bypass")
    args = ap.parse_args()

    frozen = json.loads(args.frozen_manifest.read_text(encoding="utf-8"))
    row = next((item for item in frozen["tasks"] if item["task_id"] == args.task_id), None)
    if row is None:
        raise SystemExit(f"task is not in frozen DEV manifest: {args.task_id}")

    task_root = args.source_root / "environments_harbor" / args.task_id
    required = [
        task_root / "instruction.md",
        task_root / "task.toml",
        task_root / "environment" / "Dockerfile",
        task_root / "tests" / "test.sh",
    ]
    if not all(path.is_file() for path in required):
        raise SystemExit(f"staged task is incomplete: {task_root}")
    checks = {
        "task_tree_sha256": digest_tree(task_root),
        "instruction_sha256": digest_file(task_root / "instruction.md"),
        "task_toml_sha256": digest_file(task_root / "task.toml"),
        "dockerfile_sha256": digest_file(task_root / "environment" / "Dockerfile"),
        "tests_tree_sha256": digest_tree(task_root / "tests"),
        "test_sh_sha256": digest_file(task_root / "tests" / "test.sh"),
    }
    expected = {
        "task_tree_sha256": row["tree_sha256"],
        "instruction_sha256": row["instruction_sha256"],
        "task_toml_sha256": row["task_toml_sha256"],
        "dockerfile_sha256": row["dockerfile_sha256"],
        "tests_tree_sha256": digest_tree(task_root / "tests"),
        "test_sh_sha256": row["test_sh_sha256"],
    }
    if checks["task_tree_sha256"] != expected["task_tree_sha256"]:
        raise SystemExit(f"local task tree mismatch: {checks['task_tree_sha256']} != {expected['task_tree_sha256']}")
    for key in ("instruction_sha256", "task_toml_sha256", "dockerfile_sha256", "test_sh_sha256"):
        if checks[key] != expected[key]:
            raise SystemExit(f"local {key} mismatch: {checks[key]} != {expected[key]}")

    out = args.output_root / args.task_id
    relay = out / "relay"
    relay.mkdir(parents=True, exist_ok=True)
    short_commit = SOURCE_COMMIT[:7]
    tag = f"termigen/{args.task_id.lower()}:{short_commit}-linux-amd64"
    archive = relay / f"termigen_dev_{row['freeze_index']:02d}_{args.task_id}_{short_commit}_linux_amd64.tar"
    relay_manifest = relay / f"{archive.stem}.manifest.json"
    if archive.exists() or relay_manifest.exists():
        raise SystemExit(f"refusing to overwrite existing local relay artifact: {out}")

    builder = run(["docker", "buildx", "inspect", "--builder", args.builder, "--bootstrap"], timeout=180)
    builder_text = (builder.stdout or "") + (builder.stderr or "")
    if builder.returncode != 0 or "linux/amd64" not in builder_text or "Status:           running" not in builder_text:
        raise SystemExit(f"builder preflight failed:\n{builder_text[-4000:]}")

    build_cmd = [
        "docker", "buildx", "build", "--builder", args.builder,
        "--platform", PLATFORM, "--pull=false", "--load", "--tag", tag,
        "--file", str(task_root / "environment" / "Dockerfile"),
    ]
    if args.network == "host":
        build_cmd.append("--network")
        build_cmd.append("host")
    if args.proxy_mode == "pypi-bypass":
        for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
            build_cmd += ["--build-arg", f"{name}="]
        for name in ("NO_PROXY", "no_proxy"):
            build_cmd += ["--build-arg", f"{name}=pypi.org,files.pythonhosted.org"]
    build_cmd.append(str(task_root / "environment"))
    build = run(build_cmd, timeout=3600)
    build_log = out / "local_build.log"
    build_log.write_text((build.stdout or "") + (build.stderr or ""), encoding="utf-8")
    if build.returncode != 0:
        raise SystemExit(f"Docker build failed; see {build_log}")

    inspect = run(["docker", "image", "inspect", tag, "--format", "{{.Id}}|{{.Os}}|{{.Architecture}}|{{json .RepoDigests}}"])
    if inspect.returncode != 0:
        raise SystemExit(f"image inspect failed: {inspect.stderr}")
    image_id, image_os, image_arch, repo_digests = inspect.stdout.strip().split("|", 3)
    if (image_os, image_arch) != ("linux", "amd64"):
        raise SystemExit(f"image platform mismatch: {image_os}/{image_arch}")
    saved = run(["docker", "image", "save", "--output", str(archive), tag], timeout=3600)
    if saved.returncode != 0:
        raise SystemExit(f"image save failed: {saved.stderr}")
    archive_payload = {
        "schema_version": "formal_v22_stage0a_dev_relay_manifest_v1",
        "status": "LOCAL_LINUX_AMD64_ARCHIVE_BUILT",
        "freeze_index": row["freeze_index"],
        "ordered_index": row["freeze_index"],
        "source_commit": SOURCE_COMMIT,
        "task_id": args.task_id,
        **checks,
        "platform": PLATFORM,
        "build_network": args.network,
        "proxy_mode": args.proxy_mode,
        "archive_name": archive.name,
        "archive_bytes": archive.stat().st_size,
        "archive_sha256": digest_file(archive),
        "image_id": image_id,
        "repo_digests_raw": repo_digests,
        "image_os": image_os,
        "image_architecture": image_arch,
        "server_network_required_for_import_or_run": False,
        "model_calls": 0,
        "target_model_reward_rollouts": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "formal_evaluation_trajectories": 0,
    }
    relay_manifest.write_text(json.dumps(archive_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    remote_relay = f"{args.server_root}/relay"
    remote_sif = f"{args.server_root}/sif/{row['freeze_index']:02d}_{args.task_id}.sif"
    remote_result = f"{args.server_root}/results/{row['freeze_index']:02d}_{args.task_id}.json"
    remote_runtime = f"{args.server_root}/runtime/{row['freeze_index']:02d}_{args.task_id}"
    remote_log = f"{args.server_root}/logs/{row['freeze_index']:02d}_{args.task_id}.qualification.log"
    ssh = ["ssh", "-p", args.ssh_port, "-o", "ConnectTimeout=30", args.server]
    scp = ["scp", "-P", args.ssh_port, "-o", "ConnectTimeout=30"]
    made = run(ssh + [f"mkdir -p {args.server_root}/relay {args.server_root}/sif {args.server_root}/results {args.server_root}/runtime {args.server_root}/logs {args.server_root}/cache {args.server_root}/tmp"], timeout=120)
    if made.returncode != 0:
        raise SystemExit(f"server directory setup failed: {made.stderr}")
    for path in (archive, relay_manifest):
        copied = run(scp + [str(path), f"{args.server}:{remote_relay}/"], timeout=3600)
        if copied.returncode != 0:
            raise SystemExit(f"relay failed for {path}: {copied.stderr}")

    remote_archive = f"{remote_relay}/{archive.name}"
    remote_manifest = f"{remote_relay}/{relay_manifest.name}"
    qualify = (
        "set -eu; "
        f"R=/mnt/data/ywj/formal_v21_materialization/repo_ordered_universe; "
        f"PYTHONPATH=$R/src /mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python "
        f"$R/scripts/formal_v21_import_and_qualify.py "
        f"--archive {remote_archive!r} --relay-manifest {remote_manifest!r} "
        f"--source-root /mnt/data/ywj/formal_v21_source/termigen_terminal_bench_env_from_local "
        f"--project-root {args.server_root!r} --sif {remote_sif!r} "
        f"--runtime-root {remote_runtime!r} "
        f"--apptainer /mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/apptainer-1.5.3/bin/apptainer "
        f"--output {remote_result!r}"
    )
    qualified = run(ssh + [qualify], timeout=3600)
    (out / "server_qualification.log").write_text(
        (qualified.stdout or "") + (qualified.stderr or ""), encoding="utf-8"
    )
    if qualified.returncode != 0:
        raise SystemExit(f"server import/qualification failed; see {out / 'server_qualification.log'}")
    fetched = run(scp + [f"{args.server}:{remote_result}", str(out / "qualification.json")], timeout=600)
    if fetched.returncode != 0:
        raise SystemExit(f"qualification evidence fetch failed: {fetched.stderr}")
    fetched_log = run(scp + [f"{args.server}:{remote_log}", str(out / "qualification.log")], timeout=600)
    if fetched_log.returncode != 0:
        raise SystemExit(f"qualification log fetch failed: {fetched_log.stderr}")
    result = json.loads((out / "qualification.json").read_text(encoding="utf-8"))
    if result.get("task_id") != args.task_id or result.get("ordered_index") != row["freeze_index"]:
        raise SystemExit(f"qualification identity mismatch: {result}")

    # After the server has independently verified the archive and SIF, remove
    # only this task's relay files and image; BuildKit cache is untouched.
    cleanup_server = run(ssh + [f"rm -f -- {remote_archive!r} {remote_manifest!r}"], timeout=120)
    cleanup_local = run(["docker", "image", "rm", tag], timeout=180)
    archive.unlink(missing_ok=True)
    relay_manifest.unlink(missing_ok=True)
    cleanup = {
        "server_relay_cleanup_returncode": cleanup_server.returncode,
        "local_image_cleanup_returncode": cleanup_local.returncode,
        "local_archive_deleted": not archive.exists(),
        "local_relay_manifest_deleted": not relay_manifest.exists(),
        "buildkit_cache_pruned": False,
    }
    (out / "cleanup.json").write_text(json.dumps(cleanup, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    result["local_materialization"] = {
        "build_log": str(build_log),
        "build_log_sha256": digest_file(build_log),
        "archive_sha256": archive_payload["archive_sha256"],
        "archive_bytes": archive_payload["archive_bytes"],
        "relay_manifest": archive_payload,
        "cleanup": cleanup,
    }
    (out / "sealed_result.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": result.get("status"), "task_id": args.task_id, "freeze_index": row["freeze_index"], "sif": result.get("sif"), "checks": result.get("checks")}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

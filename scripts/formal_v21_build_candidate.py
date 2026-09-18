#!/usr/bin/env python3
"""Build one frozen Formal v2.1 candidate on the networked local machine."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

SOURCE_COMMIT = "03bddac74ada2fa344df0e93b4a3ace2034294d1"
PLATFORM = "linux/amd64"


def digest_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def digest_tree(root: Path) -> str:
    h = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = path.relative_to(root).as_posix().encode()
        h.update(len(rel).to_bytes(8, "big"))
        h.update(rel)
        h.update(path.stat().st_size.to_bytes(8, "big"))
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
    return h.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--ordered-universe", type=Path, required=True)
    parser.add_argument("--ordered-index", type=int, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--builder", default="desktop-linux")
    parser.add_argument(
        "--network",
        choices=("default", "host"),
        default="default",
        help="Generic Docker build network mode; host is allowed only by the approved recovery task.",
    )
    parser.add_argument(
        "--proxy-mode",
        choices=("default", "pypi-bypass"),
        default="default",
        help="Generic per-build proxy mode authorized by the approved recovery task.",
    )
    args = parser.parse_args()

    manifest = json.loads(args.ordered_universe.read_text(encoding="utf-8"))
    assert manifest["assertions"]["candidate_builds_started"] is False
    rows = [r for r in manifest["ordered_candidates"] if r["ordered_index"] == args.ordered_index]
    if len(rows) != 1:
        raise SystemExit(f"ordered index is not unique: {args.ordered_index}")
    row = rows[0]
    task_id = row["task_id"]

    observed_commit = subprocess.check_output(
        ["git", "-C", str(args.source_root), "rev-parse", "HEAD"], text=True
    ).strip()
    if observed_commit != SOURCE_COMMIT:
        raise SystemExit(f"source commit mismatch: {observed_commit}")

    task_root = args.source_root / "environments_harbor" / task_id
    dockerfile = task_root / "environment" / "Dockerfile"
    instruction = task_root / "instruction.md"
    task_toml = task_root / "task.toml"
    tests_root = task_root / "tests"
    test_sh = tests_root / "test.sh"
    for path in (dockerfile, instruction, task_toml, test_sh):
        if not path.is_file():
            raise SystemExit(f"required task file missing: {path}")

    checks = {
        "task_tree_sha256": digest_tree(task_root),
        "instruction_sha256": digest_file(instruction),
        "task_toml_sha256": digest_file(task_toml),
        "dockerfile_sha256": digest_file(dockerfile),
        "tests_tree_sha256": digest_tree(tests_root),
        "test_sh_sha256": digest_file(test_sh),
    }
    for key, expected in checks.items():
        if expected != row[key]:
            raise SystemExit(f"{key} mismatch: {expected} != {row[key]}")

    builder_info = subprocess.run(
        ["docker", "buildx", "inspect", "--builder", args.builder, "--bootstrap"],
        text=True,
        capture_output=True,
        check=False,
    )
    builder_text = builder_info.stdout + builder_info.stderr
    if builder_info.returncode != 0 or "linux/amd64" not in builder_text:
        raise SystemExit("Docker builder is not ready for linux/amd64")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    short_commit = SOURCE_COMMIT[:7]
    tag_task_id = task_id.lower()
    tag = f"termigen/{tag_task_id}:{short_commit}-linux-amd64"
    archive_name = f"termigen_{args.ordered_index:04d}_{task_id}_{short_commit}_linux_amd64.tar"
    archive = args.output_dir / archive_name
    relay_manifest = args.output_dir / f"{archive.stem}.manifest.json"
    if archive.exists() or relay_manifest.exists():
        raise SystemExit("refusing to overwrite an existing relay artifact")

    build_cmd = [
        "docker", "buildx", "build", "--builder", args.builder,
        "--platform", PLATFORM, "--load", "--tag", tag,
        "--file", str(dockerfile),
    ]
    if args.network == "host":
        build_cmd.extend(["--network", "host"])
    if args.proxy_mode == "pypi-bypass":
        for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
            build_cmd.extend(["--build-arg", f"{name}="])
        for name in ("NO_PROXY", "no_proxy"):
            build_cmd.extend(["--build-arg", f"{name}=pypi.org,files.pythonhosted.org"])
    build_cmd.append(str(task_root / "environment"))
    subprocess.run(build_cmd, check=True)
    image_meta = subprocess.check_output(
        [
            "docker", "image", "inspect", tag,
            "--format", "{{.Id}}|{{.Os}}|{{.Architecture}}|{{json .RepoDigests}}",
        ],
        text=True,
    ).strip()
    image_id, image_os, image_arch, repo_digests = image_meta.split("|", 3)
    if (image_os, image_arch) != ("linux", "amd64"):
        raise SystemExit(f"image platform mismatch: {image_os}/{image_arch}")

    subprocess.run(["docker", "image", "save", "--output", str(archive), tag], check=True)
    archive_bytes = archive.stat().st_size
    archive_sha256 = digest_file(archive)
    payload = {
        "schema_version": "formal_v21_candidate_relay_manifest_v1",
        "status": "LOCAL_LINUX_AMD64_ARCHIVE_BUILT",
        "ordered_index": args.ordered_index,
        "source_commit": SOURCE_COMMIT,
        "task_id": task_id,
        **checks,
        "platform": PLATFORM,
        "build_network": args.network,
        "proxy_mode": args.proxy_mode,
        "proxy_build_args": (
            {
                "HTTP_PROXY": "",
                "HTTPS_PROXY": "",
                "ALL_PROXY": "",
                "http_proxy": "",
                "https_proxy": "",
                "all_proxy": "",
                "NO_PROXY": "pypi.org,files.pythonhosted.org",
                "no_proxy": "pypi.org,files.pythonhosted.org",
            }
            if args.proxy_mode == "pypi-bypass"
            else {}
        ),
        "archive_name": archive_name,
        "archive_bytes": archive_bytes,
        "archive_sha256": archive_sha256,
        "image_id": image_id,
        "repo_digests_raw": repo_digests,
        "image_os": image_os,
        "image_architecture": image_arch,
        "server_network_required_for_import_or_run": False,
        "target_model_reward_rollouts": 0,
        "optimizer_updates": 0,
    }
    relay_manifest.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"archive": str(archive), "manifest": str(relay_manifest), **payload}, sort_keys=True))


if __name__ == "__main__":
    main()

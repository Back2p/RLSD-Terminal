#!/usr/bin/env python3
"""Model-free Path-Q/Path-S positive-control differential for Formal v2.2."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
from typing import Any

from terminal_rlsd import TermiGenSifEnv


SOURCE_COMMIT = "99f4c74b75faacf21e53d3dc01df170902e924cb"
TASK_IDS = (
    "task_000000_7f5e2ef2",
    "task_000000_f6529d5b",
    "task_000000_cd25eca8",
    "task_000000_5b2cfec6",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def tree_sha256(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = path.relative_to(root).as_posix().encode("utf-8")
        digest.update(len(rel).to_bytes(8, "big"))
        digest.update(rel)
        digest.update(path.stat().st_size.to_bytes(8, "big"))
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    return digest.hexdigest()


def relay_inventory(root: Path) -> dict[str, dict[str, Any]]:
    """Record relay contents without making an unreadable cache entry fatal."""
    inventory: dict[str, dict[str, Any]] = {}
    for path in sorted(root.rglob("*")):
        try:
            stat = path.lstat()
        except OSError as exc:
            inventory[str(path.relative_to(root))] = {
                "type": "unstatable",
                "error": f"{type(exc).__name__}: {exc}",
            }
            continue
        relative = str(path.relative_to(root))
        if path.is_symlink():
            inventory[relative] = {
                "type": "symlink",
                "target": os.readlink(path),
            }
            continue
        if not path.is_file():
            continue
        entry: dict[str, Any] = {"type": "file", "bytes": stat.st_size}
        try:
            entry["sha256"] = sha256_file(path)
        except OSError as exc:
            entry["sha256_error"] = f"{type(exc).__name__}: {exc}"
        inventory[relative] = entry
    return inventory


def jsonable_step(step: Any) -> dict[str, Any]:
    data = step.to_dict()
    return {
        **data,
        "stdout_sha256": hashlib.sha256(data["stdout"].encode()).hexdigest(),
        "stderr_sha256": hashlib.sha256(data["stderr"].encode()).hexdigest(),
        "observation_sha256": hashlib.sha256(data["observation"].encode()).hexdigest(),
    }


def instance_list(apptainer: Path) -> str:
    result = subprocess.run(
        [str(apptainer), "instance", "list"],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    return (result.stdout or "") + (result.stderr or "")


def host_snapshot() -> dict[str, Any]:
    result = subprocess.run(
        ["/bin/bash", "-lc", "umask; id -u; id -g; command -v apptainer || true"],
        capture_output=True,
        text=True,
        check=False,
    )
    return {"stdout": result.stdout, "stderr": result.stderr, "returncode": result.returncode}


def container_snapshot(env: TermiGenSifEnv, label: str) -> dict[str, Any]:
    command = r'''set +e
printf '%s\n' '--- identity ---'
id -u; id -g; umask; pwd
printf 'PATH=%s\n' "$PATH"
printf '%s\n' '--- executables ---'
for x in bash sh curl env uv uvx python python3 pip; do
  printf '%s=' "$x"; command -v "$x" || true
done
for x in bash sh curl env uv uvx python python3 pip; do
  p="$(command -v "$x" 2>/dev/null || true)"
  if [ -n "$p" ] && [ -f "$p" ]; then
    printf '%s_sha256=' "$x"; sha256sum "$p" 2>/dev/null || true
  fi
done
printf '%s\n' '--- versions ---'
for x in uv uvx python python3 pip; do
  command -v "$x" >/dev/null 2>&1 && "$x" --version 2>&1 || true
done
printf '%s\n' '--- student visibility ---'
test ! -e /tests; printf 'tests_absent_rc=%s\n' "$?"
test ! -e /logs/verifier/reward.txt; printf 'reward_absent_rc=%s\n' "$?"
printf '%s\n' '--- state metadata ---'
for root in /home /root /tmp /workspace /app /work /project; do
  if [ -d "$root" ]; then
    find "$root" -xdev -type f -not -path "$root/.cache/*" -printf '%p %s %m\n' 2>/dev/null | sort | head -400
  fi
done
'''
    step = env.step(command, timeout_s=60.0)
    return {"label": label, "step": jsonable_step(step)}


def task_identity(task_dir: Path, sif: Path, apptainer: Path) -> dict[str, Any]:
    files = {}
    for path in sorted(p for p in task_dir.rglob("*") if p.is_file()):
        rel = path.relative_to(task_dir).as_posix()
        files[rel] = {"bytes": path.stat().st_size, "sha256": sha256_file(path)}
    version = subprocess.run(
        [str(apptainer), "--version"], capture_output=True, text=True, check=False
    )
    return {
        "task_id": task_dir.name,
        "task_tree_sha256": tree_sha256(task_dir),
        "sif": {"path": str(sif), "bytes": sif.stat().st_size, "sha256": sha256_file(sif)},
        "tests_test_sh_sha256": sha256_file(task_dir / "tests" / "test.sh"),
        "tests_tree_sha256": tree_sha256(task_dir / "tests"),
        "solution_solve_sh_sha256": sha256_file(task_dir / "solution" / "solve.sh"),
        "task_files": files,
        "apptainer_version": (version.stdout or version.stderr).strip(),
    }


def runtime_contract(mode: str, relay: Path | None) -> dict[str, Any]:
    if mode in {"qualification_relay", "screening_repaired"}:
        if relay is None:
            raise ValueError("relay is required for qualification_relay")
        binds = [
            f"{relay / 'root_local_bin'}:/root/.local/bin:ro",
            f"{relay / 'apt_archives'}:/var/cache/apt/archives",
            f"{relay / 'uv_cache'}:/root/.cache/uv",
        ]
        environment = {
            "HOME": "/root",
            "PATH": "/root/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
        }
        return {
            "name": "Path Q" if mode == "qualification_relay" else "Path S repaired",
            "dependency_strategy": "project_owned_uv_relay_and_writable_apt_cache",
            "instance_binds": binds,
            "instance_environment": environment,
            "relay_root": str(relay),
            "relay_files": relay_inventory(relay),
        }
    return {
        "name": "Path S",
        "dependency_strategy": "official_tests_direct",
        "instance_binds": [],
        "instance_environment": {},
        "relay_root": None,
        "relay_files": {},
    }


def run_one(
    *,
    mode: str,
    task_dir: Path,
    sif: Path,
    runtime_root: Path,
    apptainer: Path,
    relay: Path | None,
    command_timeout: float,
    verifier_timeout: float,
) -> dict[str, Any]:
    contract = runtime_contract(mode, relay)
    identity = task_identity(task_dir, sif, apptainer)
    result: dict[str, Any] = {
        "mode": mode,
        "contract": contract,
        "identity": identity,
        "host_snapshot": host_snapshot(),
        "umask_requested": "022",
    }
    binds = tuple(contract["instance_binds"])
    environment = contract["instance_environment"]

    def make_env(root: Path) -> TermiGenSifEnv:
        return TermiGenSifEnv(
            sif_path=sif,
            task_id=task_dir.name,
            tests_path=task_dir / "tests",
            runtime_root=root,
            apptainer_path=apptainer,
            source_commit=SOURCE_COMMIT,
            sif_sha256=identity["sif"]["sha256"],
            max_output_chars=1_000_000,
            agent_timeout_s=command_timeout,
            verifier_timeout_s=verifier_timeout,
            instance_binds=binds,
            instance_environment=environment,
        )

    pristine_env = make_env(runtime_root / "pristine")
    try:
        pristine_episode = pristine_env.reset()
        pristine = pristine_env.verify(timeout_s=verifier_timeout)
        result["pristine"] = {
            "episode_id": pristine_episode,
            "result": pristine.to_dict(),
        }
    finally:
        pristine_env.close()

    positive_env = make_env(runtime_root / "positive")
    try:
        episode_id = positive_env.reset()
        before = container_snapshot(positive_env, "before_reference_solution")
        solution = (task_dir / "solution" / "solve.sh").read_text(encoding="utf-8")
        solution_step = positive_env.step(
            f"bash -lc {shlex.quote(solution)}", timeout_s=command_timeout
        )
        after = container_snapshot(positive_env, "after_reference_solution")
        verification = positive_env.verify(timeout_s=verifier_timeout)
        result["positive"] = {
            "episode_id": episode_id,
            "before_reference_solution": before,
            "reference_solution": jsonable_step(solution_step),
            "after_reference_solution": after,
            "verifier": verification.to_dict(),
        }
    except Exception as exc:
        result["positive_error"] = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        positive_env.close()
    result["instance_list_after"] = instance_list(apptainer)
    return result


def main() -> int:
    os.umask(0o022)
    parser = argparse.ArgumentParser()
    parser.add_argument("--task-root", type=Path, required=True)
    parser.add_argument("--sif-root", type=Path, required=True)
    parser.add_argument("--runtime-root", type=Path, required=True)
    parser.add_argument("--apptainer", type=Path, required=True)
    parser.add_argument("--relay", type=Path)
    parser.add_argument(
        "--mode",
        choices=("qualification_relay", "screening_direct", "screening_repaired"),
        required=True,
    )
    parser.add_argument("--task-ids", nargs="+", default=list(TASK_IDS))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--command-timeout", type=float, default=180.0)
    parser.add_argument("--verifier-timeout", type=float, default=240.0)
    args = parser.parse_args()
    if args.mode in {"qualification_relay", "screening_repaired"} and args.relay is None:
        parser.error("--relay is required for relay-backed modes")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    task_ids = tuple(args.task_ids)
    if not task_ids:
        parser.error("--task-ids must contain at least one task")
    for task_id in task_ids:
        task_dir = args.task_root / task_id
        sif = args.sif_root / f"{task_id}.sif"
        print(f"DIAG {args.mode} {task_id}", flush=True)
        rows.append(
            run_one(
                mode=args.mode,
                task_dir=task_dir,
                sif=sif,
                runtime_root=args.runtime_root / args.mode / task_id,
                apptainer=args.apptainer,
                relay=args.relay,
                command_timeout=args.command_timeout,
                verifier_timeout=args.verifier_timeout,
            )
        )
    payload = {
        "schema_version": "formal_v22_positive_control_path_differential_v1",
        "mode": args.mode,
        "source_commit": SOURCE_COMMIT,
        "task_ids": list(task_ids),
        "model_calls": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "formal_evaluation_trajectories": 0,
        "tasks": rows,
    }
    temporary = args.output.with_suffix(args.output.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True, ensure_ascii=False)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, args.output)
    print(json.dumps({
        "mode": args.mode,
        "tasks": len(rows),
        "rewards": [
            row.get("positive", {}).get("verifier", {}).get("reward")
            for row in rows
        ],
        "output": str(args.output),
    }, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

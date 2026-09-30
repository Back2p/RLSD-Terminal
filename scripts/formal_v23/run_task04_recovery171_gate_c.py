#!/usr/bin/env python3
"""Exercise the real launcher marker/output validator on isolated synthetic state."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import socket
import sys
from datetime import datetime, timezone
from pathlib import Path


TASK04_ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01")
TRANSPORT_ROOT = Path("/mnt/data/ywj/formal_v23_task04_transport171")
EVIDENCE_REL = Path("docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01")
OFFICIAL_AUTH = TASK04_ROOT / "status/TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V5.json"
OFFICIAL_DISPATCH_ROOT = TASK04_ROOT / "status/v5_dispatch"
OFFICIAL_RESOURCE = TASK04_ROOT / "status/lr_low_recovery170_v5_train_start_resource_preflight.json"


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic_json(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(payload, sort_keys=True, indent=2) + "\n").encode("utf-8")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    dirfd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dirfd)
    finally:
        os.close(dirfd)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle-root", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--attestation", type=Path, required=True)
    args = parser.parse_args()
    if socket.gethostname() != "lh4090-node031":
        raise SystemExit("Protocol171 Gate C must run on lh4090-node031")
    if any(name in sys.modules for name in ("torch", "ray", "vllm", "transformers")):
        raise SystemExit("model/runtime import detected before synthetic Gate C")
    bundle = args.bundle_root.resolve(strict=True)
    scripts = bundle / "scripts/formal_v23"
    sys.path.insert(0, str(scripts))
    sys.path.insert(0, str(bundle / EVIDENCE_REL / "runtime"))
    from task04_lr_low_recovery170_contract import EXPECTED_OUTPUT_ROOTS, canonical_sha256
    from task04_lr_low_recovery169_contract import EXPECTED_SCOPE, EXPECTED_ARMS, EXPECTED_EXECUTION_ORDER, REQUIRED_BINDING_KEYS, REQUIRED_ONE_SHOT
    from task04_lr_low_recovery170_launcher import (
        DISPATCH_COUNTER_FIELDS,
        DISPATCH_MARKER_NAMES,
        DISPATCH_MARKER_STATUSES,
        V5_EXECUTION_ENABLED as LAUNCHER_ENABLED,
        expected_v5_dispatch_bindings,
        sha256_file as launcher_sha256_file,
        validate_v5_dispatch_state_and_outputs,
    )
    from task04_lr_low_recovery169_dispatcher import V5_EXECUTION_ENABLED as DISPATCHER_ENABLED
    from task04_lr_low_recovery169_wrapper import V5_EXECUTION_ENABLED as WRAPPER_ENABLED

    if LAUNCHER_ENABLED or DISPATCHER_ENABLED or WRAPPER_ENABLED:
        raise SystemExit("a V5 execution switch is enabled during Gate C")
    if OFFICIAL_AUTH.exists() or OFFICIAL_AUTH.is_symlink() or OFFICIAL_DISPATCH_ROOT.exists() or OFFICIAL_DISPATCH_ROOT.is_symlink():
        raise SystemExit("official V5 authorization/dispatch state must remain absent during synthetic Gate C")
    output_roots = dict(EXPECTED_OUTPUT_ROOTS)
    official_run = Path(output_roots["run_root"])
    resource = OFFICIAL_RESOURCE
    run_started = official_run / "status/RUN_STARTED.json"
    official_absent_before = [OFFICIAL_AUTH, OFFICIAL_DISPATCH_ROOT, resource, *map(Path, output_roots.values()), run_started]
    if any(path.exists() or path.is_symlink() for path in official_absent_before):
        raise SystemExit("official V5 output/auth path exists before Gate C")

    bundle_commit = args.source_commit
    qualification_sha = launcher_sha256_file(Path(__file__).resolve(strict=True))
    namespace_id = hashlib.sha256(f"{bundle_commit}:{qualification_sha}".encode()).hexdigest()[:16]
    work_root = TRANSPORT_ROOT / f"protocol171_gate_c_realpath_{namespace_id}"
    dispatch_root = work_root / "synthetic_v5_dispatch"
    if work_root.exists() or work_root.is_symlink():
        raise SystemExit(f"Gate C synthetic namespace already exists; refusing reuse: {work_root}")
    if not TRANSPORT_ROOT.exists():
        TRANSPORT_ROOT.mkdir(parents=True, exist_ok=False)
    if TRANSPORT_ROOT.is_symlink() or not TRANSPORT_ROOT.is_dir():
        raise SystemExit("Protocol171 transport root is not a regular directory")

    binding_values = {key: hashlib.sha256(f"synthetic:{key}".encode()).hexdigest() for key in REQUIRED_BINDING_KEYS}
    synthetic_auth = {
        "status": "TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V5",
        "protocol": 170,
        "execution_order": list(EXPECTED_EXECUTION_ORDER),
        "arms": [dict(item) for item in EXPECTED_ARMS],
        "scope": dict(EXPECTED_SCOPE),
        "one_shot": dict(REQUIRED_ONE_SHOT),
        "binding_hashes": binding_values,
        "output_roots": dict(EXPECTED_OUTPUT_ROOTS),
    }
    auth_sha256 = canonical_sha256(synthetic_auth)
    state_dir = dispatch_root / auth_sha256[:16]
    # Synthetic authorization bytes are kept beside, not inside, the identity child.
    atomic_json(work_root / "synthetic_authorization.json", synthetic_auth)
    marker_bindings = expected_v5_dispatch_bindings(
        auth_sha256=auth_sha256,
        state_dir=state_dir,
        host=socket.gethostname(),
        dispatcher_sha256=binding_values["dispatcher_sha256"],
        wrapper_sha256=binding_values["wrapper_sha256"],
        launcher_sha256=binding_values["scientific_launcher_sha256"],
        scientific_launcher_python_sha256=binding_values["scientific_launcher_python_sha256"],
    )
    state_dir.mkdir(parents=True, exist_ok=False)
    marker_hashes: dict[str, str] = {}
    for name in DISPATCH_MARKER_NAMES:
        payload = {
            **marker_bindings,
            "status": DISPATCH_MARKER_STATUSES[name],
            "utc": datetime.now(timezone.utc).isoformat(),
            "remote_pid": os.getpid(),
            **{counter: 0 for counter in DISPATCH_COUNTER_FIELDS},
        }
        atomic_json(state_dir / name, payload)
        marker_hashes[name] = sha256_file(state_dir / name)

    preflight = validate_v5_dispatch_state_and_outputs(
        dispatch_root=dispatch_root,
        auth_sha256=auth_sha256,
        expected_bindings=marker_bindings,
        output_roots=output_roots,
        resource_preflight_path=resource,
        run_started_path=run_started,
    )
    official_absent_after = [path for path in official_absent_before if not path.exists() and not path.is_symlink()]
    if len(official_absent_after) != len(official_absent_before):
        raise SystemExit("Gate C changed or observed an official authorization/scientific output path")
    loaded = sorted(name for name in ("torch", "ray", "vllm", "transformers") if name in sys.modules)
    if loaded:
        raise SystemExit(f"model/runtime imports occurred during Gate C: {loaded}")

    payload = {
        "status": "TASK04_RECOVERY171_GATE_C_REAL_PATH_PREFLIGHT_PASS",
        "protocol": 171,
        "utc": datetime.now(timezone.utc).isoformat(),
        "host": socket.gethostname(),
        "source_git_commit": bundle_commit,
        "launcher_python_sha256": launcher_sha256_file(bundle / "scripts/formal_v23/task04_lr_low_recovery170_launcher.py"),
        "launcher_shell_sha256": launcher_sha256_file(bundle / "scripts/formal_v23/launch_task04_lr_low_recovery170_v5.sh"),
        "gate_c_helper_sha256": qualification_sha,
        "synthetic_auth_canonical_sha256": auth_sha256,
        "synthetic_namespace": str(work_root),
        "synthetic_namespace_isolated_from_official_v5_paths": True,
        "marker_sha256": marker_hashes,
        "real_launcher_shared_validator_result": preflight,
        "official_paths_absent_before_and_after": [str(path) for path in official_absent_before],
        "official_v5_auth_created": False,
        "v5_switches_false": True,
        "model_runtime_imports": loaded,
        "model_free": True,
        "model_calls": 0,
        "generation": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "evaluation": 0,
    }
    encoded = (json.dumps(payload, sort_keys=True, indent=2) + "\n").encode("utf-8")
    if args.attestation.exists() or args.attestation.is_symlink():
        raise SystemExit(f"Gate C attestation already exists: {args.attestation}")
    atomic_json(args.attestation, payload)
    print(json.dumps({**payload, "attestation_sha256": hashlib.sha256(encoded).hexdigest()}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

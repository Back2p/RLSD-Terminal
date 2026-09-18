#!/usr/bin/env python3
"""Create the append-only Formal v2.1 index-11 blind-order correction."""

from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OLD_MANIFEST = ROOT / "docs/evidence/formal_v21/formal_v21_blind_frozen_manifest.json"
UNIVERSE = ROOT / "docs/evidence/formal_v21/formal_v21_ordered_universe.json"
RESULTS = Path("/tmp/formal_v21_materialization/server_results")
LOGS = Path("/tmp/formal_v21_materialization/server_logs")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def canonical_sha256(value: object) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return hashlib.sha256(raw).hexdigest()


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def result_to_entry(result: dict, candidate: dict) -> dict:
    qualification_log = Path(result["qualification_log"])
    log_path = LOGS / qualification_log.name
    evidence = {
        "status": result["status"],
        "checks": result["checks"],
        "teardown": result["teardown"],
    }
    return {
        "archive": result["archive"],
        "dockerfile_sha256": result["dockerfile_sha256"],
        "formal_evaluation_trajectories": result["formal_evaluation_trajectories"],
        "fresh_reset": result["checks"]["fresh_reset"],
        "import_log": {
            "path": result["import"]["log_path"],
            "sha256": result["import"]["log_sha256"],
        },
        "instruction_sha256": result["instruction_sha256"],
        "model_calls": result["model_calls"],
        "optimizer_updates": result["optimizer_updates"],
        "order_key": candidate["order_key"],
        "ordered_index": result["ordered_index"],
        "persistent_episode": result["checks"]["persistent_episode"],
        "post_verify_step_blocked": result["checks"]["persistent_episode"]["post_verify_step_blocked"],
        "pristine_verifier": result["checks"]["pristine_verifier"],
        "qualification_evidence_sha256": canonical_sha256(evidence),
        "qualification_log": {
            "path": result["qualification_log"],
            "sha256": sha256_file(log_path),
        },
        "reservation_rank": None,
        "role": None,
        "sif": result["sif"],
        "source_commit": result["source_commit"],
        "source_relative_task_path": candidate["source_relative_task_path"],
        "student_phase_isolation": result["checks"]["student_phase_isolation"],
        "target_model_reward_rollouts": result["target_model_reward_rollouts"],
        "task_id": result["task_id"],
        "task_toml_sha256": result["task_toml_sha256"],
        "task_tree_sha256": result["task_tree_sha256"],
        "teardown": result["teardown"],
        "test_sh_sha256": result["test_sh_sha256"],
        "tests_tree_sha256": result["tests_tree_sha256"],
    }


def main() -> None:
    old = json.loads(OLD_MANIFEST.read_text())
    universe = json.loads(UNIVERSE.read_text())
    candidates = {x["ordered_index"]: x for x in universe["ordered_candidates"]}
    by_index = {x["ordered_index"]: deepcopy(x) for x in old["blind_primary"] + old["blind_alternates"]}
    result11 = json.loads((RESULTS / "0011_pihole_ad_blocking_dns_server_medium.json").read_text())
    by_index[11] = result_to_entry(result11, candidates[11])

    primary = []
    for index in range(12):
        entry = by_index[index]
        entry["role"] = "BLIND_PRIMARY"
        entry["reservation_rank"] = index + 1
        primary.append(entry)
    alternates = []
    for rank, index in enumerate((12, 13), 1):
        entry = by_index[index]
        entry["role"] = "BLIND_ALTERNATE"
        entry["reservation_rank"] = rank
        alternates.append(entry)

    entry14 = deepcopy(old["blind_alternates"][1])
    entry14["role"] = "NON_BLIND_POST_CORRECTION"
    entry14["reservation_rank"] = None

    old_hash = sha256_file(OLD_MANIFEST)
    manifest = {
        "schema_version": "formal_v21_blind_frozen_manifest_v2",
        "status": "BLIND_SET_FROZEN_CORRECTED",
        "correction": {
            "reason": "ordered index 11 was previously unknown because the local Docker builder timed out before candidate build; frozen rule requires first 14 structurally-qualified identities",
            "previous_provisional_manifest_commit": "406fc04a5cc197ea1a95192cf69b26676070d565",
            "previous_provisional_manifest_path": "docs/evidence/formal_v21/formal_v21_blind_frozen_manifest.json",
            "previous_provisional_manifest_sha256": old_hash,
            "previous_index11_status": "LOCAL_DOCKER_BUILDER_NOT_READY",
            "previous_index11_interpretation": "UNKNOWN_NOT_STRUCTURAL_FAILURE",
            "corrected_index": 11,
            "corrected_task_id": "pihole_ad_blocking_dns_server_medium",
            "corrected_structural_outcome": "STRUCTURALLY_QUALIFIED",
            "role_change_rule": "roles recomputed mechanically from frozen ordered universe and structural outcome only",
            "index14_final_role": "NON_BLIND_POST_CORRECTION",
            "created_at_utc": now_utc(),
        },
        "source": {
            "repository": "ucsb-mlsec/terminal-bench-env",
            "commit": "03bddac74ada2fa344df0e93b4a3ace2034294d1",
            "raw_metadata_complete_pool": 3566,
            "dev_excluded": 12,
            "ordered_universe_candidates": 3554,
        },
        "ordered_universe": {
            "commit": "133c927fd0005a2266b73fd9e5e883ad5f0844ae",
            "json_sha256": sha256_file(UNIVERSE),
            "ordering_salt": "formal-v21-termigen-confirmatory-v1",
            "duplicate_full_tree_groups": 0,
        },
        "materialization": {
            "correction_started_at_utc": "2026-09-18T08:20:00Z",
            "correction_ended_at_utc": now_utc(),
            "candidates_attempted_total": 15,
            "local_linux_amd64_builds_pass_total": 15,
            "offline_sif_imports_pass_total": 15,
            "pristine_reward_zero_pass_total": 15,
            "structurally_qualified_total": 15,
            "final_blind_reservation_count": 14,
            "server_free_before_correction_bytes": 519237701632,
            "server_free_after_correction_bytes": result11["free_after_bytes"],
        },
        "assertions": {
            "target_model_rollouts_before_correction": 0,
            "target_model_rollouts_during_correction": 0,
            "blind_model_screening": 0,
            "hindsight_critic_runs": 0,
            "privileged_teacher_runs": 0,
            "guidelines_generated": 0,
            "optimizer_updates": 0,
            "formal_evaluation_trajectories": 0,
            "training_screen_window_selected": False,
            "role_change_informed_by_model_reward": False,
        },
        "blind_primary": primary,
        "blind_alternates": alternates,
        "non_blind_post_correction": [entry14],
        "historical_provisional_manifest_is_superseded_not_deleted": True,
    }
    out = ROOT / "docs/evidence/formal_v21/formal_v21_blind_frozen_manifest_v2.json"
    out.write_text(json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=False) + "\n")

    correction = {
        "schema_version": "formal_v21_index11_blind_order_correction_v1",
        "status": "BLIND_SET_FROZEN_CORRECTED",
        "ordered_index": 11,
        "task_id": result11["task_id"],
        "builder_health": {
            "docker_version_reachable": True,
            "buildx_reachable": True,
            "linux_amd64_supported": True,
            "builder": "desktop-linux",
        },
        "previous_result": {
            "status": "UNKNOWN",
            "failure_class": "LOCAL_DOCKER_BUILDER_NOT_READY",
            "reason": "daemon ping context deadline exceeded before candidate build",
        },
        "corrected_result": result11,
        "final_roles": {
            "blind_primary_indices": list(range(12)),
            "blind_alternate_indices": [12, 13],
            "index14": "NON_BLIND_POST_CORRECTION",
        },
        "assertions": manifest["assertions"],
        "previous_provisional_manifest": {
            "commit": "406fc04a5cc197ea1a95192cf69b26676070d565",
            "path": "docs/evidence/formal_v21/formal_v21_blind_frozen_manifest.json",
            "sha256": old_hash,
        },
    }
    evidence = ROOT / "docs/evidence/formal_v21/formal_v21_index11_correction.json"
    evidence.write_text(json.dumps(correction, indent=2, sort_keys=True, ensure_ascii=False) + "\n")

    report = ROOT / "docs/63_FORMAL_V21_BLIND_ORDER_INTEGRITY_CORRECTION.md"
    report.write_text(f"""# Formal v2.1 blind-order integrity correction\n\n## Result\n\n- Status: `BLIND_SET_FROZEN_CORRECTED`\n- Corrected candidate: ordered index `11`, `pihole_ad_blocking_dns_server_medium`\n- Previous provisional manifest: commit `406fc04a5cc197ea1a95192cf69b26676070d565`; SHA256 `{old_hash}`\n- Reason: index 11 previously stopped before build because the local Docker daemon ping timed out. That was an infrastructure `UNKNOWN`, not a structural task failure.\n\n## Correction outcome\n\nAfter a healthy builder preflight (`desktop-linux`, `linux/amd64`), index 11 passed unchanged Docker build, archive relay/hash verification, offline Apptainer import, student-phase verifier isolation, pristine verifier reward `0`, persistent state, same-episode verifier, post-verify step blocking, reset isolation, and teardown. Its archive SHA256 is `{result11['archive']['sha256']}` and SIF SHA256 is `{result11['sif']['sha256']}`.\n\nThe frozen order therefore yields:\n\n- `BLIND_PRIMARY`: indices `0–11`;\n- `BLIND_ALTERNATE`: indices `12–13`;\n- index `14` (`tcpdump_permission_denied_interface_hard`): `NON_BLIND_POST_CORRECTION`.\n\nThe role change is mechanical from the already-pushed ordered universe and the newly established structural outcome. No model result, reward, screening result, critic, teacher, or training signal was used.\n\n## Integrity assertions\n\n- Non-DEV target-model rollouts before/during correction: `0`\n- Qwen/model screening: `0`\n- Hindsight critic / privileged teacher / guideline generation: `0`\n- Optimizer updates and backward passes: `0`\n- Formal evaluation trajectories: `0`\n- Training-screen window selected: `NO`\n- Prior provisional manifest: retained as historical evidence and superseded, not deleted\n\nDetailed append-only evidence is in `docs/evidence/formal_v21/formal_v21_index11_correction.json`. The corrected manifest is `docs/evidence/formal_v21/formal_v21_blind_frozen_manifest_v2.json`. Execution stops here.\n""")

    print(json.dumps({
        "status": manifest["status"],
        "manifest": str(out),
        "manifest_sha256": sha256_file(out),
        "evidence": str(evidence),
        "report": str(report),
        "primary": list(range(12)),
        "alternates": [12, 13],
        "index14": "NON_BLIND_POST_CORRECTION",
    }, indent=2))


if __name__ == "__main__":
    main()

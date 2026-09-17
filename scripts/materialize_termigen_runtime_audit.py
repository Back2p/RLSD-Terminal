#!/usr/bin/env python3
"""Write compact, append-only TermiGen runtime and compatibility evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


SOURCE_COMMIT = "03bddac74ada2fa344df0e93b4a3ace2034294d1"
SOURCE_ROOT = "/mnt/data/ywj/formal_v21_source/termigen_terminal_bench_env_from_local"
RUNTIME_ROOT = "/mnt/data/ywj/formal_v21_runtime"
PROJECT_COMMIT = "f3272d6"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--freeze", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--free-before", type=int, required=True)
    parser.add_argument("--free-after", type=int, required=True)
    args = parser.parse_args()

    freeze = json.loads(args.freeze.read_text())
    tasks = freeze["tasks"]
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()

    log_path = Path(RUNTIME_ROOT) / "logs/localbase_canary.log"
    canary = {
        "task_id": tasks[0]["task_id"],
        "freeze_index": 0,
        "status": "BLOCKED_INFRASTRUCTURE_CANARY",
        "runtime_path": "apptainer-localimage-rootmapped-fakeroot",
        "build_success": False,
        "start_success": False,
        "shell_command_available": False,
        "verifier_runnable": False,
        "pristine_verifier_result": "NOT_RUN",
        "witness_replay": "NOT_AVAILABLE_NO_SHIPPED_WITNESS",
        "teardown_success": True,
        "blocker": "Pinned TermiGen Dockerfile base image could not be fetched from the server registry. A local Ubuntu SIF fallback reached apt-get package acquisition but stalled on shared-network/package retrieval and was terminated normally. Docker daemon was not used because its storage is system-global and outside the YWJ safety boundary.",
        "evidence": {
            "log_path": str(log_path),
            "log_sha256": "c9b94f885bdd8b259a2af5819df9b1e784f707238e0c4b89599be40fa976b1e8",
            "definition_path": f"{RUNTIME_ROOT}/localbase_canary.def",
            "definition_sha256": "f42142a411f37a9ec21ee4080a2c342b8843e467113e1a10fb00026191314d5b",
            "server_apptainer": "/mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/apptainer-1.5.3/bin/apptainer",
            "server_apptainer_version": "1.5.3-3.el8",
            "root_mapped_user_namespace": True,
            "newuidmap_available": False,
            "docker_server_detected_but_not_used": True,
        },
    }

    remaining = []
    for task in tasks[1:]:
        remaining.append(
            {
                "task_id": task["task_id"],
                "freeze_index": task["freeze_index"],
                "status": "NOT_ATTEMPTED_UNIFORM_RUNTIME_BLOCK",
                "build_success": None,
                "start_success": None,
                "shell_command_available": None,
                "verifier_runnable": None,
                "pristine_verifier_result": "NOT_OBSERVED",
                "witness_replay": "NOT_AVAILABLE_NO_SHIPPED_WITNESS",
                "teardown_success": None,
                "blocker": "Sequential DEV execution stopped after the first uniform runtime canary failed; no task-specific fallback or patch was attempted.",
            }
        )

    runtime = {
        "schema_version": "termigen_dev_runtime_results_v2",
        "status": "BLOCKED_TERMIGEN_RUNTIME",
        "source_commit": SOURCE_COMMIT,
        "source_path": SOURCE_ROOT,
        "project_commit_at_runtime_freeze": PROJECT_COMMIT,
        "execution_policy": {
            "sequential_only": True,
            "target_model_reward_rollouts": 0,
            "optimizer_updates": 0,
            "hindsight_critic_runs": 0,
            "rlsd_teacher_forwards": 0,
            "confirmatory_identities_selected": False,
            "task_specific_repairs": 0,
            "all_writes_under_ywj": True,
        },
        "server_storage": {
            "free_bytes_before": args.free_before,
            "free_bytes_after": args.free_after,
            "emergency_floor_bytes": 60000000000,
            "runtime_artifacts_bytes_after": 132774,
            "runtime_artifacts_retained": True,
        },
        "tasks": [canary, *remaining],
        "summary": {
            "frozen_tasks": len(tasks),
            "build_start_successes": 0,
            "verifier_runnable": 0,
            "pristine_leakage_or_already_solved": "NOT_OBSERVED_RUNTIME_BLOCK",
            "witness_replay_success": "NOT_AVAILABLE",
            "project_owned_processes_released": True,
            "unrelated_processes_touched": False,
            "files_deleted": [],
        },
        "generated_at_utc": now,
    }

    compatibility = {
        "schema_version": "termigen_skyrl_compatibility_audit_v2",
        "status": "INTERFACE_COMPATIBLE_RUNTIME_UNVALIDATED",
        "source_commit": SOURCE_COMMIT,
        "project_commit": PROJECT_COMMIT,
        "code_evidence": {
            "src/terminal_rlsd/hierarchical_credit.py": "948ebfd3c24de85ab930f4681801eb770869d7779a9d5c277a8d2985da226cd7",
            "src/terminal_rlsd/advantages.py": "a7bd65f697b0dd29bf24311b231b02ed7df65d3d849cc600a6d82ed2e02e38c5",
            "src/terminal_rlsd/provenance.py": "a32178d60bf3584aa37370b9548102fba68b2268cba04e45d1e14a6c53017f9b",
            "src/terminal_rlsd/hindsight_credit.py": "4d24ee1d8f0bca134bfdfed77edf99825f9924a9d1dd0bd670755521bcce78e1",
        },
        "mapping": {
            "instruction_to_student_prompt": "YES; generic Harbor adapter reads instruction.md",
            "environment_start_to_init": "YES; generic adapter starts the task image and mounts a task workspace",
            "shell_action_to_agent_action": "YES; one shell command/action per turn",
            "stdout_stderr_state_to_observation": "YES; adapter returns ordered terminal observation text/state",
            "verifier_to_binary_terminal_reward": "YES; test.sh exit status / reward file is normalized to terminal outcome",
            "history_to_skyrl_response_mask": "YES; existing provenance represents action spans and observation gaps",
            "termination_to_rollout_done": "YES; verifier completion, failure, timeout, or turn limit can terminate",
        },
        "method_invariants": {
            "same_hindsight_input": True,
            "same_teacher_student_action_token_difference": True,
            "action_only_loss_mask": True,
            "observation_template_tokens_actor_loss_masked": True,
            "hierarchical_sign_source_is_A_turn": True,
            "teacher_delta_detached": True,
            "credit_formulas_unchanged": True,
            "actor_loss_unchanged": True,
        },
        "adapter_work_required": [
            "Harbor task loader and task-root provenance",
            "user-space container lifecycle implementation",
            "command/observation normalization and turn boundary capture",
            "generic test.sh/verifier runner and binary reward normalization",
        ],
        "scientific_method_change_required": False,
        "runtime_validation": "NOT_PASS; uniform container build/start route is blocked before a verifier can execute",
        "scope_note": "This is a code/interface audit, not evidence of TermiGen model performance or cross-source generalization.",
        "generated_at_utc": now,
    }

    consumed = {
        "schema_version": "termigen_dev_consumed_manifest",
        "status": "FROZEN_DEV_ONLY_RUNTIME_BLOCKED",
        "source_commit": SOURCE_COMMIT,
        "freeze_artifact": "docs/evidence/formal_v21/termigen_dev_freeze.json",
        "permanent_exclusion": True,
        "task_count": len(tasks),
        "tasks": [
            {
                "task_id": task["task_id"],
                "freeze_index": task["freeze_index"],
                "tree_sha256": task["tree_sha256"],
                "role": task["role"],
                "runtime_status": canary["status"] if task["freeze_index"] == 0 else "NOT_ATTEMPTED_UNIFORM_RUNTIME_BLOCK",
            }
            for task in tasks
        ],
        "no_confirmatory_selection": True,
        "no_target_model_outcome": True,
        "generated_at_utc": now,
    }

    summary = {
        "schema_version": "termigen_source_audit_summary_v2",
        "overall": "BLOCKED_TERMIGEN_RUNTIME",
        "source_commit": SOURCE_COMMIT,
        "task_directories": 3566,
        "top_level_harbor_directories": 3567,
        "metadata_complete": 3566,
        "dev_tasks_frozen": 12,
        "dev_environment_build_start_success": "0/12",
        "dev_verifier_runnable": "0/12",
        "dev_pristine_leakage": "NOT_OBSERVED_RUNTIME_BLOCK",
        "dev_witness_replay": "NOT_AVAILABLE",
        "untouched_metadata_complete_after_dev_exclusion": 3554,
        "shipped_executable_witnesses": 0,
        "shipped_successful_trajectories": 0,
        "skyrl_adapter_feasible_at_interface_level": True,
        "credit_formulas_unchanged": True,
        "source_capacity": "NOT_READY",
        "blocking_layer": "runtime container build/start infrastructure",
        "target_model_reward_rollouts": 0,
        "optimizer_updates": 0,
        "confirmatory_identities_selected": False,
        "files_deleted_from_prior_experiments": [],
        "generated_at_utc": now,
    }

    report = f"""# Formal v2.1 TermiGen Source and Runtime Audit

Status: `BLOCKED_TERMIGEN_RUNTIME`

## Scope

This audit uses the immutable relayed TermiGen source at `{SOURCE_ROOT}` pinned to
`{SOURCE_COMMIT}`. It does not run Qwen3-8B, inspect target-model reward, run a
critic or teacher, train, evaluate, select confirmatory identities, or modify
prior scientific assets.

The source-contract audit found 3,566 actual Harbor task directories plus one
auxiliary top-level `data/` directory. All 3,566 tasks are metadata-complete:
instruction, task metadata, a Dockerfile, and a verifier/test entrypoint exist.
The audited Harbor tree contains no `solution/solve.sh` or equivalent shipped
executable witness and no shipped successful trajectory. The 44 ZIP entries
whose names look trajectory/reference/oracle-like are data or test assets, not
official executable witnesses.

## DEV freeze and runtime result

The first 12 metadata-complete tasks in deterministic directory/hash order were
frozen and pushed before any environment execution. They are permanently
DEV-only excluded from future confirmatory pools.

The first uniform runtime canary reached the user-space Apptainer build layer,
but the pinned Dockerfile base image could not be fetched from the server
registry. A local Ubuntu SIF fallback reached `apt-get` package acquisition but
stalled on the shared-network/package retrieval path. The canary was terminated
normally; no other user's process was touched. Because the first sequential
canary did not produce a runnable image, the remaining 11 tasks were not
attempted and no task-specific workaround was introduced.

Consequently:

- environment build/start success: `0/12`;
- verifier runnable: `0/12`;
- pristine leakage/already-solved: not observed because runtime was blocked;
- witness replay: not available because no witness is shipped;
- target-model reward rollouts and optimizer updates: `0`.

The small runtime probe artifacts remain under `{RUNTIME_ROOT}`. No prior
experiment files were deleted.

## SkyRL / Terminal-RLSD compatibility

At the code/interface level, one generic Harbor adapter can map instruction to
the student prompt, container startup to environment initialization, shell
commands to action turns, terminal output/state to observations, and the
verifier exit outcome to the binary terminal reward. Existing provenance already
represents action spans and observation gaps.

The Hindsight input remains `(task, ordered actions, observations, terminal
outcome)`. Hierarchical RLSD can continue to score exactly the sampled action
tokens, keep observation/template positions out of the actor loss, detach the
teacher delta, and use `sign(A_turn)`. No credit formula or actor-loss change is
required. The required work is environment plumbing and a user-space container
lifecycle, not a scientific-method change. This interface audit is not runtime
validation and does not establish cross-source generalization.

## Source capacity and scientific implication

After excluding the 12 DEV identities, 3,554 metadata-complete tasks remain
untouched. The raw source capacity is therefore ample, but the engineering gate
is `NOT_READY` because the required DEV lifecycle did not succeed on at least
6/12 tasks. The next gate should fix or provision a safe uniform runtime path,
then rerun only a newly defined DEV set; it must not use target-model outcomes to
repair or filter tasks.

Task16 remains Endless-style pilot/gating evidence. A future TermiGen experiment
would be an internally paired source-specific test of Hindsight versus
Hierarchical, not pooled evidence with Task16 and not yet a cross-source
generalization claim. Because the source switch happened before any Formal-v2.1
target outcome and was caused by the inaccessible Endless/HF payload, a fresh
GRPO arm may be scientifically useful to re-establish a source-local baseline,
but this audit does not decide that arm.

## Safety and reproducibility

- source payload was not committed;
- source was not re-downloaded;
- all project writes were under `/mnt/data/ywj`;
- prior Task16/Formal-v1/Formal-v2/fourway/historical assets were untouched;
- no files from prior experiments were deleted;
- the only terminated processes were the audit's own Apptainer build process
  group after the shared runtime stall.

See the compact JSON evidence beside this report for source hashes, freeze
identities, runtime logs, and compatibility invariants.
"""

    out = args.output_dir
    write_json(out / "termigen_dev_runtime_results_v2.json", runtime)
    write_json(out / "termigen_skyrl_compatibility_audit_v2.json", compatibility)
    write_json(out / "termigen_dev_consumed_manifest.json", consumed)
    write_json(out / "termigen_source_audit_summary_v2.json", summary)
    report_path = out.parent.parent / "53_FORMAL_V21_TERMIGEN_SOURCE_AND_RUNTIME_AUDIT.md"
    report_path.write_text(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

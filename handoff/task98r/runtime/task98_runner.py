"""Task98 model-free production-pipeline control plane.

This module validates Task98 stage receipts and reports missing Task98-specific
workers. It intentionally cannot dispatch training or evaluation in this
candidate: production dispatch remains disabled pending independent review and
new execution authorization.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

from task98_identity import sha256_file
from task98_orchestrator import STAGES, Task98Orchestrator

RUNNER_SCHEMA = "task98_production_pipeline_control_v1"
PRODUCTION_DISPATCH_ENABLED = False
REQUIRED_TASK98_EXECUTORS = {
    "sft": "task98_sft_executor.py",
    "merge": "task98_merge_executor.py",
    "grpo": "task98_grpo_executor.py",
    "evaluation": "task98_evaluation_executor.py",
}
ZERO_COUNTERS = (
    "model_loads", "training_forwards", "generation", "optimizer_updates",
    "merge", "evaluation",
)


def audit_task98_executors(runtime_root: Path) -> dict[str, Any]:
    """Inspect only Task98-named worker modules; never import or execute them."""
    root = Path(runtime_root)
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Task98 runner runtime root must be an existing real directory")
    records = {}
    missing = []
    unpinned = []
    for role, filename in REQUIRED_TASK98_EXECUTORS.items():
        path = root / filename
        if path.is_symlink():
            raise ValueError(f"Task98 {role} executor must not be a symlink")
        if not path.exists():
            records[role] = {"path": str(path), "status": "MISSING", "sha256": None}
            missing.append(role)
            continue
        if not path.is_file():
            raise ValueError(f"Task98 {role} executor is not a regular file")
        records[role] = {
            "path": str(path.resolve(strict=True)),
            "status": "PRESENT_UNPINNED",
            "sha256": sha256_file(path),
        }
        # A present file is not executable evidence until a future immutable
        # plan binds its SHA and its own model-free qualification.
        unpinned.append(role)
    not_ready = [role for role in REQUIRED_TASK98_EXECUTORS
                 if role in missing or role in unpinned]
    status = ("BLOCKED_MISSING_EXECUTORS" if missing else
              "BLOCKED_UNPINNED_EXECUTORS" if unpinned else "PASS")
    return {
        "schema": "task98_executor_inventory_v1",
        "status": status,
        "executors": records,
        "missing_roles": missing,
        "unpinned_roles": unpinned,
        "not_ready_roles": not_ready,
        "imports_performed": 0,
        "processes_started": 0,
    }


class Task98ProductionRunner:
    """Receipt-connected controller with a model-free dry-run boundary only."""

    def __init__(self, *, runtime_root: Path, claim_path: Path, output_root: Path) -> None:
        self.runtime_root = Path(runtime_root)
        self.claim_path = Path(claim_path)
        self.output_root = Path(output_root)

    def dry_run(self, *, validated_bindings: Mapping[str, Any]) -> dict[str, Any]:
        """Validate the pipeline contract without creating paths or claims."""
        orchestrator = Task98Orchestrator(
            claim_path=self.claim_path,
            output_root=self.output_root,
        )
        preview = orchestrator.preview(validated_bindings=validated_bindings)
        executor_audit = audit_task98_executors(self.runtime_root)
        missing = executor_audit["missing_roles"]
        unpinned = executor_audit["unpinned_roles"]
        return {
            "schema": RUNNER_SCHEMA,
            "status": "TASK98R_CONTROL_DRY_RUN_PASS",
            "production_status": (
                "BLOCKED_TASK98_STAGE_EXECUTORS_MISSING" if missing else
                "BLOCKED_TASK98_STAGE_EXECUTORS_UNPINNED" if unpinned else
                "BLOCKED_PRODUCTION_DISPATCH_DISABLED"
            ),
            "stages": list(STAGES),
            "orchestrator_preview": preview,
            "executor_audit": executor_audit,
            "production_dispatch_enabled": PRODUCTION_DISPATCH_ENABLED,
            "claim_created": False,
            "output_root_created": False,
            "dispatch_called": False,
            "counters": {name: 0 for name in ZERO_COUNTERS},
        }

    @staticmethod
    def validate_receipt_chain(*, preflight_receipt: Mapping[str, Any],
                                receipts: Mapping[str, Mapping[str, Any]],
                                expected_bindings: Mapping[str, Any]) -> dict[str, Any]:
        """Run every existing stage validator in strict order, including DEV40 closeout."""
        expected_names = STAGES[1:]
        if set(receipts) != set(expected_names):
            raise ValueError("Task98 receipt chain must contain each post-preflight stage exactly once")
        if preflight_receipt.get("status") != "TASK98R_SFT_ENTRYPOINT_PREFLIGHT_PASS":
            raise ValueError("Task98 receipt chain requires the validated model-free preflight")
        preview = preflight_receipt.get("orchestrator_preview")
        if not isinstance(preview, Mapping) or dict(preview.get("validated_bindings", {})) != dict(expected_bindings):
            raise ValueError("Task98 preflight bindings differ from the expected frozen plan")
        for counter in ZERO_COUNTERS:
            if type(preflight_receipt.get(counter)) is not int or preflight_receipt[counter] != 0:
                raise ValueError(f"Task98 preflight has a nonzero or missing counter: {counter}")

        config_sha = str(expected_bindings.get("task98_sft_config_sha256", ""))
        if not config_sha:
            raise ValueError("Task98 receipt chain requires the frozen SFT config SHA256")
        sft = receipts["SFT_COMPLETE"]
        Task98Orchestrator.validate_transition(
            "PREFLIGHT", "SFT_COMPLETE", sft,
            expected_bindings=expected_bindings,
        )
        merged = receipts["M2_PRIME_MERGED"]
        Task98Orchestrator.validate_transition(
            "SFT_COMPLETE", "M2_PRIME_MERGED", merged,
            previous_receipt=sft,
            expected_bindings=expected_bindings,
        )
        grpo = receipts["GRPO_COMPLETE"]
        Task98Orchestrator.validate_transition(
            "M2_PRIME_MERGED", "GRPO_COMPLETE", grpo,
            previous_receipt=merged,
            expected_bindings=expected_bindings,
        )
        eval_ready = receipts["EVAL_READY"]
        Task98Orchestrator.validate_transition(
            "GRPO_COMPLETE", "EVAL_READY", eval_ready,
            previous_receipt=grpo,
            expected_bindings=expected_bindings,
        )
        eval_complete = receipts["EVAL_COMPLETE"]
        Task98Orchestrator.validate_transition(
            "EVAL_READY", "EVAL_COMPLETE", eval_complete,
            previous_receipt=eval_ready,
            expected_bindings={**dict(expected_bindings), "grpo_receipt": grpo},
        )
        return {
            "status": "TASK98_RECEIPT_CHAIN_VERIFIED",
            "stages": list(STAGES),
            "receipts_verified": len(receipts),
            "model_loads": 0,
            "training_forwards": 0,
            "generation": 0,
            "optimizer_updates_in_validation": 0,
            "evaluation_runs_in_validation": 0,
        }

    @staticmethod
    def dispatch(*_args: Any, **_kwargs: Any) -> None:
        """Hard stop: no Task98 production stage dispatcher is authorized here."""
        raise PermissionError(
            "Task98-R runner-only candidate has no production dispatch; "
            "stage workers, independent review and new authorization are required"
        )

"""Task98 fail-closed stage contract with a claim-free, dispatch-free dry run."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Mapping

from task98_identity import DATASET_SHA256, MANIFEST_SHA256, M0_CONFIG_SHA256, M0_RECEIPT_SHA256, M0_TREE_SHA256

STAGES = ("PREFLIGHT", "SFT_COMPLETE", "M2_PRIME_MERGED", "GRPO_COMPLETE", "EVAL_READY")
STAGE_RECEIPT_STATUS = {
    "SFT_COMPLETE": "TASK98_SFT_COMPLETE",
    "M2_PRIME_MERGED": "TASK98_M2_PRIME_MERGE_COMPLETE",
    "GRPO_COMPLETE": "TASK98_GRPO_COMPLETE",
    "EVAL_READY": "TASK98_EVAL_READY",
}


class Task98Orchestrator:
    def __init__(self, *, claim_path: Path, output_root: Path) -> None:
        self.claim_path = Path(claim_path)
        self.output_root = Path(output_root)

    def preview(self, *, validated_bindings: Mapping[str, Any],
                dispatcher: Callable[..., Any] | None = None) -> dict[str, Any]:
        """Return the future state graph without creating files or invoking dispatch."""
        if self.claim_path.exists():
            raise FileExistsError("Task98 claim path already exists; no resume or overwrite")
        if self.output_root.exists():
            raise FileExistsError("Task98 run root already exists; no reuse or overwrite")
        required = ("dataset_sha256", "data_manifest_sha256", "m0_tree_sha256",
                    "m0_receipt_sha256", "m0_config_sha256", "task98_sft_config_sha256")
        missing = [key for key in required if not validated_bindings.get(key)]
        if missing:
            raise ValueError(f"Task98 dry-run missing validated identity bindings: {missing}")
        # `dispatcher` is accepted as a test spy, but intentionally never called.
        return {
            "status": "TASK98R_DRY_RUN_PASS",
            "states": list(STAGES),
            "atomic_training_claim_boundary": "single claim before SFT, covering SFT->merge->GRPO",
            "claim_created": False,
            "claim_path": str(self.claim_path),
            "dispatch_called": False,
            "model_loads": 0,
            "training_forwards": 0,
            "generation": 0,
            "optimizer_updates": 0,
            "production_merge": 0,
            "evaluation": 0,
            "validated_bindings": dict(validated_bindings),
        }

    @staticmethod
    def validate_transition(previous: str, next_stage: str, receipt: Mapping[str, Any], *,
                            previous_receipt: Mapping[str, Any] | None = None,
                            expected_bindings: Mapping[str, Any] | None = None) -> None:
        if previous not in STAGES or next_stage not in STAGES:
            raise ValueError("unknown Task98 pipeline state")
        expected_index = STAGES.index(previous) + 1
        if expected_index >= len(STAGES) or STAGES[expected_index] != next_stage:
            raise ValueError(f"illegal Task98 transition: {previous} -> {next_stage}")
        expected_status = STAGE_RECEIPT_STATUS[next_stage]
        if receipt.get("status") != expected_status:
            raise ValueError(f"Task98 transition receipt status must be {expected_status}")

        if next_stage == "SFT_COMPLETE":
            from task98_provenance import validate_sft_receipt
            bindings = dict(expected_bindings or {})
            config_sha = str(bindings.get("task98_sft_config_sha256", ""))
            if not config_sha:
                raise ValueError("Task98 SFT transition requires an independently pinned config hash")
            validate_sft_receipt(receipt, task98_sft_config_sha256=config_sha)
        elif next_stage == "M2_PRIME_MERGED":
            from task98_provenance import build_m2prime_receipt
            bindings = dict(expected_bindings or {})
            config_sha = str(bindings.get("task98_sft_config_sha256", ""))
            if previous_receipt is None or not config_sha:
                raise ValueError("Task98 M2' transition requires the exact SFT receipt and config binding")
            build_m2prime_receipt(previous_receipt, receipt,
                                  task98_sft_config_sha256=config_sha)
        elif next_stage == "GRPO_COMPLETE":
            from task98_provenance import canonical_sha, validate_grpo_initializer
            if previous_receipt is None:
                raise ValueError("Task98 GRPO transition requires the verified M2' receipt")
            initializer = receipt.get("initializer_plan")
            if not isinstance(initializer, Mapping):
                raise ValueError("Task98 GRPO receipt lacks its exact initializer plan")
            validate_grpo_initializer(initializer, previous_receipt)
            if receipt.get("m2prime_receipt_sha256") != canonical_sha(dict(previous_receipt)):
                raise ValueError("Task98 GRPO receipt is not linked to the preceding M2' receipt")
            if int(receipt.get("applied_global_updates", -1)) != 5:
                raise ValueError("Task98 GRPO receipt must report exactly five applied updates")
            if int(receipt.get("fresh_rollouts", -1)) != 80:
                raise ValueError("Task98 GRPO receipt must report exactly 80 fresh rollouts")
        elif next_stage == "EVAL_READY":
            from task98_eval_adapter import (
                DEV40_MANIFEST_SHA256, EVALUATOR_CORE_SHA256,
                EVALUATOR_ADAPTER_SHA256, current_free_bytes,
                validate_persisted_preflight,
            )
            if receipt.get("dev40_manifest_sha256") != DEV40_MANIFEST_SHA256:
                raise ValueError("Task98 evaluation transition has a wrong DEV40 manifest")
            if receipt.get("evaluator_core_sha256") != EVALUATOR_CORE_SHA256:
                raise ValueError("Task98 evaluation transition has a wrong evaluator core")
            if receipt.get("evaluator_adapter_sha256") != EVALUATOR_ADAPTER_SHA256:
                raise ValueError("Task98 evaluation transition has a wrong evaluator adapter")
            preflight_path = receipt.get("resource_preflight_path")
            filesystem_path = receipt.get("filesystem_path")
            expected_sha = receipt.get("resource_preflight_sha256")
            if not isinstance(preflight_path, str) or not preflight_path:
                raise ValueError("Task98 EVAL_READY requires the persisted preflight file path")
            if not isinstance(filesystem_path, str) or not filesystem_path:
                raise ValueError("Task98 EVAL_READY requires the evaluation filesystem path")
            if not Path(preflight_path).is_absolute() or not Path(filesystem_path).is_absolute():
                raise ValueError("Task98 EVAL_READY requires absolute preflight and filesystem paths")
            if (not isinstance(expected_sha, str) or len(expected_sha) != 64
                    or any(ch not in "0123456789abcdef" for ch in expected_sha)):
                raise ValueError("Task98 EVAL_READY requires the bound preflight SHA256")
            validated = validate_persisted_preflight(
                Path(preflight_path), current_free=current_free_bytes(Path(filesystem_path)))
            if validated["persisted_file_sha256"] != expected_sha:
                raise ValueError("Task98 EVAL_READY preflight file hash differs from its bound SHA256")
            if (validated["dev40_manifest_sha256"] != receipt["dev40_manifest_sha256"]
                    or validated["evaluator_core_sha256"] != receipt["evaluator_core_sha256"]
                    or validated["evaluator_adapter_sha256"] != receipt["evaluator_adapter_sha256"]):
                raise ValueError("Task98 EVAL_READY receipt differs from the validated preflight identity")

    @staticmethod
    def preflight_grpo_initializer(initializer_plan: Mapping[str, Any],
                                   m2prime_receipt: Mapping[str, Any]) -> dict[str, Any]:
        """The only Task98 GRPO admission path; performs hashes, not model loading."""
        from task98_provenance import validate_grpo_initializer
        return validate_grpo_initializer(initializer_plan, m2prime_receipt)

    @staticmethod
    def create_training_claim_once(*, claim_path: Path, claim_id: str,
                                   immutable_binding: Mapping[str, Any],
                                   authorization: Mapping[str, Any],
                                   final_gate: Mapping[str, Any]) -> str:
        """Future single claim boundary; Task98-R deliberately never calls it."""
        from task98_provenance import build_claim_payload, create_claim_once

        if final_gate.get("status") != "TASK98_PRECLAIM_ALL_GATES_PASS":
            raise PermissionError("Task98 all-gates preclaim receipt is required")
        if final_gate.get("claim_absent") is not True or final_gate.get("output_roots_absent") is not True:
            raise PermissionError("Task98 final gate must prove claim/output roots absent")
        for counter in ("model_loads", "training_forwards", "generation", "optimizer_updates", "merge", "evaluation"):
            if int(final_gate.get(counter, -1)) != 0:
                raise PermissionError(f"Task98 preclaim gate has nonzero counter: {counter}")
        if dict(final_gate.get("immutable_binding", {})) != dict(immutable_binding):
            raise PermissionError("Task98 final gate is not bound to this exact immutable plan")
        payload = build_claim_payload(immutable_binding, claim_id=claim_id)
        return create_claim_once(claim_path, payload, authorization)

    @staticmethod
    def dispatch(*_args: Any, **_kwargs: Any) -> None:
        raise PermissionError("Task98-R has no training/evaluation dispatch mode")

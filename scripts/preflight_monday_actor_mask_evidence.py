#!/usr/bin/env python3
"""CPU-only source and synthetic-data preflight for PURE_RLSD actor masks.

This script intentionally does not import Ray, CUDA model code, tokenizers, or
start a model.  ``--skyrl-root`` must point at the exact pinned SkyRL source
tree used for the failed certification attempt so the source hashes and AST
checks bind to the runtime under review.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import torch


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _source(path: Path) -> tuple[str, ast.Module]:
    text = path.read_text(encoding="utf-8")
    return text, ast.parse(text, filename=str(path))


def _class_method(tree: ast.Module, class_name: str, method_name: str) -> ast.FunctionDef:
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            for child in node.body:
                if isinstance(child, ast.FunctionDef) and child.name == method_name:
                    return child
    raise AssertionError(f"missing {class_name}.{method_name}")


def _is_batch_subscript(node: ast.AST, field: str) -> bool:
    return (
        isinstance(node, ast.Subscript)
        and isinstance(node.value, ast.Name)
        and node.value.id == "batch"
        and isinstance(node.slice, ast.Constant)
        and node.slice.value == field
    )


def _inspect_skyrl(skyrl_root: Path) -> dict[str, Any]:
    worker_path = skyrl_root / "skyrl_train/workers/worker.py"
    worker_utils_path = skyrl_root / "skyrl_train/workers/worker_utils.py"
    training_batch_path = skyrl_root / "skyrl_train/training_batch.py"
    replay_buffer_path = skyrl_root / "skyrl_train/dataset/replay_buffer.py"

    worker_text, worker_tree = _source(worker_path)
    utils_text, utils_tree = _source(worker_utils_path)
    training_batch_text, training_batch_tree = _source(training_batch_path)
    replay_text, replay_tree = _source(replay_buffer_path)

    policy_step = _class_method(worker_tree, "PolicyWorkerBase", "training_step")
    loss_forward = _class_method(worker_tree, "PolicyLoss", "forward")
    batch_to_experience = _class_method(utils_tree, "BatchIterator", "batch_to_experience")
    experience_class = next(
        (node for node in replay_tree.body if isinstance(node, ast.ClassDef) and node.name == "Experience"),
        None,
    )
    if experience_class is None:
        raise AssertionError("missing Experience class")
    experience_fields = {
        target.id
        for node in experience_class.body
        if isinstance(node, ast.AnnAssign)
        for target in [node.target]
        if isinstance(target, ast.Name)
    }
    if not {"loss_mask", "action_mask", "metadata"}.issubset(experience_fields):
        raise AssertionError("Experience does not expose loss_mask/action_mask/metadata")

    loss_mask_assignment_lines = [
        node.lineno
        for node in ast.walk(policy_step)
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "loss_mask" for target in node.targets)
        and isinstance(node.value, ast.Attribute)
        and isinstance(node.value.value, ast.Name)
        and node.value.value.id == "experience"
        and node.value.attr == "loss_mask"
    ]
    loss_mask_actor_calls = [
        node
        for node in ast.walk(policy_step)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "actor_loss_fn"
        and any(
            keyword.arg == "loss_mask"
            and isinstance(keyword.value, ast.Name)
            and keyword.value.id == "loss_mask"
            for keyword in node.keywords
        )
    ]
    if len(loss_mask_assignment_lines) != 1 or len(loss_mask_actor_calls) != 1:
        raise AssertionError("PolicyWorkerBase.training_step does not have one auditable loss-mask path")
    if loss_mask_assignment_lines[0] >= loss_mask_actor_calls[0].lineno:
        raise AssertionError("actor_loss_fn use precedes Experience.loss_mask assignment")

    masked_policy_reductions = [
        node
        for node in ast.walk(loss_forward)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "masked_mean"
        and len(node.args) >= 2
        and isinstance(node.args[0], ast.Name)
        and node.args[0].id == "loss"
        and isinstance(node.args[1], ast.Name)
        and node.args[1].id == "loss_mask"
    ]
    if not masked_policy_reductions:
        raise AssertionError("PolicyLoss.forward does not reduce policy loss with supplied loss_mask")

    kw = {
        item.arg: item.value
        for item in ast.walk(batch_to_experience)
        if isinstance(item, ast.Call)
        and isinstance(item.func, ast.Name)
        and item.func.id == "Experience"
        for item in item.keywords
    }
    if not (
        _is_batch_subscript(kw.get("loss_mask", ast.Constant(None)), "loss_mask")
        and _is_batch_subscript(kw.get("action_mask", ast.Constant(None)), "response_mask")
        and isinstance(kw.get("metadata"), ast.Attribute)
        and isinstance(kw["metadata"].value, ast.Name)
        and kw["metadata"].value.id == "batch"
        and kw["metadata"].attr == "metadata"
    ):
        raise AssertionError("batch_to_experience does not map the expected response/loss masks and metadata")

    row_metadata_keys = None
    for node in training_batch_tree.body:
        targets = node.targets if isinstance(node, ast.Assign) else []
        if any(isinstance(target, ast.Name) and target.id == "MONDAY_ROW_ALIGNED_METADATA_KEYS" for target in targets):
            if (
                isinstance(node.value, ast.Call)
                and isinstance(node.value.func, ast.Name)
                and node.value.func.id == "frozenset"
                and node.value.args
            ):
                row_metadata_keys = ast.literal_eval(node.value.args[0])
    if row_metadata_keys is None or "turn_metadata" not in row_metadata_keys:
        raise AssertionError("training_batch chunk contract does not row-align turn_metadata")

    lines = worker_text.splitlines(keepends=True)
    policy_loss_source = "".join(lines[loss_forward.lineno - 1 : loss_forward.end_lineno])
    return {
        "paths": {
            "worker_py": str(worker_path),
            "worker_utils_py": str(worker_utils_path),
            "training_batch_py": str(training_batch_path),
            "replay_buffer_py": str(replay_buffer_path),
        },
        "sha256": {
            "worker_py": _sha256(worker_path.read_bytes()),
            "worker_utils_py": _sha256(worker_utils_path.read_bytes()),
            "training_batch_py": _sha256(training_batch_path.read_bytes()),
            "replay_buffer_py": _sha256(replay_buffer_path.read_bytes()),
            "PolicyLoss.forward_source": _sha256(policy_loss_source.encode("utf-8")),
        },
        "checks": {
            "Experience_has_loss_mask_action_mask_metadata": True,
            "batch_to_experience_maps_batch_loss_mask": True,
            "batch_to_experience_maps_response_mask_to_action_mask": True,
            "batch_to_experience_preserves_metadata": True,
            "training_batch_chunks_turn_metadata_by_row": True,
            "PolicyWorkerBase_reads_experience_loss_mask": True,
            "same_loss_mask_passed_to_actor_loss_fn": True,
            "PolicyLoss_forward_masks_final_policy_loss_reduction": True,
        },
        "source_lines": {
            "experience_loss_mask_assignment": loss_mask_assignment_lines[0],
            "actor_loss_fn_call": loss_mask_actor_calls[0].lineno,
            "policy_loss_masked_reduction": [node.lineno for node in masked_policy_reductions],
        },
    }


def _load_adapter(project_root: Path):
    adapter_path = project_root / "scripts/turn_credit_pilot_train.py"
    spec = importlib.util.spec_from_file_location("monday_actor_mask_preflight_adapter", adapter_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load project adapter: {adapter_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module, adapter_path


def _synthetic_experience():
    return SimpleNamespace(
        action_mask=torch.tensor(
            [[1, 1, 1, 1, 0, 0], [1, 1, 1, 0, 0, 0]], dtype=torch.int64
        ),
        loss_mask=torch.tensor(
            [[1, 0, 1, 0, 0, 0], [0, 1, 0, 0, 0, 0]], dtype=torch.float32
        ),
        metadata={
            "turn_metadata": [
                {
                    "task_id": "task-a",
                    "rollout_id": "rollout-a",
                    "response_ids": [11, 12, 13, 14],
                    "loss_mask": [1, 0, 1, 0],
                },
                {
                    "task_id": "task-b",
                    "rollout_id": "rollout-b",
                    "response_ids": [21, 22, 23],
                    "loss_mask": [0, 1, 0],
                },
            ]
        },
    )


def _run_project_checks(project_root: Path) -> dict[str, Any]:
    project_src = str(project_root / "src")
    if project_src not in sys.path:
        sys.path.insert(0, project_src)
    adapter, adapter_path = _load_adapter(project_root)
    experience = _synthetic_experience()
    response_before = experience.action_mask.clone()
    loss_before = experience.loss_mask.clone()
    evidence = adapter._verify_worker_actor_loss_mask(experience)
    assert evidence["response_token_count"] == 7
    assert evidence["action_loss_token_count"] == 3
    assert evidence["observation_nonaction_token_count"] == 4
    assert evidence["nonresponse_actor_loss_nonzero_count"] == 0
    assert evidence["observation_actor_loss_nonzero_count"] == 0
    assert evidence["max_abs_loss_mask_on_observation"] == 0.0
    assert evidence["experience_loss_mask_matches_rollout_metadata"] is True
    assert torch.equal(response_before, experience.action_mask)
    assert torch.equal(loss_before, experience.loss_mask)

    negative = _synthetic_experience()
    negative.loss_mask[0, 1] = 1.0
    negative.loss_mask[1, 5] = 1.0
    try:
        adapter._verify_worker_actor_loss_mask(negative)
    except adapter.ActorLossMaskAttestationError as exc:
        negative_evidence = exc.evidence
    else:
        raise AssertionError("negative observation/nonresponse mask fixture did not fail closed")
    assert negative_evidence["observation_actor_loss_nonzero_count"] == 1
    assert negative_evidence["nonresponse_actor_loss_nonzero_count"] == 1
    assert negative_evidence["max_abs_loss_mask_on_observation"] == 1.0

    nonbinary = _synthetic_experience()
    nonbinary.metadata["turn_metadata"][0]["loss_mask"][1] = 0.5
    try:
        adapter._verify_worker_actor_loss_mask(nonbinary)
    except adapter.ActorLossMaskAttestationError as exc:
        assert "must be binary" in str(exc)
    else:
        raise AssertionError("nonbinary rollout-provenance mask did not fail closed")

    from terminal_rlsd.advantages import build_terminal_rlsd_advantages

    baseline = torch.tensor([[0.4, 0.4, -0.3, -0.3]], dtype=torch.float32)
    loss_mask = torch.tensor([[1.0, 0.0, 1.0, 0.0]], dtype=torch.float32)
    student_log_probs = torch.tensor([[-0.6, -0.7, -0.4, -0.8]], dtype=torch.float32)
    teacher_log_probs = torch.tensor([[-0.3, -0.2, -0.9, -0.1]], dtype=torch.float32)
    reweighted, primitive_metrics = build_terminal_rlsd_advantages(
        teacher_log_probs=teacher_log_probs,
        student_log_probs=student_log_probs,
        advantages=baseline,
        loss_mask=loss_mask,
        lam=0.5,
        clip_range=0.2,
    )
    assert primitive_metrics["outside_action_advantages_unchanged"] is True
    assert torch.equal(reweighted[loss_mask == 0], baseline[loss_mask == 0])

    fsync_calls: list[int] = []
    original_fsync = adapter.os.fsync
    with tempfile.TemporaryDirectory(prefix="monday-actor-mask-preflight-") as temp_dir:
        evidence_path = Path(temp_dir) / "accounting.jsonl"
        adapter.os.fsync = lambda fd: fsync_calls.append(fd)
        try:
            adapter._append_identity_evidence(
                str(evidence_path),
                {
                    "event": "actor_loss_mask_verified_pre_optimizer",
                    "observation_nonaction_token_count": evidence[
                        "observation_nonaction_token_count"
                    ],
                },
            )
        finally:
            adapter.os.fsync = original_fsync
        saved = json.loads(evidence_path.read_text(encoding="utf-8").strip())
        assert saved["event"] == "actor_loss_mask_verified_pre_optimizer"
        assert fsync_calls

    adapter_text = adapter_path.read_text(encoding="utf-8")
    adapter_tree = ast.parse(adapter_text, filename=str(adapter_path))
    mask_helper = next(
        (node for node in adapter_tree.body if isinstance(node, ast.FunctionDef) and node.name == "_verify_worker_actor_loss_mask"),
        None,
    )
    if mask_helper is None:
        raise AssertionError("project actor-mask attestation helper is missing")
    mutating_mask_targets = [
        target
        for node in ast.walk(mask_helper)
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign))
        for target in (node.targets if isinstance(node, ast.Assign) else [node.target])
        if isinstance(target, ast.Attribute)
        and isinstance(target.value, ast.Name)
        and target.value.id == "experience"
        and target.attr in {"loss_mask", "action_mask", "response_mask"}
    ]
    if mutating_mask_targets:
        raise AssertionError("actor-mask helper mutates the actual Experience mask")
    worker_start = adapter_text.index("class TurnCreditPolicyWorker(FSDPPolicyRayActorBase):")
    method_start = adapter_text.index(
        "def training_step(self, experience, global_step, local_step, accumulation_steps):",
        worker_start,
    )
    method_end = adapter_text.index("async def init_weight_sync_state", method_start)
    method_text = adapter_text[method_start:method_end]
    order = [
        method_text.index("_verify_worker_actor_loss_mask(experience)"),
        method_text.index('"event": "actor_loss_mask_verified_pre_optimizer"'),
        method_text.index("super().training_step("),
        method_text.index('status["terminal_rlsd/actor_mask_verified_pre_optimizer"]'),
    ]
    assert order == sorted(order), "actor-mask attestation/status is not ordered before parent training"
    gate_source = adapter_text[adapter_text.index("def train_critic_and_policy(self, data):") :]
    for gate_name in (
        "terminal_rlsd/actor_mask_verified_pre_optimizer",
        "terminal_rlsd/experience_loss_mask_matches_rollout_metadata",
        "terminal_rlsd/observation_nonaction_token_count",
        "terminal_rlsd/nonresponse_actor_loss_nonzero_count",
        "terminal_rlsd/observation_actor_loss_nonzero_count",
        "terminal_rlsd/max_abs_loss_mask_on_observation",
    ):
        assert gate_name in gate_source, f"trainer gate does not require {gate_name}"

    return {
        "project_files": {
            "adapter_path": str(adapter_path),
            "adapter_sha256": _sha256(adapter_path.read_bytes()),
        },
        "checks": {
            "positive_multiturn_masks_pass_without_mutation": True,
            "rollout_source_mask_matches_actual_experience_mask": True,
            "observation_and_nonresponse_injections_fail_closed": True,
            "nonbinary_rollout_provenance_mask_fails_closed": True,
            "fsynced_attestation_helper_invoked": True,
            "attestation_event_precedes_parent_training": True,
            "status_is_returned_only_after_attestation": True,
            "attestation_helper_does_not_mutate_experience_masks": True,
            "trainer_gate_requires_mask_counts_and_attestation": True,
            "outside_action_advantages_unchanged": primitive_metrics[
                "outside_action_advantages_unchanged"
            ],
        },
        "positive_fixture_counts": {
            key: evidence[key]
            for key in (
                "response_token_count",
                "action_loss_token_count",
                "observation_nonaction_token_count",
                "nonresponse_actor_loss_nonzero_count",
                "observation_actor_loss_nonzero_count",
                "max_abs_loss_mask_on_observation",
            )
        },
        "negative_fixture_counts": {
            key: negative_evidence[key]
            for key in (
                "nonresponse_actor_loss_nonzero_count",
                "observation_actor_loss_nonzero_count",
                "max_abs_loss_mask_on_observation",
            )
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skyrl-root", type=Path, required=True)
    parser.add_argument(
        "--project-root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
    )
    args = parser.parse_args()
    skyrl = _inspect_skyrl(args.skyrl_root.resolve())
    project = _run_project_checks(args.project_root.resolve())
    result = {
        "status": "PURE_RLSD_ACTOR_MASK_EVIDENCE_PREFLIGHT_PASS",
        "cpu_only": not torch.cuda.is_initialized(),
        "model_calls": 0,
        "optimizer_updates": 0,
        "ray_imported": "ray" in sys.modules,
        "skyrl": skyrl,
        "project": project,
    }
    if not result["cpu_only"] or result["ray_imported"]:
        raise AssertionError("preflight unexpectedly initialized CUDA or imported Ray")
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    main()

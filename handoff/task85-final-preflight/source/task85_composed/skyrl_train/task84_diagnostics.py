"""Opt-in, read-only GRPO diagnostics for the Task83 V2 SkyRL snapshot.

This module deliberately has no torch/vLLM/Ray imports.  Call sites pass
detached scalar/list snapshots; the returned records are never inputs to the
training computation.  It is disabled unless TASK84_DIAGNOSTICS_DIR is set.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


SCHEMA = "task84-grpo-token-events-v1"
TASK84_B0_U1_B1_GUARD_ENV = "TASK84_B0_U1_B1_GUARD"
TASK84_B0_TASK_IDS_ENV = "TASK84_B0_TASK_IDS_JSON"
TASK84_B1_TASK_IDS_ENV = "TASK84_B1_TASK_IDS_JSON"


def b0_u1_b1_guard_enabled() -> bool:
    """Enable the bounded two-batch diagnostic only when explicitly requested."""
    return diagnostics_root() is not None and os.environ.get(TASK84_B0_U1_B1_GUARD_ENV) == "1"


def frozen_task_ids_from_env(version: int) -> tuple[str, ...]:
    """Read the pre-frozen task group; never infer it from rewards or rollout order."""
    key = TASK84_B0_TASK_IDS_ENV if int(version) == 0 else TASK84_B1_TASK_IDS_ENV
    raw = os.environ.get(key)
    if raw is None:
        raise RuntimeError(f"Task84 diagnostic requires frozen task IDs in {key}")
    try:
        values = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Task84 frozen task IDs in {key} are not valid JSON") from exc
    if (
        not isinstance(values, list)
        or len(values) != 4
        or any(not isinstance(value, str) or not value for value in values)
        or len(set(values)) != 4
    ):
        raise RuntimeError(f"Task84 {key} must be a JSON array of four unique task IDs")
    return tuple(values)


def task_id_from_env_extra(env_extra: Mapping[str, Any]) -> str:
    """Return task identity only from the frozen environment metadata field."""
    extra_info = env_extra.get("extra_info") or {}
    task_id = extra_info.get("task_id")
    if not isinstance(task_id, str) or not task_id:
        raise RuntimeError("Task84 requires task_id in generator env_extras.extra_info")
    return task_id


class OneOptimizerUpdateGuard:
    """Model-free one-update cap; second PPO microbatch is rejected pre-forward."""

    def __init__(self) -> None:
        self.optimizer_attempts = 0
        self.optimizer_applied = 0
        self.parameter_manifest_changed: bool | None = None
        self._awaiting_result = False

    def before_policy_forward(self) -> None:
        if self.optimizer_attempts >= 1:
            raise RuntimeError("Task84 one-update cap: refusing policy forward after the sole optimizer attempt")

    def before_optimizer_step(self) -> None:
        if self.optimizer_attempts >= 1 or self._awaiting_result:
            raise RuntimeError("Task84 one-update cap: refusing a second optimizer call")
        self.optimizer_attempts += 1
        self._awaiting_result = True

    def record_optimizer_result(
        self, applied: bool, parameter_manifest_changed: bool | None = None
    ) -> None:
        if not self._awaiting_result:
            raise RuntimeError("Task84 optimizer result has no matching optimizer call")
        self._awaiting_result = False
        self.parameter_manifest_changed = parameter_manifest_changed
        if applied:
            self.optimizer_applied += 1


class B0U1B1RolloutBudget:
    """Require fresh B0/U1/B1 batches, then stop before B1 scoring or update."""

    ROWS_PER_BATCH = 16
    TASKS_PER_BATCH = 4
    ROLLOUTS_PER_TASK = 4
    MAX_TURNS_PER_ROLLOUT = 8
    MAX_NEW_TOKENS_PER_TURN = 4096
    MAX_TOTAL_TRAJECTORIES = 32
    MAX_TOTAL_TURNS = 256
    MAX_TOTAL_NEW_TOKENS = 1_048_576
    MAX_TOTAL_GENERATION_REQUESTS = 256

    def __init__(self, expected_task_ids_by_version: Mapping[int, Sequence[str]] | None = None) -> None:
        self.batches: dict[int, dict[str, Any]] = {}
        self.optimizer_attempted = False
        self.optimizer_applied = False
        self.expected_task_ids_by_version = {
            int(version): tuple(str(task_id) for task_id in task_ids)
            for version, task_ids in (expected_task_ids_by_version or {}).items()
        }

    def validate_task_group(self, version: int, task_ids: Sequence[str]) -> None:
        if len(task_ids) != self.ROWS_PER_BATCH:
            raise RuntimeError("Task84 task group must contain 16 rollout rows")
        counts = {task_id: list(task_ids).count(task_id) for task_id in set(task_ids)}
        if len(counts) != self.TASKS_PER_BATCH or any(
            count != self.ROLLOUTS_PER_TASK for count in counts.values()
        ):
            raise RuntimeError("Task84 task group must contain exactly 4 tasks x 4 rollouts")
        expected = self.expected_task_ids_by_version.get(int(version))
        if expected is not None:
            expected_rows = tuple(task_id for task_id in expected for _ in range(self.ROLLOUTS_PER_TASK))
            if tuple(task_ids) != expected_rows:
                raise RuntimeError(
                    f"Task84 policy version {version} task IDs/order differ from the frozen 4x4 group"
                )

    def assert_rollout_version_allowed(self, version: int) -> None:
        if int(version) == 0:
            if 0 in self.batches:
                raise RuntimeError("Task84 B0/U1 input batch already consumed")
            return
        if int(version) == 1:
            if 0 not in self.batches or not self.optimizer_applied or 1 in self.batches:
                raise RuntimeError("Task84 B1 requires one successfully applied U1 and may occur only once")
            return
        raise RuntimeError(f"Task84 diagnostic only permits policy versions 0 and 1, got {version}")

    def record_rollout_batch(self, version: int, rows: Sequence[Mapping[str, Any]]) -> None:
        self.assert_rollout_version_allowed(version)
        if len(rows) != self.ROWS_PER_BATCH:
            raise RuntimeError(f"Task84 batch must contain 16 fresh rollouts, got {len(rows)}")
        rollout_uids = [str(row.get("rollout_uid") or "") for row in rows]
        task_ids = [str(row.get("task_id") or "") for row in rows]
        if any(not value for value in rollout_uids + task_ids):
            raise RuntimeError("Task84 rollout/task identity is missing")
        if len(set(rollout_uids)) != self.ROWS_PER_BATCH:
            raise RuntimeError("Task84 rollout UIDs must be unique within a batch")
        prior_uids = {
            uid
            for batch in self.batches.values()
            for uid in batch["rollout_uids"]
        }
        if prior_uids.intersection(rollout_uids):
            raise RuntimeError("Task84 B1 must use fresh rollout UIDs, not reuse U1 rows")
        counts = {task_id: task_ids.count(task_id) for task_id in set(task_ids)}
        if len(counts) != self.TASKS_PER_BATCH or any(
            count != self.ROLLOUTS_PER_TASK for count in counts.values()
        ):
            raise RuntimeError("Task84 batch must be 4 tasks x 4 rollouts")
        self.validate_task_group(version, task_ids)
        batch_turns = sum(int(row.get("turn_count", 0)) for row in rows)
        batch_tokens = sum(int(row.get("new_token_count", 0)) for row in rows)
        batch_requests = sum(int(row.get("generation_request_count", 0)) for row in rows)
        if any(int(row.get("turn_count", 0)) > self.MAX_TURNS_PER_ROLLOUT for row in rows):
            raise RuntimeError("Task84 rollout exceeded the frozen H8 turn cap")
        if any(int(row.get("max_turn_new_tokens", 0)) > self.MAX_NEW_TOKENS_PER_TURN for row in rows):
            raise RuntimeError("Task84 turn exceeded the frozen 4096-token generation cap")
        prior_turns = sum(batch["turn_count"] for batch in self.batches.values())
        prior_tokens = sum(batch["new_token_count"] for batch in self.batches.values())
        prior_requests = sum(batch["generation_request_count"] for batch in self.batches.values())
        if sum(batch["rollout_count"] for batch in self.batches.values()) + len(rows) > self.MAX_TOTAL_TRAJECTORIES:
            raise RuntimeError("Task84 diagnostic exceeded 32 total trajectories")
        if prior_turns + batch_turns > self.MAX_TOTAL_TURNS:
            raise RuntimeError("Task84 diagnostic exceeded 256 total action turns")
        if prior_tokens + batch_tokens > self.MAX_TOTAL_NEW_TOKENS:
            raise RuntimeError("Task84 diagnostic exceeded 1,048,576 new tokens")
        if prior_requests + batch_requests > self.MAX_TOTAL_GENERATION_REQUESTS:
            raise RuntimeError("Task84 diagnostic exceeded 256 generation requests")
        self.batches[int(version)] = {
            "rollout_uids": rollout_uids,
            "task_ids": task_ids,
            "rollout_count": len(rows),
            "turn_count": batch_turns,
            "new_token_count": batch_tokens,
            "generation_request_count": batch_requests,
        }

    def record_optimizer_result(self, attempts: int, applied: int) -> None:
        if 0 not in self.batches or self.optimizer_attempted:
            raise RuntimeError("Task84 permits exactly one optimizer attempt after the U1 input batch")
        self.optimizer_attempted = True
        if int(attempts) != 1 or int(applied) != 1:
            raise RuntimeError(
                f"Task84 requires exactly one applied optimizer update, got attempts={attempts}, applied={applied}"
            )
        self.optimizer_applied = True


def diagnostics_root() -> Path | None:
    value = os.environ.get("TASK84_DIAGNOSTICS_DIR")
    return Path(value) if value else None


def alignment_summary(
    sampled_ids: Sequence[int],
    training_ids: Sequence[int],
    response_mask: Sequence[int | float],
    loss_mask: Sequence[int | float],
) -> dict[str, Any]:
    """Compare raw sampler IDs to the exact response IDs passed to SkyRL.

    A mismatch is returned as evidence, not raised away, so the caller can
    fsync the discrepancy before the run's fail-closed gate reacts to it.
    """
    sampled = [int(x) for x in sampled_ids]
    training = [int(x) for x in training_ids]
    response = [int(bool(x)) for x in response_mask]
    loss = [int(bool(x)) for x in loss_mask]
    lengths_match = len(training) == len(response) == len(loss)
    mismatch_positions = [
        i for i, (left, right) in enumerate(zip(sampled, training)) if left != right
    ]
    mask_violations = [
        i for i, (r, m) in enumerate(zip(response, loss)) if m and not r
    ]
    return {
        "sampled_training_ids_equal": sampled == training,
        "sampled_training_length_equal": len(sampled) == len(training),
        "training_mask_lengths_equal": lengths_match,
        "sampled_id_mismatch_positions": mismatch_positions,
        "response_loss_mask_violations": mask_violations,
        "sampled_token_count": len(sampled),
        "training_token_count": len(training),
        "response_mask_count": sum(response),
        "loss_mask_count": sum(loss),
        "pass": sampled == training and lengths_match and not mask_violations,
    }


def token_events(
    *,
    rollout_uid: str,
    task_id: str | None,
    update: int,
    sampled_response_ids: Sequence[int],
    training_response_ids: Sequence[int],
    response_mask: Sequence[int | float],
    loss_mask: Sequence[int | float],
    turns: Sequence[Mapping[str, Any]],
    old_logprobs: Sequence[float] | None = None,
    current_logprobs: Sequence[float] | None = None,
    reference_logprobs: Sequence[float] | None = None,
    behavior_logprobs: Sequence[float | None] | None = None,
    policy_version: int | None = None,
    ppo_pass: int | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Build one row attestation and token-indexed records.

    ``turns`` use response-relative half-open spans: action_start/end and
    observation_start/end.  Raw sampled IDs are attached to a turn only when
    the turn span has the same length; no partial zip is silently treated as
    an identity proof.
    """
    sampled = [int(x) for x in sampled_response_ids]
    training = [int(x) for x in training_response_ids]
    response = [int(bool(x)) for x in response_mask]
    loss = [int(bool(x)) for x in loss_mask]
    summary = alignment_summary(sampled, training, response, loss)
    n = len(training)

    def values_at(values: Sequence[float] | None, index: int) -> float | None:
        if values is None or index >= len(values):
            return None
        value = float(values[index])
        return value if math.isfinite(value) else None

    spans: list[tuple[int, int, int, str, Sequence[int] | None]] = []
    for turn in turns:
        turn_index = int(turn["turn_index"])
        for role in ("action", "observation"):
            start = int(turn[f"{role}_start"])
            end = int(turn[f"{role}_end"])
            if start < 0 or end < start or end > n:
                raise ValueError(f"invalid {role} span for turn {turn_index}: [{start}, {end}) / {n}")
            raw = turn.get("sampled_token_ids") if role == "action" else None
            spans.append((start, end, turn_index, role, raw))

    events: list[dict[str, Any]] = []
    for i, token_id in enumerate(training):
        matched = [span for span in spans if span[0] <= i < span[1]]
        if len(matched) > 1:
            raise ValueError(f"overlapping turn spans at response token {i}")
        turn_index = matched[0][2] if matched else None
        region = matched[0][3] if matched else "template_or_unmapped"
        sampled_id = None
        if matched and region == "action":
            start, end, _, _, raw = matched[0]
            if raw is not None and len(raw) == end - start:
                sampled_id = int(raw[i - start])
        events.append(
            {
                "schema": SCHEMA,
                "event": "token_alignment",
                "rollout_uid": rollout_uid,
                "task_id": task_id,
                "update": int(update),
                "policy_version": policy_version,
                "ppo_pass": ppo_pass,
                "token_position": i,
                "turn_index": turn_index,
                "region": region,
                "sampled_token_id": sampled_id,
                "training_token_id": token_id,
                "sampled_token_matches_training": sampled_id == token_id if sampled_id is not None else None,
                "response_mask": response[i] if i < len(response) else None,
                "loss_mask": loss[i] if i < len(loss) else None,
                "old_logprob": values_at(old_logprobs, i),
                "current_logprob": values_at(current_logprobs, i),
                "reference_logprob": values_at(reference_logprobs, i),
                "behavior_logprob": values_at(behavior_logprobs, i),
            }
        )
    return summary, events


def rollout_token_records(
    *,
    rollout_uid: str,
    task_id: str | None,
    update: int,
    training_response_ids: Sequence[int],
    response_mask: Sequence[int | float],
    loss_mask: Sequence[int | float],
    token_regions: Sequence[Mapping[str, Any]],
    turns: Sequence[Mapping[str, Any]],
    training_prompt_ids: Sequence[int] | None = None,
    old_logprobs: Sequence[float] | None = None,
    current_logprobs: Sequence[float] | None = None,
    reference_logprobs: Sequence[float] | None = None,
    advantages: Sequence[float] | None = None,
    behavior_logprobs_by_turn: Sequence[Sequence[float | None] | None] | None = None,
    expected_training_response_ids: Sequence[int] | None = None,
    clip_eps_low: float | None = None,
    clip_eps_high: float | None = None,
    loss_type: str = "regular",
    clip_ratio_c: float = 3.0,
    policy_version: int | None = None,
    ppo_pass: int | None = None,
    require_reference_logprobs: bool | None = None,
    turn_span_mapping_valid: bool | None = None,
    template_mirror_exact: bool | None = None,
    rendered_token_ids_equal_training_response: bool | None = None,
    template_mapping_error: str | None = None,
    independent_region_mapping_status: str | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Join sampled per-turn IDs to the final response token axis without guessing.

    Each turn must carry response-relative half-open ``action_start`` and
    ``action_end`` spans. Missing or non-equal spans remain explicit failures
    in the returned evidence; they are not silently zipped/truncated.
    """
    training = [int(x) for x in training_response_ids]
    response = [int(bool(x)) for x in response_mask]
    loss = [int(bool(x)) for x in loss_mask]
    n = len(training)
    shapes_match = len(response) == len(loss) == len(token_regions) == n
    valid_training_ids = [token_id for token_id, valid in zip(training, response) if valid]
    expected_ids_match = (
        expected_training_response_ids is None
        or valid_training_ids == [int(x) for x in expected_training_response_ids]
    )
    turn_checks = []
    turn_context_checks = []
    occupied = set()
    sampled_by_position: dict[int, int] = {}
    behavior_by_position: dict[int, float | None] = {}
    turn_by_position: dict[int, int] = {}
    validated_action_positions: set[int] = set()
    span_errors = []

    for turn_position, turn in enumerate(turns):
        turn_index = int(turn.get("turn_index", turn_position))
        start = int(turn.get("action_start", -1))
        end = int(turn.get("action_end", -1))
        sampled = [int(x) for x in turn.get("sampled_token_ids", [])]
        valid_span = 0 <= start <= end <= n
        if not valid_span:
            span_errors.append({"turn_index": turn_index, "start": start, "end": end, "response_length": n})
            turn_checks.append({"turn_index": turn_index, "pass": False, "reason": "invalid_span"})
            continue
        positions = set(range(start, end))
        overlap = sorted(occupied & positions)
        if overlap:
            span_errors.append({"turn_index": turn_index, "overlap_positions": overlap})
        occupied |= positions
        train_span = training[start:end]
        ids_match = sampled == train_span
        turn_checks.append(
            {
                "turn_index": turn_index,
                "action_start": start,
                "action_end": end,
                "sampled_token_count": len(sampled),
                "training_action_token_count": len(train_span),
                "sampled_training_ids_equal": ids_match,
                "pass": ids_match and not overlap,
            }
        )
        sampled_prompt = turn.get("sampling_prompt_token_ids")
        if sampled_prompt is None or training_prompt_ids is None:
            context_equal = None
            training_context_ids = None
        else:
            training_context_ids = [int(x) for x in training_prompt_ids] + training[:start]
            context_equal = [int(x) for x in sampled_prompt] == training_context_ids
        turn_context_checks.append(
            {
                "turn_index": turn_index,
                "sampling_prompt_present": sampled_prompt is not None,
                "training_prefix_present": training_context_ids is not None,
                "sampling_prompt_equals_training_prefix_before_action": context_equal,
                "sampling_prompt_token_count": len(sampled_prompt) if sampled_prompt is not None else None,
                "training_prefix_token_count": len(training_context_ids) if training_context_ids is not None else None,
            }
        )
        if ids_match and not overlap and context_equal is True:
            validated_action_positions.update(positions)
        for offset, position in enumerate(range(start, end)):
            turn_by_position[position] = turn_index
            if offset < len(sampled):
                sampled_by_position[position] = sampled[offset]
            if behavior_logprobs_by_turn is not None and turn_position < len(behavior_logprobs_by_turn):
                values = behavior_logprobs_by_turn[turn_position]
                if values is not None and offset < len(values):
                    value = float(values[offset])
                    behavior_by_position[position] = value if math.isfinite(value) else None

    mask_violations = [i for i, (r, m) in enumerate(zip(response, loss)) if m and not r]
    actor_loss_positions = [i for i, selected in enumerate(loss) if selected]
    action_span_loss_mask_violations = []
    for position in actor_loss_positions:
        region = token_regions[position] if position < len(token_regions) else {}
        region_turn = region.get("turn_index")
        if (
            position not in validated_action_positions
            or region.get("region") != "action"
            or (region_turn is not None and int(region_turn) != turn_by_position.get(position))
            or sampled_by_position.get(position) != training[position]
        ):
            action_span_loss_mask_violations.append(position)

    reference_required = (
        reference_logprobs is not None
        if require_reference_logprobs is None
        else bool(require_reference_logprobs)
    )
    probability_vectors = {
        "old_logprobs": (old_logprobs, True),
        "current_logprobs": (current_logprobs, True),
        "reference_logprobs": (reference_logprobs, reference_required),
    }
    probability_checks: dict[str, dict[str, Any]] = {}
    for name, (values, required) in probability_vectors.items():
        if name == "reference_logprobs" and not required:
            probability_checks[name] = {
                "required": False,
                "present": values is not None,
                "length": len(values) if values is not None else None,
                "expected_length": n,
                "length_matches": None,
                "missing_actor_loss_positions": [],
                "nonfinite_actor_loss_positions": [],
                "not_checked_because_kl_inactive": True,
                "pass": True,
            }
            continue
        missing_actor_positions = (
            actor_loss_positions
            if values is None and required
            else [position for position in actor_loss_positions if position >= len(values)]
            if values is not None
            else []
        )
        nonfinite_actor_positions = []
        if values is not None:
            for position in actor_loss_positions:
                if position < len(values) and _finite_at(values, position) is None:
                    nonfinite_actor_positions.append(position)
        length_matches = len(values) == n if values is not None else not required
        probability_checks[name] = {
            "required": bool(required),
            "present": values is not None,
            "length": len(values) if values is not None else None,
            "expected_length": n,
            "length_matches": length_matches,
            "missing_actor_loss_positions": missing_actor_positions,
            "nonfinite_actor_loss_positions": nonfinite_actor_positions,
            "pass": (
                (values is not None or not required)
                and length_matches
                and not missing_actor_positions
                and not nonfinite_actor_positions
            ),
        }
    nonfinite_ppo_ratio_positions = [
        position
        for position in actor_loss_positions
        if _ratio_at(current_logprobs, old_logprobs, position) is None
    ]
    probability_validation_errors = []
    if not actor_loss_positions:
        probability_validation_errors.append("no_actor_loss_tokens")
    for name, check in probability_checks.items():
        if not check["pass"]:
            probability_validation_errors.append(f"{name}_invalid")
    if nonfinite_ppo_ratio_positions:
        probability_validation_errors.append("nonfinite_ppo_ratio")
    events = []
    for i, token_id in enumerate(training):
        region = token_regions[i] if i < len(token_regions) else {}
        turn_index = turn_by_position.get(i, region.get("turn_index"))
        raw_log_ratio = _difference_at(current_logprobs, old_logprobs, i)
        mask_selected = bool(loss[i]) if i < len(loss) else False
        effective_log_ratio = raw_log_ratio if mask_selected else 0.0
        effective_ratio = _exp_or_none(effective_log_ratio)
        advantage = _finite_at(advantages, i)
        clipped_branch_selected = None
        dual_clip_applied = None
        if mask_selected and advantage is not None and effective_ratio is not None:
            if clip_eps_low is None or clip_eps_high is None:
                clipped_branch_selected = None
            else:
                clipped_ratio = min(
                    max(effective_ratio, 1.0 - clip_eps_low),
                    1.0 + clip_eps_high,
                )
                surrogate_1 = effective_ratio * advantage
                surrogate_2 = clipped_ratio * advantage
                clipped_branch_selected = -surrogate_2 > -surrogate_1
                if loss_type == "dual_clip" and advantage < 0:
                    policy_loss = -min(surrogate_1, surrogate_2)
                    dual_loss = -advantage * float(clip_ratio_c)
                    dual_clip_applied = min(dual_loss, policy_loss) != policy_loss
        events.append(
            {
                "schema": SCHEMA,
                "event": "token_alignment",
                "rollout_uid": rollout_uid,
                "task_id": task_id,
                "update": int(update),
                "policy_version": policy_version,
                "ppo_pass": ppo_pass,
                "token_position": i,
                "turn_index": turn_index,
                "region": region.get("region", "unknown"),
                "sampled_token_id": sampled_by_position.get(i),
                "training_token_id": token_id,
                "sampled_token_matches_training": (
                    sampled_by_position[i] == token_id if i in sampled_by_position else None
                ),
                "response_mask": response[i] if i < len(response) else None,
                "loss_mask": loss[i] if i < len(loss) else None,
                "old_logprob": _finite_at(old_logprobs, i),
                "current_logprob": _finite_at(current_logprobs, i),
                "reference_logprob": _finite_at(reference_logprobs, i),
                "behavior_logprob": behavior_by_position.get(i),
                "advantage": advantage,
                "ppo_raw_log_ratio": raw_log_ratio,
                "ppo_effective_log_ratio_after_loss_mask": effective_log_ratio,
                "ppo_ratio": effective_ratio,
                "ppo_ratio_outside_clip": _ratio_outside_clip(
                    current_logprobs,
                    old_logprobs,
                    i,
                    clip_eps_low,
                    clip_eps_high,
                ) if mask_selected else (False if effective_ratio is not None else None),
                "ppo_clip_objective_branch_selected": clipped_branch_selected,
                "ppo_dual_clip_applied": dual_clip_applied,
                "ppo_loss_type": loss_type,
                "ppo_clip_ratio_c": float(clip_ratio_c),
            }
        )
    identity_complete = len(turn_checks) == len(turns) and all(x.get("pass") for x in turn_checks)
    contexts_equal = (
        all(item["sampling_prompt_equals_training_prefix_before_action"] is True for item in turn_context_checks)
        if turn_context_checks
        else False
    )
    token_identity_pass = (
        shapes_match
        and expected_ids_match
        and turn_span_mapping_valid is True
        and template_mirror_exact is True
        and rendered_token_ids_equal_training_response is True
        and template_mapping_error is None
        and independent_region_mapping_status == "PASS"
        and identity_complete
        and not mask_violations
        and not action_span_loss_mask_violations
        and not span_errors
        and bool(turn_context_checks)
        and contexts_equal
    )
    probability_validation_pass = (
        bool(actor_loss_positions)
        and all(check["pass"] for check in probability_checks.values())
        and not nonfinite_ppo_ratio_positions
    )
    summary = {
        "rollout_uid": rollout_uid,
        "task_id": task_id,
        "update": int(update),
        "training_token_count": n,
        "valid_response_token_count": len(valid_training_ids),
        "training_response_ids_equal_prepad_record": expected_ids_match,
        "turn_span_mapping_valid": turn_span_mapping_valid,
        "template_mirror_exact": template_mirror_exact,
        "rendered_token_ids_equal_training_response": rendered_token_ids_equal_training_response,
        "template_mapping_error": template_mapping_error,
        "independent_region_mapping_status": independent_region_mapping_status,
        "independent_region_mapping_pass": (
            turn_span_mapping_valid is True
            and template_mirror_exact is True
            and rendered_token_ids_equal_training_response is True
            and template_mapping_error is None
            and independent_region_mapping_status == "PASS"
        ),
        "turn_identity_checks": turn_checks,
        "turn_context_identity_checks": turn_context_checks,
        "identity_complete_and_equal": identity_complete,
        "tensor_and_region_lengths_equal": shapes_match,
        "loss_mask_outside_response_positions": mask_violations,
        "validated_action_positions": sorted(validated_action_positions),
        "actor_loss_positions": actor_loss_positions,
        "loss_mask_outside_validated_action_span_or_wrong_region": action_span_loss_mask_violations,
        "span_errors": span_errors,
        "all_turn_contexts_equal": contexts_equal,
        "token_identity_pass": token_identity_pass,
        "probability_validation_pass": probability_validation_pass,
        "probability_checks": probability_checks,
        "nonfinite_ppo_ratio_positions": nonfinite_ppo_ratio_positions,
        "probability_validation_errors": probability_validation_errors,
        "pass": token_identity_pass and probability_validation_pass,
    }
    return summary, events


def _finite_at(values: Sequence[float] | None, index: int) -> float | None:
    if values is None or index >= len(values):
        return None
    try:
        value = float(values[index])
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def _difference_at(
    left: Sequence[float] | None, right: Sequence[float] | None, index: int
) -> float | None:
    left_value = _finite_at(left, index)
    right_value = _finite_at(right, index)
    if left_value is None or right_value is None:
        return None
    value = left_value - right_value
    return value if math.isfinite(value) else None


def _ratio_at(
    current: Sequence[float] | None, old: Sequence[float] | None, index: int
) -> float | None:
    log_ratio = _difference_at(current, old, index)
    if log_ratio is None:
        return None
    return _exp_or_none(log_ratio)


def _exp_or_none(log_value: float | None) -> float | None:
    if log_value is None:
        return None
    try:
        value = math.exp(log_value)
    except OverflowError:
        return None
    return value if math.isfinite(value) else None


def _ratio_outside_clip(
    current: Sequence[float] | None,
    old: Sequence[float] | None,
    index: int,
    clip_eps_low: float | None,
    clip_eps_high: float | None,
) -> bool | None:
    if clip_eps_low is None or clip_eps_high is None:
        return None
    ratio = _ratio_at(current, old, index)
    if ratio is None:
        return None
    return ratio < 1.0 - clip_eps_low or ratio > 1.0 + clip_eps_high


def append_jsonl_fsync(path: str | Path, record: Mapping[str, Any]) -> None:
    """Append one canonical JSON record and fsync it before a gate advances."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()
    created = False
    try:
        fd = os.open(target, os.O_APPEND | os.O_WRONLY)
    except FileNotFoundError:
        try:
            fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_APPEND | os.O_WRONLY, 0o600)
            created = True
        except FileExistsError:
            fd = os.open(target, os.O_APPEND | os.O_WRONLY)
    try:
        written = os.write(fd, raw)
        if written != len(raw):
            raise OSError(f"short diagnostic write: {written}/{len(raw)} bytes")
        os.fsync(fd)
    finally:
        os.close(fd)
    if created:
        dir_fd = os.open(target.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)


def slice_row_aligned(values: Sequence[Any], chunk_size: int, expected_rows: int) -> list[list[Any]]:
    """CPU reference for the row slicing contract used by DP/microbatching."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if len(values) != expected_rows:
        raise ValueError(f"row metadata has {len(values)} rows, expected {expected_rows}")
    return [list(values[start : start + chunk_size]) for start in range(0, expected_rows, chunk_size)]


def packed_boundaries(position_ids: Sequence[int]) -> list[int]:
    """Mirror HF's FA2 packed-position boundary extraction on CPU."""
    ids = [int(x) for x in position_ids]
    if not ids:
        return [0]
    starts = [i for i, value in enumerate(ids) if value == 0]
    if not starts or starts[0] != 0:
        raise ValueError("packed position ids must begin with a zero reset")
    return starts + [len(ids)]


def qwen3_message_char_regions(
    messages: Sequence[Mapping[str, Any]], observation_message_indices: Sequence[int]
) -> tuple[str, list[dict[str, Any]]]:
    """Render the pinned Task83 Qwen3 template and expose independent regions.

    The caller must compare the returned text byte-for-byte with the actual
    tokenizer template rendering and map tokenizer offsets before using these
    regions. Assistant content is the raw action span; message delimiters are
    explicitly labeled template. This is a diagnostic mirror, not a replacement
    serializer, and no loss-mask values are used to define a region.
    """
    observations = {int(i) for i in observation_message_indices}
    rendered_parts: list[str] = []
    regions: list[dict[str, Any]] = []
    cursor = 0
    for index, message in enumerate(messages):
        role = str(message["role"])
        content = str(message.get("content", ""))
        prefix = f"<|im_start|>{role}\n"
        rendered_parts.append(prefix)
        regions.append(
            {
                "message_index": index,
                "role": role,
                "region": "template",
                "char_start": cursor,
                "char_end": cursor + len(prefix),
            }
        )
        cursor += len(prefix)
        if role != "assistant":
            content_start = cursor
            regions.append(
                {
                    "message_index": index,
                    "role": role,
                    "region": "observation" if index in observations else "context",
                    "char_start": content_start,
                    "char_end": content_start + len(content),
                }
            )
            rendered_parts.append(content)
            cursor += len(content)
        else:
            is_last_assistant_message = index == len(messages) - 1 and messages[-1]["role"] == "assistant"
            rendered_content = content
            if "</think>" in content and not is_last_assistant_message:
                rendered_content = content.split("</think>")[-1].lstrip("\n")
            # The frozen Qwen3 template places the assistant end marker inside
            # its generation span; the trailing newline remains template text.
            action_text = rendered_content + "<|im_end|>"
            action_start = cursor
            regions.append(
                {
                    "message_index": index,
                    "role": role,
                    "region": "action",
                    "char_start": action_start,
                    "char_end": action_start + len(action_text),
                }
            )
            rendered_parts.append(action_text)
            cursor += len(action_text)
        suffix = "\n" if role == "assistant" else "<|im_end|>\n"
        rendered_parts.append(suffix)
        regions.append(
            {
                "message_index": index,
                "role": role,
                "region": "template",
                "char_start": cursor,
                "char_end": cursor + len(suffix),
            }
        )
        cursor += len(suffix)
    return "".join(rendered_parts), regions


def token_regions_from_offsets(
    offsets: Sequence[Sequence[int]], regions: Sequence[Mapping[str, Any]]
) -> list[dict[str, Any]]:
    """Map tokenizer offset pairs to unique message/region labels when possible."""
    result = []
    for token_index, pair in enumerate(offsets):
        start, end = int(pair[0]), int(pair[1])
        matches = [
            region
            for region in regions
            if end > start and start < int(region["char_end"]) and end > int(region["char_start"])
        ]
        if len(matches) == 1:
            result.append(
                {
                    "token_position": token_index,
                    "message_index": matches[0]["message_index"],
                    "region": matches[0]["region"],
                    "offset": [start, end],
                }
            )
        else:
            result.append(
                {
                    "token_position": token_index,
                    "message_index": None,
                    "region": "template_or_unmapped" if not matches else "ambiguous_boundary",
                    "offset": [start, end],
                }
            )
    return result


def contiguous_mask_spans(mask: Sequence[int | float]) -> list[tuple[int, int]]:
    """Return half-open spans of nonzero mask entries in sequence order."""
    spans: list[tuple[int, int]] = []
    start = None
    for index, value in enumerate(mask):
        active = bool(value)
        if active and start is None:
            start = index
        elif not active and start is not None:
            spans.append((start, index))
            start = None
    if start is not None:
        spans.append((start, len(mask)))
    return spans


def packed_actor_predictors(
    prompt_lengths: Sequence[int],
    response_lengths: Sequence[int],
    action_masks: Sequence[Sequence[int | float]],
) -> list[dict[str, Any]]:
    """Return packed predictor positions selected by action-only loss masks.

    Causal logits at input position p score the token at p+1. The last packed
    token's cross-example target is therefore never an action predictor for
    its own sample. This mirrors SkyRL's response slice ending before -1.
    """
    if not (len(prompt_lengths) == len(response_lengths) == len(action_masks)):
        raise ValueError("sample metadata row counts differ")
    offsets: list[int] = []
    max_response_len = max(response_lengths, default=0)
    cursor = 0
    for prompt_len, response_len, mask in zip(prompt_lengths, response_lengths, action_masks):
        if prompt_len <= 0 or response_len < 0 or len(mask) != max_response_len:
            raise ValueError("invalid prompt/response/mask lengths")
        offsets.append(cursor)
        cursor += prompt_len + response_len
    result = []
    for row, (offset, prompt_len, response_len, mask) in enumerate(
        zip(offsets, prompt_lengths, response_lengths, action_masks)
    ):
        for response_index, enabled in enumerate(mask[:response_len]):
            if enabled:
                predictor = offset + prompt_len + response_index - 1
                target = predictor + 1
                result.append(
                    {
                        "row": row,
                        "response_index": response_index,
                        "predictor_position": predictor,
                        "target_position": target,
                        "crosses_sample_boundary": target >= offset + prompt_len + response_len,
                    }
                )
        # The pinned model packs non-padding tokens, then rolls the packed
        # sequence left by one to form next-token targets.  The final input
        # token of each row therefore points at the next row's first token.
        # After pad_input, this slot lands at response_index=response_len.
        # It is safe only because that slot is outside the actual response
        # and its padded loss_mask is zero.  Emit it explicitly for auditing.
        if row + 1 < len(prompt_lengths) and response_len < max_response_len:
            result.append(
                {
                    "row": row,
                    "response_index": response_len,
                    "predictor_position": offset + prompt_len + response_len - 1,
                    "target_position": offsets[row + 1],
                    "crosses_sample_boundary": True,
                    "padded_response_slot": True,
                    "selected_by_loss_mask": bool(mask[response_len]),
                }
            )
        elif response_len < max_response_len:
            result.append(
                {
                    "row": row,
                    "response_index": response_len,
                    "predictor_position": offset + prompt_len + response_len - 1,
                    "target_position": None,
                    "crosses_sample_boundary": False,
                    "padded_response_slot": True,
                    "selected_by_loss_mask": bool(mask[response_len]),
                }
            )
    return result


def loss_mask_selects_packed_boundary(
    prompt_lengths: Sequence[int],
    response_lengths: Sequence[int],
    action_masks: Sequence[Sequence[int | float]],
) -> bool:
    """Check the exact packed cross-row predictor slots against padded masks."""
    predictors = packed_actor_predictors(prompt_lengths, response_lengths, action_masks)
    return any(
        item.get("crosses_sample_boundary") and item.get("selected_by_loss_mask")
        for item in predictors
    )


def reference_logprobs(logits: Sequence[float], temperature: float, top_p: float | None = None) -> list[float]:
    """Diagnostic softmax/nucleus reference; not a substitute for pinned vLLM."""
    if temperature <= 0:
        raise ValueError("temperature must be positive")
    if top_p is not None and not 0 < top_p <= 1:
        raise ValueError("top_p must be in (0, 1]")
    scaled = [float(x) / temperature for x in logits]
    peak = max(scaled)
    probs = [math.exp(x - peak) for x in scaled]
    total = sum(probs)
    probs = [p / total for p in probs]
    if top_p is not None and top_p < 1:
        order = sorted(range(len(probs)), key=lambda i: (-probs[i], i))
        kept = []
        cumulative = 0.0
        for idx in order:
            kept.append(idx)
            cumulative += probs[idx]
            if cumulative >= top_p:
                break
        kept_total = sum(probs[i] for i in kept)
        probs = [p / kept_total if i in kept else 0.0 for i, p in enumerate(probs)]
    return [math.log(p) if p > 0 else float("-inf") for p in probs]


def parameter_manifest_sha256(items: Iterable[tuple[str, str, Sequence[int], bytes]]) -> str:
    """Hash a stable, named manifest of detached tensor byte snapshots."""
    digest = hashlib.sha256()
    for name, dtype, shape, raw in sorted(items, key=lambda item: item[0]):
        header = json.dumps(
            {"name": name, "dtype": dtype, "shape": list(shape), "nbytes": len(raw)},
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        digest.update(len(header).to_bytes(8, "big"))
        digest.update(header)
        digest.update(raw)
    return digest.hexdigest()


def tensor_manifest_sha256(records: Iterable[Mapping[str, Any]]) -> str:
    """Hash an ordered-independent manifest of tensor payload attestations."""
    digest = hashlib.sha256()
    for record in sorted(records, key=lambda item: str(item["name"])):
        normalized = {
            "name": str(record["name"]),
            "dtype": str(record["dtype"]),
            "shape": [int(x) for x in record["shape"]],
            "tensor_sha256": str(record["tensor_sha256"]),
        }
        raw = json.dumps(normalized, sort_keys=True, separators=(",", ":")).encode()
        digest.update(len(raw).to_bytes(8, "big"))
        digest.update(raw)
    return digest.hexdigest()


def tensor_payload_sha256(tensor: Any, byte_view_dtype: Any) -> str:
    """Hash a detached tensor's exact bytes plus dtype/shape, without importing torch."""
    value = tensor.detach()
    if hasattr(value, "to_local"):
        value = value.to_local()
    value = value.cpu().contiguous()
    raw = value.view(byte_view_dtype).numpy().tobytes()
    header = json.dumps(
        {"dtype": str(value.dtype), "shape": list(value.shape), "nbytes": len(raw)},
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(len(header).to_bytes(8, "big") + header + raw).hexdigest()


def flatten_records(value: Any) -> list[dict[str, Any]]:
    """Flatten nested Ray/engine responses while retaining only dict records."""
    if isinstance(value, Mapping):
        return [dict(value)]
    if isinstance(value, (list, tuple)):
        return [record for item in value for record in flatten_records(item)]
    return []


def validate_task84_worker_guard_status(value: Any, expected_workers: int) -> list[dict[str, Any]]:
    """Fail before B0 if any Ray policy worker lacks the one-update guard."""
    records = flatten_records(value)
    worker_ids = [str(record.get("worker_id") or "") for record in records]
    if expected_workers <= 0 or len(records) != expected_workers:
        raise RuntimeError(
            f"Task84 expected guard readiness from {expected_workers} workers, got {len(records)}"
        )
    if any(not worker_id for worker_id in worker_ids) or len(set(worker_ids)) != expected_workers:
        raise RuntimeError("Task84 worker guard readiness has missing or duplicate worker IDs")
    if any(
        record.get("guard_enabled") is not True
        or int(record.get("optimizer_attempts", -1)) != 0
        or int(record.get("optimizer_applied", -1)) != 0
        for record in records
    ):
        raise RuntimeError("Task84 one-update guard is not enabled and fresh on every policy worker")
    return records


def validate_task84_worker_update_status(value: Any, expected_workers: int) -> list[dict[str, Any]]:
    """Require one applied update from every worker and at least one changed shard.

    FSDP shards may legally remain locally unchanged even when the global model
    update is real, so this deliberately does not require every rank's local
    parameter manifest to change.
    """
    records = flatten_records(value)
    worker_ids = [str(record.get("worker_id") or "") for record in records]
    if expected_workers <= 0 or len(records) != expected_workers:
        raise RuntimeError(
            f"Task84 expected post-update status from {expected_workers} workers, got {len(records)}"
        )
    if any(not worker_id for worker_id in worker_ids) or len(set(worker_ids)) != expected_workers:
        raise RuntimeError("Task84 post-update status has missing or duplicate worker IDs")
    if any(
        record.get("guard_enabled") is not True
        or int(record.get("optimizer_attempts", -1)) != 1
        or int(record.get("optimizer_applied", -1)) != 1
        or not isinstance(record.get("parameter_manifest_changed"), bool)
        for record in records
    ):
        raise RuntimeError("Task84 every policy worker must report one applied optimizer update")
    if not any(record["parameter_manifest_changed"] for record in records):
        raise RuntimeError("Task84 no policy worker reports a changed local parameter manifest")
    return records


def validate_tensor_acks(
    acknowledgements: Sequence[Mapping[str, Any]],
    *,
    name: str,
    dtype: str,
    shape: Sequence[int],
    version: int,
    digest: str,
) -> set[str]:
    """Validate per-vLLM-worker version/name/shape/payload ACKs, not ACK presence alone."""
    if not acknowledgements:
        raise ValueError(f"expected vLLM weight ACKs for {name}, got none")
    worker_ids: set[str] = set()
    expected_shape = [int(x) for x in shape]
    for ack in acknowledgements:
        if (
            ack.get("task84_load_ack") is not True
            or ack.get("task84_policy_version") != int(version)
            or ack.get("name") != name
            or ack.get("dtype") != dtype
            or ack.get("shape") != expected_shape
            or ack.get("tensor_sha256") != digest
        ):
            raise ValueError(f"vLLM weight ACK mismatch for tensor {name}: {ack}")
        worker_id = ack.get("worker_gpu_uuid")
        if not isinstance(worker_id, str) or not worker_id:
            raise ValueError(f"vLLM ACK worker identity missing for tensor {name}")
        if worker_id in worker_ids:
            raise ValueError(f"duplicate vLLM ACK worker identity for tensor {name}: {worker_id}")
        worker_ids.add(worker_id)
    return worker_ids


def local_parameter_snapshot(named_parameters: Iterable[tuple[str, Any]], byte_view_dtype: Any) -> dict[str, Any]:
    """Hash local (FSDP-sharded) parameter bytes and retain a deterministic sketch.

    This function never writes to tensors. The caller supplies ``torch.uint8``
    as ``byte_view_dtype`` so hashing works for bfloat16 without converting the
    model values. Only a small evenly spaced float32 sketch is retained.
    """
    digest = hashlib.sha256()
    sketches = {}
    parameter_count = 0
    total_elements = 0
    for name, parameter in sorted(named_parameters, key=lambda item: item[0]):
        parameter_count += 1
        value = parameter.detach()
        if hasattr(value, "to_local"):
            value = value.to_local()
        value = value.cpu().contiguous()
        shape = list(value.shape)
        dtype = str(value.dtype)
        raw = value.view(byte_view_dtype).numpy().tobytes()
        header = json.dumps(
            {"name": str(name), "dtype": dtype, "shape": shape, "nbytes": len(raw)},
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        digest.update(len(header).to_bytes(8, "big"))
        digest.update(header)
        digest.update(raw)
        flat = value.reshape(-1)
        count = int(flat.numel())
        total_elements += count
        sample_count = min(count, 128)
        if sample_count:
            if sample_count == 1:
                indices = [0]
            else:
                indices = [round(i * (count - 1) / (sample_count - 1)) for i in range(sample_count)]
            sketches[str(name)] = [float(x) for x in flat[indices].float().tolist()]
        else:
            sketches[str(name)] = []
    return {
        "manifest_sha256": digest.hexdigest(),
        "parameter_count": parameter_count,
        "local_element_count": total_elements,
        "sampled_values": sketches,
    }


def parameter_delta_summary(before: Mapping[str, Any], after: Mapping[str, Any]) -> dict[str, Any]:
    """Compare snapshots without retaining full model tensors on host memory."""
    left = before.get("sampled_values", {})
    right = after.get("sampled_values", {})
    if set(left) != set(right):
        return {"parameter_manifest_changed": before.get("manifest_sha256") != after.get("manifest_sha256"),
                "sampled_comparison_complete": False}
    deltas = []
    for name in sorted(left):
        if len(left[name]) != len(right[name]):
            return {"parameter_manifest_changed": before.get("manifest_sha256") != after.get("manifest_sha256"),
                    "sampled_comparison_complete": False}
        deltas.extend(float(b) - float(a) for a, b in zip(left[name], right[name]))
    return {
        "parameter_manifest_changed": before.get("manifest_sha256") != after.get("manifest_sha256"),
        "sampled_comparison_complete": True,
        "sampled_value_count": len(deltas),
        "sampled_delta_l2": math.sqrt(sum(x * x for x in deltas)),
        "sampled_delta_max_abs": max((abs(x) for x in deltas), default=0.0),
        "sampled_changed_value_count": sum(x != 0.0 for x in deltas),
    }


def sync_certificate(
    *,
    expected_version: int,
    source_manifest_sha256: str,
    loaded_version: int,
    loaded_manifest_sha256: str,
    request_version: int,
    sync_ack: bool,
) -> dict[str, Any]:
    """ACK is necessary but never sufficient: versions and content digests join."""
    version_match = expected_version == loaded_version == request_version
    content_match = source_manifest_sha256 == loaded_manifest_sha256
    return {
        "expected_version": expected_version,
        "loaded_version": loaded_version,
        "request_version": request_version,
        "version_match": version_match,
        "source_manifest_sha256": source_manifest_sha256,
        "loaded_manifest_sha256": loaded_manifest_sha256,
        "content_match": content_match,
        "sync_ack": bool(sync_ack),
        "pass": bool(sync_ack) and version_match and content_match,
    }

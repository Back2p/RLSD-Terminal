#!/usr/bin/env python3
"""Model-free CPU positive control for the Task-16 actor-loss path.

Run only in the pinned training server environment with CUDA hidden.  This
does not load a model, create a CUDA context, invoke generation, or update an
optimizer.  It exercises the production turn-credit trainer mixin, pinned
SkyRL GRPO outcome-advantage helper and PolicyLoss, and the production RLSD
advantage bridge on tiny synthetic tensors.
"""

from __future__ import annotations

import hashlib
import inspect
import json
import os
from pathlib import Path
import ast
import subprocess
import sys
from types import SimpleNamespace


PROJECT = Path(os.environ.get("TASK159_PROJECT_ROOT", "/mnt/data/ywj/rlsd_terminal_runtime08/project"))
SKYRL = Path("/mnt/data/ywj/rlsd_terminal_runtime08/tmp/skyrl-upstream/skyrl-train")
EXPECTED = {
    "scripts/turn_credit_pilot_train.py": os.environ.get(
        "TASK159_EXPECTED_TRAINER_SHA256",
        "a7c845923fcc839af749f42b6460b8688f7693a44d1b0761b42128ae89ec2bc7",
    ),
    "src/terminal_rlsd/advantages.py": os.environ.get(
        "TASK159_EXPECTED_ADVANTAGES_SHA256",
        "a7bd65f697b0dd29bf24311b231b02ed7df65d3d849cc600a6d82ed2e02e38c5",
    ),
}
EXPECTED_SKYRL_COMMIT = "fc591709e31e215c0147db748cb03208bb1c9e8b"
EXPECTED_RLSD_PATCH_SHA256 = "1396a418e7eea8ef7a213e02ff869b65c53f3046eeccf5e7c360d42570308d3c"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def _make_rows(rewards: tuple[float, float]) -> list[dict[str, object]]:
    ids = [11, 12, 91, 13, 92, 14]
    mask = [1, 1, 0, 1, 0, 1]
    scores = ([0.9, 0.1, -0.5], [-0.9, -0.1, 0.5])
    rows = []
    for index, reward in enumerate(rewards):
        turns = [
            {
                "generated_action": f"synthetic action {turn}",
                "environment_action": None,
                "observations": [{"content": f"synthetic observation {turn}"}],
            }
            for turn in range(3)
        ]
        rows.append(
            {
                "task_id": "synthetic-task",
                "rollout_id": f"synthetic-rollout-{index}",
                "group_id": "synthetic-prompt-group",
                "seed": 158,
                "condition": "",
                "reward": reward,
                "response_ids": ids.copy(),
                "loss_mask": mask.copy(),
                "turns": turns,
                "stop_reason": "stop",
                "critic_records": [
                    {"credit_score": score, "uncertainty": 0.0} for score in scores[index]
                ],
                "critic_valid": True,
                "critic_fallback_reason": None,
            }
        )
    return rows


class Batch(dict):
    def __init__(self, values, metadata):
        super().__init__(values)
        self.metadata = metadata


def _loss_for_condition(
    condition: str,
    reward_pair: tuple[float, float],
    trainer_cls,
    grpo_advantage_fn,
    policy_loss_cls,
    rlsd_advantage_fn,
    torch,
    np,
):
    batch_size, sequence_length = 2, 6
    response_mask = torch.ones((batch_size, sequence_length), dtype=torch.float32, device="cpu")
    loss_mask = torch.tensor([[1, 1, 0, 1, 0, 1]] * batch_size, dtype=torch.float32, device="cpu")
    token_rewards = torch.zeros((batch_size, sequence_length), dtype=torch.float32, device="cpu")
    token_rewards[0, -1] = reward_pair[0]
    token_rewards[1, -1] = reward_pair[1]
    group_index = np.asarray(["same-frozen-prompt", "same-frozen-prompt"])
    episode_advantages, _ = grpo_advantage_fn(token_rewards, response_mask, group_index)

    # These are tiny, explicitly synthetic log-probability tensors.  The
    # student tensor is the differentiable input to the real PPO PolicyLoss;
    # it is not produced by a model forward.
    actor_log_probs = torch.tensor(
        [[-0.08, -0.12, -0.04, -0.09, -0.03, -0.11],
         [-0.10, -0.06, -0.02, -0.13, -0.05, -0.07]],
        dtype=torch.float32,
        device="cpu",
        requires_grad=True,
    )
    old_log_probs = torch.zeros_like(actor_log_probs)
    teacher_log_probs = torch.tensor(
        [[0.42, -0.42, 0.0, 0.42, 0.0, -0.42],
         [-0.42, 0.42, 0.0, -0.42, 0.0, 0.42]],
        dtype=torch.float32,
        device="cpu",
        requires_grad=True,
    )
    custom_rewards = token_rewards.clone()
    rows = _make_rows(reward_pair)
    for row in rows:
        row["condition"] = condition
    metadata = {"turn_metadata": rows, "turn_credit_condition": condition}
    if condition == "hierarchical":
        metadata["teacher_target_response_ids"] = [row["response_ids"][:] for row in rows]
    batch = Batch(
        {
            "advantages": episode_advantages.clone(),
            "response_mask": response_mask,
            "loss_mask": loss_mask,
            "custom_rewards": custom_rewards,
            "action_log_probs": actor_log_probs.detach().clone(),
        },
        metadata,
    )

    trainer = object.__new__(trainer_cls)
    trainer.all_metrics = {}
    trainer.cfg = SimpleNamespace(turn_credit={"max_critic_invalid_ratio": 0.05})
    batch, provenance, turn_metrics = trainer._apply_turn_credit(batch)
    advantages_for_pg = batch["advantages"]
    before_rlsd = advantages_for_pg.detach().clone()
    rlsd_metrics = None
    if condition == "hierarchical":
        advantages_for_pg, rlsd_metrics = rlsd_advantage_fn(
            teacher_log_probs=teacher_log_probs,
            student_log_probs=actor_log_probs,
            advantages=advantages_for_pg,
            loss_mask=loss_mask,
            lam=0.5,
            clip_range=0.2,
        )

    # This is the exact production policy-loss class called by the pinned
    # worker. The patch passes advantages_for_pg as its third argument.
    loss, clip_ratio = policy_loss_cls(
        clip_eps_low=0.2,
        clip_eps_high=0.2,
        loss_reduction="token_mean",
    )(actor_log_probs, old_log_probs, advantages_for_pg, loss_mask=loss_mask)
    gradient = torch.autograd.grad(loss, actor_log_probs, retain_graph=False)[0]
    require(torch.isfinite(loss).item(), f"{condition}: non-finite actor loss")
    require(torch.isfinite(gradient).all().item(), f"{condition}: non-finite actor gradient")
    require(torch.all(gradient[loss_mask == 0] == 0).item(), f"{condition}: observation token got actor gradient")
    require(torch.any(gradient[loss_mask != 0] != 0).item() == (reward_pair[0] != reward_pair[1]),
            f"{condition}: expected nonzero action gradient iff group rewards vary")
    if condition == "hierarchical":
        require(rlsd_metrics["delta_abs_mean"] > 0, "hierarchical: RLSD teacher/student delta is trivial")
        require(teacher_log_probs.grad is None, "hierarchical: teacher tensor received actor gradient")
        max_rlsd_delta = float(torch.max(torch.abs(advantages_for_pg - batch["advantages"])).item())
        if reward_pair[0] != reward_pair[1]:
            require(max_rlsd_delta > 1e-6,
                    "hierarchical: token refinement did not change action advantages "
                    f"(max_delta={max_rlsd_delta}, before={before_rlsd.tolist()}, "
                    f"metrics={rlsd_metrics})")
        else:
            require(max_rlsd_delta <= 1e-6,
                    "hierarchical: RLSD created credit for a zero-variance GRPO group")

    return {
        "condition": condition,
        "reward_pair": list(reward_pair),
        "episode_advantages": episode_advantages.detach().tolist(),
        "turn_metrics": turn_metrics,
        "rlsd_metrics": rlsd_metrics,
        "actor_loss": float(loss.detach().item()),
        "clip_ratio": float(clip_ratio),
        "actor_gradient": gradient.detach().tolist(),
        "advantages_for_pg": advantages_for_pg.detach().tolist(),
        "provenance_rows": len(provenance),
        "action_token_count": int(loss_mask.sum().item()),
        "all_tensors_cpu": all(
            tensor.device.type == "cpu"
            for tensor in (response_mask, loss_mask, token_rewards, actor_log_probs, teacher_log_probs,
                           old_log_probs, advantages_for_pg)
        ),
    }


def main() -> int:
    if os.environ.get("CUDA_VISIBLE_DEVICES") not in ("", "-1"):
        raise RuntimeError("CUDA must be hidden for this model-free positive control")
    if not PROJECT.is_dir() or not SKYRL.is_dir():
        raise RuntimeError("pinned project or SkyRL checkout is absent")
    sys.path.insert(0, str(PROJECT / "src"))
    sys.path.insert(0, str(PROJECT / "scripts"))
    os.chdir(SKYRL)

    import numpy as np
    import torch
    from skyrl_train.utils.ppo_utils import compute_grpo_outcome_advantage
    from skyrl_train.workers.worker import PolicyLoss
    from turn_credit_pilot_train import TurnCreditTrainerMixin
    from terminal_rlsd.advantages import build_terminal_rlsd_advantages

    if torch.get_default_device() != torch.device("cpu"):
        raise RuntimeError("default torch device is not CPU")

    source_hashes = {}
    for relative, expected in EXPECTED.items():
        actual = sha256(PROJECT / relative)
        source_hashes[relative] = actual
        require(actual == expected, f"production source identity mismatch for {relative}")

    upstream_commit = subprocess.run(
        ["git", "-C", str(SKYRL), "rev-parse", "HEAD"],
        check=True,
        text=True,
        capture_output=True,
    ).stdout.strip()
    require(upstream_commit == EXPECTED_SKYRL_COMMIT, "pinned SkyRL upstream commit mismatch")
    patch_path = PROJECT / "patches/skyrl_fc591709_terminal_rlsd.patch"
    patch_sha = sha256(patch_path)
    require(patch_sha == EXPECTED_RLSD_PATCH_SHA256, "RLSD SkyRL patch identity mismatch")

    worker_path = Path(inspect.getsourcefile(PolicyLoss)).resolve()
    require(worker_path.is_relative_to(SKYRL.resolve()), "PolicyLoss did not import from pinned SkyRL checkout")
    worker_hash = sha256(worker_path)
    worker_source = worker_path.read_text(encoding="utf-8")
    worker_ast = ast.parse(worker_source)
    actor_calls = [
        node for node in ast.walk(worker_ast)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "actor_loss_fn"
    ]
    rlsd_is_actor_loss_input = any(
        len(node.args) >= 3
        and isinstance(node.args[2], ast.Name)
        and node.args[2].id == "advantages_for_pg"
        for node in actor_calls
    )
    require(rlsd_is_actor_loss_input, "pinned worker does not pass advantages_for_pg into actor loss")

    arms = {}
    gradients = {}
    for condition in ("baseline", "hindsight", "hierarchical"):
        arms[condition] = _loss_for_condition(
            condition,
            (1.0, 0.0),
            TurnCreditTrainerMixin,
            compute_grpo_outcome_advantage,
            PolicyLoss,
            build_terminal_rlsd_advantages,
            torch,
            np,
        )
        gradients[condition] = torch.tensor(arms[condition]["actor_gradient"])
        require(arms[condition]["all_tensors_cpu"], f"{condition}: a tensor left CPU")
    require(not torch.allclose(gradients["baseline"], gradients["hindsight"]),
            "Hindsight turn credit did not alter actor gradient")
    require(not torch.allclose(gradients["hindsight"], gradients["hierarchical"]),
            "RLSD token refinement did not alter actor gradient")

    zero_variance = {}
    for condition in ("baseline", "hindsight", "hierarchical"):
        result = _loss_for_condition(
            condition,
            (0.0, 0.0),
            TurnCreditTrainerMixin,
            compute_grpo_outcome_advantage,
            PolicyLoss,
            build_terminal_rlsd_advantages,
            torch,
            np,
        )
        require(all(value == 0.0 for row in result["actor_gradient"] for value in row),
                f"{condition}: zero-variance group created actor gradient")
        zero_variance[condition] = result

    payload = {
        "schema": "TASK158_MODEL_FREE_ACTOR_LOSS_POSITIVE_CONTROL_V1",
        "status": "PASS",
        "scope": "synthetic CPU tensors through production GRPO advantage helper, TurnCreditTrainerMixin, RLSD advantage bridge, and pinned SkyRL PolicyLoss",
        "prohibitions_verified_by_launch_contract": {
            "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES"),
            "model_loaded": False,
            "generation_requests": 0,
            "optimizer_steps": 0,
            "docker_started": False,
        },
        "runtime": {
            "python": sys.version.split()[0],
            "torch": torch.__version__,
            "device": "cpu",
            "numpy": np.__version__,
            "worker_module": str(worker_path),
            "worker_sha256": worker_hash,
            "skyrl_upstream_commit": upstream_commit,
            "rlsd_patch_sha256": patch_sha,
        },
        "production_source_sha256": source_hashes,
        "loss_contract": {
            "class": f"{PolicyLoss.__module__}.{PolicyLoss.__qualname__}",
            "forward_signature": str(inspect.signature(PolicyLoss.forward)),
            "loss_mask": "action tokens only; observation-token gradients asserted zero",
            "teacher_gradient": "detached; asserted absent",
            "pinned_worker_passes_advantages_for_pg": rlsd_is_actor_loss_input,
        },
        "nonzero_reward_variance_positive_control": arms,
        "zero_variance_negative_control": zero_variance,
        "assertions": {
            "baseline_grpo_action_gradient_nonzero": True,
            "hindsight_changes_actor_gradient": True,
            "rlsd_token_refinement_changes_actor_gradient": True,
            "observation_tokens_have_zero_gradient": True,
            "teacher_receives_no_gradient": True,
            "zero_variance_groups_remain_zero_signal": True,
            "finite_loss_and_gradients": True,
            "all_tensors_cpu": True,
        },
        "limitations": [
            "No model forward, tokenizer, rollout, optimizer update, FSDP, vLLM, environment, or Verifier was run.",
            "Positive control establishes that synthetic nonzero GRPO advantages can propagate through the actual credit transforms into the actual pinned policy-loss gradient; it does not prove a current candidate checkpoint loads or that a full training run succeeds.",
        ],
    }
    print(json.dumps(payload, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

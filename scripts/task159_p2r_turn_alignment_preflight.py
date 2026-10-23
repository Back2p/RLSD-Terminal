#!/usr/bin/env python3
"""CPU-only two-turn token-alignment contract using the frozen Task86 stack.

This loads tokenizer assets only. It never loads model weights, initializes
Ray/vLLM, executes a Terminal command, creates an SIF runtime, or updates an
optimizer. The two response strings are synthetic fixtures.
"""

from __future__ import annotations

import argparse
import hashlib
import inspect
import json
import os
from pathlib import Path
import sys
from typing import Any

# This preflight loads a tokenizer and CPU fixtures only. Mask accelerators
# before importing Transformers/Torch so the check cannot initialize CUDA.
os.environ["CUDA_VISIBLE_DEVICES"] = ""


EXPECTED_MODEL_TREE_SHA256 = "56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e"
EXPECTED_SKYRL_GENERATOR_SHA256 = "1f092e87bdc5b91c3ed644deb4bcb5a76c50f018449d5bd2db60f526bae12e0b"
EXPECTED_P1_CONFIG_SHA256 = "4e27ffc69f0751a9b8dbd7595b7b59ad6371ac42fdc94a950234eafcf0c7557a"
EXPECTED_P1_EXECUTION_COMMIT = "af6e2bfc192d080672000fe1eccd9ab1790a0906"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _flat_ids(value: Any) -> list[int]:
    if hasattr(value, "detach"):
        value = value.detach().cpu().tolist()
    elif hasattr(value, "tolist"):
        value = value.tolist()
    if isinstance(value, dict):
        value = value["input_ids"]
    if len(value) == 1 and isinstance(value[0], (list, tuple)):
        value = value[0]
    if not isinstance(value, (list, tuple)) or any(type(item) is not int for item in value):
        raise TypeError("expected one integer token ID sequence")
    return list(value)


def _expect_reject(label: str, callback) -> dict[str, Any]:
    try:
        callback()
    except (TypeError, ValueError, RuntimeError) as exc:
        return {"case": label, "rejected": True, "error_type": type(exc).__name__}
    raise AssertionError(f"negative control was accepted: {label}")


def run(config_path: Path, project_root: Path) -> dict[str, Any]:
    config_path = config_path.resolve(strict=True)
    project_root = project_root.resolve(strict=True)
    if _sha256(config_path) != EXPECTED_P1_CONFIG_SHA256:
        raise RuntimeError("frozen Task159-P1 hierarchical resolved config SHA mismatch")
    config = json.loads(config_path.read_text(encoding="utf-8"))
    task86 = config["task86"]
    if task86.get("execution_commit") != EXPECTED_P1_EXECUTION_COMMIT:
        raise RuntimeError("frozen Task159-P1 configuration execution identity mismatch")
    model_path = Path(task86["model_path"]).resolve(strict=True)
    if task86.get("model_identity", {}).get("tree_sha256") != EXPECTED_MODEL_TREE_SHA256:
        raise RuntimeError("resolved config is not bound to the frozen Task117 candidate")
    skyrl_root = Path(task86["skyrl_template_sources"]["generator_path"]).resolve(strict=True)
    if _sha256(skyrl_root) != EXPECTED_SKYRL_GENERATOR_SHA256:
        raise RuntimeError("pinned production SkyRL generator source SHA mismatch")
    skyrl_package_root = skyrl_root.parents[2]
    configured_roots = [Path(relative).resolve(strict=True) for relative in task86["pythonpath_roots"]]
    if skyrl_package_root not in configured_roots:
        raise RuntimeError("pinned SkyRL package root is absent from the frozen worker path contract")
    # Preserve local Task159 modules, then make the explicitly pinned Task86
    # SkyRL checkout win over later upstream/vendor paths in pythonpath_roots.
    ordered_roots = [skyrl_package_root] + [
        root for root in configured_roots if root != skyrl_package_root
    ]
    local_roots = [project_root / "scripts", project_root / "src"]
    sys.path[:0] = [str(path) for path in local_roots + ordered_roots]

    worker_source = Path(
        task86["source_file_sha256"]["skyrl:skyrl_train/workers/worker.py"]["path"]
    ).resolve(strict=True)
    worker_sha = str(
        task86["source_file_sha256"]["skyrl:skyrl_train/workers/worker.py"]["sha256"]
    )
    if _sha256(worker_source) != worker_sha:
        raise RuntimeError("pinned production SkyRL PolicyLoss source SHA mismatch")

    from transformers import AutoTokenizer

    from turn_credit_pilot_train import _install_task86_model_template_override
    from terminal_rlsd.task86_turnwise import (
        attach_teacher_guideline_context,
        compute_turnwise_actor_objective,
        generation_prompt_token_ids,
        make_episode_reward_carrier,
        make_turn_record,
        SYNTHETIC_SAMPLED_TOKEN_SOURCE,
        pack_turnwise_examples,
        token_ids_sha256,
        validate_decoded_action_binding,
        validate_teacher_turn_targets,
        validate_turn_sampling_binding,
        validate_turn_score_binding,
    )
    from terminal_rlsd.termigen_skyrl_env import ENDLESS_SYSTEM_MESSAGE, extract_terminal_action
    from skyrl_train.generators.skyrl_gym_generator import SkyRLGymGenerator
    from skyrl_train.workers.worker import PolicyLoss
    from skyrl_train.dataset.preprocess import convert_prompts_responses_to_batch_tensors
    from skyrl_train.utils.ppo_utils import compute_grpo_outcome_advantage
    import torch

    if torch.cuda.is_initialized():
        raise RuntimeError("CPU-only preflight unexpectedly initialized CUDA")
    if Path(inspect.getsourcefile(SkyRLGymGenerator) or "").resolve() != skyrl_root:
        raise RuntimeError("imported SkyRL generator did not resolve to the frozen Task86 source")
    if Path(inspect.getsourcefile(PolicyLoss) or "").resolve() != worker_source:
        raise RuntimeError("imported PolicyLoss did not resolve to the frozen Task86 worker source")
    if _sha256(Path(inspect.getsourcefile(compute_grpo_outcome_advantage) or "")) != str(
        task86["source_file_sha256"]["skyrl:skyrl_train/utils/ppo_utils.py"]["sha256"]
    ):
        raise RuntimeError("imported GRPO advantage implementation does not match its frozen source SHA")
    preprocess_source = Path(
        inspect.getsourcefile(convert_prompts_responses_to_batch_tensors) or ""
    ).resolve(strict=True)
    if skyrl_package_root not in preprocess_source.parents:
        raise RuntimeError("SkyRL batch preprocessing did not resolve inside the pinned Task86 checkout")
    _install_task86_model_template_override(task86)
    tokenizer = AutoTokenizer.from_pretrained(
        str(model_path), local_files_only=True, trust_remote_code=True
    )
    from skyrl_train.generators import utils as skyrl_generator_utils

    custom_template = skyrl_generator_utils.get_custom_chat_template(str(model_path))
    if not isinstance(custom_template, str) or "{% generation" not in custom_template:
        raise RuntimeError("frozen Task86 generation-aware chat template was not selected")

    # Invoke the pinned production generator's actual history updater. The
    # inference response IDs below are tokenizer-encoded fixtures, not model
    # samples; they test the production representation contract only.
    generator = SkyRLGymGenerator.__new__(SkyRLGymGenerator)
    generator.tokenizer = tokenizer
    generator.custom_chat_template = custom_template
    history = [
        {"role": "system", "content": ENDLESS_SYSTEM_MESSAGE},
        {"role": "user", "content": "Synthetic two-turn alignment fixture."},
    ]
    prompt_ids_1 = generation_prompt_token_ids(tokenizer, history)
    raw_action_1 = "<command>ls -la</command>"
    response_ids_1 = _flat_ids(tokenizer(raw_action_1, add_special_tokens=False)["input_ids"])
    decoded_1 = tokenizer.decode(
        response_ids_1, skip_special_tokens=True, clean_up_tokenization_spaces=False
    )
    if decoded_1 != raw_action_1:
        raise RuntimeError("synthetic sampled IDs do not decode to the raw parser input")
    parsed_1 = extract_terminal_action(decoded_1)
    if parsed_1.get("type") != "command" or parsed_1.get("command") != "ls -la":
        raise RuntimeError("production TermiGen parser did not normalize the first synthetic Action")
    observation_1 = [{"role": "user", "content": "synthetic ls observation"}]
    initial_ids = _flat_ids(
        tokenizer.apply_chat_template(history, add_generation_prompt=False, tokenize=True)
    )
    history, chat_end_index, loss_mask, input_ids = generator._update_engine_input_chat_history(
        history,
        len(history),
        [],
        initial_ids,
        parsed_1["command"],
        observation_1,
    )
    prompt_ids_2 = generation_prompt_token_ids(tokenizer, history)
    raw_action_2 = "<command>pwd</command>"
    response_ids_2 = _flat_ids(tokenizer(raw_action_2, add_special_tokens=False)["input_ids"])
    decoded_2 = tokenizer.decode(
        response_ids_2, skip_special_tokens=True, clean_up_tokenization_spaces=False
    )
    parsed_2 = extract_terminal_action(decoded_2)
    if parsed_2.get("type") != "command" or parsed_2.get("command") != "pwd":
        raise RuntimeError("production TermiGen parser did not normalize the second synthetic Action")
    observation_2 = [{"role": "user", "content": "synthetic pwd observation"}]

    episode_id = "p2r-synthetic-episode-0001"
    task_id = "task159-p2r-synthetic-only"
    turns = [
        make_turn_record(
            episode_id=episode_id,
            task_id=task_id,
            turn_index=0,
            sampling_prompt_messages=[
                {"role": "system", "content": ENDLESS_SYSTEM_MESSAGE},
                {"role": "user", "content": "Synthetic two-turn alignment fixture."},
            ],
            sampling_prompt_token_ids=prompt_ids_1,
            sampled_action_token_ids=response_ids_1,
            sampled_token_source=SYNTHETIC_SAMPLED_TOKEN_SOURCE,
            generated_action=decoded_1,
            environment_action=parsed_1["command"],
            observations=observation_1,
            stop_reason="stop",
            step_reward=0.0,
            returncode=0,
        ),
        make_turn_record(
            episode_id=episode_id,
            task_id=task_id,
            turn_index=1,
            sampling_prompt_messages=[dict(message) for message in history],
            sampling_prompt_token_ids=prompt_ids_2,
            sampled_action_token_ids=response_ids_2,
            sampled_token_source=SYNTHETIC_SAMPLED_TOKEN_SOURCE,
            generated_action=decoded_2,
            environment_action=parsed_2["command"],
            observations=observation_2,
            stop_reason="stop",
            step_reward=0.0,
            returncode=0,
        ),
    ]
    for turn, request_ids, response_ids, decoded in zip(
        turns, (prompt_ids_1, prompt_ids_2), (response_ids_1, response_ids_2), (decoded_1, decoded_2)
    ):
        validate_turn_sampling_binding(
            turn,
            request_prompt_token_ids=request_ids,
            engine_response_token_ids=response_ids,
        )
        validate_decoded_action_binding(turn, tokenizer=tokenizer, generated_action=decoded)

    tokenizer_observation_ids = set(
        _flat_ids(tokenizer(observation_1[0]["content"], add_special_tokens=False)["input_ids"])
    )
    if not set(response_ids_1).isdisjoint(tokenizer_observation_ids):
        # Not a correctness failure: token ID overlap is legal. The actual
        # boundary check below is positional, not based on token values.
        overlap_note = "token-id vocabulary overlap is possible; position mapping is authoritative"
    else:
        overlap_note = "synthetic Action and observation fixture token sets happen to be disjoint"

    episode = {
        "rollout_id": episode_id,
        "task_id": task_id,
        "group_id": task_id,
        "seed": 17,
        "reward": 1.0,
        "turns": turns,
    }
    guideline = "Synthetic frozen TRAIN-only Teacher guideline."
    attach_teacher_guideline_context(
        episode,
        guideline=guideline,
        tokenizer=tokenizer,
        guideline_prefix="Teacher-only: ",
    )
    validate_teacher_turn_targets(episode)

    pad_token_id = tokenizer.pad_token_id
    if pad_token_id is None:
        pad_token_id = tokenizer.eos_token_id
    if pad_token_id is None:
        raise RuntimeError("frozen Task117 tokenizer has neither PAD nor EOS token ID")
    packed = pack_turnwise_examples([episode], pad_token_id=int(pad_token_id))
    episode_carrier = make_episode_reward_carrier(int(tokenizer.eos_token_id))
    (
        carrier_sequences,
        carrier_attention_mask,
        carrier_response_mask,
        carrier_rewards,
        carrier_loss_mask,
    ) = convert_prompts_responses_to_batch_tensors(
        tokenizer,
        [prompt_ids_1, prompt_ids_2],
        [episode_carrier["response_ids"], episode_carrier["response_ids"]],
        [[0.0], [1.0]],
        [episode_carrier["loss_mask"], episode_carrier["loss_mask"]],
    )
    del carrier_sequences, carrier_attention_mask
    if not bool(carrier_response_mask.bool().all()) or bool(carrier_loss_mask.bool().any()):
        raise RuntimeError("pinned SkyRL preprocessing did not separate GRPO response and Actor loss masks")
    for row_index, turn in enumerate(turns):
        if packed["turn_identity_map"][row_index]["prompt_token_ids_sha256"] != turn[
            "sampling_prompt_token_ids_sha256"
        ]:
            raise RuntimeError("packed Turn lost the sampling-time prompt identity")
        if packed["turn_identity_map"][row_index]["target_token_ids_sha256"] != turn[
            "sampled_action_token_ids_sha256"
        ]:
            raise RuntimeError("packed Turn lost the original raw Action target identity")
        start, end = packed["position_spans"][row_index]["action_target_positions"]
        response_ids = turn["sampled_action_token_ids"]
        if packed["sequences"][row_index][start:end] != response_ids:
            raise RuntimeError("Actor target positions do not contain the original sampled Action IDs")
        if packed["loss_mask"][row_index][: len(response_ids)] != [1] * len(response_ids):
            raise RuntimeError("Actor loss mask does not cover every original sampled Action token")
        if any(packed["loss_mask"][row_index][len(response_ids) :]):
            raise RuntimeError("template/padding positions entered the Actor loss mask")

    # Directly exercise the pinned production PolicyLoss on CPU with synthetic
    # log-probabilities. This is a gradient-path contract test, not a model run.
    torch.set_grad_enabled(True)
    width = packed["response_length"]
    student = torch.full((2, width), -0.25, dtype=torch.float32, requires_grad=True)
    old = torch.full((2, width), -0.30, dtype=torch.float32)
    teacher = student.detach() + torch.linspace(0.02, 0.08, width).repeat(2, 1)
    action_mask = torch.tensor(packed["loss_mask"], dtype=torch.float32)
    advantages = torch.ones((2, width), dtype=torch.float32)
    policy_loss = PolicyLoss(loss_reduction="token_mean")
    objective = compute_turnwise_actor_objective(
        actor_loss_fn=policy_loss,
        student_log_probs=student,
        old_log_probs=old,
        advantages=advantages,
        loss_mask=action_mask,
        episode_indices=packed["episode_indices"],
        episode_count=1,
        teacher_log_probs=teacher,
        terminal_rlsd_enabled=True,
    )
    objective["policy_loss"].backward()
    gradient = student.grad
    if gradient is None or not bool(torch.isfinite(gradient).all()):
        raise RuntimeError("pinned PolicyLoss did not produce finite CPU gradients")
    if not bool((gradient[action_mask == 1] != 0).any()):
        raise RuntimeError("pinned PolicyLoss did not update any sampled Action target position")
    if not bool((gradient[action_mask == 0] == 0).all()):
        raise RuntimeError("padding/template positions received direct Actor target gradients")

    # Verify the active Episode carrier is what the pinned GRPO function uses
    # to retain the Episode-level group advantage. The Turn Actor mask remains
    # independent and is built only from sampled Action IDs above.
    group_advantages, _ = compute_grpo_outcome_advantage(
        token_level_rewards=carrier_rewards,
        response_mask=carrier_response_mask,
        index=["same-task", "same-task"],
        norm_adv_by_std_in_grpo=True,
    )
    if not bool((group_advantages != 0).any()):
        raise RuntimeError("pinned GRPO produced no Episode signal through the active reward-carrier mask")
    zero_carrier_advantages, _ = compute_grpo_outcome_advantage(
        token_level_rewards=carrier_rewards,
        response_mask=torch.zeros_like(carrier_response_mask),
        index=["same-task", "same-task"],
        norm_adv_by_std_in_grpo=True,
    )
    if bool((zero_carrier_advantages != 0).any()):
        raise RuntimeError("pinned GRPO unexpectedly retained advantages through an all-zero carrier mask")

    negative_controls = [
        _expect_reject(
            "parsed-bare-command-token-ids-substituted-for-raw-action",
            lambda: validate_turn_sampling_binding(
                turns[0],
                request_prompt_token_ids=prompt_ids_1,
                engine_response_token_ids=_flat_ids(
                    tokenizer("ls -la", add_special_tokens=False)["input_ids"]
                ),
            ),
        ),
        _expect_reject(
            "second-turn-prompt-identity-mismatch",
            lambda: validate_turn_sampling_binding(
                turns[1],
                request_prompt_token_ids=prompt_ids_2[:-1] + [prompt_ids_2[-1] + 1],
                engine_response_token_ids=response_ids_2,
            ),
        ),
    ]
    bad_teacher_episode = json.loads(json.dumps(episode))
    bad_teacher_episode["turns"][0]["teacher_target_response_ids"][0] += 1
    negative_controls.append(
        _expect_reject(
            "teacher-student-target-token-mismatch",
            lambda: validate_teacher_turn_targets(bad_teacher_episode),
        )
    )
    bad_mask_episode = json.loads(json.dumps(episode))
    bad_mask_episode["turns"][0]["action_mask"][0] = 0
    negative_controls.append(
        _expect_reject(
            "template-token-added-to-action-mask",
            lambda: pack_turnwise_examples([bad_mask_episode], pad_token_id=0),
        )
    )

    # Verify the second prompt was built from normalized production history,
    # and not a raw wrapper accidentally inserted as an assistant message.
    if not any(
        message.get("role") == "assistant" and message.get("content") == "ls -la"
        for message in history
    ):
        raise RuntimeError("production history updater did not append the normalized first Action")
    if any(
        message.get("role") == "assistant" and message.get("content") == raw_action_1
        for message in history
    ):
        raise RuntimeError("production history updater unexpectedly appended raw wrapper text")
    if generation_prompt_token_ids(tokenizer, history) != prompt_ids_2:
        raise RuntimeError("second prompt token identity differs from the actual updated production history")

    return {
        "schema": "TASK159_P2R_TWO_TURN_CPU_PREFLIGHT_V1",
        "status": "PASS",
        "classification": "SYNTHETIC_TOKENIZER_PARSER_AND_PRODUCTION_POLICYLOSS_ONLY",
        "python": sys.version.split()[0],
        "model_weights_loaded": False,
        "cuda_initialized": bool(torch.cuda.is_initialized()),
        "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES"),
        "ray_initialized": False,
        "vllm_started": False,
        "optimizer_step": False,
        "real_task86_environment_or_verifier_executed": False,
        "tokenizer_model_tree_identity_reference": EXPECTED_MODEL_TREE_SHA256,
        "pinned_skyrl_generator_sha256": EXPECTED_SKYRL_GENERATOR_SHA256,
        "pinned_skyrl_worker_sha256": worker_sha,
        "pinned_skyrl_preprocess_path": str(preprocess_source),
        "pinned_skyrl_preprocess_sha256": _sha256(preprocess_source),
        "frozen_p1_config_sha256": EXPECTED_P1_CONFIG_SHA256,
        "turns": [
            {
                "turn_index": index,
                "prompt_token_count": len(turn["sampling_prompt_token_ids"]),
                "prompt_token_ids_sha256": turn["sampling_prompt_token_ids_sha256"],
                "sampled_action_token_count": len(turn["sampled_action_token_ids"]),
                "sampled_action_token_ids_sha256": turn["sampled_action_token_ids_sha256"],
                "sampled_token_source": turn["sampled_token_source"],
                "termination_token_policy": turn["termination_token_policy"],
                "action_target_positions": packed["position_spans"][index]["action_target_positions"],
                "action_logprob_positions": packed["position_spans"][index]["action_logprob_positions"],
            }
            for index, turn in enumerate(turns)
        ],
        "episode_turn_ranges": packed["episode_turn_ranges"],
        "teacher_target_identity_pass": all(
            turn["teacher_target_response_ids"] == turn["sampled_action_token_ids"] for turn in turns
        ),
        "production_termigen_parser_pass": True,
        "production_skyrl_history_update_pass": True,
        "second_turn_uses_normalized_history": True,
        "production_policy_loss_cpu_backward_pass": True,
        "pinned_grpo_episode_advantage_carrier_pass": True,
        "grpo_episode_advantage_values": group_advantages.flatten().tolist(),
        "action_token_gradient_count": int((action_mask == 1).sum().item()),
        "masked_position_gradient_count": int((action_mask == 0).sum().item()),
        "rlsd_metrics": objective["rlsd_metrics"],
        "negative_controls": negative_controls,
        "overlap_note": overlap_note,
        "final_updated_input_ids_count": len(input_ids),
        "history_chat_end_index": chat_end_index,
        "history_helper_loss_mask_length": len(loss_mask),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--project-root", type=Path, required=True)
    args = parser.parse_args()
    result = run(args.config, args.project_root)
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

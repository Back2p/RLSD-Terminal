#!/usr/bin/env python3
"""Build Task86 action-only SFT rows from frozen Task83 successful train traces.

This script is CPU/tokenizer-only. It never imports AutoModel, torch model
classes, vLLM, Ray, a verifier, or an environment runner. Raw trace contents and
tokenized examples stay on the server; only aggregate hashes are publishable.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
from typing import Any, Mapping, Sequence


EXPECTED_SPLIT_SHA256 = "b529ca5322cff1e7c7dfebf78075ab2a04cb4cc6e5efb953e5a7ec736d8a9b7e"
EXPECTED_PARQUET_SHA256 = "bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff"
EXPECTED_PROVENANCE_SHA256 = "2c8b1f89edaec6b4a8437261bd6f1dd8ef14c1586e617c05fd172d22b40e6b30"
EXPECTED_ENV_CLASS = "termigen_formal_v23_h8_screen"
MAX_LENGTH = 36608  # frozen Task83 max_input_length; overlength is rejected, never truncated.

DONE_RE = re.compile(r"<action>\s*done\s*</action>", re.IGNORECASE)
COMMAND_RE = re.compile(r"<command>\s*(.*?)\s*</command>", re.IGNORECASE | re.DOTALL)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def canonical_json_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def parse_frozen_action(raw: str) -> dict[str, str | None]:
    """Mirror termigen_skyrl_env.extract_terminal_action exactly."""
    if DONE_RE.search(raw):
        return {"type": "done", "command": None}
    matches = COMMAND_RE.findall(raw)
    if matches:
        command = matches[-1].strip()
        if command.lower() == "done":
            return {"type": "done", "command": None}
        return {"type": "command", "command": command}
    return {"type": "invalid", "command": None}


def make_action_labels(
    input_ids: Sequence[int], action_positions: Sequence[int], eos_position: int
) -> tuple[list[int], list[int]]:
    """Label only an independently identified action span plus one assistant EOS."""
    n = len(input_ids)
    positions = list(action_positions)
    if not positions or positions != list(range(positions[0], positions[-1] + 1)):
        raise ValueError("action positions must be a nonempty contiguous span")
    if positions[0] < 0 or positions[-1] >= n:
        raise ValueError("action span is outside input_ids")
    if eos_position != positions[-1] + 1 or not 0 <= eos_position < n:
        raise ValueError("assistant EOS must immediately follow the action span")
    mask = [0] * n
    labels = [-100] * n
    for i in positions:
        mask[i] = 1
        labels[i] = int(input_ids[i])
    mask[eos_position] = 1
    labels[eos_position] = int(input_ids[eos_position])
    if any(label != -100 for i, label in enumerate(labels) if not mask[i]):
        raise AssertionError("non-action label leaked")
    return labels, mask


def action_target(parsed: Mapping[str, Any], raw: str) -> str | None:
    """Create a parser-valid action-only target; never include model reasoning."""
    if parsed["type"] == "command":
        command = str(parsed["command"] or "")
        if not command:
            raise ValueError("parser returned an empty command")
        return f"<command>{command}</command>"
    if parsed["type"] == "done":
        # Canonical parser action only; any preceding <think> text is excluded.
        return "<action>done</action>"
    return None


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        if not isinstance(row, dict):
            raise ValueError(f"JSONL row {line_no} is not an object")
        rows.append(row)
    return rows


def _find_rollout_files(runtime_root: Path, step: int, task_id: str, rollout_id: str):
    found = []
    task_root = runtime_root / f"update_{step:02d}" / task_id
    for sample_dir in sorted(task_root.glob("sample_*")):
        raw_path = sample_dir / "raw_assistant_outputs.jsonl"
        if not raw_path.is_file():
            continue
        lines = _read_jsonl(raw_path)
        if any(str(x.get("trajectory_id")) == rollout_id for x in lines):
            found.append((sample_dir, lines))
    if len(found) != 1:
        raise ValueError(f"rollout_id maps to {len(found)} raw-output sample directories")
    return found[0]


def _encode_example(tokenizer: Any, messages: list[dict[str, str]], target: str,
                    command_body: str | None, expected_body_ids: Sequence[int] | None) -> dict[str, Any]:
    rendered = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=False)
    if not isinstance(rendered, str):
        raise TypeError("tokenizer chat template did not return text")
    target_start = rendered.rfind(target)
    if target_start < 0 or rendered[target_start:target_start + len(target)] != target:
        raise ValueError("action target absent from final rendered assistant message")
    target_end = target_start + len(target)
    if tokenizer.eos_token != "<|im_end|>" or tokenizer.eos_token_id is None:
        raise ValueError("unexpected Qwen assistant terminator")
    eos_char = rendered.find(tokenizer.eos_token, target_end)
    if eos_char < 0:
        raise ValueError("assistant im_end is absent after action target")

    encoded = tokenizer(rendered, add_special_tokens=False, return_offsets_mapping=True)
    input_ids = [int(x) for x in encoded["input_ids"]]
    offset_mapping = [(int(a), int(b)) for a, b in encoded["offset_mapping"]]
    templated_ids = list(tokenizer.apply_chat_template(messages, tokenize=True, add_generation_prompt=False))
    if input_ids != templated_ids:
        raise ValueError("offset-tokenized input differs from apply_chat_template token IDs")
    if len(input_ids) > MAX_LENGTH:
        raise ValueError(f"overlength action context ({len(input_ids)} > {MAX_LENGTH}); truncation forbidden")

    positions = []
    for i, (start, end) in enumerate(offset_mapping):
        overlaps = end > start and start < target_end and end > target_start
        contained = end > start and start >= target_start and end <= target_end
        if overlaps and not contained:
            raise ValueError("token crosses action/prompt boundary")
        if contained:
            positions.append(i)
    if not positions:
        raise ValueError("tokenizer produced an empty action span")
    decoded = tokenizer.decode([input_ids[i] for i in positions], skip_special_tokens=False,
                               clean_up_tokenization_spaces=False)
    if decoded != target:
        raise ValueError("action span token IDs do not decode exactly to parser target")

    if command_body is not None:
        body_start = target_start + len("<command>")
        body_end = body_start + len(command_body)
        body_positions = []
        body_crosses_command_marker = False
        for i, (start, end) in enumerate(offset_mapping):
            overlaps = end > start and start < body_end and end > body_start
            contained = end > start and start >= body_start and end <= body_end
            if overlaps and not contained:
                body_crosses_command_marker = True
            if contained:
                body_positions.append(i)
        if body_crosses_command_marker:
            # This is safe for the full action mask (the token remains inside
            # <command>...</command>) but the body-only token identity is UNKNOWN.
            body_ids_match_task83 = "CROSSES_COMMAND_MARKER_BOUNDARY"
        else:
            body_ids = [input_ids[i] for i in body_positions]
            if tokenizer.decode(body_ids, skip_special_tokens=True,
                                 clean_up_tokenization_spaces=False).strip() != command_body:
                raise ValueError("rendered command body does not decode to parsed command")
            body_ids_match_task83 = (
                "EXACT_TASK83_IDS" if expected_body_ids is not None and body_ids == [int(x) for x in expected_body_ids]
                else "DIFFERS_FROM_TASK83_IDS"
            )
    else:
        body_ids_match_task83 = "NOT_APPLICABLE"

    eos_positions = [i for i, (token, (start, end)) in enumerate(zip(input_ids, offset_mapping))
                     if token == int(tokenizer.eos_token_id) and start == eos_char]
    if len(eos_positions) != 1:
        raise ValueError("expected one rendered assistant EOS at the action boundary")
    labels, mask = make_action_labels(input_ids, positions, eos_positions[0])
    return {
        "input_ids": input_ids,
        "attention_mask": [1] * len(input_ids),
        "labels": labels,
        "action_loss_mask": mask,
        "action_token_count": sum(mask),
        "sequence_length": len(input_ids),
        "body_token_ids_match_task83": body_ids_match_task83,
    }


def build(args: argparse.Namespace) -> dict[str, Any]:
    # Keep this path tokenizer-only; torch is not imported by this script.
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    split_path = Path(args.split_manifest)
    parquet_path = Path(args.training_parquet)
    provenance_path = Path(args.provenance)
    runtime_root = Path(args.runtime_root)
    model_path = Path(args.model_path)
    for path in (split_path, parquet_path, provenance_path, runtime_root, model_path):
        if not path.exists():
            raise FileNotFoundError(path)
    split_sha, parquet_sha, provenance_sha = map(sha256_file, (split_path, parquet_path, provenance_path))
    if split_sha != EXPECTED_SPLIT_SHA256:
        raise ValueError("Task86 split manifest SHA256 mismatch")
    if parquet_sha != EXPECTED_PARQUET_SHA256:
        raise ValueError("frozen Task83 training parquet SHA256 mismatch")
    if provenance_sha != EXPECTED_PROVENANCE_SHA256:
        raise ValueError("Task83 provenance SHA256 mismatch")

    split = json.loads(split_path.read_text(encoding="utf-8"))
    train_ids = list(split["train_task_ids"])
    heldout_ids = list(split["heldout_eval_task_ids"])
    if len(train_ids) != 10 or len(set(train_ids)) != 10 or set(train_ids) & set(heldout_ids):
        raise ValueError("invalid frozen Task86 split")
    if split["source"]["training_parquet_sha256"] != parquet_sha:
        raise ValueError("split manifest does not bind the supplied parquet")

    import pyarrow.parquet as pq
    parquet_rows = pq.read_table(parquet_path).to_pylist()
    rows_by_id = {str(r["extra_info"]["task_id"]): r for r in parquet_rows}
    if len(rows_by_id) != 20 or set(rows_by_id) != set(train_ids) | set(heldout_ids):
        raise ValueError("parquet task ID set differs from frozen 20-task split")
    for task_id, row in rows_by_id.items():
        if row["env_class"] != EXPECTED_ENV_CLASS:
            raise ValueError("frozen environment class mismatch")
        if row["prompt"][-1]["role"] != "user" or row["prompt"][-1]["content"] != row["extra_info"]["task_instruction"]:
            raise ValueError("parquet prompt/task instruction mismatch")

    from transformers import AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained(str(model_path), local_files_only=True,
                                              trust_remote_code=False, use_fast=True)
    if not tokenizer.is_fast:
        raise ValueError("Task86 requires the frozen fast tokenizer for offset checks")

    provenance_rows = _read_jsonl(provenance_path)
    successes = []
    task_success_counts: dict[str, int] = {task_id: 0 for task_id in train_ids}
    rollout_seen: set[str] = set()
    counters = {"source_rollouts": 0, "heldout_rollouts_excluded": 0,
                "train_rollouts": 0, "train_success_rollouts": 0,
                "raw_turns_verified": 0, "command_turns": 0,
                "done_turns": 0, "invalid_turns_not_supervised": 0,
                "journal_command_turns_verified": 0,
                "action_body_ids_verified": 0, "legacy_done_span_exact": 0,
                "legacy_done_span_total": 0,
                "sft_body_token_ids_equal_task83": 0,
                "sft_body_token_ids_differ_task83": 0,
                "sft_body_token_ids_cross_boundary": 0}

    for update_row in provenance_rows:
        step = int(update_row["global_step"])
        for traj in update_row["trajectories"]:
            counters["source_rollouts"] += 1
            task_id = str(traj["task_id"])
            if task_id in heldout_ids:
                counters["heldout_rollouts_excluded"] += 1
                continue
            if task_id not in train_ids:
                raise ValueError("provenance task not present in frozen Task86 split")
            counters["train_rollouts"] += 1
            rollout_id = str(traj["rollout_id"])
            if rollout_id in rollout_seen:
                raise ValueError("duplicate Task83 rollout_id")
            rollout_seen.add(rollout_id)
            if float(traj["terminal_reward"]) != 1.0:
                continue
            counters["train_success_rollouts"] += 1
            task_success_counts[task_id] += 1
            sample_dir, raw_lines = _find_rollout_files(runtime_root, step, task_id, rollout_id)
            raw_map = {int(x["turn_index"]): x for x in raw_lines
                       if str(x.get("trajectory_id")) == rollout_id}
            if len(raw_map) != len(traj["turns"]):
                raise ValueError("raw assistant log turn count differs from provenance")
            for turn in traj["turns"]:
                ti = int(turn["turn_index"])
                raw_entry = raw_map.get(ti)
                if raw_entry is None or raw_entry.get("raw_assistant_text") != turn.get("action_text"):
                    raise ValueError("raw assistant log does not match provenance turn")
                counters["raw_turns_verified"] += 1

            receipt_paths = sorted((sample_dir / "episodes").glob("*/logs/verifier/reward.txt"))
            if len(receipt_paths) != 1 or float(receipt_paths[0].read_text().strip()) != 1.0:
                raise ValueError("successful rollout lacks exactly one positive verifier receipt")
            if float(traj["terminal_reward"]) != 1.0:
                raise ValueError("positive verifier receipt/provenance reward mismatch")

            journal_path = sample_dir / "terminal_env_journal.jsonl"
            journal_rows = _read_jsonl(journal_path)
            journal_by_turn = {int(x["turn_index"]): x for x in journal_rows}
            if len(journal_by_turn) != len(journal_rows):
                raise ValueError("duplicate terminal journal turn index")

            prompt = [dict(m) for m in rows_by_id[task_id]["prompt"]]
            context = prompt
            extra = rows_by_id[task_id]["extra_info"]
            if not context or context[-1].get("role") != "user" or context[-1].get("content") != extra["task_instruction"]:
                raise ValueError("runtime prompt would need an unmanifested task instruction append")

            for turn in traj["turns"]:
                raw = str(turn.get("action_text") or "")
                parsed = parse_frozen_action(raw)
                action_type = str(parsed["type"])
                target = action_target(parsed, raw)
                action_start, action_end = int(turn["action_start"]), int(turn["action_end"])
                response_ids = traj["response_token_ids"]
                span_ids = [int(x) for x in turn["action_token_ids"]]
                loss_mask = traj["loss_mask"]
                if not (0 <= action_start < action_end <= len(response_ids)):
                    raise ValueError("Task83 action span is outside response IDs")
                if list(response_ids[action_start:action_end]) != span_ids or not all(loss_mask[action_start:action_end]):
                    raise ValueError("Task83 action span/loss mask identity check failed")

                command_body = None
                expected_body_ids = None
                if action_type == "command":
                    command_body = str(parsed["command"] or "")
                    if turn.get("environment_action_text") != command_body:
                        raise ValueError("parser command differs from actual postprocessed environment action")
                    if tokenizer.decode(span_ids, skip_special_tokens=True,
                                        clean_up_tokenization_spaces=False).strip() != command_body:
                        raise ValueError("Task83 sampled action token IDs differ from parser command")
                    expected_body_ids = span_ids
                    journal = journal_by_turn.get(int(turn["turn_index"]))
                    if journal is None or journal.get("action_type") != "command" or journal.get("command") != command_body:
                        raise ValueError("terminal journal command does not match parsed action")
                    if journal.get("raw_assistant_text") != raw:
                        raise ValueError("terminal journal raw output does not match assistant log")
                    counters["journal_command_turns_verified"] += 1
                    counters["command_turns"] += 1
                elif action_type == "done":
                    if turn.get("environment_action_text") is not None:
                        raise ValueError("done action unexpectedly has a postprocessed command")
                    counters["done_turns"] += 1
                    counters["legacy_done_span_total"] += 1
                    # A historical done span may contain model reasoning; it is never copied as an SFT target.
                    decoded = tokenizer.decode(span_ids, skip_special_tokens=True,
                                               clean_up_tokenization_spaces=False)
                    counters["legacy_done_span_exact"] += int(
                        re.sub(r"\s+", "", decoded).lower() == "<action>done</action>"
                    )
                else:
                    counters["invalid_turns_not_supervised"] += 1

                if target is not None:
                    messages = context + [{"role": "assistant", "content": target}]
                    encoded = _encode_example(tokenizer, messages, target,
                                             command_body, expected_body_ids)
                    ex_id = f"{rollout_id}:{int(turn['turn_index'])}"
                    record = {
                        "example_id": ex_id,
                        "task_id": task_id,
                        "rollout_id": rollout_id,
                        "task83_update": step,
                        "turn_index": int(turn["turn_index"]),
                        "action_type": action_type,
                        **encoded,
                    }
                    successes.append(record)
                    if command_body is not None:
                        counters["action_body_ids_verified"] += 1
                        body_status = encoded["body_token_ids_match_task83"]
                        counters["sft_body_token_ids_equal_task83"] += int(body_status == "EXACT_TASK83_IDS")
                        counters["sft_body_token_ids_differ_task83"] += int(body_status == "DIFFERS_FROM_TASK83_IDS")
                        counters["sft_body_token_ids_cross_boundary"] += int(body_status == "CROSSES_COMMAND_MARKER_BOUNDARY")

                # Mirror SkyRL history: parsed commands become bare assistant text;
                # invalid outputs remain raw; observations are user messages.
                postprocessed = turn.get("environment_action_text")
                previous_output = str(postprocessed) if postprocessed is not None else raw
                if previous_output.endswith(tokenizer.eos_token):
                    previous_output = previous_output[:-len(tokenizer.eos_token)]
                context = context + [{"role": "assistant", "content": previous_output}]
                observation = turn.get("observation_text")
                if not isinstance(observation, str) or not observation:
                    raise ValueError("successful trace is missing its full environment observation")
                context = context + [{"role": "user", "content": observation}]

    if len(successes) != 135:
        raise ValueError(f"expected 135 parser-valid action examples; got {len(successes)}")
    if len({x["example_id"] for x in successes}) != len(successes):
        raise ValueError("duplicate SFT example IDs")
    if any(x["task_id"] not in train_ids or x["task_id"] in heldout_ids for x in successes):
        raise ValueError("heldout evaluation task leaked into SFT")
    if counters["action_body_ids_verified"] != counters["command_turns"]:
        raise ValueError("not every command target has exact Task83 body-token identity")
    if counters["journal_command_turns_verified"] != counters["command_turns"]:
        raise ValueError("not every supervised command has a matching terminal journal record")

    examples_bytes = b"".join(canonical_json_bytes(x) + b"\n" for x in successes)
    per_example = [{"example_id": x["example_id"], "task_id": x["task_id"],
                   "rollout_id": x["rollout_id"], "turn_index": x["turn_index"],
                   "action_type": x["action_type"], "sequence_length": x["sequence_length"],
                   "action_token_count": x["action_token_count"],
                   "record_sha256": sha256_bytes(canonical_json_bytes(x))}
                  for x in successes]
    task_identity = {}
    for task_id in train_ids:
        r = rows_by_id[task_id]
        e = r["extra_info"]
        identity = {"task_id": task_id, "env_class": r["env_class"], "prompt": r["prompt"],
                    "source_commit": e.get("source_commit"), "source_path": e.get("source_path"),
                    "task_tree_sha256": e.get("task_tree_sha256"), "sif_sha256": e.get("sif_sha256"),
                    "tests_path": e.get("tests_path"), "agent_timeout_sec": e.get("agent_timeout_sec"),
                    "verifier_timeout_sec": e.get("verifier_timeout_sec"),
                    "instance_binds": e.get("instance_binds"), "instance_environment": e.get("instance_environment")}
        task_identity[task_id] = sha256_bytes(canonical_json_bytes(identity))

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=False, mode=0o700)
    dataset_path = output_dir / "task86_sft_examples.jsonl"
    dataset_path.write_bytes(examples_bytes)
    os.chmod(dataset_path, 0o600)
    summary = {
        "schema_version": "task86_sft_data_manifest_v1",
        "status": "MODEL_FREE_SFT_DATA_PREFLIGHT_PASS",
        "split_manifest_sha256": split_sha,
        "source_training_parquet_sha256": parquet_sha,
        "task83_provenance_sha256": provenance_sha,
        "task83_runtime_root": str(runtime_root),
        "task83_model_init": str(model_path),
        "env_class": EXPECTED_ENV_CLASS,
        "train_task_ids": train_ids,
        "heldout_eval_task_ids_excluded": heldout_ids,
        "train_task_identity_sha256": task_identity,
        "successful_training_rollouts": counters["train_success_rollouts"],
        "successful_task_coverage": sum(task_success_counts[x] > 0 for x in train_ids),
        "train_tasks_without_successful_rollout": [x for x in train_ids if task_success_counts[x] == 0],
        "successful_rollouts_per_task": task_success_counts,
        "sft_action_examples": len(successes),
        "source_counts": counters,
        "sequence_lengths": [x["sequence_length"] for x in successes],
        "action_token_counts": [x["action_token_count"] for x in successes],
        "examples_jsonl_sha256": sha256_bytes(examples_bytes),
        "examples_jsonl_bytes": len(examples_bytes),
        "example_records": per_example,
        "target_contract": "parser-valid command/done action only plus one assistant im_end; no think; no prompt/observation labels; invalid parser turns are context-only",
        "truncation": False,
        "model_loads": 0,
        "model_calls": 0,
        "generation": 0,
        "optimizer_updates": 0,
        "evaluation": 0,
        "cuda_initialized": False,
    }
    manifest_path = output_dir / "task86_sft_data_manifest.json"
    manifest_bytes = json.dumps(summary, sort_keys=True, indent=2, ensure_ascii=False).encode("utf-8") + b"\n"
    manifest_path.write_bytes(manifest_bytes)
    os.chmod(manifest_path, 0o600)
    return {"manifest_path": str(manifest_path), "dataset_path": str(dataset_path),
            "manifest_sha256": sha256_bytes(manifest_bytes), "dataset_sha256": sha256_bytes(examples_bytes),
            "examples": len(successes), "successful_rollouts": counters["train_success_rollouts"],
            "task_coverage": sum(task_success_counts[x] > 0 for x in train_ids),
            "sequence_length_min": min(x["sequence_length"] for x in successes),
            "sequence_length_median": sorted(x["sequence_length"] for x in successes)[len(successes)//2],
            "sequence_length_max": max(x["sequence_length"] for x in successes),
            "action_token_total": sum(x["action_token_count"] for x in successes),
            "counters": counters}


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--split-manifest", required=True, type=Path)
    p.add_argument("--training-parquet", required=True, type=Path)
    p.add_argument("--provenance", required=True, type=Path)
    p.add_argument("--runtime-root", required=True, type=Path)
    p.add_argument("--model-path", required=True, type=Path)
    p.add_argument("--output-dir", required=True, type=Path)
    args = p.parse_args()
    print(json.dumps(build(args), sort_keys=True, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Verify real baseline/RLSD dump alignment without rerunning the trainer.

The two runtime jobs may return the same rollout group in a different row
order.  This check matches rows by the exact sampled response token IDs and
then verifies the student tensors, masks, and teacher target suffixes.
"""

from __future__ import annotations

import argparse
import hashlib
import pickle
from collections import defaultdict, deque
from pathlib import Path

import torch


def _response_records(batch):
    sequences = batch["sequences"]
    response_mask = batch["response_mask"]
    input_block_len = sequences.shape[1] - response_mask.shape[1]
    records = []
    for row in range(sequences.shape[0]):
        response_len = int(response_mask[row].sum().item())
        response_ids = sequences[row, input_block_len : input_block_len + response_len]
        digest = hashlib.sha256(response_ids.numpy().tobytes()).hexdigest()
        records.append((digest, row, response_len))
    return records


def _load(path: Path):
    with path.open("rb") as handle:
        return pickle.load(handle)


def verify(baseline_path: Path, rlsd_path: Path) -> dict[str, object]:
    baseline = _load(baseline_path)
    rlsd = _load(rlsd_path)
    baseline_records = _response_records(baseline)
    rlsd_records = _response_records(rlsd)

    baseline_by_digest = defaultdict(deque)
    rlsd_by_digest = defaultdict(deque)
    for digest, row, response_len in baseline_records:
        baseline_by_digest[digest].append((row, response_len))
    for digest, row, response_len in rlsd_records:
        rlsd_by_digest[digest].append((row, response_len))

    if set(baseline_by_digest) != set(rlsd_by_digest):
        raise AssertionError("baseline and RLSD response-id multisets differ")
    if sorted(map(len, baseline_by_digest.values())) != sorted(map(len, rlsd_by_digest.values())):
        raise AssertionError("baseline and RLSD response-id multiplicities differ")

    matched = 0
    for digest in sorted(baseline_by_digest):
        while baseline_by_digest[digest]:
            baseline_row, response_len = baseline_by_digest[digest].popleft()
            rlsd_row, rlsd_response_len = rlsd_by_digest[digest].popleft()
            if response_len != rlsd_response_len:
                raise AssertionError(f"response length differs for {digest[:16]}")
            for key in ("sequences", "attention_mask", "response_mask", "loss_mask"):
                if not torch.equal(baseline[key][baseline_row], rlsd[key][rlsd_row]):
                    raise AssertionError(f"{key} differs for response {digest[:16]}")
            matched += 1

    if not {"teacher_sequences", "teacher_attention_mask"}.issubset(rlsd.keys()):
        raise AssertionError("RLSD dump has no teacher tensors")
    student_sequences = rlsd["sequences"]
    response_mask = rlsd["response_mask"]
    student_input_block_len = student_sequences.shape[1] - response_mask.shape[1]
    teacher_target_equal = True
    for row in range(student_sequences.shape[0]):
        response_len = int(response_mask[row].sum().item())
        student_response = student_sequences[row, student_input_block_len : student_input_block_len + response_len]
        teacher_active = rlsd["teacher_sequences"][row][rlsd["teacher_attention_mask"][row].bool()]
        teacher_target = teacher_active[-response_len:]
        teacher_target_equal &= torch.equal(student_response, teacher_target)
    if not teacher_target_equal:
        raise AssertionError("teacher target suffix differs from student response IDs")

    finite = all(
        torch.isfinite(rlsd[key]).all().item()
        for key in ("action_log_probs", "advantages", "returns", "loss_mask")
    )
    if not finite:
        raise AssertionError("non-finite RLSD training tensor")

    return {
        "same_response_id_multiset": True,
        "matched_rows": matched,
        "matched_student_tensors_and_masks_equal": True,
        "teacher_target_ids_equal_student_response_ids": True,
        "student_response_mask_shape": list(rlsd["response_mask"].shape),
        "student_loss_mask_shape": list(rlsd["loss_mask"].shape),
        "teacher_sequence_shape": list(rlsd["teacher_sequences"].shape),
        "teacher_attention_shape": list(rlsd["teacher_attention_mask"].shape),
        "rlsd_training_tensors_finite": True,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline-dump", type=Path, required=True)
    parser.add_argument("--rlsd-dump", type=Path, required=True)
    args = parser.parse_args()
    print(verify(args.baseline_dump, args.rlsd_dump))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Verify the real Task-09 RLSD batch and compact per-token evidence."""

from __future__ import annotations

import argparse
import json
import pickle
from pathlib import Path

import torch


def verify(dump_path: Path, evidence_paths: list[Path], lam: float = 0.5, clip_range: float = 0.2) -> dict[str, object]:
    with dump_path.open("rb") as handle:
        batch = pickle.load(handle)

    sequences = batch["sequences"]
    response_mask = batch["response_mask"]
    loss_mask = batch["loss_mask"]
    teacher_sequences = batch["teacher_sequences"]
    teacher_attention_mask = batch["teacher_attention_mask"]
    input_block_len = sequences.shape[1] - response_mask.shape[1]

    teacher_target_equal = True
    for row in range(sequences.shape[0]):
        response_len = int(response_mask[row].sum().item())
        student_response = sequences[row, input_block_len : input_block_len + response_len]
        teacher_active = teacher_sequences[row][teacher_attention_mask[row].bool()]
        teacher_target_equal &= torch.equal(student_response, teacher_active[-response_len:])
    if not teacher_target_equal:
        raise AssertionError("teacher target suffix differs from student response IDs")

    if not torch.all((loss_mask == 0) | (loss_mask == 1)):
        raise AssertionError("loss_mask is not binary")
    if not torch.all(loss_mask <= response_mask):
        raise AssertionError("loss_mask credits tokens outside the response")
    observation_positions = (response_mask == 1) & (loss_mask == 0)
    if not bool(observation_positions.any()):
        raise AssertionError("real batch has no response positions with loss_mask=0")

    if not evidence_paths:
        raise AssertionError("no RLSD evidence files found")
    total_evidence = nonzero_count = changed_count = 0
    max_abs_change = 0.0
    for evidence_path in evidence_paths:
        with evidence_path.open("r", encoding="utf-8") as handle:
            evidence = json.load(handle)
        raw_a = torch.tensor(evidence["raw_A"], dtype=torch.float64)
        student_logp = torch.tensor(evidence["student_logp"], dtype=torch.float64)
        teacher_logp = torch.tensor(evidence["teacher_logp"], dtype=torch.float64)
        delta = torch.tensor(evidence["delta"], dtype=torch.float64)
        weight = torch.tensor(evidence["weight"], dtype=torch.float64)
        clipped_weight = torch.tensor(evidence["clipped_weight"], dtype=torch.float64)
        a_hat = torch.tensor(evidence["A_hat"], dtype=torch.float64)
        evidence_mask = torch.tensor(evidence["loss_mask"], dtype=torch.float64)
        tensors = (raw_a, student_logp, teacher_logp, delta, weight, clipped_weight, a_hat, evidence_mask)
        if not all(bool(torch.isfinite(value).all()) for value in tensors):
            raise AssertionError(f"non-finite value in real RLSD evidence: {evidence_path.name}")
        if not bool(torch.all(evidence_mask == 1)):
            raise AssertionError(f"evidence includes a non-action token: {evidence_path.name}")

        expected_weight = torch.exp(torch.sign(raw_a) * (teacher_logp - student_logp))
        expected_clipped = torch.clamp(expected_weight, 1.0 - clip_range, 1.0 + clip_range)
        expected_a_hat = raw_a * ((1.0 - lam) + lam * expected_clipped)
        if not torch.allclose(weight, expected_weight, rtol=1e-5, atol=1e-6):
            raise AssertionError(f"evidence weight does not match the RLSD formula: {evidence_path.name}")
        if not torch.allclose(clipped_weight, expected_clipped, rtol=1e-5, atol=1e-6):
            raise AssertionError(f"evidence clipped weight does not match the RLSD formula: {evidence_path.name}")
        if not torch.allclose(a_hat, expected_a_hat, rtol=1e-5, atol=1e-6):
            raise AssertionError(f"evidence A_hat does not match the RLSD formula: {evidence_path.name}")

        nonzero_adv = raw_a.abs() > 1e-9
        changed = (a_hat - raw_a).abs() > 1e-8
        total_evidence += len(raw_a)
        nonzero_count += int(nonzero_adv.sum().item())
        changed_count += int((nonzero_adv & changed).sum().item())
        max_abs_change = max(max_abs_change, float((a_hat - raw_a).abs().max().item()))

    if changed_count == 0:
        raise AssertionError("no action token proves A != 0 and A_hat != A")

    return {
        "teacher_target_ids_equal_student_response_ids": True,
        "loss_mask_binary_and_subset_of_response_mask": True,
        "response_positions_with_loss_mask_zero": int(observation_positions.sum().item()),
        "finite_evidence": True,
        "evidence_files": len(evidence_paths),
        "evidence_action_tokens": total_evidence,
        "nonzero_raw_advantage_tokens": nonzero_count,
        "changed_advantage_tokens": changed_count,
        "max_abs_A_hat_minus_A": max_abs_change,
        "formula_reproduced": True,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dump", type=Path, required=True)
    evidence_group = parser.add_mutually_exclusive_group(required=True)
    evidence_group.add_argument("--evidence", type=Path, nargs="+")
    evidence_group.add_argument("--evidence-dir", type=Path)
    args = parser.parse_args()
    evidence_paths = args.evidence or sorted(args.evidence_dir.glob("terminal_rlsd_evidence_step_1_rank_*.json"))
    print(json.dumps(verify(args.dump, evidence_paths), sort_keys=True))


if __name__ == "__main__":
    main()

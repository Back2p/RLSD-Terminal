# Task42 closeout — GRPO device mapping / contract diagnosis

**Disposition:** `DIAGNOSTIC_ONLY_NO_TRAIN`; Task42 stopped at the Stage B hard stop. Stage A completed, but the required no-model CUDA topology smoke did not pass within the three-attempt cap. No production device-placement defect was proved. Stages C, D, and E were not entered.

## What the evidence supports

- Task41 static audit confirms an initialization-order gap and missing physical-device attestation, but explicitly leaves the device cause unproved: `ORDERING_GAP_CONFIRMED_DEVICE_CAUSE_UNPROVEN`.
- Smoke attempts 1–3 all ended `FAIL_OR_INCOMPLETE`; none produced a complete policy/reference/vLLM physical-UUID matrix. Attempt 3 failed in the smoke harness's no-Ray-process check before Ray/CUDA initialization. The three-round A/B limit is exhausted, so no fourth smoke is allowed.
- Attempt 2 reached the policy-side NCCL/device-mesh setup before its reference observer failed; its final evidence does not contain a complete mapping result. This is not a Stage B pass.
- Model-related counters for Task42 are all zero: Qwen initialization/load, model forward, generation, optimizer update, critic, teacher, and evaluation. No diagnostic or training claim was created.
- The final host snapshot (2026-10-09 14:21:14 UTC) showed eight GPUs with 0 MiB used; GPU 7 reported 1% utilization. The compute-app PID table and Ray service process check were empty. `/mnt/data` free space was 1,110,789,898,240 bytes, 110,789,898,240 bytes above the fixed 1,000,000,000,000-byte guard. No cleanup was performed.

## Hard-stop reason

Attempt 3 stopped at the smoke preflight command `ps -C raylet,gcs_server -o pid=`: on this host, the comma-separated process-name form returns exit status 1 when no process matches, and `check_output` classified that expected empty result as an exception. Independent `ps -C raylet -C gcs_server` checks returned no processes. The defect is in the diagnostic harness, not evidence of a production GPU mapping failure. Because the taskbook caps A/B at three rounds, this is recorded and not repaired-and-rerun.

## Boundary and next-action status

No model diagnostic, GRPO training, compatibility copy, or endpoint evaluation was authorized by the passed gates; none occurred. Task40/41 artifacts and all three Task42 smoke directories remain untouched. This closeout does not authorize a new attempt or a successor task.

Evidence files: `TASK42_DEVICE_PLACEMENT_AUDIT.json`, `TASK42_DIAGNOSTIC_CONTRACTS.json`, `TASK42_INPUT_HASH_MANIFEST.json`, `TASK42_TIME_AND_CALL_LEDGER.json`, and `TASK42_CLOSEOUT.json`. Remote evidence root: `/mnt/data/ywj/formal_v23_task42_grpo_contract_20261009T132920Z/`.

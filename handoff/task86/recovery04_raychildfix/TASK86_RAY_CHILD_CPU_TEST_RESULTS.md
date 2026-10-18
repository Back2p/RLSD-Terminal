# Task86 Ray-child TemplateFix — CPU Gate Closeout

**Result: PASS (3/3 targeted tests). GPU/model work was not run.** Tests were executed on `lh4090-node031` using `/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python` (Python 3.12.14, Ray 2.44.0, Torch 2.7.0+cu128, Transformers 4.53.0). The real Ray child used CPU-only settings; no CUDA initialization, vLLM import, model load, forward, generation, optimizer update, or evaluation occurred.

## Test cases

1. `test_real_task83_get_generator_reproduces_and_fixes_m2_path_failure` — invokes the frozen Task83 generator construction path, observes the original path-name heuristic fail for the frozen M2 location, installs the path-scoped override in the isolated process, and verifies M2 selects template bytes identical to M0.
2. `test_path_scoped_selector_delegates_other_models_and_rejects_wrong_m2_identity` — verifies unrelated paths continue to use the original selector and wrong M2 identity is rejected.
3. `test_real_ray_child_runs_task83_generator_with_m2_template_fix` — starts an actual CPU Ray remote task, with the production-like child import/runtime environment, and reports child PID/host, hook and selected SkyRL source paths/hashes, M2 config/model identity, M0/M2 template hashes, and negative non-Qwen guard. It does not call the Task83 training main or instantiate model/GPU workers.

The successful invocation returned `Ran 3 tests ... OK` (47.903 s). Benign Ray/tokenizers resource/fork warnings were emitted; no test failure or nonzero model/runtime counter occurred. Earlier pre-success test invocations failed before any model activity because of test-harness/API wiring defects; those attempts are not included in the passing result and are retained in the execution transcript. The final successful evidence is the only PASS attestation.

## Real child evidence

Server evidence: `/mnt/data/ywj/task86_sft_grpo_20261018/status/TASK86_RAY_CHILD_CPU_GATE_20261018.json`

- SHA256: `97d2e6501f8b664b54d70b54fcc97874bfec1bd9c27f5524163a3d18c3a7e83d`
- Status: `TASK86_RAY_CHILD_CPU_TEST_PASS`
- Child PID / host: `2241005` / `lh4090-node031`
- Frozen Task83 trainer SHA256: `001068f670e98b5428860046adb99c990dee2f235b6ea385730d852074b37915`
- SkyRL `skyrl_gym_generator.py` SHA256: `1f092e87bdc5b91c3ed644deb4bcb5a76c50f018449d5bd2db60f526bae12e0b`
- Selector utils SHA256: `5cdaf8709dc8216f8803dfa580b7d393cd64475a957dd5e06737b79819c46bc3`
- PPO utils import SHA256: `81eba23e8638307695419fef6f59629bfe7ddb626b1fbaa85b417b95ceec52df` (expected = actual)
- M0 and M2 selected template SHA256: both `8b28229302df432981c661d4bd1651256ad76fe3f678c495de354684d75319ed`
- Non-Qwen3 negative guard: PASS
- Model loads, forward calls, generations, optimizer updates: all 0
- CUDA initialized: false; vLLM imported: false

The fixture's `TASK83_PLAN_SHA256` was a synthetic test-only value (`86` repeated 32 bytes), not a production execution-plan binding. This test proves the Ray-child import/template path, not a production GRPO run, GPU behavior, FSDP, vLLM synchronization, or endpoint quality.

## Candidate artifact SHA256

| File | SHA256 |
|---|---|
| `task86_grpo_preflight.py` | `e0ab293f262f7ce13c27b0db725196808c827f48286fe866cfe5e33bca0fd51c` |
| `task86_grpo_runner.py` | `2ae40054b41ca7bb1aa2b2d52abec53c5199cc0a29a959cd07beb25282b571fd` |
| `task86_m2_qwen3_template_override.py` | `a563a8382b9af12d80c9747f84bcb1f508191483e841e13d10270ff17501cb5f` |
| `task86_ray_child_template_hook.py` | `c3aa1764dbb06b7a61a21e98dc2730bcde59b3da7210f57cf1d8188e18950ebb` |
| `test_task86_m2_qwen3_template_override_cpu.py` | `2e3acaf5791c490377bda8ab4d22ac4aa28407401e9feac60dbbb50b21dba2de` |
| `test_task86_ray_child_template_cpu.py` | `f8abce67570107d2154486db6d266fcc64b1ec3bb1e4a273f8e6c9f3a506126b` |

This closeout is limited to the CPU Ray-child gate. The conditional GPU one-shot remains subject to the separate fresh package/preflight/config/resource/authorization checks; this CPU PASS by itself does not authorize bypassing those gates.

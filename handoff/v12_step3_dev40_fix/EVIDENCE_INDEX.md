# Step3 DEV40 launch fix evidence

| Artifact | What it proves |
|---|---|
| [`LAUNCH_RCA.md`](LAUNCH_RCA.md) | Root cause, pinned Core/Harness Parquet semantics, Claim-order fix, CPU-only scope, and authorization boundary. |
| [`CPU_LAUNCH_BOUNDARY.json`](CPU_LAUNCH_BOUNDARY.json) | Raw production CPU boundary result: actual pinned runtime/Core, binding plan digest, no CUDA/model/environment/run_base/Claim, scratch removed. |
| [`../../tests/test_step3_dev40_runner.py`](../../tests/test_step3_dev40_runner.py) | 14 targeted local positive/negative tests, including preclaim failure leaves output/Claim absent and CPU check does not touch the old consumed root. |
| Commit `4961a15b91603aac720f3445ece6d33934d46f8e` | Minimal execution-code and tests diff from frozen base `42d29cdcca436b764d21dec361df995a9b554591`. |

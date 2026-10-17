# Task84-R2a CPU test results

Executed on 2026-10-17 from the isolated Task84 worktree.

| Check | Command | Result |
|---|---|---|
| Full prior + R2a CPU suite | `python3.12 -B -m unittest discover -s task84/tests -q` | Exit 0; **64 tests passed** |
| Candidate source syntax | `compile()` over every `candidate/skyrl_train/**/*.py` | Exit 0; **15 Python files compiled** |
| Test preservation | AST comparison of R2 and R2a test names | **61/61 prior cases retained; 3 added; 0 removed** |

## R2a regression cases

1. `test_action_region_and_span_are_derived_from_template_offsets_not_loss_mask` — executes the candidate generator's actual trace finalizer with a matching fake Qwen template and offsets; all-zero loss mask still yields the independently mapped action region and span.
2. `test_real_generator_mapping_failure_blocks_g1_even_when_mask_and_sampled_ids_agree` — executes the actual candidate trace finalizer with template mismatch, while sampled IDs equal the supplied response and loss mask is all one; unmapped region evidence cannot pass G1.
3. `test_unavailable_token_offsets_remain_unknown_and_cannot_pass_g1` — executes the actual trace finalizer with unavailable offsets; the action span stays invalid, mapping status is UNKNOWN, and G1 fails.

The original 61 R2 tests all remain in the suite and pass. Two positive fixtures
were supplied with explicit independent mapping attestations because R2a makes
those attestations mandatory for G1; no test was removed or weakened.

No real tokenizer/model/runtime, GPU, Ray, vLLM, rollout, optimizer, critic,
teacher, or endpoint evaluation was initialized or called. Real Qwen3 tokenizer
offset behavior and actual production mapping remain UNKNOWN.

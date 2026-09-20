# Formal v2.2 Stage 0A.1 — Mode Propagation Audit

Status: `PASS_MODE_PROPAGATION_AUDIT`

Inference authorization: `false`

The audit was performed under task commit
`6404888fadb2427168f26267d55a2561fb4782e0` and did not start Qwen, vLLM
rollouts, training, critic, teacher, or evaluation.

## Finding

The pinned SkyRL vLLM path re-renders conversation prompts through
`tokenizer.apply_chat_template` when it receives message prompts. A mode flag
held only in the outer generator would therefore be lost. The repaired runner
uses a `ModeAwareTokenizer` for initial/history/mask rendering and passes the
resulting `prompt_token_ids` to SkyRL, preventing a silent fallback to the
default template mode.

Both native branches are now covered:

```text
enable_thinking=True  → initial template → every history turn → prompt IDs → response mask → parser
enable_thinking=False → initial template → every history turn → prompt IDs → response mask → parser
```

The two rendered templates are intentionally different. The empty
`<think></think>` span in the OFF branch is native Qwen template behavior and
is included in the offline prompt/mask audit; it is not removed or faked by the
runner.

## Evidence

- Runner SHA256: `7d58d78a898e1e60958dab3d16b31f5d23cb1f7e467a4f9b0f7b1e27baabe140`
- Test SHA256: `d36534417e06c1bae3ed423900a21923d669bb1300df81c8680b22771ee97cdb`
- Server tests: `24 passed`
- Runner compilation: `PASS`
- Real Qwen tokenizer rendering: 12 tasks × 2 modes, `PASS`
- Multi-turn consistency: `PASS`
- Response-mask template path: `PASS`
- Pinned SkyRL pre-tokenized request path: `PASS`
- Qwen/vLLM requests during audit: `0`

The complete per-task rendered-prompt and token-ID hashes are in
`docs/evidence/formal_v22/formal_v22_stage0a1_prompt_rendering_preflight.json`.

## Frozen future experiment boundary

The future primary comparison remains Thinking ON versus Thinking OFF, both at
`G=4096` and `max_input_length=36608`. This audit does not authorize that
experiment. The next action requires Supervisor review and a separate
execution authorization before any model call.

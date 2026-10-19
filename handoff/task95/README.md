# Task95 Hindsight arm — model-free package

This sealed package contains the isolated Task95 H arm, frozen Task83/Task86
baseline copies, the Task86 M2 Qwen3 template bridge, and CPU-only gate tests.
The one-shot H authorization is kept separately from the sealed execution
bundle; no run claim, training result, or DEV result is part of this package.

`build_task86_grpo_schedule.py` is copied byte-for-byte from the existing
Task86 Recovery-04 source because the frozen schedule manifest binds its
SHA256 (`14fb4d64891e47e5978d443ecb133e5747e14988185da5c955e3538320be9c84`).

The candidate binds the student and KL reference to the sealed Task86 M2 tree
and the Hindsight critic to the Task16 Qwen3-8B source contract. The critic
payload is freshly inventoried and bound to its Hub revision and cached
safetensors SHA256 metadata; no prior full Task16 critic-tree receipt has been
located, so historical byte identity remains unverified. The frozen critic
generation budget is 1024 tokens.

Model-free verification currently covers 22 CPU tests. Passing these tests is
not evidence of real Qwen3, Ray/FSDP, GPU, critic-generation, optimizer, model
export, or DEV behavior. Server-side G0/preflight and resource gates remain
separate and must pass before any one-shot claim.

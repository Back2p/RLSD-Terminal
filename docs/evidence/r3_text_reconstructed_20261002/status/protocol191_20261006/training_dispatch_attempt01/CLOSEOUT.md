# Protocol191 consumed training attempt — hard stop

Source commit: 42a203ffc6ba42a9f5ad33ecc150ccf8d7abb57f.
Qualification/auth seal: fdf27e4a6e58225700d354b495d3af467d4878e5.
Pinned-server suite 98/98; integrated CPU/Gloo rehearsal 4/4 stopped before
tokenizer loading. Thus that rehearsal did not test loaded-model structure.

Single dispatch claim SHA256:
`c60f311fd397703b8182e43e9c0cd0c2cb8bd24b190ca78099c33b00ee7bfd10`.
Submitted 2026-10-06T00:36:00.865992+00:00. Child exit code 1 at
00:37:02.554724+00:00 after 61.612925 seconds. All four rank traces show
`Qwen3 model-load structural attestation failed` after loading all five shards.

The loaded-model guard requires layers=36 and RMSNorm count=73. Read-only pinned
source inspection shows q_norm and k_norm in each attention block, plus input
and post-attention norms, and one final norm: expected 36*4+1=145. This strongly
identifies an incorrect structural expectation; actual count was not logged
before raising, so do not present 145 as a captured runtime measurement.

Model/tokenizer loading occurred on four ranks. Model forward/backward,
optimizer updates, generation requests, critic, teacher, endpoint trajectories,
checkpoints and exports: 0. The loader guard is before all training forward and
optimizer construction. Training root contains RUN_STARTED only; endpoint root
is absent. Eight GPUs returned to 0 MiB. Endpoint is NOT AVAILABLE, not 0/40.

Preserve every copied raw status/log/claim and the original server roots.
No retry, resume, alternate root, replacement authorization or endpoint under
Protocol191. Existing Protocol187/189/190 evidence remains untouched.

Next bounded engineering task, if separately continued: model-free structural
validation against the pinned Qwen3 module construction, including attention
q/k norms, with failed-condition values recorded. Do not consume another model
attempt to discover this count. Do not change scientific inputs or infer
supervision effectiveness/model capability from this engineering stop.

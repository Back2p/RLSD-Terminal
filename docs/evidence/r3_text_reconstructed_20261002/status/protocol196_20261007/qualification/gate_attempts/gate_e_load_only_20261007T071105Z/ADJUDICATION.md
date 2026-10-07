# Protocol196 Gate E consumed hard stop

Observed at 2026-10-07 07:11:05–07:11:07 UTC on `lh4090-node031`.

## Identity and outcome

- Protocol: `Protocol196`, exact source checkout HEAD `d97338326a35886d4cf6cd5562ead9b24a8144fd`.
- Gate E claim SHA256: `c4ab9d2bef5c746e173773a1b8f4b33ed9d4416a0ac3dae4d8add29a65a4fab6`.
- Supervisor accepted one tmux submission (`tmux_returncode=0`); child exited nonzero after 2.190 seconds (`return_code=1`).
- Terminal status: `EXITED_NONZERO`. The one-shot Gate E claim is consumed; retry and resume are forbidden by the claim and Protocol196.

## Failure evidence

The child stopped in `require_gate_e_child_claim()` before the model-loading code. The precise error was:

```text
RuntimeError: Protocol196 Gate E environment mismatch: OMP_NUM_THREADS
```

The claim's frozen `environment` omitted `OMP_NUM_THREADS`. The raw child log records PyTorch `torch.distributed.run` setting `OMP_NUM_THREADS=1` by default, after which the child validator compared the child environment against the claim and rejected it. This is an environment-contract/launcher interaction, not a model-load result.

A preceding CLI invocation without the frozen project `PYTHONPATH` failed while importing `terminal_rlsd`; it failed before the Gate E root or claim was created. The corrected invocation used the `safe_job_environment()` path order and is the single invocation that created the claim and submitted the child.

## Counters and preserved state

- Model weight loads: 0 (the child rejected the claim before the code path that loads model weights; no rank attestation was produced).
- Model forward/backward: 0; generation: 0; optimizer construction/update: 0; critic: 0; teacher: 0; endpoint trajectories: 0.
- Training root and endpoint root remain absent. Training authorization and execution binding remain absent.
- No rank success/failure attestation was produced. All eight GPUs were idle after exit; no R3 process remained.
- The raw nine-file server Gate E attempt directory is copied byte-for-byte alongside this note. The server originals were not changed or removed.

## Disposition

Gate E did not pass. Protocol196 says a consumed production claim is terminal for that stage: no retry, resume, alternate output root, or automatic successor protocol. No training authorization was created and no SFT or endpoint work was started. Preserve this evidence and stop pending an explicitly authorized new protocol that changes the one-shot boundary.

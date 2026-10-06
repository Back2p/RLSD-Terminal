# Protocol194 Gate E dispatch hard stop — 2026-10-07

Status: **CLOSED / HARD STOP.** The single permitted Gate E preflight claim was
created, but the supervisor rejected it before durable submission or tmux
launch. Do not retry or resume Gate E under Protocol194, and do not create a
Protocol194 training authorization. This is an engineering failure, not a
learning result.

## Exact failure

On `lh4090-node031`, the isolated checkout was at
`e224db3f60714f420773d950cb7ed95fedfbf16d`; the qualified source commit was
`172e4adc92ca906371179ebe6d5d5c8d1cde02f8`. V3 source qualification was
`R3_PROTOCOL194_GATES_A_D_SOURCE_QUALIFICATION_PASS`, SHA256
`c5ed027da68f0134067b6a17d09dd7d83c15ba3deb1fdf6120059e660ddc60bc`. The
pinned Gate D suite had passed **33/33** tests and compiled **17/17** paths.

The one invocation of
`python scripts/r3_protocol194_executor.py gate-e-preflight` passed the
model-free import guard, source-qualification verification, frozen model-file
inventory verification, immutable Protocol193 evidence verification, and
fresh live-host/resource gates. It then created the Gate E claim and claim
attestation and called `submit_tmux_supervisor()`.

The exact exception was:

```text
RuntimeError: job dispatch claim status is not the required one-shot state
```

The Gate E executor writes claim status
`R3_PROTOCOL194_GATE_E_LOAD_ONLY_CLAIMED`; the generic supervisor at
`scripts/r3_sft_job_supervisor_protocol194.py:117` requires
`R3_JOB_DISPATCH_CLAIMED`. That check is performed before the supervisor writes
`tmux_submission_attempted.json` and before it calls `tmux new-session`. The
stack exited at executor line 994, at the supervisor call. A subsequent
read-only `gate-e-status` reported
`CLAIMED_SUPERVISOR_NOT_CONFIRMED_FAIL_CLOSED` with
`tmux_session_exists=false`.

The Gate E directory contains exactly the immutable claim and claim
attestation—no submission marker, dispatch record, log, rank records, or final
attestation. The server originals remain in place. Copied evidence hashes:

- Claim: `d77643955976664ffe7c290ac423113e12752af61cd0d842ffb143b27c3d3b32`
- Claim attestation: `802713c774f8945f9bd62400cc209b32103ed7f6b13643fa99164e7e9a4b2f5a`
- Machine-readable hard-stop snapshot: see `gate_e_dispatch_failure.json` in
  the adjacent evidence directory.

## Post-stop audit

Read-only post-stop audit at `2026-10-06T19:10:02Z` confirmed:

- Host `lh4090-node031`; no Protocol194/R3 related process; no Gate E tmux
  session.
- All eight RTX4090s had 0 MiB allocated. GPU utilization was 0% except a
  transient 1% on GPU7; `gpu_idle=true` under the protocol audit.
- Available disk: `1,313,114,587,136` bytes; reservation: `50,000,000,000`;
  projected free: `1,263,114,587,136`; guard: `1,100,000,000,000` bytes.
- Only the Gate E status root/claim files exist. Authorization, execution
  binding, training root, endpoint root, dispatch record, submission marker,
  rank-attestation directory, and final Gate E attestation are absent.
- Protocol193 immutable evidence still matches exactly:
  - claim `43cc337b5b2fc1239b43324feeb8d9ab0f2a02bed7657b0a4e02b76c1a6e0295`
  - `RUN_STARTED` `f8465682159a1fe0b810db319d35388416510eeed8d8afee2ca2b6a454b05c04`
  - failure log `90939c610f3757efd70ed8b7872dbb1363f70c388bfa5034973f535620234a95`
- Blocked model/runtime modules (`torch`, `ray`, `transformers`, `vllm`) were
  absent from the read-only audit process.
- Activity counters: model weight loads **0**; model forwards **0**; generation
  **0**; optimizer updates **0**; critic **0**; teacher **0**; evaluation **0**.

## Research-line disposition

The two-week R3 objective remains the bounded selected-19 text-reconstructed
supervision learnability diagnostic: one fixed seed17 SFT followed by the same
frozen 40-key paired BASE endpoint. Protocol193 stopped before an optimizer
step, and Protocol194 stopped before dispatch/model loading. There is therefore
no SFT learning result and no endpoint score to compare with BASE 22/40. Do not
call this evidence that the supervision failed, and do not report 0/40.

The V3 qualification and the Gate E claim/failure artifacts are preserved.
Any future attempt must use a distinct protocol, with a separately authorized
one-shot Gate E boundary; this closeout itself authorizes no repair-and-retry,
model load, training, endpoint, or other experiment.

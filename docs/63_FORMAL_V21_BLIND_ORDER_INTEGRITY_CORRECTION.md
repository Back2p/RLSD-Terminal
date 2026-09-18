# Formal v2.1 blind-order integrity correction

## Result

- Status: `BLIND_SET_FROZEN_CORRECTED`
- Corrected candidate: ordered index `11`, `pihole_ad_blocking_dns_server_medium`
- Previous provisional manifest: commit `406fc04a5cc197ea1a95192cf69b26676070d565`; SHA256 `c1606f96266632c2cdc91a9da0afe60343aad98f760c6e470a05b805d19ccb10`
- Reason: index 11 previously stopped before build because the local Docker daemon ping timed out. That was an infrastructure `UNKNOWN`, not a structural task failure.

## Correction outcome

After a healthy builder preflight (`desktop-linux`, `linux/amd64`), index 11 passed unchanged Docker build, archive relay/hash verification, offline Apptainer import, student-phase verifier isolation, pristine verifier reward `0`, persistent state, same-episode verifier, post-verify step blocking, reset isolation, and teardown. Its archive SHA256 is `fa18ae5a0cfc3403efdfc38c3b735259c6e3728e79b756467dce4cfe9b6cb32c` and SIF SHA256 is `2591fd78a77afdcc3bc1a9116df4c62c80948b662015cd0558776eda54103807`.

The frozen order therefore yields:

- `BLIND_PRIMARY`: indices `0–11`;
- `BLIND_ALTERNATE`: indices `12–13`;
- index `14` (`tcpdump_permission_denied_interface_hard`): `NON_BLIND_POST_CORRECTION`.

The role change is mechanical from the already-pushed ordered universe and the newly established structural outcome. No model result, reward, screening result, critic, teacher, or training signal was used.

## Integrity assertions

- Non-DEV target-model rollouts before/during correction: `0`
- Qwen/model screening: `0`
- Hindsight critic / privileged teacher / guideline generation: `0`
- Optimizer updates and backward passes: `0`
- Formal evaluation trajectories: `0`
- Training-screen window selected: `NO`
- Prior provisional manifest: retained as historical evidence and superseded, not deleted

Detailed append-only evidence is in `docs/evidence/formal_v21/formal_v21_index11_correction.json`. The corrected manifest is `docs/evidence/formal_v21/formal_v21_blind_frozen_manifest_v2.json`. Execution stops here.

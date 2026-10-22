#!/usr/bin/env bash
set +e
cd /home/user || exit 40
python3 /task127/task127_snapshot_initial_state.py \
  > /evidence/initial_snapshot.json 2> /evidence/initial_snapshot.stderr.txt
rc=$?
printf 'TASK127_RESET_SNAPSHOT_RC=%s\n' "$rc"
exit "$rc"

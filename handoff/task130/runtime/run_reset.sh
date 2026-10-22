#!/usr/bin/env bash
set +e
cd /home/user || exit 40
python3 /task130/task130_snapshot_initial_state.py \
  > /evidence/initial_snapshot.json 2> /evidence/initial_snapshot.stderr.txt
rc=$?
printf 'TASK130_RESET_SNAPSHOT_RC=%s\n' "$rc"
exit "$rc"

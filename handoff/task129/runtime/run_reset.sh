#!/usr/bin/env bash
set +e
cd /home/user || exit 40
python3 /task129/task129_snapshot_initial_state.py \
  > /evidence/initial_snapshot.json 2> /evidence/initial_snapshot.stderr.txt
rc=$?
printf 'TASK129_RESET_SNAPSHOT_RC=%s\n' "$rc"
exit "$rc"

#!/usr/bin/env bash
set +e
cd /home/user || exit 20
mkdir -p /logs/verifier /evidence

python3 /task127/task127_snapshot_initial_state.py \
  > /evidence/initial_snapshot.json 2> /evidence/initial_snapshot.stderr.txt
snapshot_rc=$?
printf 'TASK127_SNAPSHOT_RC=%s\n' "$snapshot_rc"
if [ "$snapshot_rc" -ne 0 ]; then exit 21; fi

python3 -m pytest /task127/test_initial_state.py -v \
  > /evidence/initial_state.stdout.txt 2> /evidence/initial_state.stderr.txt
initial_rc=$?
printf '%s\n' "$initial_rc" > /evidence/initial_state.returncode.txt
printf 'TASK127_INITIAL_STATE_RC=%s\n' "$initial_rc"
if [ "$initial_rc" -ne 0 ]; then exit 22; fi

bash /tests/test.sh > /evidence/verifier.stdout.txt 2> /evidence/verifier.stderr.txt
verifier_rc=$?
printf '%s\n' "$verifier_rc" > /evidence/verifier_script.returncode.txt
printf 'TASK127_VERIFIER_SCRIPT_RC=%s\n' "$verifier_rc"
if [ -f /logs/verifier/reward.txt ]; then
  printf 'TASK127_VERIFIER_REWARD='
  tr -d '\r\n' < /logs/verifier/reward.txt
  printf '\n'
else
  printf '%s\n' 'TASK127_VERIFIER_REWARD=MISSING'
fi
exit "$verifier_rc"

#!/usr/bin/env bash
set +e
cd /home/user || exit 30
mkdir -p /logs/verifier /evidence

python3 /task126/task126_snapshot_initial_state.py \
  > /evidence/initial_snapshot.json 2> /evidence/initial_snapshot.stderr.txt
snapshot_rc=$?
printf 'TASK126_REFERENCE_INITIAL_SNAPSHOT_RC=%s\n' "$snapshot_rc"
if [ "$snapshot_rc" -ne 0 ]; then exit 31; fi

python3 -m pytest /task126/test_initial_state.py -v \
  > /evidence/initial_state.stdout.txt 2> /evidence/initial_state.stderr.txt
initial_rc=$?
printf '%s\n' "$initial_rc" > /evidence/initial_state.returncode.txt
printf 'TASK126_REFERENCE_INITIAL_STATE_RC=%s\n' "$initial_rc"
if [ "$initial_rc" -ne 0 ]; then exit 32; fi

solution_sha=$(sha256sum /task126/solve.sh | awk '{print $1}')
solution_mode=$(stat -c '%a' /task126/solve.sh)
printf '%s\n' "$solution_sha" > /evidence/action.sha256.txt
printf '%s\n' "$solution_mode" > /evidence/action.mode.txt
printf 'TASK126_REFERENCE_SHA256=%s\n' "$solution_sha"
printf 'TASK126_REFERENCE_MODE=%s\n' "$solution_mode"
if [ "$solution_sha" != 'c586c1958360dfb080870e71d66135c5ee0af4b71f498fc5b2f2e49fc5a81fef' ] || \
   [ "$solution_mode" != '600' ]; then
  printf '%s\n' 'TASK126_REFERENCE_INPUT_STATUS=REJECTED'
  exit 33
fi

# The private frozen copy is intentionally mode 0600; bash reads it without
# changing the protected reference file or relaxing its permissions.
bash /task126/solve.sh > /evidence/action.stdout.txt 2> /evidence/action.stderr.txt
action_rc=$?
printf '%s\n' "$action_rc" > /evidence/action.returncode.txt
printf 'TASK126_REFERENCE_ACTION_RC=%s\n' "$action_rc"
if [ "$action_rc" -ne 0 ]; then exit 34; fi

bash /tests/test.sh > /evidence/verifier.stdout.txt 2> /evidence/verifier.stderr.txt
verifier_rc=$?
printf '%s\n' "$verifier_rc" > /evidence/verifier_script.returncode.txt
printf 'TASK126_VERIFIER_SCRIPT_RC=%s\n' "$verifier_rc"
if [ -f /logs/verifier/reward.txt ]; then
  printf 'TASK126_VERIFIER_REWARD='
  tr -d '\r\n' < /logs/verifier/reward.txt
  printf '\n'
else
  printf '%s\n' 'TASK126_VERIFIER_REWARD=MISSING'
fi
exit "$verifier_rc"

#!/usr/bin/env bash
set +e
cd /home/user || exit 30
mkdir -p /logs/verifier /evidence

python3 /task132/task132_snapshot_initial_state.py \
  > /evidence/initial_snapshot.json 2> /evidence/initial_snapshot.stderr.txt
snapshot_rc=$?
printf 'TASK132_REFERENCE_INITIAL_SNAPSHOT_RC=%s\n' "$snapshot_rc"
if [ "$snapshot_rc" -ne 0 ]; then exit 31; fi

PYTHONPATH=/task132-deps PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -S -m pytest \
  /task132/test_initial_state.py -v \
  > /evidence/initial_state.stdout.txt 2> /evidence/initial_state.stderr.txt
initial_rc=$?
printf '%s\n' "$initial_rc" > /evidence/initial_state.returncode.txt
printf 'TASK132_REFERENCE_INITIAL_STATE_RC=%s\n' "$initial_rc"
if [ "$initial_rc" -ne 0 ]; then exit 32; fi

solution_sha=$(sha256sum /task132/solve.sh | awk '{print $1}')
solution_mode=$(stat -c '%a' /task132/solve.sh)
printf '%s\n' "$solution_sha" > /evidence/action.sha256.txt
printf '%s\n' "$solution_mode" > /evidence/action.mode.txt
printf 'TASK132_REFERENCE_SHA256=%s\n' "$solution_sha"
printf 'TASK132_REFERENCE_MODE=%s\n' "$solution_mode"
if [ "$solution_sha" != 'c586c1958360dfb080870e71d66135c5ee0af4b71f498fc5b2f2e49fc5a81fef' ] || \
   [ "$solution_mode" != '600' ]; then
  printf '%s\n' 'TASK132_REFERENCE_INPUT_STATUS=REJECTED'
  exit 33
fi

# The frozen reference file is intentionally mode 0600; bash reads it without
# changing the protected file or relaxing its permissions.
bash /task132/solve.sh > /evidence/action.stdout.txt 2> /evidence/action.stderr.txt
action_rc=$?
printf '%s\n' "$action_rc" > /evidence/action.returncode.txt
printf 'TASK132_REFERENCE_ACTION_RC=%s\n' "$action_rc"
if [ "$action_rc" -ne 0 ]; then exit 34; fi

PYTHONPATH=/task132-deps PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -S \
  /task132/task132_verifier_adapter.py \
  --phase reference \
  --test-file /tests/test_final_state.py \
  --evidence-dir /evidence \
  --reward-file /logs/verifier/reward.txt
adapter_rc=$?
printf '%s\n' "$adapter_rc" > /evidence/verifier_script.returncode.txt
printf 'TASK132_VERIFIER_ADAPTER_RC=%s\n' "$adapter_rc"
if [ -f /logs/verifier/reward.txt ]; then
  printf 'TASK132_VERIFIER_REWARD='
  tr -d '\r\n' < /logs/verifier/reward.txt
  printf '\n'
else
  printf '%s\n' 'TASK132_VERIFIER_REWARD=MISSING'
fi
exit "$adapter_rc"

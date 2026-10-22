#!/usr/bin/env bash
set +e
cd /home/user || exit 20
mkdir -p /logs/verifier /evidence

python3 /task128/task128_snapshot_initial_state.py \
  > /evidence/initial_snapshot.json 2> /evidence/initial_snapshot.stderr.txt
snapshot_rc=$?
printf 'TASK128_SNAPSHOT_RC=%s\n' "$snapshot_rc"
if [ "$snapshot_rc" -ne 0 ]; then exit 21; fi

PYTHONPATH=/task128-deps PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -S -m pytest \
  /task128/test_initial_state.py -v \
  > /evidence/initial_state.stdout.txt 2> /evidence/initial_state.stderr.txt
initial_rc=$?
printf '%s\n' "$initial_rc" > /evidence/initial_state.returncode.txt
printf 'TASK128_INITIAL_STATE_RC=%s\n' "$initial_rc"
if [ "$initial_rc" -ne 0 ]; then exit 22; fi

PYTHONPATH=/task128-deps PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -S \
  /task128/task128_verifier_adapter.py \
  --test-file /tests/test_final_state.py \
  --evidence-dir /evidence \
  --reward-file /logs/verifier/reward.txt
adapter_rc=$?
printf '%s\n' "$adapter_rc" > /evidence/verifier_script.returncode.txt
printf 'TASK128_VERIFIER_ADAPTER_RC=%s\n' "$adapter_rc"
if [ -f /logs/verifier/reward.txt ]; then
  printf 'TASK128_VERIFIER_REWARD='
  tr -d '\r\n' < /logs/verifier/reward.txt
  printf '\n'
else
  printf '%s\n' 'TASK128_VERIFIER_REWARD=MISSING'
fi
exit "$adapter_rc"

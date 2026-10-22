#!/usr/bin/env bash
set -u

phase="${1:-}"
case "$phase" in
  pristine|reference|reset-01|reset-02) ;;
  *) printf '%s\n' 'unknown synthetic phase' >&2; exit 90 ;;
esac

cd /home/user || exit 20
mkdir -p /logs/verifier /evidence

python3 /task130/task130_snapshot_initial_state.py \
  > /evidence/initial_snapshot.json 2> /evidence/initial_snapshot.stderr.txt
snapshot_rc=$?
printf '%s\n' "$snapshot_rc" > /evidence/initial_snapshot.returncode.txt
if [ "$snapshot_rc" -ne 0 ]; then exit 21; fi

if [[ "$phase" == reset-* ]]; then
  exit 0
fi

PYTHONPATH=/task130-deps PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -S -m pytest \
  /tests/test_initial_state.py -v \
  > /evidence/initial_state.stdout.txt 2> /evidence/initial_state.stderr.txt
initial_rc=$?
printf '%s\n' "$initial_rc" > /evidence/initial_state.returncode.txt
if [ "$initial_rc" -ne 0 ]; then exit 22; fi

if [ "$phase" == reference ]; then
  sha256sum /task130/solve.sh | awk '{print $1}' > /evidence/action.sha256.txt
  stat -c '%a' /task130/solve.sh > /evidence/action.mode.txt
  bash /task130/solve.sh > /evidence/action.stdout.txt 2> /evidence/action.stderr.txt
  action_rc=$?
  printf '%s\n' "$action_rc" > /evidence/action.returncode.txt
  if [ "$action_rc" -ne 0 ]; then exit 34; fi
fi

PYTHONPATH=/task130-deps PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -S \
  /task130/task130_verifier_adapter.py \
  --mode synthetic-e2e \
  --phase "$phase" \
  --test-file /tests/test_case.py \
  --evidence-dir /evidence \
  --reward-file /logs/verifier/reward.txt
adapter_rc=$?
printf '%s\n' "$adapter_rc" > /evidence/verifier_script.returncode.txt
exit "$adapter_rc"

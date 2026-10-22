#!/usr/bin/env bash
set +e
cd /home/user
printf '%s\n' 'TASK125_INITIAL_SNAPSHOT_BEGIN'
python3 /task125/snapshot_initial_state.py
snapshot_rc=$?
printf 'TASK125_INITIAL_SNAPSHOT_RC=%s\n' "$snapshot_rc"
if [ "$snapshot_rc" -ne 0 ]; then
  exit 21
fi

printf '%s\n' 'TASK125_INITIAL_STATE_TEST_BEGIN'
python3 -m pytest /task125/test_initial_state.py -v
initial_state_rc=$?
printf 'TASK125_INITIAL_STATE_TEST_RC=%s\n' "$initial_state_rc"
if [ "$initial_state_rc" -ne 0 ]; then
  exit 22
fi

printf '%s\n' 'TASK125_PRISTINE_VERIFIER_BEGIN'
bash /tests/test.sh > /evidence/verifier.stdout.txt 2> /evidence/verifier.stderr.txt
verifier_script_rc=$?
printf 'TASK125_VERIFIER_SCRIPT_RC=%s\n' "$verifier_script_rc"
if [ -f /logs/verifier/reward.txt ]; then
  printf 'TASK125_VERIFIER_REWARD='
  tr -d '\n' < /logs/verifier/reward.txt
  printf '\n'
else
  printf '%s\n' 'TASK125_VERIFIER_REWARD=MISSING'
fi

if [ "$verifier_script_rc" -ne 0 ] || \
   ! grep -Eq '^=+ 4 failed in .* =+$' /evidence/verifier.stdout.txt || \
   [ "$(tr -d '\r\n' < /logs/verifier/reward.txt 2>/dev/null)" != "0" ]; then
  printf '%s\n' 'TASK125_PRISTINE_VERIFIER_STATUS=NOT_QUALIFIED'
  exit 23
fi
printf '%s\n' 'TASK125_PRISTINE_VERIFIER_STATUS=EXPECTED_NEGATIVE_CONFIRMED'
exit 0

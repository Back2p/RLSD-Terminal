#!/usr/bin/env bash
set +e
cd /home/user
/task125/solve.sh > /evidence/action.stdout.txt 2> /evidence/action.stderr.txt
action_rc=$?
printf '%s\n' "$action_rc" > /evidence/action.returncode.txt
printf 'TASK125_REFERENCE_ACTION_RC=%s\n' "$action_rc"
if [ "$action_rc" -ne 0 ]; then
  exit 31
fi

bash /tests/test.sh > /evidence/verifier.stdout.txt 2> /evidence/verifier.stderr.txt
verifier_script_rc=$?
printf '%s\n' "$verifier_script_rc" > /evidence/verifier-script.returncode.txt
printf 'TASK125_VERIFIER_SCRIPT_RC=%s\n' "$verifier_script_rc"
if [ -f /logs/verifier/reward.txt ]; then
  printf 'TASK125_VERIFIER_REWARD='
  tr -d '\n' < /logs/verifier/reward.txt
  printf '\n'
else
  printf '%s\n' 'TASK125_VERIFIER_REWARD=MISSING'
fi

if [ "$verifier_script_rc" -ne 0 ] || \
   ! grep -Eq '^=+ 4 passed(, [0-9]+ warnings?)? in .* =+$' /evidence/verifier.stdout.txt || \
   [ "$(tr -d '\r\n' < /logs/verifier/reward.txt 2>/dev/null)" != "1" ]; then
  printf '%s\n' 'TASK125_REFERENCE_VERIFIER_STATUS=NOT_QUALIFIED'
  exit 32
fi
printf '%s\n' 'TASK125_REFERENCE_VERIFIER_STATUS=EXPECTED_POSITIVE_CONFIRMED'
exit 0

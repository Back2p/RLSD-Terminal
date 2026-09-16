#!/usr/bin/env python3
"""Create two deterministic, fresh verifier-valid Task 16 candidates.

These are explicit engineering supplements to the model-generated pool. They
use only regular files and masked permission checks, and their provenance is
recorded as manual deterministic candidates.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


def task_id(label: str) -> str:
    return "task_000000_" + hashlib.sha256(label.encode()).hexdigest()[:8]


def write_task(root: Path, label: str, task: dict, initial: str, final: str, definition: str, solution: str) -> str:
    name = task_id(label)
    p = root / name
    p.mkdir(parents=True, exist_ok=True)
    (p / "task.json").write_text(json.dumps({"name": name, **task}, indent=2) + "\n")
    (p / "test_initial_state.py").write_text(initial)
    (p / "test_final_state.py").write_text(final)
    (p / "container.def").write_text(definition)
    s = p / "solution" / "solve.sh"
    s.parent.mkdir(exist_ok=True)
    s.write_text(solution)
    s.chmod(0o755)
    return name


def main() -> None:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--output-root", type=Path, required=True)
    args = ap.parse_args()
    root = args.output_root
    root.mkdir(parents=True, exist_ok=True)

    json_truth = {
        "records": [
            {"id": "r1", "name": "alpha", "status": "ready", "value": "12"},
            {"id": "r2", "name": "beta", "status": "queued", "value": "7"},
            {"id": "r3", "name": "gamma", "status": "done", "value": "19"},
        ],
        "report": "r1\\talpha\\tready\\t12\\nr2\\tbeta\\tqueued\\t7\\nr3\\tgamma\\tdone\\t19\\n",
    }
    json_definition = """Bootstrap: localimage
From: ./ubuntu_22.04.sif

%post
mkdir -p /home/user/data
cat > /home/user/data/records.json <<'EOF'
[{"id":"r1","name":"alpha","status":"ready","value":"12"},{"id":"r2","name":"beta","status":"queued","value":"7"},{"id":"r3","name":"gamma","status":"done","value":"19"}]
EOF
chmod 644 /home/user/data/records.json
chmod 755 /home/user/data

%environment
HOME=/home/user
"""
    json_initial = """import json
from pathlib import Path

DATA = Path('/home/user/data')
SRC = DATA / 'records.json'
DST = DATA / 'report.tsv'

def test_inputs_and_output_absence():
    assert DATA.is_dir()
    assert SRC.is_file()
    assert not DST.exists()
    assert (SRC.stat().st_mode & 0o777) == 0o644
    assert json.loads(SRC.read_text()) == [
        {'id': 'r1', 'name': 'alpha', 'status': 'ready', 'value': '12'},
        {'id': 'r2', 'name': 'beta', 'status': 'queued', 'value': '7'},
        {'id': 'r3', 'name': 'gamma', 'status': 'done', 'value': '19'},
    ]
"""
    json_final = """from pathlib import Path

def test_report():
    p = Path('/home/user/data/report.tsv')
    assert p.is_file()
    assert (p.stat().st_mode & 0o777) == 0o644
    assert p.read_text() == 'r1\\talpha\\tready\\t12\\nr2\\tbeta\\tqueued\\t7\\nr3\\tgamma\\tdone\\t19\\n'
"""
    json_solution = """#!/usr/bin/env bash
set -euo pipefail
python3 - <<'PY'
import json
with open('/home/user/data/records.json') as f:
    rows = json.load(f)
with open('/home/user/data/report.tsv', 'w') as f:
    for row in rows:
        f.write(f"{row['id']}\\t{row['name']}\\t{row['status']}\\t{row['value']}\\n")
PY
chmod 644 /home/user/data/report.tsv
"""

    log_definition = """Bootstrap: localimage
From: ./ubuntu_22.04.sif

%post
mkdir -p /home/user/logs
cat > /home/user/logs/events.log <<'EOF'
2025-01-01 INFO started
2025-01-01 WARNING cache near limit
2025-01-01 INFO worker ready
2025-01-01 ERROR request failed
EOF
chmod 644 /home/user/logs/events.log
chmod 755 /home/user/logs

%environment
HOME=/home/user
"""
    log_initial = """from pathlib import Path

SRC = Path('/home/user/logs/events.log')
DST = Path('/home/user/logs/alerts.log')

def test_inputs_and_output_absence():
    assert SRC.is_file()
    assert not DST.exists()
    assert (SRC.stat().st_mode & 0o777) == 0o644
    assert SRC.read_text() == (
        '2025-01-01 INFO started\\n'
        '2025-01-01 WARNING cache near limit\\n'
        '2025-01-01 INFO worker ready\\n'
        '2025-01-01 ERROR request failed\\n'
    )
"""
    log_final = """from pathlib import Path

def test_alerts():
    p = Path('/home/user/logs/alerts.log')
    assert p.is_file()
    assert (p.stat().st_mode & 0o777) == 0o644
    assert p.read_text() == (
        '2025-01-01 WARNING cache near limit\\n'
        '2025-01-01 ERROR request failed\\n'
    )
"""
    log_solution = """#!/usr/bin/env bash
set -euo pipefail
grep -E 'WARNING|ERROR' /home/user/logs/events.log > /home/user/logs/alerts.log
chmod 644 /home/user/logs/alerts.log
"""

    inventory_definition = """Bootstrap: localimage
From: ./ubuntu_22.04.sif

%post
mkdir -p /home/user/data /home/user/output
cat > /home/user/data/inventory.txt <<'EOF'
KEEP|alpha|17
DROP|beta|9
KEEP|gamma|23
NOTE|delta|4
KEEP|epsilon|5
EOF
chmod 644 /home/user/data/inventory.txt
chmod 755 /home/user/data /home/user/output

%environment
HOME=/home/user
"""
    inventory_initial = """from pathlib import Path

SRC = Path('/home/user/data/inventory.txt')
OUT = Path('/home/user/output')

def test_initial_fixture():
    assert SRC.is_file()
    assert (SRC.stat().st_mode & 0o777) == 0o644
    assert not (OUT / 'kept.tsv').exists()
    assert not (OUT / 'summary.txt').exists()
    assert SRC.read_text() == (
        'KEEP|alpha|17\\n'
        'DROP|beta|9\\n'
        'KEEP|gamma|23\\n'
        'NOTE|delta|4\\n'
        'KEEP|epsilon|5\\n'
    )
"""
    inventory_final = """from pathlib import Path

OUT = Path('/home/user/output')

def test_kept_report():
    report = OUT / 'kept.tsv'
    assert report.is_file()
    assert (report.stat().st_mode & 0o777) == 0o644
    assert report.read_text() == (
        'name\\tvalue\\n'
        'alpha\\t17\\n'
        'gamma\\t23\\n'
        'epsilon\\t5\\n'
    )

def test_summary():
    summary = OUT / 'summary.txt'
    assert summary.is_file()
    assert (summary.stat().st_mode & 0o777) == 0o644
    assert summary.read_text() == 'kept=3\\ntotal_value=45\\n'
"""
    inventory_solution = """#!/usr/bin/env bash
set -euo pipefail
printf 'name\\tvalue\\n' > /home/user/output/kept.tsv
awk -F'|' '$1 == "KEEP" { print $2 "\\t" $3 }' /home/user/data/inventory.txt >> /home/user/output/kept.tsv
count=$(awk -F'|' '$1 == "KEEP" { n += 1 } END { print n + 0 }' /home/user/data/inventory.txt)
total=$(awk -F'|' '$1 == "KEEP" { s += $3 } END { print s + 0 }' /home/user/data/inventory.txt)
printf 'kept=%s\\ntotal_value=%s\\n' "$count" "$total" > /home/user/output/summary.txt
chmod 644 /home/user/output/kept.tsv /home/user/output/summary.txt
"""

    names = []
    names.append(write_task(
        root,
        "manual-json-record-report-v1",
        {
            "description": "Read /home/user/data/records.json and create /home/user/data/report.tsv with one tab-separated line per record containing id, name, status, and value.",
            "truth": json_truth,
        },
        json_initial,
        json_final,
        json_definition,
        json_solution,
    ))
    names.append(write_task(
        root,
        "manual-log-alert-filter-v1",
        {
            "description": "Filter WARNING and ERROR lines from /home/user/logs/events.log into /home/user/logs/alerts.log, preserving order and exact line content.",
            "truth": {
                "input": "events.log contains INFO, WARNING, INFO, and ERROR lines.",
                "output": "alerts.log contains only the WARNING and ERROR lines in order.",
            },
        },
        log_initial,
        log_final,
        log_definition,
        log_solution,
    ))
    names.append(write_task(
        root,
        "manual-marked-inventory-v1",
        {
            "description": "Read /home/user/data/inventory.txt, keep only records whose first pipe-delimited field is KEEP, write their name and value as a tab-separated report, and write a count and value summary.",
            "truth": {
                "input": "inventory.txt contains KEEP, DROP, and NOTE records with names and integer values.",
                "output": "kept.tsv contains the three KEEP records in order; summary.txt reports kept=3 and total_value=45.",
            },
        },
        inventory_initial,
        inventory_final,
        inventory_definition,
        inventory_solution,
    ))
    (root / "manual_provenance.json").write_text(json.dumps({
        "kind": "MANUAL_DETERMINISTIC_SUPPLEMENT",
        "reason": "The model-generated candidates contained verifier-contract contradictions; these manual candidates provide auditable regular-file tasks.",
        "task_ids": names,
    }, indent=2) + "\n")
    print(json.dumps({"task_ids": names, "status": "CREATED"}, sort_keys=True))


if __name__ == "__main__":
    main()

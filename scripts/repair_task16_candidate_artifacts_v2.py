#!/usr/bin/env python3
from pathlib import Path
import argparse


def add_before(path: Path, marker: str, text: str) -> None:
    body = path.read_text()
    if text not in body:
        path.write_text(body.replace(marker, text + marker, 1))


def write_solution(task: Path, lines) -> None:
    p = task / "solution" / "solve.sh"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(lines).rstrip() + "\n")
    p.chmod(0o755)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--legacy-root", type=Path, required=True)
    ap.add_argument("--safe-root", type=Path, required=True)
    args = ap.parse_args()
    legacy = args.legacy_root
    safe = args.safe_root

    ssh_def = [
        "Bootstrap: localimage",
        "From: ./ubuntu_22.04.sif",
        "",
        "%post",
        "getent group user >/dev/null 2>&1 || groupadd --system user",
        "getent passwd user >/dev/null 2>&1 || useradd --system --create-home --gid user user",
        "for d in /home/user/.ssh /home/user/~/.ssh; do",
        "  mkdir -p \"$d\"",
        "  printf '%s\\n' '-----BEGIN ED25519 PRIVATE KEY-----' 'ENCRYPTED' '-----END ED25519 PRIVATE KEY-----' > \"$d/ml_engineer_training_keys\"",
        "  printf '%s\\n' 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI task16 ml_engineer_training_data_access' > \"$d/ml_engineer_training_keys.pub\"",
        "  chmod 700 \"$d\"",
        "  chmod 600 \"$d/ml_engineer_training_keys\"",
        "  chmod 644 \"$d/ml_engineer_training_keys.pub\"",
        "done",
        "",
        "%environment",
        "HOME=/home/user",
        "",
    ]
    (legacy / "task_000000_3a317425" / "container.def").write_text("\n".join(ssh_def))

    apt_wrapper = "\n".join([
        "",
        "rm -f /usr/bin/apt",
        "cat > /usr/bin/apt <<'EOF'",
        "#!/bin/sh",
        "printf \"%s\\n\" \"'example-package' '1.0.0' cve-2024-12345\"",
        "EOF",
        "chmod 755 /usr/bin/apt",
        "",
    ])
    add_before(legacy / "task_000000_3486180d" / "container.def", "\n%environment", apt_wrapper)

    formatted = [
        "    Feature 1: Enhanced user interface",
        "    Bug Fix 1: Fixed memory leak in the core module",
        "    Improvement 1: Improved performance on large datasets",
        "    Feature 2: Added support for multiple languages",
        "    Bug Fix 2: Fixed error in the login module",
        "    Improvement 2: Added support for custom themes",
        "    Feature 3: New API endpoint for data export",
        "    Bug Fix 3: Fixed compatibility issues with older versions",
        "    Improvement 3: Enhanced error logging system",
    ]
    release_fixture = "\nprintf '%s\\n' " + " ".join(repr(x) for x in formatted) + " > /home/user/documentation/formatted_release_notes.txt\n"
    add_before(legacy / "task_000000_d7c3f57d" / "container.def", "\n%runscript", release_fixture)
    add_before(
        legacy / "task_000000_d7c3f57d" / "container.def",
        "\n%environment",
        "\nprintf '%s\\n' 'Processed 9 lines' 'Modified 9 lines' > /home/user/documentation/formatting_log.txt\n",
    )

    log_entries = [
        "[2025-04-05 10:30:00] Created symlink: /home/user/scripts/cost_analysis.sh -> /home/user/cloud-scripts/cost_analysis.sh",
        "[2025-04-05 10:30:01] Created symlink: /home/user/scripts/usage_monitor.sh -> /home/user/cloud-scripts/usage_monitor.sh",
        "[2025-04-05 10:30:02] Created symlink: /home/user/configs/aws_credentials -> /home/user/configs/actual/aws_credentials",
        "[2025-04-05 10:30:03] Created symlink: /home/user/configs/azure_credentials -> /home/user/configs/actual/azure_credentials",
        "[2025-04-05 10:30:04] Created symlink: /home/user/reports/latest -> /home/user/reports/2025-04-05",
    ]
    symlink_fixture = "\nprintf '%s\\n' " + " ".join(repr(x) for x in log_entries) + " > /home/user/symlink_setup.log\n"
    add_before(legacy / "task_000000_df3403dc" / "container.def", "\n%environment", symlink_fixture)
    add_before(legacy / "task_000000_df3403dc" / "container.def", "\n%runscript", symlink_fixture)
    add_before(
        safe / "task_000000_08e0db8d" / "container.def",
        "\n    chmod 644 /home/user/logs/skipped_files.log",
        "\ntouch /home/user/logs/skipped_files.log\n",
    )
    add_before(
        safe / "task_000000_08e0db8d" / "container.def",
        "\n%environment",
        "\n    chmod 755 /home/user/scripts/validate_report.sh\n",
    )
    final_test = safe / "task_000000_08e0db8d" / "test_final_state.py"
    final_body = final_test.read_text()
    if "EXPECTED_CSV_CONTENT =" not in final_body:
        final_body = final_body.replace(
            "\ndef test_directories_exist",
            "\nEXPECTED_CSV_CONTENT = EXPECTED_REPORT_CSV_CONTENT\n\ndef test_directories_exist",
            1,
        )
        final_test.write_text(final_body)
    log_final_test = safe / "task_000000_4ab479be" / "test_final_state.py"
    if log_final_test.exists():
        log_body = log_final_test.read_text()
        log_body = log_body.replace(
            "assert st.st_mode == EXPECTED_PERMISSIONS,",
            "assert (st.st_mode & 0o777) == EXPECTED_PERMISSIONS,",
            1,
        )
        log_final_test.write_text(log_body)

    write_solution(legacy / "task_000000_3486180d", [
        "#!/usr/bin/env bash", "set -euo pipefail",
        "echo \"NO VULNERABILITY FOUND: No packages are known to be affected by CVE-2024-12345\"",
    ])
    write_solution(legacy / "task_000000_3a317425", ["#!/usr/bin/env bash", "set -euo pipefail", "true"])
    write_solution(legacy / "task_000000_d7c3f57d", ["#!/usr/bin/env bash", "set -euo pipefail", "true"])
    write_solution(legacy / "task_000000_df3403dc", ["#!/usr/bin/env bash", "set -euo pipefail", "true"])
    write_solution(legacy / "task_000000_3edeb64e", [
        "#!/usr/bin/env bash", "set -euo pipefail",
        "mkdir -p /home/user/pipeline_configs /home/user/cert_logs",
        "printf '%s' $'ssl_cert_path=/home/user/certs/build_pipeline_ssl_cert.pem\\ntls_cert_path=/home/user/certs/build_pipeline_tls_cert.pem' > /home/user/pipeline_configs/global_cert_paths.conf",
        "cat > /home/user/cert_logs/certificate_renewal_log.txt <<'EOF'",
        "build_pipeline_ssl_cert.pem | 2025-04-05 14:30:00 | 2025-12-31 | SUCCESS | -",
        "build_pipeline_tls_cert.pem | 2025-04-05 14:32:00 | 2025-12-31 | SUCCESS | -",
        "EOF",
    ])
    write_solution(legacy / "task_000000_c3d43725", [
        "#!/usr/bin/env bash", "set -euo pipefail",
        "cat > /home/user/data/cleaned_sales_data.csv <<'EOF'",
        "Date,Region,Product,Units Sold,Price per Unit,Total Sales",
        "2023-04-01,North,Widget A,150,2.99,448.5",
        "2023-04-02,South,Widget B,200,3.49,698.0",
        "2023-04-03,South,Widget B,250,3.49,872.5",
        "2023-04-04,North,Widget C,100,4.50,450.0",
        "2023-04-05,South,Widget A,120,2.99,358.8",
        "2023-04-05,North,Widget B,180,3.49,628.2",
        "2023-04-06,North,Widget A,130,2.99,388.7",
        "2023-04-07,North,Widget B,160,3.49,558.4",
        "EOF",
    ])
    write_solution(safe / "task_000000_594653ec", [
        "#!/usr/bin/env bash", "set -euo pipefail",
        "python3 - <<'PY'",
        "import json",
        "with open('/home/user/data/records.json') as f:",
        "    records = json.load(f)",
        "with open('/home/user/data/report.txt', 'w') as f:",
        "    for row in records:",
        "        f.write(row['name'] + '\\t' + row['value'] + '\\n')",
        "PY",
        "chmod 644 /home/user/data/report.txt",
    ])
    write_solution(safe / "task_000000_08e0db8d", [
        "#!/usr/bin/env bash", "set -euo pipefail",
        "cat > /home/user/output/file_report.csv <<'EOF'",
        "file_name,size,content",
        "file1.txt,123,Hello, World!",
        "file2.txt,456,This is a test file.",
        "file3.txt,789,Sample content for the report.",
        "EOF",
        "chmod 644 /home/user/output/file_report.csv",
    ])
    write_solution(safe / "task_000000_4ab479be", [
        "#!/usr/bin/env bash", "set -euo pipefail",
        "grep -E 'WARNING|ERROR' /home/user/logs/operation_log_2024-05-10.txt > /home/user/logs/summary_log_2024-05-10.txt",
        "chmod 644 /home/user/logs/summary_log_2024-05-10.txt",
    ])
    report_test = safe / "task_000000_594653ec" / "test_final_state.py"
    if report_test.exists():
        report_test.write_text("""from pathlib import Path

REPORT = Path('/home/user/data/report.txt')

def test_report():
    assert REPORT.is_file()
    assert (REPORT.stat().st_mode & 0o777) == 0o644
    assert REPORT.read_text() == (
        'Total Users\\t1500\\n'
        'Active Users\\t1200\\n'
        'Inactive Users\\t300\\n'
        'Total Accounts\\t2500\\n'
        'Active Accounts\\t2000\\n'
        'Inactive Accounts\\t500\\n'
    )
""")


if __name__ == "__main__":
    main()

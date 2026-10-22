from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import task137_semantics as semantics


class Task137StaticAnalyzerGuardTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, name: str, body: str) -> Path:
        path = self.root / name
        path.write_text(body, encoding="utf-8")
        return path

    def test_os_access_static_modes_are_bound_to_path(self) -> None:
        verifier = self.write("test_final_state.py", """import os
from pathlib import Path
TARGET = Path('/home/user/docs/venv')
def test_permissions_reasonable():
    assert os.access(TARGET, os.R_OK | os.X_OK)
""")
        result = semantics.audit_test_semantics(verifier, None)
        case = result["cases"][0]
        self.assertEqual(result["coverage_status"], "STATIC_VERIFIER_ACCESS_COMPLETE_REFERENCE_NOT_MOUNTED")
        self.assertEqual(case["unresolved_file_accesses"], [])
        self.assertEqual(case["observed_path_sha256"], [semantics.sha256_text("/home/user/docs/venv")])

    def test_dynamic_os_access_mode_remains_unresolved(self) -> None:
        verifier = self.write("test_final_state.py", """import os
TARGET = '/home/user/docs/venv'
def test_permissions_reasonable(mode):
    assert os.access(TARGET, mode)
""")
        result = semantics.audit_test_semantics(verifier, None)
        unresolved = result["cases"][0]["unresolved_file_accesses"]
        self.assertEqual(len(unresolved), 1)
        self.assertEqual(unresolved[0]["operation"], "dynamic:os.access-mode")

    def test_string_predicate_literal_is_not_a_path(self) -> None:
        verifier = self.write("test_final_state.py", """from pathlib import Path
CFG = Path('/home/user/docs/venv/pyvenv.cfg')
def test_cfg():
    assert CFG.read_text().startswith('home = /usr')
""")
        result = semantics.audit_test_semantics(verifier, None)
        case = result["cases"][0]
        self.assertEqual(case["unresolved_file_accesses"], [])
        self.assertEqual(case["observed_path_sha256"], [semantics.sha256_text("/home/user/docs/venv/pyvenv.cfg")])

    def test_exact_venv_command_enumerates_only_inspected_artifacts(self) -> None:
        reference = self.write("solve.sh", """#!/bin/bash
python3 -m venv /home/user/docs/venv
""")
        result = semantics.audit_reference_writes(reference)
        self.assertEqual(result["unresolved"], [])
        self.assertEqual(
            {item["path_sha256"] for item in result["writes"]},
            {
                semantics.sha256_text("/home/user/docs/venv"),
                semantics.sha256_text("/home/user/docs/venv/bin"),
                semantics.sha256_text("/home/user/docs/venv/bin/activate"),
                semantics.sha256_text("/home/user/docs/venv/pyvenv.cfg"),
                semantics.sha256_text("/home/user/docs/venv/bin/python"),
            },
        )

    def test_python_command_with_flags_or_dynamic_target_is_not_guessed(self) -> None:
        for command in (
            "python3 -m venv --system-site-packages /home/user/docs/venv",
            "python3 -m venv \"$TARGET\"",
            "python3 -c 'do_something()'",
        ):
            with self.subTest(command=command):
                reference = self.write("solve.sh", command + "\n")
                result = semantics.audit_reference_writes(reference)
                self.assertTrue(result["unresolved"], command)

    def test_reference_venv_parser_does_not_accept_non_task_paths(self) -> None:
        reference = self.write("solve.sh", "python3 -m venv /tmp/other\n")
        result = semantics.audit_reference_writes(reference)
        self.assertEqual(result["writes"], [])
        self.assertTrue(result["unresolved"])

    def test_access_site_inventory_binds_helper_call_frame(self) -> None:
        verifier = self.write("test_final_state.py", """from pathlib import Path
STATUS = Path('/home/user/docs/status.log')
def _read_status(path):
    return path.read_bytes()
def test_status():
    return _read_status(STATUS)
""")
        sites = semantics.access_site_inventory(verifier)
        case_id = semantics.sha256_text("test_final_state::test_status")
        self.assertEqual(len(sites[case_id]), 1)
        self.assertEqual(sites[case_id][0]["line"], 4)
        self.assertEqual(sites[case_id][0]["operation"], "read_bytes")
        self.assertEqual(sites[case_id][0]["path_sha256"],
                         semantics.sha256_text("/home/user/docs/status.log"))
        self.assertEqual(sites[case_id][0]["function"], "_read_status")
        self.assertEqual(len(sites[case_id][0]["call_sha256"]), 64)


if __name__ == "__main__":
    unittest.main()

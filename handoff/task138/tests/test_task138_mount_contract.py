from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


REPO_ROOT = Path(__file__).resolve().parents[3]
RUNTIME = REPO_ROOT / "handoff/task137/runtime"
if str(RUNTIME) not in sys.path:
    sys.path.insert(0, str(RUNTIME))

import task137_policy as policy
import task137_runner as runner
import task137_semantics as semantics
import task137_verifier_adapter as adapter


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Task138MountContractTests(unittest.TestCase):
    def test_pristine_source_check_command_uses_production_mount_builder_without_reference(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = {}
            for name in ("runtime", "tests", "pytest_deps", "pytest_compat", "reference"):
                path = root / name
                path.mkdir()
                paths[name] = str(path)
            evidence, logs = root / "evidence", root / "logs"
            evidence.mkdir(); logs.mkdir()
            config = {"ordered_index": 135, "task_id": "task_000000_77c55706",
                      "container_identity": {"uid": 0, "gid": 0, "home": "/home/user"}}
            with patch.object(runner, "_docker_name", return_value="task137-i135-abcdef12-source-pristine"):
                argv, _name = runner._docker_command(
                    config=config, image_id="sha256:" + "a" * 64, paths=paths,
                    evidence=evidence, logs=logs, phase="pristine", owner="task137-owner-abcdef12",
                    source_check_only=True,
                )
            rendered = " ".join(argv)
            self.assertIn("--source-check-only", rendered)
            self.assertIn("/task137/task137_verifier_adapter.py", rendered)
            self.assertNotIn("dst=/task137-reference", rendered)
            self.assertIn("--read-only", argv)
            self.assertIn("--network=none", argv)

    def test_reference_source_check_uses_same_builder_with_read_only_reference(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = {}
            for name in ("runtime", "tests", "pytest_deps", "pytest_compat", "reference"):
                path = root / name
                path.mkdir()
                paths[name] = str(path)
            evidence, logs = root / "evidence", root / "logs"
            evidence.mkdir(); logs.mkdir()
            config = {"ordered_index": 135, "task_id": "task_000000_77c55706",
                      "container_identity": {"uid": 0, "gid": 0, "home": "/home/user"}}
            with patch.object(runner, "_docker_name", return_value="task137-i135-abcdef12-source-reference"):
                argv, _name = runner._docker_command(
                    config=config, image_id="sha256:" + "a" * 64, paths=paths,
                    evidence=evidence, logs=logs, phase="reference", owner="task137-owner-abcdef12",
                    source_check_only=True,
                )
            mounts = [arg for arg in argv if "dst=/task137-reference" in arg]
            self.assertEqual(len(mounts), 1)
            self.assertTrue(mounts[0].endswith(",readonly"))
            self.assertIn("--source-check-only", " ".join(argv))

    def test_generic_assembly_probe_does_not_mount_reference(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = {}
            for name in ("runtime", "tests", "pytest_deps", "pytest_compat", "reference"):
                path = root / name
                path.mkdir()
                paths[name] = str(path)
            evidence, logs = root / "evidence", root / "logs"
            evidence.mkdir(); logs.mkdir()
            config = {"ordered_index": 135, "task_id": "task_000000_77c55706",
                      "container_identity": {"uid": 0, "gid": 0, "home": "/home/user"}}
            with patch.object(runner, "_docker_name", return_value="task137-i135-abcdef12-assembly-probe"):
                argv, _name = runner._docker_command(
                    config=config, image_id="sha256:" + "a" * 64, paths=paths,
                    evidence=evidence, logs=logs, phase="probe", owner="task137-owner-abcdef12",
                    readonly_probe=True,
                )
            self.assertNotIn("dst=/task137-reference", " ".join(argv))
            self.assertIn("task137_assembly_probe.py", " ".join(argv))

    def test_container_name_uses_owner_hex_token_before_phase_suffix(self):
        owner = "task138-index135-20261023T120000Z-6f9bebccf1-acde1234-pristine"
        with patch.object(runner, "RUN_SLUG", "task138"), \
             patch.object(runner.subprocess, "run", return_value=type(
                 "Result", (), {"returncode": 0, "stdout": ""}
             )()):
            name = runner._docker_name(135, owner, "source-pristine")
        self.assertEqual(name, "task138-i135-acde1234-source-pristine")

    def test_synthetic_source_validation_is_phase_aware_and_does_not_open_reference_in_pristine(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            verifier = root / "test_final_state.py"
            verifier.write_text("def test_one():\n    assert True\n", encoding="utf-8")
            reference = root / "solve.sh"
            reference.write_text("#!/bin/bash\ntrue\n", encoding="utf-8")
            case_id = semantics._test_functions(
                __import__("ast").parse(verifier.read_text()), verifier.name
            )[0][2]
            sites = policy.assertion_inventory(verifier)
            config = {
                "synthetic_only": True,
                "verifier": {"sha256": policy.sha256_file(verifier)},
                "reference": {"sha256": policy.sha256_file(reference)},
                "semantic_audit": {"policy": {"verifier_cases": [{
                    "case_id_sha256": case_id,
                    "assertion_sites": [{"line": line, "sha256": digest}
                                        for line, digest in sites[case_id].items()],
                }]}}
            }
            pristine = policy.validate_runtime_verifier_source(
                config, verifier, phase="pristine", reference_path=None
            )
            self.assertTrue(pristine["status"] == "PASS")
            self.assertFalse(pristine["reference_source_read"])
            with self.assertRaisesRegex(policy.Task137PolicyError, "phase contract"):
                policy.validate_runtime_verifier_source(
                    config, verifier, phase="pristine", reference_path=reference
                )
            reference_result = policy.validate_runtime_verifier_source(
                config, verifier, phase="reference", reference_path=reference
            )
            self.assertTrue(reference_result["reference_source_read"])
            with self.assertRaisesRegex(policy.Task137PolicyError, "phase contract"):
                policy.validate_runtime_verifier_source(
                    config, verifier, phase="reference", reference_path=None
                )

    def test_formal_source_validation_reports_phase_specific_reference_read(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            verifier = root / "test_final_state.py"
            verifier.write_text("def test_one():\n    assert True\n", encoding="utf-8")
            reference = root / "solve.sh"
            reference.write_text("#!/bin/bash\ntrue\n", encoding="utf-8")
            case_id = semantics._test_functions(
                __import__("ast").parse(verifier.read_text()), verifier.name
            )[0][2]
            sites = policy.assertion_inventory(verifier)
            verifier_sha = policy.sha256_file(verifier)
            case_record = {
                "case_id_sha256": case_id,
                "assertion_sites": [{"line": line, "sha256": digest}
                                    for line, digest in sites[case_id].items()],
            }
            frozen_policy = {"verifier": {"sha256": verifier_sha, "cases": [case_record]}}
            semantic_audit = {
                "policy": frozen_policy,
                "policy_v1": {}, "policy_evidence_v1": {}, "policy_evidence": {},
                "policy_v1_sha256": "1" * 64, "policy_evidence_v1_sha256": "2" * 64,
                "policy_evidence_sha256": "3" * 64, "source_recheck": {},
                "source_recheck_sha256": "4" * 64, "source_recheck_code_sha256": "5" * 64,
            }
            config = {"semantic_audit": semantic_audit,
                      "runtime_path_bindings": {"expected": "binding"}}
            span = {"status": "EXACT_SOURCE_SHA_AND_FINE_GRAINED_BINDINGS"}
            for phase, reference_path, expected_read in (
                ("pristine", None, False), ("reference", reference, True),
            ):
                with self.subTest(phase=phase), \
                     patch.object(policy, "validate_runtime_policy_artifacts", return_value={}), \
                     patch.object(policy, "runtime_path_bindings", return_value=config["runtime_path_bindings"]), \
                     patch.object(policy, "validate_task137_runtime_sources", return_value={
                         "status": "PASS", "reference_source_read": expected_read,
                         "source_span_validation": span,
                     }):
                    result = policy.validate_runtime_verifier_source(
                        config, verifier, phase=phase, reference_path=reference_path
                    )
                self.assertEqual(result["reference_source_read"], expected_read)
                self.assertEqual(result["case_count"], 1)

    def test_pristine_mount_is_absent_and_reference_mount_must_be_read_only(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            absent = root / "absent"
            config = {"reference": {"sha256": "0" * 64, "mode_octal": "444"}}
            with patch.object(adapter.os.path, "lexists", return_value=False), \
                 patch.object(adapter, "_mount_record", return_value=None):
                result = adapter.validate_reference_mount_contract(
                    "pristine", config, reference_root=absent
                )
            self.assertFalse(result["reference_mounted"])

            reference_root = root / "reference"
            reference_root.mkdir()
            script = reference_root / "solve.sh"
            contents = b"#!/bin/bash\ntrue\n"
            script.write_bytes(contents)
            script.chmod(0o444)
            config["reference"] = {"sha256": sha256_bytes(contents), "mode_octal": "444"}
            with patch.object(adapter, "_mount_record", return_value={
                "mountpoint": str(reference_root), "read_only": True, "read_write": False,
            }):
                result = adapter.validate_reference_mount_contract(
                    "reference", config, reference_root=reference_root
                )
            self.assertTrue(result["reference_mounted"])
            self.assertTrue(result["mount_read_only"])
            with patch.object(adapter, "_mount_record", return_value={
                "mountpoint": str(reference_root), "read_only": False, "read_write": True,
            }), self.assertRaisesRegex(RuntimeError, "read-only"):
                adapter.validate_reference_mount_contract(
                    "reference", config, reference_root=reference_root
                )

    def test_mountinfo_uses_mountpoint_flags_not_underlying_superblock_flags(self):
        mountinfo = (
            "41 25 0:47 / /task137-reference ro,relatime - ext4 /dev/sda1 rw,errors=remount-ro\n"
        )
        with patch.object(adapter.Path, "read_text", return_value=mountinfo):
            record = adapter._mount_record(Path("/task137-reference"))
        self.assertEqual(record, {
            "mountpoint": "/task137-reference", "read_only": True, "read_write": False,
        })

    def test_formal_policy_mounts_are_bound_to_embedded_and_on_disk_identities(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            semantic = {
                "policy_v1": {"schema": "v1"},
                "policy_evidence_v1": {"schema": "v1-evidence"},
                "policy": {"schema": "v2"},
                "policy_evidence": {"schema": "v2-evidence"},
                "source_recheck": {"schema": "source-recheck"},
            }
            payloads = {
                "TASK135_INDEX135_FROZEN_POLICY.json": semantic["policy_v1"],
                "TASK135_STATIC_COVERAGE_EVIDENCE.json": semantic["policy_evidence_v1"],
                "TASK137_INDEX135_SEMANTIC_POLICY_V2.json": semantic["policy"],
                "TASK137_STATIC_COVERAGE_EVIDENCE_V2.json": semantic["policy_evidence"],
                "TASK137_SOURCE_HASH_RECHECK.json": semantic["source_recheck"],
                "task137_source_hash_recheck.py": None,
            }
            digest_fields = {
                "TASK135_INDEX135_FROZEN_POLICY.json": "policy_v1_sha256",
                "TASK135_STATIC_COVERAGE_EVIDENCE.json": "policy_evidence_v1_sha256",
                "TASK137_INDEX135_SEMANTIC_POLICY_V2.json": "policy_sha256",
                "TASK137_STATIC_COVERAGE_EVIDENCE_V2.json": "policy_evidence_sha256",
                "TASK137_SOURCE_HASH_RECHECK.json": "source_recheck_sha256",
                "task137_source_hash_recheck.py": "source_recheck_code_sha256",
            }
            for name, value in payloads.items():
                data = (json.dumps(value, ensure_ascii=False, sort_keys=True,
                                   indent=2).encode()
                        if value is not None else b"# checker\n")
                (root / name).write_bytes(data)
                semantic[digest_fields[name]] = sha256_bytes(data)
            config = {"semantic_audit": semantic}
            result = policy.validate_runtime_policy_artifacts(config, root)
            self.assertEqual(set(result), set(payloads))
            original_policy = semantic["policy"]
            semantic["policy"] = {"schema": "tampered"}
            with self.assertRaisesRegex(policy.Task137PolicyError, "differs from mounted JSON"):
                policy.validate_runtime_policy_artifacts(config, root)
            semantic["policy"] = original_policy
            (root / "TASK137_INDEX135_SEMANTIC_POLICY_V2.json").write_text("{}", encoding="utf-8")
            with self.assertRaisesRegex(policy.Task137PolicyError, "artifact SHA mismatch"):
                policy.validate_runtime_policy_artifacts(config, root)

    def test_policy_bundle_rejects_missing_required_policy_mount(self):
        config = {"semantic_audit": {
            "policy_v1_sha256": "0" * 64, "policy_v1": {},
            "policy_evidence_v1_sha256": "0" * 64, "policy_evidence_v1": {},
            "policy_sha256": "0" * 64, "policy": {},
            "policy_evidence_sha256": "0" * 64, "policy_evidence": {},
            "source_recheck_sha256": "0" * 64, "source_recheck": {},
            "source_recheck_code_sha256": "0" * 64,
        }}
        with TemporaryDirectory() as temporary, self.assertRaisesRegex(
                policy.Task137PolicyError, "unavailable"):
            policy.validate_runtime_policy_artifacts(config, Path(temporary))
            config["reference"]["sha256"] = "f" * 64
            with patch.object(adapter, "_mount_record", return_value={
                "mountpoint": str(reference_root), "read_only": True, "read_write": False,
            }), self.assertRaisesRegex(RuntimeError, "SHA256"):
                adapter.validate_reference_mount_contract(
                    "reference", config, reference_root=reference_root
                )

    def test_task138_entrypoint_uses_new_claim_root_and_namespace(self):
        env = dict(os.environ)
        env.pop("RLSD_TASK_QUALIFICATION_NAMESPACE", None)
        code = (
            "import sys; from pathlib import Path; "
            f"sys.path.insert(0, {str(REPO_ROOT / 'handoff/task138/runtime')!r}); "
            "import task138_runner, task137_runner as r; "
            "print(r.RUN_NAMESPACE); print(r.STATE_ROOT); print(r.claim_path(135)); "
            "print('task138_runner.py' in r.runtime_identity()['files_sha256'])"
        )
        result = subprocess.run([sys.executable, "-c", code], env=env,
                                text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                timeout=10, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.splitlines()
        self.assertEqual(lines[0], "TASK138")
        self.assertEqual(lines[1], "/mnt/data/ywj/task138_index135_primary_20261023")
        self.assertTrue(lines[2].endswith("TASK138_QUALIFICATION_CLAIM.json"))
        self.assertEqual(lines[3], "True")


if __name__ == "__main__":
    unittest.main()

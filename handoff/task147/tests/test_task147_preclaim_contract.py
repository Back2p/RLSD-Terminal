from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from stat import S_IMODE
from unittest import mock

from handoff.task144.runtime.task144_static_contract import EXPECTED_INDICES, validate_bundle


ROOT = Path(__file__).resolve().parents[3]
READINESS_PATH = ROOT / "handoff/task144/TASK144_PRIMARY_READINESS.json"
sys.path.insert(0, str(ROOT / "handoff/task137/runtime"))
import task137_runner as runner  # noqa: E402


class Task147PreclaimContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.readiness = json.loads(READINESS_PATH.read_text(encoding="utf-8"))
        cls.bundle = validate_bundle(ROOT)
        cls.rows = {row["ordered_index"]: row for row in cls.readiness["tasks"]}

    def policy(self, index):
        row = self.rows[index]
        return json.loads((ROOT / row["policy_path"]).read_text(encoding="utf-8"))

    def evidence(self, index):
        row = self.rows[index]
        return json.loads((ROOT / row["evidence_path"]).read_text(encoding="utf-8"))

    def test_frozen_order_and_task_ids_are_unchanged(self):
        self.assertEqual(tuple(self.rows), EXPECTED_INDICES)
        self.assertEqual(self.rows[138]["task_id"], "task_000000_164fd07b")
        self.assertEqual(self.rows[139]["task_id"], "task_000000_8113449f")
        self.assertEqual(self.bundle["status"], "PASS")

    def test_index138_parameterized_testcase_expansion_is_11_not_9(self):
        policy = self.policy(138)
        self.assertEqual(policy["verifier"]["test_function_count"], 9)
        self.assertEqual(policy["verifier"]["expanded_case_count"], 11)
        self.assertEqual(len(policy["verifier"]["cases"]), 11)
        ids = [row["case_id_sha256"] for row in policy["verifier"]["cases"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(policy["initial_state"]["expanded_case_count"], 5)

    def test_index138_does_not_infer_a_specific_uid_or_capability(self):
        policy = self.policy(138)
        identity = policy["runtime_identity"]
        self.assertEqual(identity["dockerfile_user_directive"], "NONE_DEFAULT_ROOT")
        self.assertEqual(identity["verifier_uid_assertion"], "NONE_FOUND")
        self.assertEqual(identity["future_runtime_uid_numeric"], "NOT_VERIFIED")
        self.assertFalse(self.evidence(138)["environment_and_permission_evidence"]["container_permissions_or_mounts_tested"])

    def test_index139_four_tests_and_writable_image_user_are_frozen(self):
        policy = self.policy(139)
        self.assertEqual(policy["verifier"]["test_function_count"], 4)
        self.assertEqual(policy["verifier"]["expanded_case_count"], 4)
        self.assertEqual(len(policy["verifier"]["cases"]), 4)
        self.assertEqual(policy["initial_state"]["expanded_case_count"], 2)
        identity = policy["runtime_identity"]
        self.assertIn("USER user", identity["dockerfile_user_directive"])
        self.assertIn("writable identity", identity["future_runtime_principal"])
        self.assertEqual(identity["future_runtime_uid_numeric"], "NOT_VERIFIED_WITHOUT_BUILD_OR_CONTAINER")

    def test_index139_directory_enumeration_remains_conditional_and_fail_closed(self):
        case = self.policy(139)["verifier"]["cases"][-1]
        self.assertEqual(case["pristine_expected"], "CONDITIONAL")
        self.assertTrue(case["condition"]["invalid_if_unexpected_csv_present"])
        self.assertEqual(case["expected_failure"]["exception_type"], "AssertionError")

    def test_index137_static_conflict_remains_blocked(self):
        self.assertEqual(self.rows[137]["preclaim_status"], "STATIC_PRECLAIM_BLOCKED")
        self.assertEqual(
            self.rows[137]["preclaim_blocker"],
            "FROZEN_REFERENCE_APPENDS_TWICE_WHILE_FROZEN_VERIFIER_REQUIRES_ONE_RESULT",
        )

    def test_static_readiness_is_not_an_environment_or_model_evaluation(self):
        for index in (138, 139):
            row = self.rows[index]
            evidence = self.evidence(index)
            self.assertEqual(row["static_semantics_status"], "STATIC_SEMANTICS_QUALIFIED")
            self.assertNotEqual(row["preclaim_status"], "ENV_QUALIFIED")
            self.assertFalse(evidence["analysis_boundary"]["verifier_executed"])
            self.assertFalse(evidence["analysis_boundary"]["reference_executed"])
            self.assertFalse(evidence["analysis_boundary"]["container_started"])
        self.assertEqual(self.readiness["historical_boundary"]["task141"], "FAILED / ONE_SHOT_CONSUMED; unchanged")

    def test_bundled_docker_frontend_skips_heredoc_body_and_accepts_cmd(self):
        source = (
            "# syntax=docker/dockerfile:1\n"
            "FROM ubuntu:22.04\n"
            "RUN cat > /tmp/app.env <<'APP_ENV'\n"
            "APP_NAME=SampleApp\n"
            "APP_PORT=8080\n"
            "APP_ENV\n"
            "CMD [\"bash\"]\n"
        )
        normalized = runner.use_bundled_docker_frontend(source)
        self.assertNotIn("# syntax=", normalized)
        self.assertIn("APP_NAME=SampleApp", normalized)
        self.assertIn('CMD ["bash"]', normalized)

    def test_bundled_docker_frontend_still_rejects_unapproved_instructions_and_run_flags(self):
        with self.assertRaises(runner.GateError):
            runner.use_bundled_docker_frontend("FROM ubuntu:22.04\nCOPY secret /tmp/secret\n")
        with self.assertRaises(runner.GateError):
            runner.use_bundled_docker_frontend("FROM ubuntu:22.04\nRUN --mount=type=cache echo x\n")

    def test_image_identity_probe_parser_normalizes_proc_field_colons(self):
        raw = (
            "UID=0\nGID=0\nHOME=/root\n"
            "CapInh:=0x0000000000000000\nCapPrm:=0x0000000000000000\n"
            "CapEff:=0x0000000000000000\nCapBnd:=0x0000000000000000\n"
        )
        parsed = runner.parse_image_identity_probe_output(raw)
        self.assertEqual((parsed["uid"], parsed["gid"], parsed["home"]), (0, 0, "/root"))
        self.assertEqual(set(parsed["capability_masks"].values()), {"0x0"})
        with self.assertRaises(runner.GateError):
            runner.parse_image_identity_probe_output(raw + "CapEff:=0x0000000000000000\n")
        with self.assertRaises(runner.GateError):
            runner.parse_image_identity_probe_output(raw.replace("CapEff:=0x0000000000000000",
                                                                  "CapEff:=0x0000000000000002"))

    def test_task148_writable_bind_leaf_is_limited_to_owned_private_state(self):
        with tempfile.TemporaryDirectory() as temporary:
            state_root = Path(temporary) / "state"
            state_root.mkdir(mode=0o700)
            evidence = state_root / "attempt" / "evidence"
            evidence.mkdir(mode=0o700, parents=True)
            verifier_logs = state_root / "attempt" / "logs" / "verifier"
            verifier_logs.mkdir(mode=0o700, parents=True)
            with mock.patch.object(runner, "STATE_ROOT", state_root):
                runner.prepare_task148_writable_mount(evidence)
                runner.prepare_task148_writable_mount(verifier_logs)
                self.assertEqual(S_IMODE(evidence.stat().st_mode), 0o733)
                self.assertEqual(S_IMODE(verifier_logs.stat().st_mode), 0o733)
                with self.assertRaises(runner.GateError):
                    runner.prepare_task148_writable_mount(state_root / "attempt")
                outside = Path(temporary) / "logs"
                outside.mkdir(mode=0o700)
                with self.assertRaises(runner.GateError):
                    runner.prepare_task148_writable_mount(outside)

    def test_task148_dependency_staging_preserves_bytes_and_makes_private_copy_readable(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "shared-deps"
            source.mkdir(mode=0o700)
            nested = source / "package-1.0.dist-info"
            nested.mkdir(mode=0o700)
            metadata = nested / "METADATA"
            metadata.write_text("Name: package\nVersion: 1.0\n", encoding="utf-8")
            metadata.chmod(0o600)
            expected = runner.source_tree_identity(source)
            target = root / "private-attempt" / "pytest_deps"
            target.parent.mkdir(mode=0o700)

            runner.stage_readonly_tree(source, target, expected)

            self.assertEqual(runner.source_tree_identity(target), expected)
            self.assertEqual(S_IMODE(target.stat().st_mode), 0o555)
            self.assertEqual(S_IMODE((target / nested.name).stat().st_mode), 0o555)
            self.assertEqual(S_IMODE((target / nested.name / "METADATA").stat().st_mode), 0o444)
            self.assertEqual(S_IMODE(source.stat().st_mode), 0o700)
            with self.assertRaises(runner.GateError):
                runner.stage_readonly_tree(source, target, expected)

    def test_task148_synthetic_e2e_preserves_probed_capability_free_identity(self):
        identity = {
            "uid": 0, "gid": 0, "home": "/home/user", "capabilities": [],
            "capability_masks": {"CapEff": "0x0", "CapPrm": "0x0",
                                 "CapInh": "0x0", "CapBnd": "0x0"},
            "privilege_mode": "container-default-no-capabilities",
        }
        with tempfile.TemporaryDirectory(prefix="task148-synthetic-config-") as temp_name:
            with mock.patch.object(runner, "RUN_NAMESPACE", "TASK148"):
                config, sources = runner._synthetic_config(
                    Path(temp_name), {"container_identity": identity})
            self.assertEqual(config["container_identity"], identity)
            self.assertEqual(config["reference"]["mode_octal"], "444")
            self.assertEqual(S_IMODE(sources["reference"].stat().st_mode), 0o444)
            runner.validate_config(config)
            altered = dict(config)
            altered["container_identity"] = {**identity, "capabilities": ["DAC_OVERRIDE"]}
            with self.assertRaises(runner.Task137ContractError):
                runner.validate_config(altered)

    def test_task148_image_recheck_preserves_runtime_identity_receipt_field(self):
        config = {"container_identity": {
            "uid": 0, "gid": 0, "home": "/home/user", "capabilities": [],
            "capability_masks": {"CapEff": "0x0", "CapPrm": "0x0",
                                 "CapInh": "0x0", "CapBnd": "0x0"},
            "privilege_mode": "container-default-no-capabilities",
        }}
        base = {"image_id": "sha256:" + "a" * 64, "os": "linux",
                "architecture": "amd64", "size_bytes": 123,
                "task_id": "task_000000_164fd07b", "recipe_sha256": "b" * 64,
                "source_tree_sha256": "c" * 64, "code_commit": "d" * 40}
        with (mock.patch.object(runner, "RUN_NAMESPACE", "TASK148"),
              mock.patch.object(runner, "verify_image", return_value=dict(base))):
            checked = runner._verify_preflight_image(config, {})
        self.assertEqual(checked, {**base, "container_identity": config["container_identity"]})

    def test_task149_preflight_rebinds_image_receipt_after_user_identity_probe(self):
        initial_identity = {
            "uid": -1, "gid": -1, "home": "/home/user", "capabilities": [],
            "capability_masks": {"CapEff": "0x0", "CapPrm": "0x0",
                                 "CapInh": "0x0", "CapBnd": "0x0"},
            "privilege_mode": "container-default-no-capabilities",
        }
        resolved_identity = {**initial_identity, "uid": 1002, "gid": 1002}
        config = {"container_identity": initial_identity}
        base = {"image_id": "sha256:" + "a" * 64, "os": "linux",
                "architecture": "amd64", "size_bytes": 123,
                "task_id": "task_000000_8113449f", "recipe_sha256": "b" * 64,
                "source_tree_sha256": "c" * 64, "code_commit": "d" * 40}
        probe = {"status": "PASS", "uid": 1002, "gid": 1002}

        def resolve_identity(_config, _image_id, _attempt_root, _resources):
            config["container_identity"] = resolved_identity
            return probe

        with (mock.patch.object(runner, "RUN_NAMESPACE", "TASK149"),
              mock.patch.object(runner, "verify_image", return_value=dict(base)) as inspect,
              mock.patch.object(runner, "probe_image_default_identity", side_effect=resolve_identity)):
            checked, observed_probe = runner.verify_preflight_image_identity(
                config, {}, Path("/tmp/task149-test-attempt"), {})

        self.assertEqual(observed_probe, probe)
        self.assertEqual(checked, {**base, "container_identity": resolved_identity})
        self.assertEqual(inspect.call_count, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)

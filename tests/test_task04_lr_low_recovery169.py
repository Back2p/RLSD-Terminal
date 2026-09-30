from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts/formal_v23"
sys.path.insert(0, str(SCRIPTS))

import task04_lr_low_recovery169_contract as contract  # noqa: E402
import task04_lr_low_recovery169_dispatcher as dispatcher  # noqa: E402
import task04_lr_low_recovery169_wrapper as wrapper  # noqa: E402
import audit_task04_recovery169_remote as remote_audit  # noqa: E402
import verify_task04_recovery169_bundle as bundle_verifier  # noqa: E402


class Recovery169AuthorizationContractTests(unittest.TestCase):
    def sample_auth(self):
        bindings = {name: hashlib.sha256(name.encode()).hexdigest() for name in contract.REQUIRED_BINDING_KEYS}
        auth = {
            "status": contract.AUTH_STATUS,
            "execution_order": list(contract.EXPECTED_EXECUTION_ORDER),
            "arms": list(contract.EXPECTED_ARMS),
            "scope": dict(contract.EXPECTED_SCOPE),
            "one_shot": dict(contract.REQUIRED_ONE_SHOT),
            "binding_hashes": bindings,
            "output_roots": dict(contract.EXPECTED_OUTPUT_ROOTS),
        }
        return auth, bindings

    def test_future_v5_contract_accepts_only_exact_low_scope(self):
        auth, bindings = self.sample_auth()
        contract.validate_v5_authorization(
            auth,
            expected_sha256=contract.canonical_sha256(auth),
            actual_bindings=bindings,
            actual_output_roots=dict(contract.EXPECTED_OUTPUT_ROOTS),
        )

    def test_retired_v1_v2_v3_v4_are_rejected(self):
        auth, bindings = self.sample_auth()
        for status in sorted(contract.RETIRED_STATUSES):
            with self.subTest(status=status):
                altered = {**auth, "status": status}
                with self.assertRaises(ValueError):
                    contract.validate_v5_authorization(
                        altered,
                        expected_sha256=contract.canonical_sha256(altered),
                        actual_bindings=bindings,
                        actual_output_roots=dict(contract.EXPECTED_OUTPUT_ROOTS),
                    )

    def test_future_contract_requires_all_transport_one_shot_flags(self):
        auth, bindings = self.sample_auth()
        auth["one_shot"] = {**auth["one_shot"], "no_retry_after_remote_acceptance": False}
        with self.assertRaisesRegex(ValueError, "restrictions"):
            contract.validate_v5_authorization(
                auth,
                expected_sha256=contract.canonical_sha256(auth),
                actual_bindings=bindings,
                actual_output_roots=dict(contract.EXPECTED_OUTPUT_ROOTS),
            )

    def test_future_contract_rejects_binding_tamper(self):
        auth, bindings = self.sample_auth()
        tampered_bindings = dict(bindings)
        tampered_bindings["dispatcher_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "binding"):
            contract.validate_v5_authorization(
                auth,
                expected_sha256=contract.canonical_sha256(auth),
                actual_bindings=tampered_bindings,
                actual_output_roots=dict(contract.EXPECTED_OUTPUT_ROOTS),
            )

    def test_future_contract_rejects_wrong_canonical_authorization_sha(self):
        auth, bindings = self.sample_auth()
        with self.assertRaisesRegex(ValueError, "canonical SHA256"):
            contract.validate_v5_authorization(
                auth,
                expected_sha256="0" * 64,
                actual_bindings=bindings,
                actual_output_roots=dict(contract.EXPECTED_OUTPUT_ROOTS),
            )

    def test_future_contract_rejects_wrong_output_root_or_high(self):
        auth, bindings = self.sample_auth()
        with self.assertRaises(ValueError):
            contract.validate_v5_authorization(
                auth,
                expected_sha256=contract.canonical_sha256(auth),
                actual_bindings=bindings,
                actual_output_roots={**contract.EXPECTED_OUTPUT_ROOTS, "run_root": "/tmp/lr_high"},
            )
        auth["execution_order"] = ["LR-HIGH"]
        with self.assertRaises(ValueError):
            contract.validate_v5_authorization(
                auth,
                expected_sha256=contract.canonical_sha256(auth),
                actual_bindings=bindings,
                actual_output_roots=dict(contract.EXPECTED_OUTPUT_ROOTS),
            )


class Recovery169BundleTests(unittest.TestCase):
    def test_bundle_policy_binds_previous_protocol167_inventory(self):
        self.assertEqual(
            bundle_verifier.PROTOCOL167_INVENTORY_SHA256,
            "009fa1cfd4343ebc78c2aa90af80a286860dfd9aa9ed782172ed5bcd49950f63",
        )

    def test_inventory_excludes_self_and_requires_protocol169_sources(self):
        from build_task04_recovery169_bundle_inventory import (
            EXACT_FILES,
            INVENTORY_RELATIVE,
            TASK03_TEST_DEPENDENCY_FILES,
            included,
        )

        self.assertIn("scripts/formal_v23/task04_lr_low_recovery169_dispatcher.py", EXACT_FILES)
        self.assertIn("docs/169_TASK04_LR_LOW_TRANSPORT_SAFE_DISPATCH_RECOVERY.md", EXACT_FILES)
        self.assertFalse(included(INVENTORY_RELATIVE))
        self.assertEqual(len(TASK03_TEST_DEPENDENCY_FILES), 6)
        self.assertTrue(all(included(path) for path in TASK03_TEST_DEPENDENCY_FILES))


class Recovery169GateCCanaryHistoryTests(unittest.TestCase):
    def historical_gate_d_record(self):
        path = ROOT / "docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/status/task04_lr_low_recovery169_gate_d_normal_canary.json"
        return json.loads(path.read_text(encoding="utf-8"))

    def historical_gate_d_records(self):
        status = ROOT / "docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/status"
        paths = {
            "gate_d_normal_dispatch": status / "task04_lr_low_recovery169_gate_d_normal_canary.json",
            "gate_d_normal_dispatch_claim_boundary_v2": status / "protocol169_gate_c_history_canaries/task04_lr_low_recovery169_gate_d_normal_canary.json",
        }
        return {canary_id: json.loads(path.read_text(encoding="utf-8")) for canary_id, path in paths.items()}

    def materialize_historical_canaries(self, root: Path, records: dict[str, dict[str, object]]) -> None:
        for canary_id, record in records.items():
            state = root / canary_id
            state.mkdir(parents=True)
            markers = record["final_remote_status"]["markers"]
            for filename, payload in markers.items():
                (state / filename).write_text(json.dumps(payload, sort_keys=True) + "\n", encoding="utf-8")

    def materialize_single_historical_canary(self, root: Path, record: dict[str, object]) -> None:
        state = root / record["canary_id"]
        state.mkdir(parents=True)
        markers = record["final_remote_status"]["markers"]
        for filename, payload in markers.items():
            (state / filename).write_text(json.dumps(payload, sort_keys=True) + "\n", encoding="utf-8")

    def test_gate_c_accepts_only_exact_completed_historical_gate_d(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "protocol169_canary"
            records = self.historical_gate_d_records()
            self.materialize_historical_canaries(root, records)
            result = remote_audit.audit_canary_history(root, records, set())
            self.assertTrue(result["canary_namespace_matches_sealed_history"])
            self.assertEqual([item["canary_id"] for item in result["historical_completed_canaries"]], sorted(records))
            self.assertTrue(all(item["execution_count"] == 1 for item in result["historical_completed_canaries"]))
            self.assertEqual(result["pending_canary_ids_absent"], list(remote_audit.PENDING_CANARY_IDS))

    def test_gate_c_rejects_unknown_canary_state(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "protocol169_canary"
            self.materialize_historical_canaries(root, self.historical_gate_d_records())
            (root / "unrecognized_canary").mkdir()
            with self.assertRaisesRegex(SystemExit, "unexpected Protocol169 canary history"):
                remote_audit.audit_canary_history(root, self.historical_gate_d_records(), set())

    def test_gate_c_rejects_historical_marker_mutation_or_live_session(self):
        records = self.historical_gate_d_records()
        record = records["gate_d_normal_dispatch_claim_boundary_v2"]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "protocol169_canary"
            self.materialize_historical_canaries(root, records)
            marker = root / "gate_d_normal_dispatch_claim_boundary_v2/CANARY_COMPLETE.json"
            payload = json.loads(marker.read_text(encoding="utf-8"))
            payload["execution_count"] = 2
            marker.write_text(json.dumps(payload, sort_keys=True) + "\n", encoding="utf-8")
            with self.assertRaisesRegex(SystemExit, "differs from sealed record"):
                remote_audit.audit_canary_history(root, records, set())
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "protocol169_canary"
            self.materialize_historical_canaries(root, records)
            with self.assertRaisesRegex(SystemExit, "session is still active"):
                remote_audit.audit_canary_history(
                    root, records,
                    {record["final_remote_status"]["session_name"]},
                )

    def test_gate_c_rejects_pending_canary_session_alongside_sealed_history(self):
        canary_id = remote_audit.PENDING_CANARY_IDS[0]
        identity = remote_audit.canary_identity(canary_id)
        session = f"task04_p169_canary_{identity[:16]}"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "protocol169_canary"
            records = self.historical_gate_d_records()
            self.materialize_historical_canaries(root, records)
            with self.assertRaisesRegex(SystemExit, "pending Protocol169 canary session already exists"):
                remote_audit.audit_canary_history(root, records, {session})

    def test_dispatch_process_match_ignores_status_query_carrying_same_identity(self):
        identity = "5ef664bb7ae6e0793fbb08ea1283d6907083f2d06d45d89b6dc6f0d248637525"
        status_query = (
            "/usr/bin/python3 -B /tmp/task04_lr_low_recovery169_dispatcher.py remote-status "
            f"--mode canary --identity-sha256 {identity} --state-dir /tmp/status/gate_e_accept_then_disconnect"
        )
        wrapper = (
            "/usr/bin/python3 -B /mnt/data/formal_v23_task04_transport169/reseal/scripts/formal_v23/"
            "task04_lr_low_recovery169_wrapper.py --mode canary "
            f"--identity-sha256 {identity} --state-dir /tmp/status/gate_e_accept_then_disconnect"
        )
        other_identity = "0" * 64
        other_wrapper = wrapper.replace(identity, other_identity)
        self.assertFalse(dispatcher.is_matching_wrapper_process(status_query, identity))
        self.assertTrue(dispatcher.is_matching_wrapper_process(wrapper, identity))
        self.assertFalse(dispatcher.is_matching_wrapper_process(other_wrapper, identity))

    def test_inventory_covers_frozen_task03_test_inputs(self):
        from build_task04_recovery169_bundle_inventory import TASK03_TEST_DEPENDENCY_FILES

        expected = {
            "docs/evidence/formal_v23_weekly_task03_grpo_length_20260928_build04/configs/task03_resolved.json",
            "docs/evidence/formal_v23_weekly_task03_grpo_length_20260928_build04/manifests/task03_premodel_manifest.json",
            "docs/evidence/formal_v23_weekly_task03_grpo_length_20260928_build04/manifests/task03_rollout_seed_map.json",
            "docs/evidence/formal_v23_weekly_task03_grpo_length_20260928_build04/manifests/task03_training_schedule.json",
            "docs/evidence/formal_v23_weekly_task03_grpo_length_20260928_build04/runtime/task03_eval.py",
            "docs/evidence/formal_v23_weekly_task03_grpo_length_20260928_build04/runtime/turn_credit_pilot_train.py",
        }
        self.assertEqual(TASK03_TEST_DEPENDENCY_FILES, expected)

    def test_gate_a_runner_is_unittest_only_and_model_free(self):
        source = (SCRIPTS / "run_task04_recovery169_gate_a.py").read_text(encoding="utf-8")
        self.assertIn("unittest", source)
        self.assertIn("PYTHONDONTWRITEBYTECODE", source)
        self.assertNotIn("import torch", source)
        self.assertNotIn("import ray", source)
        self.assertNotIn("import vllm", source)
        self.assertIn("os.O_EXCL", source)
        self.assertIn("os.fsync", source)

    def test_gate_e_acceptance_observer_uses_remote_claim(self):
        import run_task04_recovery169_canaries as canaries

        claim = {"status": "PROTOCOL169_REMOTE_DISPATCH_CLAIMED", "remote_pid": 123}
        self.assertEqual(canaries.remote_acceptance_claim({"markers": {"DISPATCH_CLAIM.json": claim}}), claim)
        self.assertIsNone(canaries.remote_acceptance_claim({"markers": {"DISPATCH_ACCEPTED.json": claim}}))
        self.assertEqual(
            canaries.base_record()["controller_sha256"],
            hashlib.sha256(Path(canaries.__file__).read_bytes()).hexdigest(),
        )


class Recovery169DispatcherTests(unittest.TestCase):
    def test_session_identity_is_deterministic_and_mode_scoped(self):
        identity = hashlib.sha256(b"fixed auth identity").hexdigest()
        self.assertEqual(dispatcher.session_name("v5", identity), dispatcher.session_name("v5", identity))
        self.assertEqual(dispatcher.session_name("v5", identity), f"task04_lr_low_v5_{identity[:16]}")
        self.assertNotEqual(dispatcher.session_name("canary", identity), dispatcher.session_name("v5", identity))

    def test_session_identity_rejects_non_sha256_values(self):
        for value in ("short", "F" * 64, "g" * 64):
            with self.subTest(value=value), self.assertRaises(ValueError):
                dispatcher.session_name("v5", value)

    def test_second_dispatch_is_query_only_and_creates_no_second_session(self):
        state = {"session": False}
        calls = {"claim": 0, "create": 0}

        def snapshot():
            return dispatcher.Snapshot(session_exists=state["session"])

        def create():
            calls["create"] += 1
            state["session"] = True
            return True, "created"

        def claim():
            calls["claim"] += 1
            return True, "claim fsynced"

        first = dispatcher.dispatch_once(snapshot=snapshot, create_claim=claim, create_session=create)
        second = dispatcher.dispatch_once(snapshot=snapshot, create_claim=claim, create_session=create)
        self.assertEqual(first["status"], "REMOTE_DISPATCH_ACCEPTED")
        self.assertTrue(first["new_session"])
        self.assertEqual(second["status"], "ALREADY_ACCEPTED")
        self.assertFalse(second["new_session"])
        self.assertEqual(calls["create"], 1)
        self.assertEqual(calls["claim"], 1)

    def test_each_existing_acceptance_evidence_blocks_dispatch(self):
        fields = {
            "session_exists": "fixed_session",
            "claim_exists": "dispatch_claim",
            "accepted_exists": "dispatch_accepted",
            "entered_exists": "launcher_entered",
            "resource_preflight_exists": "resource_preflight",
            "run_started_exists": "run_started",
            "run_root_exists": "run_root",
            "matching_process_exists": "matching_process",
        }
        for field, blocker in fields.items():
            with self.subTest(field=field):
                snapshot = dispatcher.Snapshot(**{field: True})
                result = dispatcher.dispatch_once(
                    snapshot=lambda: snapshot,
                    create_claim=lambda: self.fail("must not claim when acceptance evidence exists"),
                    create_session=lambda: self.fail("must not create a session when evidence exists"),
                )
                self.assertEqual(result["status"], "ALREADY_ACCEPTED")
                self.assertIn(blocker, result["blockers"])

    def test_unknown_create_failure_without_remote_evidence_is_not_accepted(self):
        result = dispatcher.dispatch_once(
            snapshot=lambda: dispatcher.Snapshot(),
            create_claim=lambda: (False, "claim could not be created"),
            create_session=lambda: (False, "transport unavailable before tmux request"),
        )
        self.assertEqual(result["status"], "NOT_ACCEPTED")
        self.assertFalse(result["new_session"])

    def test_create_failure_with_session_race_fails_closed(self):
        calls = {"snapshot": 0}

        def snapshot():
            calls["snapshot"] += 1
            return dispatcher.Snapshot(session_exists=calls["snapshot"] > 1)

        result = dispatcher.dispatch_once(
            snapshot=snapshot,
            create_claim=lambda: (True, "claim fsynced"),
            create_session=lambda: (False, "tmux session collision"),
        )
        self.assertEqual(result["status"], "ACCEPTED_OR_AMBIGUOUS_FAIL_CLOSED")
        self.assertIn("fixed_session", result["blockers"])

    def test_state_path_is_confined_to_separate_namespaces(self):
        with self.assertRaises(ValueError):
            dispatcher.safe_state_dir("canary", Path("/tmp/not-a-canary"))
        with self.assertRaises(ValueError):
            dispatcher.safe_state_dir("v5", Path("/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01/status/protocol169_canary/x"))

    def test_dispatch_source_disables_scientific_v5_execution(self):
        self.assertFalse(dispatcher.V5_EXECUTION_ENABLED)

    def test_reported_acceptance_boundary_is_the_durable_claim(self):
        source = (SCRIPTS / "task04_lr_low_recovery169_dispatcher.py").read_text(encoding="utf-8")
        self.assertIn('"remote_acceptance_boundary"] = "DISPATCH_CLAIM_exclusive_fsync"', source)
        self.assertNotIn('"remote_acceptance_boundary"] = "unique_tmux_session_created"', source)

    def test_dispatch_root_is_confined_to_transport_root_or_isolated_child(self):
        source = (SCRIPTS / "task04_lr_low_recovery169_dispatcher.py").read_text(encoding="utf-8")
        self.assertIn("--transport-root", source)
        self.assertIn("transport_base not in transport_root.parents", source)
        self.assertIn("transport_root not in wrapper.parents", source)

    def test_wrong_file_sha_fails_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bound.py"
            path.write_text("# exact canary bytes\n", encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "SHA256 mismatch"):
                dispatcher._verify_file_sha(path, "0" * 64)

    def test_dispatcher_module_import_is_model_runtime_free(self):
        command = (
            f"import sys; sys.path.insert(0, {str(SCRIPTS)!r}); "
            "import task04_lr_low_recovery169_dispatcher; "
            "assert not any(x == 'torch' or x == 'ray' or x.startswith('vllm') for x in sys.modules)"
        )
        result = subprocess.run([sys.executable, "-B", "-c", command], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_wrapper_import_is_model_runtime_free(self):
        command = (
            f"import sys; sys.path.insert(0, {str(SCRIPTS)!r}); "
            "import task04_lr_low_recovery169_wrapper; "
            "assert not any(x == 'torch' or x == 'ray' or x.startswith('vllm') for x in sys.modules)"
        )
        result = subprocess.run([sys.executable, "-B", "-c", command], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


class Recovery169MarkerTests(unittest.TestCase):
    def test_claim_and_wrapper_markers_are_exclusive_and_not_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "DISPATCH_CLAIM.json"
            wrapper.atomic_create_json(path, {"status": "first"})
            before = path.read_bytes()
            with self.assertRaises(FileExistsError):
                wrapper.atomic_create_json(path, {"status": "second"})
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(json.loads(before), {"status": "first"})

    def test_dispatcher_claim_marker_is_exclusive_and_not_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "DISPATCH_CLAIM.json"
            dispatcher._atomic_create_json(path, {"status": "accepted"})
            before = path.read_bytes()
            with self.assertRaises(FileExistsError):
                dispatcher._atomic_create_json(path, {"status": "overwritten"})
            self.assertEqual(path.read_bytes(), before)

    def test_wrapper_source_is_canary_only_and_does_not_call_science(self):
        source = (SCRIPTS / "task04_lr_low_recovery169_wrapper.py").read_text(encoding="utf-8")
        self.assertIn("stdlib_sleep_only", source)
        self.assertIn("canary-only", source)
        self.assertNotIn("subprocess.run", source)
        self.assertNotIn("import torch", source)
        self.assertNotIn("import ray", source)
        self.assertNotIn("import vllm", source)

    def test_gate_c_and_canary_orchestrator_are_model_free_sources(self):
        for path in (
            SCRIPTS / "audit_task04_recovery169_remote.py",
            SCRIPTS / "run_task04_recovery169_canaries.py",
            SCRIPTS / "verify_task04_recovery169_bundle.py",
        ):
            source = path.read_text(encoding="utf-8")
            with self.subTest(path=path.name):
                self.assertNotIn("import torch", source)
                self.assertNotIn("import ray", source)
                self.assertNotIn("import vllm", source)
        orchestrator = (SCRIPTS / "run_task04_recovery169_canaries.py").read_text(encoding="utf-8")
        self.assertIn("--mode", orchestrator)
        self.assertNotIn("launch_task04_lr_low_recovery167.sh", orchestrator)
        self.assertNotIn("TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V5.json", orchestrator)


if __name__ == "__main__":
    unittest.main()

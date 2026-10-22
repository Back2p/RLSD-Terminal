from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import task130_runner as core
from task137_assembly_probe import REQUIRED_RUNTIME_FILES
import task137_runner as runner
from task137_runner import (
    GateError, _make_summary, _validate_summary, config_file_sha256, image_tag,
    runtime_bundle_matches, runtime_source_paths, source_tree_identity,
    _initialize_phase_root,
    use_bundled_docker_frontend,
)


class Task137SharedOrchestrationTests(unittest.TestCase):
    def test_fixed_server_regression_pythonpath_covers_task134_and_task136_runtimes(self):
        paths = runner.FIXED_REGRESSION_RUNTIME_PATHS
        self.assertEqual(len(paths), len(set(paths)))
        self.assertIn(runner.TASK134_RUNTIME, paths)
        self.assertIn(runner.TASK136_RUNTIME, paths)
        self.assertTrue(all(path.is_dir() for path in paths))

    def test_assembly_probe_manifest_includes_every_staged_runtime_dependency(self):
        self.assertEqual(len(REQUIRED_RUNTIME_FILES), len(set(REQUIRED_RUNTIME_FILES)))
        self.assertIn("task132_verifier_contract.py", REQUIRED_RUNTIME_FILES)
        self.assertIn("TASK137_RUNTIME_SHA256SUMS.txt", REQUIRED_RUNTIME_FILES)
        sources = runtime_source_paths()
        self.assertEqual(set(sources), set(REQUIRED_RUNTIME_FILES) - {
            "TASK137_RUNTIME_SHA256SUMS.txt", "task_config.json", "test_initial_state.py"})
        self.assertTrue(all(path.is_file() for path in sources.values()))
        self.assertEqual(sources["task132_verifier_contract.py"].parent, runner.TASK132_RUNTIME)

    def test_image_tag_binds_recipe_and_exact_code_commit(self):
        config = {"ordered_index": 135, "task_id": "task_000000_77c55706"}
        recipe = {"derived_recipe_sha256": "a" * 64}
        one = image_tag(config, recipe, "b" * 40)
        two = image_tag(config, recipe, "c" * 40)
        self.assertNotEqual(one, two)
        self.assertIn("bbbbbbbbbbbb", one)

    def test_config_hash_matches_exact_canonical_file_bytes(self):
        value = {"unicode": "任务", "ordered_index": 135}
        expected = runner.sha256_bytes(runner.canonical_bytes(value) + b"\n")
        self.assertEqual(config_file_sha256(value), expected)
        self.assertNotEqual(config_file_sha256(value), runner.canonical_sha256(value))

    def test_runtime_bundle_manifest_does_not_hash_itself(self):
        with TemporaryDirectory() as temporary:
            runtime = Path(temporary)
            (runtime / "module.py").write_text("VALUE = 1\n", encoding="utf-8")
            expected = runner.file_manifest(runtime)
            manifest = runner.manifest_text(expected).encode("ascii")
            (runtime / "TASK137_RUNTIME_SHA256SUMS.txt").write_bytes(manifest)
            self.assertTrue(runtime_bundle_matches(
                runtime, expected, runner.sha256_bytes(manifest)))
            (runtime / "module.py").write_text("VALUE = 2\n", encoding="utf-8")
            self.assertFalse(runtime_bundle_matches(
                runtime, expected, runner.sha256_bytes(manifest)))

    def test_pinned_source_tree_helper_must_return_full_digest(self):
        with TemporaryDirectory() as temporary:
            digest = source_tree_identity(Path(temporary))
            self.assertRegex(digest, r"^[0-9a-f]{64}$")
            with patch.object(runner.prior.core, "source_tree_sha256", return_value=(digest, 1, 1)):
                with self.assertRaisesRegex(GateError, "unexpected identity type"):
                    source_tree_identity(Path(temporary))

    def test_phase_root_is_created_once_and_never_reused(self):
        with TemporaryDirectory() as temporary:
            run_root = Path(temporary) / "run"
            run_root.mkdir()
            phase_root = _initialize_phase_root(run_root)
            self.assertTrue(phase_root.is_dir())
            self.assertEqual(phase_root.stat().st_mode & 0o777, 0o700)
            with self.assertRaisesRegex(GateError, "refusing reuse"):
                _initialize_phase_root(run_root)

    def test_build_recipe_uses_bundled_frontend_without_registry_fetch(self):
        original = "# syntax=docker/dockerfile:1\nFROM ubuntu:22.04\nRUN true\n"
        observed = use_bundled_docker_frontend(original)
        self.assertNotIn("# syntax=", observed)
        self.assertIn("FROM ubuntu:22.04", observed)

    def test_build_recipe_accepts_daemon_default_frontend(self):
        original = "FROM ubuntu@sha256:" + "a" * 64 + "\nRUN true\n"
        self.assertEqual(use_bundled_docker_frontend(original), original)

    def test_build_recipe_rejects_unapproved_frontend_or_instruction(self):
        for dockerfile in (
            "# syntax=docker/dockerfile:1.7\nFROM ubuntu:22.04\n",
            "# syntax=docker/dockerfile:1\nCOPY file /tmp/file\n",
            "# syntax=docker/dockerfile:1\nFROM ubuntu:22.04\nRUN --mount=type=cache,target=/tmp true\n",
        ):
            with self.subTest(dockerfile=dockerfile), self.assertRaises(GateError):
                use_bundled_docker_frontend(dockerfile)

    def _run(self, *, fail_at: str | None = None, mismatch_reset: bool = False):
        invoked: list[str] = []
        persisted: list[str] = []
        events: list[dict] = []

        def prepare(phase: str):
            invoked.append(f"prepare:{phase}")
            return {"phase": phase, "event_fields": {"synthetic_only": True}}

        def execute(phase: str, _context: dict):
            invoked.append(f"execute:{phase}")
            return {"phase": phase, "returncode": 0, "stop_reason": None,
                    "evidence_dir": "/synthetic/evidence", "logs_dir": "/synthetic/logs",
                    "container_name": f"task137-synthetic-{phase}"}

        def validate(phase: str, _result: dict, _context: dict):
            invoked.append(f"validate:{phase}")
            if fail_at == phase:
                raise GateError(f"injected {phase} validation failure")
            status = core.PHASE_VALIDATION_STATUS[phase]
            snapshot = {"normalization": "Excludes mtimes, container ID/hostname, and other ephemeral metadata.",
                        "synthetic": "same", "uid": 0, "gid": 0,
                        "home_env": "/home/user", "effective_capabilities": ["DAC_OVERRIDE"],
                        "capability_masks": {"CapEff": "0x2", "CapPrm": "0x2",
                                             "CapInh": "0x0", "CapBnd": "0x2"}}
            if mismatch_reset and phase == "reset-02":
                snapshot["synthetic"] = "different"
            return {"status": status, "snapshot": snapshot,
                    "snapshot_file_sha256": "c" * 64,
                    "container_identity": {"uid": snapshot["uid"], "gid": snapshot["gid"],
                                           "home": snapshot["home_env"],
                                           "capabilities": snapshot["effective_capabilities"],
                                           "capability_masks": snapshot["capability_masks"]}}

        def emit(event: dict):
            events.append(event)

        def persist(phase: str, _record: dict):
            persisted.append(phase)

        pipeline = core.orchestrate_four_phases(
            prepare_phase=prepare, execute_phase=execute, validate_phase=validate,
            emit_event=emit, persist_phase_result=persist,
        )
        return pipeline, invoked, persisted, events

    def test_shared_state_machine_runs_exact_four_phases_in_order(self):
        pipeline, invoked, persisted, events = self._run()
        self.assertEqual(pipeline["pipeline_status"], "ALL_FOUR_PHASES_VALIDATED")
        self.assertEqual(persisted, list(core.PHASE_SEQUENCE))
        self.assertEqual([event["phase"] for event in events if event["event"] == "phase_validated"],
                         list(core.PHASE_SEQUENCE))
        self.assertEqual(pipeline["comparison_to_pristine"], {phase: True for phase in core.PHASE_SEQUENCE[1:]})
        self.assertEqual(len(invoked), 12)

    def test_pristine_failure_prevents_reference_and_reset(self):
        with self.assertRaisesRegex(GateError, "injected pristine"):
            self._run(fail_at="pristine")

    def test_reference_failure_prevents_reset(self):
        with self.assertRaisesRegex(GateError, "injected reference"):
            self._run(fail_at="reference")

    def test_inconsistent_reset_is_rejected(self):
        with self.assertRaisesRegex(core.GateError, "snapshots differ"):
            self._run(mismatch_reset=True)

    def test_summary_cannot_be_built_from_missing_phase_results(self):
        pipeline, _invoked, _persisted, _events = self._run()
        pipeline["phase_results"].pop("reset-02")
        with self.assertRaisesRegex(GateError, "phase order or Reset comparison"):
            _make_summary(pipeline, {"task_id": "synthetic-task137-four-phase"}, synthetic=True)

    def test_summary_requires_and_preserves_event_chain_identity(self):
        pipeline, _invoked, _persisted, _events = self._run()
        pipeline["phase_results"]["pristine"]["verifier"] = {
            "status": "VALID_NEGATIVE", "reward": "0"}
        pipeline["phase_results"]["reference"]["verifier"] = {
            "status": "VALID_POSITIVE", "reward": "1"}
        metadata = {"task_id": "synthetic-task137-four-phase", "event_count": 9,
                    "event_chain_sha256": "a" * 64,
                    "container_identity": {"uid": 0, "gid": 0, "home": "/home/user",
                                           "capabilities": ["DAC_OVERRIDE"],
                                           "capability_masks": {"CapEff": "0x2", "CapPrm": "0x2",
                                                                "CapInh": "0x0", "CapBnd": "0x2"},
                                           "privilege_mode": "container-root-single-capability"}}
        summary = _make_summary(pipeline, metadata, synthetic=True)
        self.assertEqual(_validate_summary(summary)["status"], "PASS")
        self.assertEqual(summary["event_count"], 9)
        self.assertEqual(summary["event_chain_sha256"], "a" * 64)
        for result in summary["phase_results"].values():
            self.assertNotIn("snapshot", result)
            self.assertEqual(result["container_identity"],
                             {"uid": 0, "gid": 0, "home": "/home/user",
                              "capabilities": ["DAC_OVERRIDE"],
                              "capability_masks": {"CapEff": "0x2", "CapPrm": "0x2",
                                                   "CapInh": "0x0", "CapBnd": "0x2"}})
        del summary["event_chain_sha256"]
        with self.assertRaisesRegex(GateError, "event-journal identity"):
            _validate_summary(summary)

    def test_summary_rejects_phase_container_identity_mismatch(self):
        pipeline, _invoked, _persisted, _events = self._run()
        pipeline["phase_results"]["pristine"]["verifier"] = {
            "status": "VALID_NEGATIVE", "reward": "0"}
        pipeline["phase_results"]["reference"]["verifier"] = {
            "status": "VALID_POSITIVE", "reward": "1"}
        pipeline["phase_results"]["reset-02"]["container_identity"]["uid"] = 1002
        metadata = {"task_id": "synthetic-task137-four-phase", "event_count": 9,
                    "event_chain_sha256": "a" * 64,
                    "container_identity": {"uid": 0, "gid": 0, "home": "/home/user",
                                           "capabilities": ["DAC_OVERRIDE"],
                                           "capability_masks": {"CapEff": "0x2", "CapPrm": "0x2",
                                                                "CapInh": "0x0", "CapBnd": "0x2"},
                                           "privilege_mode": "container-root-single-capability"}}
        with self.assertRaisesRegex(GateError, "phase snapshot does not match"):
            _make_summary(pipeline, metadata, synthetic=True)

    def test_summary_rejects_missing_snapshot_file_identity(self):
        pipeline, _invoked, _persisted, _events = self._run()
        del pipeline["phase_results"]["pristine"]["snapshot_file_sha256"]
        metadata = {"task_id": "synthetic-task137-four-phase", "event_count": 9,
                    "event_chain_sha256": "a" * 64,
                    "container_identity": {"uid": 0, "gid": 0, "home": "/home/user",
                                           "capabilities": ["DAC_OVERRIDE"],
                                           "capability_masks": {"CapEff": "0x2", "CapPrm": "0x2",
                                                                "CapInh": "0x0", "CapBnd": "0x2"},
                                           "privilege_mode": "container-root-single-capability"}}
        with self.assertRaisesRegex(GateError, "phase snapshot does not match"):
            _make_summary(pipeline, metadata, synthetic=True)

    def test_synthetic_summary_has_no_formal_claim_identity(self):
        pipeline, _invoked, _persisted, _events = self._run()
        pipeline["phase_results"]["pristine"]["verifier"] = {
            "status": "VALID_NEGATIVE", "reward": "0"}
        pipeline["phase_results"]["reference"]["verifier"] = {
            "status": "VALID_POSITIVE", "reward": "1"}
        metadata = {
            "task_id": "synthetic-task137-four-phase", "ordered_index": 0,
            "event_count": 9, "event_chain_sha256": "a" * 64,
            "container_identity": {
                "uid": 0, "gid": 0, "home": "/home/user",
                "capabilities": ["DAC_OVERRIDE"],
                "capability_masks": {"CapEff": "0x2", "CapPrm": "0x2",
                                     "CapInh": "0x0", "CapBnd": "0x2"},
                "privilege_mode": "container-root-single-capability",
            },
        }
        summary = _make_summary(pipeline, metadata, synthetic=True)
        self.assertEqual(summary["status"], "TASK137_SYNTHETIC_ENGINEERING_PASS")
        self.assertFalse(summary["formal_claim_created"])
        self.assertFalse(summary["run_started_created"])
        self.assertEqual(_validate_summary(summary)["status"], "PASS")
        summary["status"] = "TASK137_PRIMARY_ENV_QUALIFIED"
        with self.assertRaisesRegex(GateError, "namespace or Claim state"):
            _validate_summary(summary)

    def test_formal_summary_is_bound_only_to_index135_primary(self):
        pipeline, _invoked, _persisted, _events = self._run()
        pipeline["phase_results"]["pristine"]["verifier"] = {
            "status": "VALID_NEGATIVE", "reward": "0"}
        pipeline["phase_results"]["reference"]["verifier"] = {
            "status": "VALID_POSITIVE", "reward": "1"}
        metadata = {
            "task_id": "task_000000_77c55706", "ordered_index": 135,
            "task_role": "PRIMARY_CANDIDATE", "event_count": 9,
            "event_chain_sha256": "a" * 64,
            "code_commit": "1" * 40, "claim_sha256": "2" * 64,
            "config_sha256": "3" * 64, "source_tree_sha256": "4" * 64,
            "verifier_sha256": "5" * 64, "reference_sha256": "6" * 64,
            "policy_sha256": "7" * 64, "preflight_sha256": "8" * 64,
            "engineering_e2e_sha256": "9" * 64, "image_id": "sha256:" + "a" * 64,
            "host_runtime_identity": {"identity_sha256": "b" * 64},
            "container_identity": {
                "uid": 0, "gid": 0, "home": "/home/user",
                "capabilities": ["DAC_OVERRIDE"],
                "capability_masks": {"CapEff": "0x2", "CapPrm": "0x2",
                                     "CapInh": "0x0", "CapBnd": "0x2"},
                "privilege_mode": "container-root-single-capability",
            },
        }
        summary = _make_summary(pipeline, metadata, synthetic=False)
        self.assertEqual(summary["status"], "TASK137_PRIMARY_ENV_QUALIFIED")
        self.assertTrue(summary["formal_claim_created"])
        self.assertEqual(_validate_summary(summary)["status"], "PASS")
        summary["task_id"] = "task_000000_6c29145d"
        with self.assertRaisesRegex(GateError, "not bound to the frozen PRIMARY task"):
            _validate_summary(summary)


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
RUNTIME = ROOT / "handoff/task130/runtime"
sys.path.insert(0, str(RUNTIME))
import task130_runner as runner


class Task131OrchestrationTests(unittest.TestCase):
    def _run_pipeline(self, *, fail_validation: str | None = None,
                      reset_mismatch: bool = False, malformed_result: str | None = None):
        order: list[tuple[str, str]] = []
        events: list[dict[str, object]] = []
        persisted: list[str] = []
        executed: list[str] = []

        def prepare(phase):
            order.append((phase, "prepare"))
            return {"event_fields": {"engineering_only": True}}

        def execute(phase, _context):
            order.append((phase, "execute"))
            executed.append(phase)
            result = {
                "phase": phase, "returncode": 0, "stop_reason": None,
                "evidence_dir": f"synthetic/{phase}/evidence",
                "logs_dir": f"synthetic/{phase}/logs",
            }
            if malformed_result == phase:
                result.pop("logs_dir")
            return result

        def validate(phase, _result, _context):
            order.append((phase, "validate"))
            if fail_validation == phase:
                raise runner.GateError(f"injected validation failure: {phase}")
            snapshot = {
                "normalization": "Excludes mtimes, container ID/hostname, and other ephemeral metadata.",
                "synthetic_state": "baseline" if not (reset_mismatch and phase == "reset-02") else "different",
            }
            validation = {"status": runner.PHASE_VALIDATION_STATUS[phase], "snapshot": snapshot}
            if phase == "pristine":
                validation["verifier"] = {"status": "VALID_NEGATIVE", "reward": "0"}
            elif phase == "reference":
                validation["verifier"] = {"status": "VALID_POSITIVE", "reward": "1"}
            return validation

        def emit(event):
            order.append((str(event.get("phase")), str(event["event"])))
            events.append(event)

        def persist(phase, _record):
            order.append((phase, "persist"))
            persisted.append(phase)

        pipeline = runner.orchestrate_four_phases(
            prepare_phase=prepare, execute_phase=execute, validate_phase=validate,
            emit_event=emit, persist_phase_result=persist,
        )
        return pipeline, order, events, persisted, executed

    def test_production_contract_and_orchestration_interfaces_are_valid(self):
        contract = runner.load_contract(RUNTIME)
        result = runner.validate_runtime_interfaces(contract)
        self.assertEqual(result["status"], "PASS")
        self.assertIn("orchestrate_four_phases", result["required_api_signatures"])

    def test_missing_or_wrong_contract_api_fails_interface_gate(self):
        valid = runner.load_contract(RUNTIME)
        missing = SimpleNamespace(
            parse_console_summary=valid.parse_console_summary,
            VerifierContractError=valid.VerifierContractError,
        )
        with self.assertRaisesRegex(runner.GateError, "missing callable"):
            runner.validate_runtime_interfaces(missing)
        wrong_signature = SimpleNamespace(
            parse_console_summary=valid.parse_console_summary,
            classify_result=lambda junit_xml: {},
            VerifierContractError=valid.VerifierContractError,
        )
        with self.assertRaisesRegex(runner.GateError, "signature mismatch"):
            runner.validate_runtime_interfaces(wrong_signature)

    def test_shared_core_runs_all_phases_and_persists_before_validated_event(self):
        pipeline, order, events, persisted, executed = self._run_pipeline()
        self.assertEqual(executed, list(runner.PHASE_SEQUENCE))
        self.assertEqual(persisted, list(runner.PHASE_SEQUENCE))
        self.assertEqual([e["phase"] for e in events if e["event"] == "phase_started"],
                         list(runner.PHASE_SEQUENCE))
        self.assertEqual([e["phase"] for e in events if e["event"] == "phase_validated"],
                         list(runner.PHASE_SEQUENCE))
        for phase in runner.PHASE_SEQUENCE:
            self.assertLess(order.index((phase, "persist")), order.index((phase, "phase_validated")))
        self.assertEqual(pipeline["pipeline_status"], "ALL_FOUR_PHASES_VALIDATED")
        self.assertEqual(pipeline["comparison_to_pristine"], {p: True for p in runner.PHASE_SEQUENCE[1:]})

    def test_complete_pipeline_writes_and_revalidates_synthetic_summary(self):
        pipeline, _, _, _, _ = self._run_pipeline()
        with tempfile.TemporaryDirectory() as temp:
            summary_path = Path(temp) / "TASK131_SYNTHETIC_SUMMARY.json"
            summary = runner.build_pipeline_summary(
                pipeline, {"source_commit": "a" * 40}, synthetic_only=True,
            )
            validation = runner.write_and_revalidate_summary(summary_path, summary)
            loaded = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(validation["status"], "PASS")
            self.assertEqual(loaded["status"], "TASK131_SYNTHETIC_ENGINEERING_PASS")
            self.assertTrue(loaded["synthetic_only"])
            self.assertFalse(loaded["formal_claim_created"])
            self.assertFalse(loaded["run_started_created"])
            self.assertFalse(any("CLAIM" in path.name or "RUN_STARTED" in path.name
                                 for path in Path(temp).iterdir()))

    def test_pristine_failure_is_fail_closed_before_reference(self):
        order: list[str] = []

        def prepare(phase): return {"event_fields": {}}
        def execute(phase, _):
            order.append(phase)
            return {"phase": phase, "returncode": 0, "stop_reason": None,
                    "evidence_dir": "e", "logs_dir": "l"}
        def validate(phase, *_):
            if phase == "pristine": raise runner.GateError("bad pristine")
            return {"status": runner.PHASE_VALIDATION_STATUS[phase],
                    "snapshot": {"normalization": "Excludes mtimes, container ID/hostname, and other ephemeral metadata."}}
        with self.assertRaisesRegex(runner.GateError, "bad pristine"):
            runner.orchestrate_four_phases(
                prepare_phase=prepare, execute_phase=execute, validate_phase=validate,
                emit_event=lambda _event: None, persist_phase_result=lambda *_: None,
            )
        self.assertEqual(order, ["pristine"])

    def test_reference_failure_stops_before_reset(self):
        order: list[str] = []

        def prepare(_phase): return {"event_fields": {}}
        def execute(phase, _):
            order.append(phase)
            return {"phase": phase, "returncode": 0, "stop_reason": None,
                    "evidence_dir": "e", "logs_dir": "l"}
        def validate(phase, *_):
            if phase == "reference": raise runner.GateError("bad reference")
            return {"status": runner.PHASE_VALIDATION_STATUS[phase],
                    "snapshot": {"normalization": "Excludes mtimes, container ID/hostname, and other ephemeral metadata."}}
        with self.assertRaisesRegex(runner.GateError, "bad reference"):
            runner.orchestrate_four_phases(
                prepare_phase=prepare, execute_phase=execute, validate_phase=validate,
                emit_event=lambda _event: None, persist_phase_result=lambda *_: None,
            )
        self.assertEqual(order, ["pristine", "reference"])

    def test_reset_mismatch_rejects_qualification_summary(self):
        order: list[str] = []

        def prepare(_phase): return {"event_fields": {}}
        def execute(phase, _):
            order.append(phase)
            return {"phase": phase, "returncode": 0, "stop_reason": None,
                    "evidence_dir": "e", "logs_dir": "l"}
        def validate(phase, *_):
            state = "different" if phase == "reset-02" else "baseline"
            return {"status": runner.PHASE_VALIDATION_STATUS[phase],
                    "snapshot": {"normalization": "Excludes mtimes, container ID/hostname, and other ephemeral metadata.",
                                 "state": state}}
        with self.assertRaisesRegex(runner.GateError, "snapshots differ"):
            runner.orchestrate_four_phases(
                prepare_phase=prepare, execute_phase=execute, validate_phase=validate,
                emit_event=lambda _event: None, persist_phase_result=lambda *_: None,
            )
        self.assertEqual(order, list(runner.PHASE_SEQUENCE))

    def test_bad_result_shape_stops_before_validation_and_next_phase(self):
        called = []
        def prepare(_phase): return {"event_fields": {}}
        def execute(phase, _):
            called.append(phase)
            return {"phase": phase, "returncode": 0, "stop_reason": None, "evidence_dir": "e"}
        def validate(*_): self.fail("validation must not run for malformed result")
        with self.assertRaisesRegex(runner.GateError, "missing required fields"):
            runner.orchestrate_four_phases(
                prepare_phase=prepare, execute_phase=execute, validate_phase=validate,
                emit_event=lambda _event: None, persist_phase_result=lambda *_: None,
            )
        self.assertEqual(called, ["pristine"])

    def test_wrong_phase_identity_stops_before_validation_and_next_phase(self):
        executed = []
        def prepare(_phase): return {"event_fields": {}}
        def execute(phase, _context):
            executed.append(phase)
            return {"phase": f"engineering-{phase}", "returncode": 0,
                    "stop_reason": None, "evidence_dir": "e", "logs_dir": "l"}
        def validate(*_): self.fail("validation must not run for a mismatched phase identity")
        with self.assertRaisesRegex(runner.GateError, "identity/exit state is invalid"):
            runner.orchestrate_four_phases(
                prepare_phase=prepare, execute_phase=execute, validate_phase=validate,
                emit_event=lambda _event: None, persist_phase_result=lambda *_: None,
            )
        self.assertEqual(executed, ["pristine"])

    def test_callback_signature_error_is_exposed_before_any_phase(self):
        called = []
        with self.assertRaisesRegex(runner.GateError, "callback signature mismatch"):
            runner.orchestrate_four_phases(
                prepare_phase=lambda: called.append("prepare"),
                execute_phase=lambda *_: {}, validate_phase=lambda *_: {},
                emit_event=lambda *_: None, persist_phase_result=lambda *_: None,
            )
        self.assertEqual(called, [])

    def test_incomplete_pipeline_cannot_produce_summary(self):
        incomplete = {
            "pipeline_status": "ALL_FOUR_PHASES_VALIDATED",
            "phase_results": {"pristine": {"validation_status": runner.PHASE_VALIDATION_STATUS["pristine"]}},
            "comparison_to_pristine": {},
            "snapshot_sha256": {},
        }
        with self.assertRaises(runner.GateError):
            runner.build_pipeline_summary(incomplete, {}, synthetic_only=True)

    def test_summary_rejects_wrong_synthetic_identity_and_missing_phase(self):
        pipeline, _, _, _, _ = self._run_pipeline()
        summary = runner.build_pipeline_summary(pipeline, {}, synthetic_only=True)
        invalid = dict(summary)
        invalid["formal_claim_created"] = True
        with self.assertRaisesRegex(runner.GateError, "could be confused"):
            runner.validate_pipeline_summary(invalid)
        invalid = dict(summary)
        invalid["phase_results"] = dict(summary["phase_results"])
        invalid["phase_results"].pop("reset-02")
        with self.assertRaisesRegex(runner.GateError, "omits a phase"):
            runner.validate_pipeline_summary(invalid)
        invalid = json.loads(json.dumps(summary))
        invalid["phase_results"]["pristine"]["verifier"]["reward"] = "1"
        with self.assertRaisesRegex(runner.GateError, "Verifier outcome"):
            runner.validate_pipeline_summary(invalid)

    def test_task131_container_uses_production_mount_builder_and_restrictions(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            runtime, tests, evidence, logs, home = [root / name for name in ("runtime", "tests", "evidence", "logs", "home")]
            deps = root / "pytest_deps"
            for path in (runtime, tests, evidence, logs, home, deps): path.mkdir()
            (deps / runner.PYTEST_DEPS_FILENAME).write_text(json.dumps({
                "schema": runner.PYTEST_DEPS_MANIFEST,
                "distributions": runner.PINNED_VERIFIER_DISTRIBUTIONS,
            }), encoding="utf-8")
            argv = runner.task131_synthetic_container_argv(
                "task131-e2e-pristine", runtime, tests, evidence, logs, home, phase="pristine",
            )
            joined = " ".join(argv)
            self.assertIn(f"src={home.resolve()},dst=/home/user", joined)
            self.assertIn("--network none", joined)
            self.assertIn("--cpus=1", argv)
            self.assertIn("--memory=2g", argv)
            self.assertIn("--pids-limit=256", argv)
            self.assertNotIn("--privileged", argv)
            self.assertNotIn("--gpus", joined)
            self.assertNotIn("/var/run/docker.sock", joined)
            self.assertIn("--pull=never", argv)


if __name__ == "__main__":
    unittest.main(verbosity=2)

"""Run the real marker producer and trainer consumer without launching a child."""
from contextlib import contextmanager
import json
import os
import subprocess
import unittest
from unittest.mock import patch

from test_r3_protocol190_binding_integration import ROOT, frozen_fixture, load_module


@contextmanager
def dispatched_fixture():
    with frozen_fixture() as f:
        supervisor = load_module("marker_supervisor", ROOT / "scripts/r3_sft_job_supervisor.py")
        audit = {
            "host": "lh4090-node031", "gpu_idle": True,
            "disk_projected_free_bytes": 1_200_000_000_000,
            "related_processes": [],
            "gpus": [{"index": i, "memory_used_mib": 0, "utilization_percent": 0} for i in range(8)],
        }
        (f.status / "protocol190_training_preflight_attestation.json").write_text("{}\n")

        def transport(argv, **kwargs):
            if argv[:2] != ["tmux", "new-session"]:
                raise AssertionError(f"unexpected external command: {argv}")
            return subprocess.CompletedProcess(argv, 0, "", "")

        with (
            patch.object(f.executor, "R3_ROOT", f.data.parent),
            patch.object(f.executor, "import_runtime_modules", return_value=(f.trainer, None, supervisor)),
            patch.object(f.executor, "launch_audit", return_value=audit),
            patch.object(f.trainer, "live_host_audit", return_value=audit),
            patch.object(supervisor, "session_exists", return_value=False),
            patch.object(supervisor.subprocess, "run", side_effect=transport) as transport_mock,
        ):
            f.executor.dispatch("training")
            claim_path = f.status / f"{f.executor.JOB_TRAIN}.claim.json"
            claim = json.loads(claim_path.read_text())
            f.marker_path = f.status / f"{f.executor.JOB_TRAIN}.tmux_submission_attempted.json"
            f.supervisor = supervisor
            f.claim_path = claim_path
            f.transport_mock = transport_mock
            with patch.dict(os.environ, claim["environment"]):
                yield f


class DispatchMarkerIntegrationTests(unittest.TestCase):
    def test_real_dispatch_marker_passes_executor_and_trainer_guards(self):
        with dispatched_fixture() as f:
            outer = f.executor.require_claimed_child("training")
            inner = f.trainer.require_protocol190_training_dispatch()
            self.assertEqual(outer, inner)
            self.assertIs(json.loads(f.marker_path.read_text())["resume_permitted"], False)
            self.assertEqual(f.transport_mock.call_count, 1)

    def test_real_train_entry_crosses_dispatch_guard_before_runtime_or_model(self):
        class ReachedRuntimeBoundary(Exception):
            pass
        with dispatched_fixture() as f:
            with patch.object(f.trainer, "runtime_identity", side_effect=ReachedRuntimeBoundary):
                with self.assertRaises(ReachedRuntimeBoundary):
                    f.trainer.train()
            self.assertFalse(f.trainer.RUN_DIR.exists())

    def test_historical_missing_field_is_rejected(self):
        with dispatched_fixture() as f:
            marker = json.loads(f.marker_path.read_text())
            marker.pop("resume_permitted", None)
            f.marker_path.write_text(json.dumps(marker))
            with self.assertRaisesRegex(RuntimeError, "tmux submission marker"):
                f.trainer.require_protocol190_training_dispatch()

    def test_non_false_resume_values_are_rejected(self):
        with dispatched_fixture() as f:
            marker = json.loads(f.marker_path.read_text())
            for value in (None, True, 0, "false"):
                with self.subTest(value=value):
                    marker["resume_permitted"] = value
                    f.marker_path.write_text(json.dumps(marker))
                    with self.assertRaisesRegex(RuntimeError, "tmux submission marker"):
                        f.trainer.require_protocol190_training_dispatch()

    def test_changed_claim_hash_is_rejected(self):
        with dispatched_fixture() as f:
            marker = json.loads(f.marker_path.read_text())
            marker["claim_sha256"] = "0" * 64
            f.marker_path.write_text(json.dumps(marker))
            with self.assertRaisesRegex(RuntimeError, "tmux submission marker"):
                f.trainer.require_protocol190_training_dispatch()

    def test_duplicate_submit_never_reaches_transport(self):
        with dispatched_fixture() as f:
            with self.assertRaises(FileExistsError):
                f.supervisor.submit_tmux_supervisor(f.claim_path, ROOT / "scripts/r3_sft_job_supervisor.py")
            self.assertEqual(f.transport_mock.call_count, 1)


if __name__ == "__main__":
    unittest.main()

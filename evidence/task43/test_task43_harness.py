from __future__ import annotations

import hashlib
import subprocess
import tempfile
import unittest
from pathlib import Path

from task43_harness import (
    LiveOps,
    PreflightError,
    PreflightPlan,
    classify_process_scan,
    run_model_free_preflight,
    scan_ray_processes,
    wait_for_owned_process_exit,
)


class ProcessScanContractTests(unittest.TestCase):
    def test_rc0_with_pid_is_present(self):
        result = classify_process_scan(0, "17\n23\n", "")
        self.assertEqual((result.state, result.pids), ("PRESENT", (17, 23)))

    def test_rc1_with_empty_streams_is_the_only_no_match(self):
        result = classify_process_scan(1, "", "")
        self.assertEqual((result.state, result.pids), ("EMPTY", ()))

    def test_rc0_empty_is_ambiguous_not_idle(self):
        with self.assertRaisesRegex(PreflightError, "PROCESS_SCAN_AMBIGUOUS"):
            classify_process_scan(0, "", "")

    def test_nonempty_stderr_is_never_silently_accepted(self):
        with self.assertRaisesRegex(PreflightError, "PROCESS_SCAN_FAILED"):
            classify_process_scan(1, "", "warning")

    def test_other_nonzero_is_failure(self):
        with self.assertRaisesRegex(PreflightError, "PROCESS_SCAN_FAILED"):
            classify_process_scan(2, "", "")

    def test_malformed_pid_is_failure(self):
        with self.assertRaisesRegex(PreflightError, "PROCESS_SCAN_AMBIGUOUS"):
            classify_process_scan(0, "not-a-pid\n", "")

    def test_timeout_is_failure(self):
        def timeout(*args, **kwargs):
            raise subprocess.TimeoutExpired(args[0], kwargs["timeout"])

        with self.assertRaisesRegex(PreflightError, "PROCESS_SCAN_TIMEOUT"):
            scan_ray_processes(run=timeout)


class FakeOps(LiveOps):
    def __init__(self, host, gpus, pids, ray_state, free):
        self._host = host
        self._gpus = gpus
        self._pids = pids
        self._ray_state = ray_state
        self._free = free

    def host(self):
        return self._host

    def gpus(self):
        return self._gpus

    def compute_pids(self):
        return self._pids

    def ray_processes(self):
        from task43_harness import ProcessScan

        return ProcessScan(self._ray_state, (), 1, "", "")

    def free_bytes(self):
        return self._free


class SharedPreflightTests(unittest.TestCase):
    def make_plan(self, root: Path, free=1_110_000_000_000):
        task_root = root / "task"
        task_root.mkdir()
        model = root / "model"
        model.mkdir()
        config = root / "config.json"
        config.write_text('{"frozen":true}\n', encoding="utf-8")
        output = task_root / "stageB_attempt001"
        return (
            PreflightPlan(
                expected_host="lh4090-node031",
                task_root=task_root,
                output_root=output,
                claim_paths=(task_root / "DIAGNOSTIC_CLAIM.json", task_root / "TRAIN_CLAIM.json"),
                model_path=model,
                config_path=config,
                expected_config_sha256=hashlib.sha256(config.read_bytes()).hexdigest(),
                absolute_deadline_epoch=2_000_000_000,
                disk_guard_bytes=1_000_000_000_000,
                reservation_bytes=2_000_000_000,
            ),
            free,
        )

    @staticmethod
    def idle_gpus():
        return [
            {"index": i, "uuid": f"GPU-{i}", "memory_mib": 0, "util_pct": 0}
            for i in range(8)
        ]

    def test_common_helper_passes_and_projects_actual_guard(self):
        with tempfile.TemporaryDirectory() as temp:
            plan, free = self.make_plan(Path(temp))
            ops = FakeOps("lh4090-node031", self.idle_gpus(), (), "EMPTY", free)
            result = run_model_free_preflight(plan, ops, now_epoch=1_900_000_000)
            self.assertEqual(result["status"], "PASS_MODEL_FREE_PREFLIGHT")
            self.assertEqual(result["free_bytes"], free)
            self.assertEqual(result["reservation_bytes"], 2_000_000_000)
            self.assertEqual(result["projected_free_bytes"], free - 2_000_000_000)
            self.assertEqual(result["disk_guard_bytes"], 1_000_000_000_000)
            self.assertEqual(result["model_calls"], 0)
            self.assertFalse(result["claim_created"])
            self.assertFalse(result["ray_initialized"])

    def test_exact_guard_boundary_passes_and_one_byte_below_fails(self):
        with tempfile.TemporaryDirectory() as temp:
            plan, _ = self.make_plan(Path(temp))
            exact = FakeOps(
                "lh4090-node031", self.idle_gpus(), (), "EMPTY",
                plan.disk_guard_bytes + plan.reservation_bytes,
            )
            self.assertEqual(
                run_model_free_preflight(plan, exact, now_epoch=1_900_000_000)["projected_free_bytes"],
                plan.disk_guard_bytes,
            )
            below = FakeOps(
                "lh4090-node031", self.idle_gpus(), (), "EMPTY",
                plan.disk_guard_bytes + plan.reservation_bytes - 1,
            )
            with self.assertRaisesRegex(PreflightError, "PROJECTED_DISK_GUARD_FAIL"):
                run_model_free_preflight(plan, below, now_epoch=1_900_000_000)

    def test_external_compute_pid_blocks(self):
        with tempfile.TemporaryDirectory() as temp:
            plan, free = self.make_plan(Path(temp))
            ops = FakeOps("lh4090-node031", self.idle_gpus(), (123,), "EMPTY", free)
            with self.assertRaisesRegex(PreflightError, "EXTERNAL_COMPUTE_PIDS_PRESENT"):
                run_model_free_preflight(plan, ops, now_epoch=1_900_000_000)

    def test_ray_service_blocks(self):
        with tempfile.TemporaryDirectory() as temp:
            plan, free = self.make_plan(Path(temp))
            ops = FakeOps("lh4090-node031", self.idle_gpus(), (), "PRESENT", free)
            with self.assertRaisesRegex(PreflightError, "RAY_SERVICES_PRESENT"):
                run_model_free_preflight(plan, ops, now_epoch=1_900_000_000)

    def test_config_hash_mismatch_blocks_before_resource_gate(self):
        with tempfile.TemporaryDirectory() as temp:
            plan, free = self.make_plan(Path(temp))
            plan.config_path.write_text('{"frozen":false}\n', encoding="utf-8")
            ops = FakeOps("lh4090-node031", self.idle_gpus(), (), "EMPTY", free)
            with self.assertRaisesRegex(PreflightError, "FROZEN_CONFIG_HASH_MISMATCH"):
                run_model_free_preflight(plan, ops, now_epoch=1_900_000_000)

    def test_frozen_input_hash_is_bound_and_reported(self):
        with tempfile.TemporaryDirectory() as temp:
            plan, free = self.make_plan(Path(temp))
            frozen_input = plan.task_root / "input.json"
            frozen_input.write_bytes(b'{"rows":16}\n')
            expected = hashlib.sha256(frozen_input.read_bytes()).hexdigest()
            plan = PreflightPlan(
                expected_host=plan.expected_host,
                task_root=plan.task_root,
                output_root=plan.output_root,
                claim_paths=plan.claim_paths,
                model_path=plan.model_path,
                config_path=plan.config_path,
                expected_config_sha256=plan.expected_config_sha256,
                absolute_deadline_epoch=plan.absolute_deadline_epoch,
                expected_file_sha256=((frozen_input, expected),),
            )
            ops = FakeOps("lh4090-node031", self.idle_gpus(), (), "EMPTY", free)
            result = run_model_free_preflight(plan, ops, now_epoch=1_900_000_000)
            self.assertEqual(result["bound_file_sha256"][str(frozen_input.resolve())], expected)

    def test_frozen_input_hash_mismatch_blocks_before_resource_gate(self):
        with tempfile.TemporaryDirectory() as temp:
            plan, _ = self.make_plan(Path(temp))
            frozen_input = plan.task_root / "input.json"
            frozen_input.write_bytes(b"frozen\n")
            plan = PreflightPlan(
                expected_host=plan.expected_host,
                task_root=plan.task_root,
                output_root=plan.output_root,
                claim_paths=plan.claim_paths,
                model_path=plan.model_path,
                config_path=plan.config_path,
                expected_config_sha256=plan.expected_config_sha256,
                absolute_deadline_epoch=plan.absolute_deadline_epoch,
                expected_file_sha256=((frozen_input, "0" * 64),),
            )
            ops = FakeOps("lh4090-node031", self.idle_gpus(), (), "EMPTY", 1_110_000_000_000)
            with self.assertRaisesRegex(PreflightError, "FROZEN_FILE_HASH_MISMATCH"):
                run_model_free_preflight(plan, ops, now_epoch=1_900_000_000)


class ShutdownWaitTests(unittest.TestCase):
    class Clock:
        def __init__(self):
            self.value = 0.0

        def monotonic(self):
            return self.value

        def sleep(self, duration):
            self.value += duration

    class SequenceOps:
        def __init__(self, process_rows, compute_rows):
            self.process_rows = list(process_rows)
            self.compute_rows = list(compute_rows)
            self.process_index = 0
            self.compute_index = 0

        @staticmethod
        def _next_or_last(rows, index):
            if index < len(rows):
                return rows[index], index + 1
            return (rows[-1] if rows else ()), index

        def process_pids(self, _pids):
            result, self.process_index = self._next_or_last(
                self.process_rows, self.process_index
            )
            return result

        def compute_pids(self):
            result, self.compute_index = self._next_or_last(
                self.compute_rows, self.compute_index
            )
            return result

    def run_wait(self, ops, **kwargs):
        clock = self.Clock()
        return wait_for_owned_process_exit(
            (11, 12),
            ops,
            timeout_seconds=kwargs.get("timeout_seconds", 3),
            poll_interval_seconds=1,
            monotonic=clock.monotonic,
            sleep=clock.sleep,
        )

    def test_waits_for_recorded_workers_to_exit_naturally(self):
        result = self.run_wait(
            self.SequenceOps([(11, 12), (12,), ()], [(11, 12), (12,), ()])
        )
        self.assertEqual(result["status"], "PASS_OWNED_PROCESSES_EXITED_NATURALLY")
        self.assertEqual(result["elapsed_seconds"], 2.0)
        self.assertEqual(result["signals_sent"], 0)

    def test_unowned_compute_pid_fails_immediately(self):
        result = self.run_wait(
            self.SequenceOps([(11, 12)], [(11, 99)])
        )
        self.assertEqual(result["status"], "FAIL_UNOWNED_COMPUTE_PID")
        self.assertEqual(result["observations"][0]["unowned_compute_pids"], [99])

    def test_timeout_preserves_remaining_pids_without_signalling(self):
        result = self.run_wait(
            self.SequenceOps([(11, 12)], [(11, 12)]), timeout_seconds=2
        )
        self.assertEqual(result["status"], "TIMEOUT_OWNED_PROCESSES_REMAIN")
        self.assertEqual(result["elapsed_seconds"], 2.0)
        self.assertEqual(result["observations"][-1]["owned_process_pids_alive"], [11, 12])
        self.assertEqual(result["signals_sent"], 0)

    def test_duplicate_owned_pid_set_is_rejected(self):
        with self.assertRaisesRegex(PreflightError, "OWNED_PID_SET_INVALID"):
            wait_for_owned_process_exit((11, 11), self.SequenceOps([()], [()]), timeout_seconds=0)


if __name__ == "__main__":
    unittest.main(verbosity=2)

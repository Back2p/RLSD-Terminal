from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest


REPO_ROOT = Path(__file__).resolve().parents[3]
PROBE = Path(__file__).with_name("torchrun_worker_probe.py")
BASELINE_ROOT = Path(os.environ.get("TASK111_BASELINE_SOURCE_ROOT", "/nonexistent/task110-baseline"))
for relative in ("handoff/task98/runtime", "handoff/task98r/runtime"):
    runtime_path = str(REPO_ROOT / relative)
    if runtime_path not in sys.path:
        sys.path.insert(0, runtime_path)


class Task111TorchrunInitializationTests(unittest.TestCase):
    def _run_two_rank(self, *, source_root: Path, case: str,
                      label: str, expected_error: str = "") -> tuple[list[dict], str]:
        with tempfile.TemporaryDirectory(prefix=f"task111-{case}-") as tmp:
            temp_root = Path(tmp)
            output_root = temp_root / "probe_output"
            output_root.mkdir(mode=0o700)
            log_dir = temp_root / "torchrun_logs"
            command = [
                sys.executable, "-m", "torch.distributed.run", "--standalone",
                "--nnodes=1", "--nproc-per-node=2", "--max-restarts=0",
                "--tee=3", "--log-dir", str(log_dir), str(PROBE),
                "--repo-root", str(source_root), "--output-root", str(output_root),
                "--case", case,
            ]
            if expected_error:
                command.extend(["--expected-error", expected_error])
            env = dict(os.environ)
            env["CUDA_VISIBLE_DEVICES"] = ""
            env["PYTHONUNBUFFERED"] = "1"
            completed = subprocess.run(
                command, cwd=REPO_ROOT, env=env, capture_output=True,
                text=True, timeout=90, check=False,
            )
            combined = completed.stdout + completed.stderr
            evidence_dir_value = os.environ.get("TASK111_EVIDENCE_DIR")
            if evidence_dir_value:
                evidence_dir = Path(evidence_dir_value)
                evidence_dir.mkdir(parents=True, exist_ok=True)
                evidence_path = evidence_dir / f"TASK111_TORCHRUN_{label}_{time.time_ns()}.log"
                with evidence_path.open("x", encoding="utf-8") as stream:
                    stream.write(combined)
            self.assertEqual(completed.returncode, 0, combined[-12000:])
            pattern = "worker_rank*.json" if case == "worker" else "lifecycle_rank*.json"
            rows = [json.loads(record.read_text()) for record in output_root.glob(pattern)]
            return rows, combined

    def test_original_task110_worker_reproduces_uninitialized_group_failure(self):
        self.assertTrue(BASELINE_ROOT.is_dir(),
                        "set TASK111_BASELINE_SOURCE_ROOT to the clean Task110 source checkout")
        rows, _ = self._run_two_rank(
            source_root=BASELINE_ROOT, case="worker", label="baseline_worker",
            expected_error="requires initialized eight-rank torch.distributed",
        )
        self.assertEqual(len(rows), 2)
        self.assertEqual({row["rank"] for row in rows}, {0, 1})
        self.assertTrue(all(not row["worker_process_group_initialized"] for row in rows))
        self.assertTrue(all(not row["model_loader_called"] for row in rows))

    def test_two_rank_cpu_gloo_collective_and_normal_cleanup(self):
        rows, _ = self._run_two_rank(source_root=REPO_ROOT, case="lifecycle",
                                     label="current_lifecycle")
        self.assertEqual(len(rows), 2)
        self.assertEqual({row["rank"] for row in rows}, {0, 1})
        self.assertTrue(all(row["backend"] == "gloo" for row in rows))
        self.assertTrue(all(row["world_size"] == 2 and row["collective_sum"] == 3 for row in rows))
        self.assertTrue(all(row["destroyed_on_exit"] for row in rows))

    def test_actual_worker_crosses_init_gate_and_cleans_group_on_cpu_guard(self):
        rows, _ = self._run_two_rank(
            source_root=REPO_ROOT, case="worker", label="current_worker",
            expected_error="requires CUDA/NCCL; CPU/Gloo is test-only",
        )
        self.assertEqual(len(rows), 2)
        self.assertEqual({row["rank"] for row in rows}, {0, 1})
        self.assertTrue(all(row["backend"] == "gloo" for row in rows))
        self.assertTrue(all(row["worker_process_group_initialized"] for row in rows))
        self.assertTrue(all(row["collective_sum"] == 3 for row in rows))
        self.assertTrue(all(row["worker_process_group_destroyed_after_error"] for row in rows))
        self.assertTrue(all(not row["model_loader_called"] for row in rows))

    def test_worker_rejects_unexpected_preinitialized_group_without_destroying_it(self):
        import torch
        import torch.distributed as dist
        from task98_sft_executor import _initialize_task98_process_group

        with tempfile.TemporaryDirectory(prefix="task111-preinitialized-") as tmp:
            rendezvous = Path(tmp) / "gloo-rendezvous"
            dist.init_process_group(
                backend="gloo", init_method=f"file://{rendezvous}", rank=0, world_size=1,
            )
            try:
                with self.assertRaisesRegex(RuntimeError, "already initialized"):
                    _initialize_task98_process_group(
                        torch, dist, rank=0, local_rank=0, world=1,
                        expected_world_size=1,
                    )
                self.assertTrue(dist.is_initialized(),
                                "worker must not destroy a group it did not create")
            finally:
                dist.destroy_process_group()


if __name__ == "__main__":
    unittest.main(verbosity=2)

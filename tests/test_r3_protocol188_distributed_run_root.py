from __future__ import annotations

import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
PROBE = ROOT / "tests/fixtures/r3_protocol188_gloo_run_root.py"


def pinned_torch_gloo_available() -> bool:
    check = subprocess.run(
        [
            sys.executable,
            "-c",
            "import torch, torch.distributed as d; "
            "assert d.is_available() and d.is_gloo_available()",
        ],
        capture_output=True,
        text=True,
    )
    return check.returncode == 0


@unittest.skipUnless(pinned_torch_gloo_available(), "Torch/Gloo unavailable in this interpreter")
class R3Protocol188DistributedRunRootTests(unittest.TestCase):
    def run_four_ranks(self, scenario: str, root: Path, results: Path) -> list[dict[str, object]]:
        results.mkdir(parents=True, exist_ok=False)
        env = os.environ.copy()
        env["CUDA_VISIBLE_DEVICES"] = ""
        argv = [
            sys.executable,
            "-m",
            "torch.distributed.run",
            "--standalone",
            "--nnodes=1",
            "--nproc_per_node=4",
            "--max_restarts=0",
            str(PROBE),
            "--scenario",
            scenario,
            "--root",
            str(root),
            "--results",
            str(results),
        ]
        child = subprocess.Popen(
            argv,
            cwd=ROOT,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            start_new_session=True,
        )
        try:
            output, _ = child.communicate(timeout=60)
        except subprocess.TimeoutExpired:
            os.killpg(child.pid, signal.SIGTERM)
            try:
                output, _ = child.communicate(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                output, _ = child.communicate()
            self.fail(f"4-rank CPU/Gloo probe timed out for {scenario}:\n{output}")
        self.assertEqual(child.returncode, 0, output)
        records = [json.loads((results / f"rank{rank}.json").read_text()) for rank in range(4)]
        self.assertEqual([record["rank"] for record in records], [0, 1, 2, 3])
        return records

    def test_rank_skew_claim_initializes_shared_root_once(self):
        with tempfile.TemporaryDirectory(prefix="r3-protocol188-skew-") as temp:
            root = Path(temp) / "run"
            results = Path(temp) / "results"
            records = self.run_four_ranks("success", root, results)
            self.assertEqual([record["status"] for record in records], ["PASS"] * 4)
            self.assertEqual(len({json.dumps(record["record"], sort_keys=True) for record in records}), 1)
            self.assertEqual(
                json.loads((root / "RUN_STARTED.json").read_text()),
                {"creator_rank": 0},
            )
            self.assertEqual(sorted(path.name for path in root.iterdir()), ["RUN_STARTED.json", "exports", "metrics"])

    def test_preexisting_root_fails_all_ranks_without_modification(self):
        with tempfile.TemporaryDirectory(prefix="r3-protocol188-existing-") as temp:
            root = Path(temp) / "run"
            root.mkdir()
            sentinel = root / "keep.bin"
            sentinel.write_bytes(b"immutable-existing-root")
            before = sentinel.read_bytes()
            records = self.run_four_ranks("preexisting", root, Path(temp) / "results")
            self.assertEqual([record["status"] for record in records], ["FAIL_CLOSED"] * 4)
            self.assertEqual(len({record["error"] for record in records}), 1)
            self.assertIn("FileExistsError", records[0]["error"])
            self.assertEqual(sentinel.read_bytes(), before)
            self.assertEqual(list(root.iterdir()), [sentinel])

    def test_rank_zero_initializer_error_reaches_all_ranks_without_hang(self):
        with tempfile.TemporaryDirectory(prefix="r3-protocol188-init-error-") as temp:
            root = Path(temp) / "run"
            records = self.run_four_ranks("initializer_error", root, Path(temp) / "results")
            self.assertEqual([record["status"] for record in records], ["FAIL_CLOSED"] * 4)
            self.assertEqual(len({record["error"] for record in records}), 1)
            self.assertIn("synthetic rank-zero initialization failure", records[0]["error"])
            self.assertTrue((root / "metrics").is_dir())
            self.assertFalse((root / "RUN_STARTED.json").exists())


if __name__ == "__main__":
    unittest.main()

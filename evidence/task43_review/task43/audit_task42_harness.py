"""CPU-only reproductions of two defects in the preserved Task42 harness.

PASS means the historical defect was reproduced, not that a repaired harness
or the production training path passed. No torch/Ray import or remote activity.
"""
import ast
from pathlib import Path
from types import SimpleNamespace
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1] / "task42"


def extract(path, name):
    tree = ast.parse(path.read_text())
    node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)
    return compile(ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[])), str(path), "exec")


class HistoricalDefectReproduction(unittest.TestCase):
    def test_empty_ps_selection_raises_in_actual_task42_preflight(self):
        def check_output(argv, **kwargs):
            if argv[0] == "ps":
                raise subprocess.CalledProcessError(1, argv, output="", stderr="")
            raise AssertionError("unexpected command")
        absent = SimpleNamespace(exists=lambda: False)
        class Root:
            def is_dir(self): return True
            def __truediv__(self, name): return absent
        ns = {
            "os": SimpleNamespace(uname=lambda: SimpleNamespace(nodename="lh4090-node031")),
            "TASK42_ROOT": Root(),
            "_host_gpus": lambda: [{"memory_mib": 0} for _ in range(8)],
            "_compute_pids": lambda: set(),
            "subprocess": SimpleNamespace(check_output=check_output),
        }
        exec(extract(ROOT / "task42_gpu_mapping_smoke_attempt003.py", "_assert_live_preflight"), ns)
        with self.assertRaises(subprocess.CalledProcessError):
            ns["_assert_live_preflight"]()

    def test_remote_handle_rpc_rank_access_in_actual_task42_dispatch(self):
        # Ray Python ActorHandle exposes remote methods, not instance data.
        handle = SimpleNamespace(task42_attest_device=SimpleNamespace(remote=lambda x: x))
        executor = SimpleNamespace(workers=[handle], driver_worker=SimpleNamespace(rpc_rank=0))
        ns = {}
        exec(extract(ROOT / "task42_vllm_probe.py", "_run_workers"), ns)
        with self.assertRaisesRegex(AttributeError, "rpc_rank"):
            ns["_run_workers"](executor, "init_worker", [{"rank": i} for i in range(4)])


if __name__ == "__main__":
    unittest.main(verbosity=2)

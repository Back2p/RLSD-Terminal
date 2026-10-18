import importlib.util
import json
from pathlib import Path
import tempfile
import unittest


TASK88_RUNNER = Path("/mnt/data/ywj/task88_grpo_20261018/runtime_revision_4/task88_runner_bv2.py")


@unittest.skipUnless(TASK88_RUNNER.is_file(), "requires the pinned server Task88 runner")
class ActualTask88WorkerContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("task89_actual_task88_worker_contract", TASK88_RUNNER)
        cls.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.module)

    def _invoke(self, plan):
        plan["plan_sha256"] = self.module.canonical_sha(plan)
        with tempfile.TemporaryDirectory(prefix="task89-worker-plan-contract-") as temp:
            path = Path(temp) / "plan.json"
            path.write_text(json.dumps(plan, sort_keys=True), encoding="utf-8")
            self.module.worker_main("B", path)

    def test_actual_worker_main_requires_arm_before_claim_or_model_access(self):
        with self.assertRaises(KeyError):
            self._invoke({"schema": "task89-m3-low-lr-grpo-one-shot-plan-v1"})

    def test_valid_arm_reaches_preclaim_run_root_guard_without_model_access(self):
        with self.assertRaisesRegex(self.module.Task88Error, "already-consumed claim/run root"):
            self._invoke({
                "schema": "task89-m3-low-lr-grpo-one-shot-plan-v1",
                "arm": "B",
                "run_root": "/nonexistent/task89-test-run-root",
                "claim_path": "/nonexistent/task89-test-claim.json",
            })


if __name__ == "__main__":
    unittest.main(verbosity=2)

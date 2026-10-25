from __future__ import annotations

import importlib.util
import hashlib
import json
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("step3_dev40_runner", ROOT / "scripts/step3_dev40_runner.py")
assert SPEC is not None and SPEC.loader is not None
RUNNER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RUNNER)
CONFIG = json.loads((ROOT / "configs/step3_dev40_v1.json").read_text(encoding="utf-8"))


def valid_entries() -> list[dict[str, object]]:
    rows = []
    for task_index in range(10):
        task = f"task_{task_index:06d}_example"
        for seed, slot in ((311, 0), (311, 1), (313, 0), (313, 1)):
            order = len(rows)
            rows.append({"order": order, "task_id": task, "seed": seed, "slot": slot})
    return rows


class Step3Dev40ContractTests(unittest.TestCase):
    def test_config_freezes_step3_dtype_gpu_and_budget(self) -> None:
        RUNNER.validate_config(CONFIG)
        self.assertEqual(CONFIG["model"]["runtime_dtype"], "bfloat16")
        self.assertEqual(CONFIG["evaluation"]["tensor_parallel_size"], 4)
        self.assertEqual(CONFIG["evaluation"]["slot_count"], 40)

    def test_exact_40_slot_order_passes(self) -> None:
        RUNNER.validate_slot_grid(valid_entries())

    def test_missing_duplicate_or_reordered_slot_rejected(self) -> None:
        rows = valid_entries()
        with self.assertRaises(RUNNER.EvalGateError):
            RUNNER.validate_slot_grid(rows[:-1])
        duplicate = valid_entries()
        duplicate[-1] = dict(duplicate[-2])
        with self.assertRaises(RUNNER.EvalGateError):
            RUNNER.validate_slot_grid(duplicate)
        reordered = valid_entries()
        reordered[0], reordered[1] = reordered[1], reordered[0]
        with self.assertRaises(RUNNER.EvalGateError):
            RUNNER.validate_slot_grid(reordered)

    def test_old_model_path_and_wrong_runtime_rejected(self) -> None:
        wrong_path = json.loads(json.dumps(CONFIG))
        wrong_path["model"]["path"] = "/mnt/data/ywj/old_m3"
        with self.assertRaises(RUNNER.EvalGateError):
            RUNNER.validate_config(wrong_path)
        wrong_dtype = json.loads(json.dumps(CONFIG))
        wrong_dtype["model"]["runtime_dtype"] = "float32"
        with self.assertRaises(RUNNER.EvalGateError):
            RUNNER.validate_config(wrong_dtype)
        wrong_tp = json.loads(json.dumps(CONFIG))
        wrong_tp["evaluation"]["tensor_parallel_size"] = 8
        with self.assertRaises(RUNNER.EvalGateError):
            RUNNER.validate_config(wrong_tp)

    def test_protocol_change_rejected(self) -> None:
        wrong_sampling = json.loads(json.dumps(CONFIG))
        wrong_sampling["evaluation"]["sampling"]["temperature"] = 0.1
        with self.assertRaises(RUNNER.EvalGateError):
            RUNNER.validate_config(wrong_sampling)
        wrong_core = json.loads(json.dumps(CONFIG))
        wrong_core["task86"]["evaluator_core_sha256"] = "0" * 64
        with self.assertRaises(RUNNER.EvalGateError):
            RUNNER.validate_config(wrong_core)
        weak_disk = json.loads(json.dumps(CONFIG))
        weak_disk["resources"]["disk_guard_bytes"] = 1
        with self.assertRaises(RUNNER.EvalGateError):
            RUNNER.validate_config(weak_disk)

    def test_output_cannot_overlap_model_and_fresh_root_is_required(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            cfg = json.loads(json.dumps(CONFIG))
            cfg["run_root"] = str(Path(temp) / "run")
            model = Path(temp) / "run" / "model"
            model.mkdir(parents=True)
            cfg["model"]["path"] = str(model)
            with self.assertRaises(RUNNER.EvalGateError):
                RUNNER.validate_isolation(cfg)

    def test_claim_creation_is_exclusive(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "claim.json"
            RUNNER._write_new_json(path, {"status": "claimed"})
            with self.assertRaises(FileExistsError):
                RUNNER._write_new_json(path, {"status": "claimed-again"})

    def test_model_tree_digest_matches_pinned_core_algorithm(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "b.bin").write_bytes(b"second")
            (root / "a.json").write_bytes(b"first")
            rows, actual = RUNNER._hash_model_tree_once(root, progress=False)
            expected = hashlib.sha256()
            for path in sorted(root.rglob("*")):
                if not path.is_file():
                    continue
                relative = path.relative_to(root).as_posix().encode("utf-8")
                payload = path.read_bytes()
                expected.update(len(relative).to_bytes(8, "big"))
                expected.update(relative)
                expected.update(len(payload).to_bytes(8, "big"))
                expected.update(payload)
            self.assertEqual(actual, expected.hexdigest())
            self.assertEqual([row["path"] for row in rows], ["a.json", "b.bin"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

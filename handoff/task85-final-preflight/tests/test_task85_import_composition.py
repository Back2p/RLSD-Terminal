import ast
import hashlib
import json
import unittest
from pathlib import Path


HANDOFF = Path(__file__).resolve().parents[1]
COMPOSED = HANDOFF / "source/task85_composed/skyrl_train"
BASE = HANDOFF / "source/task83_v2/skyrl-train/skyrl_train"
MANIFEST = HANDOFF / "TASK85_B0_B1_MANIFEST.json"
ACCEPTED_R2A_FLAT_SHA256 = "cf73c2a61b14a7f900d71e2fca24a5980192f5927bdc6d625835b274063df00f"
TASK83_NESTED_SHA256 = "5432601e5664c372659737436597b538ba7811f9aafb287d4c8af90b26d57843"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def find_async_function(tree, name):
    return next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.AsyncFunctionDef) and node.name == name
    )


class Task85ImportCompositionTests(unittest.TestCase):
    def test_task83_entrypoint_imports_the_nested_fsdp_worker(self):
        path = COMPOSED / "entrypoints/main_base.py"
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imports = {
            node.module
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom)
        }
        self.assertIn("skyrl_train.workers.fsdp.fsdp_worker", imports)

    def test_actual_nested_worker_is_exact_accepted_r2a_worker_bytes(self):
        selected = COMPOSED / "workers/fsdp/fsdp_worker.py"
        candidate = COMPOSED / "workers/fsdp_worker.py"
        baseline = BASE / "workers/fsdp/fsdp_worker.py"
        self.assertEqual(sha256(selected), ACCEPTED_R2A_FLAT_SHA256)
        self.assertEqual(sha256(candidate), ACCEPTED_R2A_FLAT_SHA256)
        self.assertEqual(sha256(baseline), TASK83_NESTED_SHA256)
        self.assertNotEqual(sha256(selected), sha256(baseline))

    def test_selected_worker_accepts_version_keyword_used_by_manager(self):
        worker_path = COMPOSED / "workers/fsdp/fsdp_worker.py"
        manager_path = COMPOSED / "weights_manager.py"
        worker_tree = ast.parse(worker_path.read_text(encoding="utf-8"))
        manager_tree = ast.parse(manager_path.read_text(encoding="utf-8"))
        method = find_async_function(worker_tree, "broadcast_to_inference_engines")
        parameters = {arg.arg for arg in method.args.args}
        self.assertIn("task84_policy_version", parameters)

        version_keywords = [
            node
            for node in ast.walk(manager_tree)
            if isinstance(node, ast.keyword) and node.arg == "task84_policy_version"
        ]
        self.assertTrue(version_keywords)

    def test_b0_b1_environment_identity_hashes_recompute(self):
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        shared = manifest["shared_environment"]
        for task in manifest["task_catalog_in_task_order"]:
            identity = {
                "env_class": shared["env_class"],
                "source_commit": shared["source_commit"],
                "dependency_strategy": shared["dependency_strategy"],
                "dependency_relay": shared["dependency_relay"],
                "task_tree_sha256": task["task_tree_sha256"],
                "sif_sha256": task["sif_sha256"],
                "command_timeout_seconds": shared["command_timeout_seconds"],
                "generation_budget_tokens": shared["generation_budget_tokens"],
            }
            encoded = json.dumps(
                identity,
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
            ).encode("utf-8")
            self.assertEqual(
                hashlib.sha256(encoded).hexdigest(),
                task["environment_identity_sha256"],
                task["task_id"],
            )

    def test_b0_b1_slot_count_order_overlap_and_nonreuse(self):
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        batches = {batch["batch"]: batch for batch in manifest["batches"]}
        b0, b1 = batches["B0"], batches["B1"]
        self.assertEqual(len(b0["tasks"]), 4)
        self.assertEqual(len(b1["tasks"]), 4)
        self.assertEqual(
            [task["task_id"] for task in b0["tasks"]],
            [task["task_id"] for task in b1["tasks"]],
        )
        self.assertEqual(
            [slot["rollout_order"] for task in b0["tasks"] for slot in task["slots"]],
            list(range(1, 17)),
        )
        self.assertEqual(
            [slot["rollout_order"] for task in b1["tasks"] for slot in task["slots"]],
            list(range(17, 33)),
        )
        all_slots = [
            slot
            for batch in (b0, b1)
            for task in batch["tasks"]
            for slot in task["slots"]
        ]
        self.assertTrue(all(len(task["slots"]) == 4 for task in b0["tasks"] + b1["tasks"]))
        self.assertTrue(all(slot["seed"] == 17 for slot in all_slots))
        self.assertEqual(len({slot["rollout_uid"] for slot in all_slots}), 32)


if __name__ == "__main__":
    unittest.main()

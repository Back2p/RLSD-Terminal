from __future__ import annotations

import ast
import json
import tempfile
import unittest
from pathlib import Path

from scripts.step3_gpu_runtime_qual import (
    CORE_ENGINE_EXPR,
    QualificationError,
    _create_exclusive_claim,
    extract_core_engine_contract,
    parse_compute_app_rows,
    parse_gpu_rows,
    resolve_cuda_device_binding,
    validate_config,
    validate_vllm_visible_device_parser,
    validate_worker_mapping,
)


def fixture_gpu_rows() -> list[dict]:
    return [
        {
            "index": index,
            "uuid": f"GPU-{index}",
            "name": "NVIDIA GeForce RTX 4090",
            "pci_bus_id": f"00000000:{1 + index * 0x22:02X}:00.0",
            "memory_used_mib": 0,
            "utilization_percent": 0,
        }
        for index in range(8)
    ]


def fixture_worker_rows() -> list[dict]:
    return [
        {
            "pid": 1000 + rank,
            "rank": rank,
            "local_rank": rank,
            "cuda_device": rank,
            "cuda_uuid": f"GPU-{rank}",
            "cuda_visible_devices": "0,1,2,3",
            "process_name": f"worker-{rank}",
        }
        for rank in range(4)
    ]


class Step3GpuRuntimeQualificationTests(unittest.TestCase):
    def test_frozen_config_scope_and_authorization(self) -> None:
        path = Path(__file__).parents[1] / "configs/step3_gpu_runtime_qual_20261026.json"
        validate_config(json.loads(path.read_text(encoding="utf-8")))

    def test_numeric_and_physical_gpu_inventory_parsing(self) -> None:
        output = "\n".join(
            f"{i}, GPU-{i}, NVIDIA GeForce RTX 4090, 00000000:{1 + i * 0x22:02X}:00.0, 0, 0"
            for i in range(8)
        )
        rows = parse_gpu_rows(output)
        self.assertEqual(rows[0]["uuid"], "GPU-0")
        self.assertEqual(rows[3]["index"], 3)

    def test_vllm_device_parser_receives_integer_ordinals(self) -> None:
        seen: list[int] = []

        def parser(ordinal: int) -> str:
            self.assertIs(type(ordinal), int)
            seen.append(ordinal)
            return str(ordinal)

        self.assertEqual(
            validate_vllm_visible_device_parser(parser, "0,1,2,3"),
            ["0", "1", "2", "3"],
        )
        self.assertEqual(seen, [0, 1, 2, 3])

        with self.assertRaisesRegex(QualificationError, "preserve numeric device order"):
            validate_vllm_visible_device_parser(lambda ordinal: str(ordinal + 1), "0,1,2,3")

    def test_compute_process_parser(self) -> None:
        rows = parse_compute_app_rows("GPU-0, 1234, python, 256")
        self.assertEqual(rows, [{
            "gpu_uuid": "GPU-0",
            "pid": 1234,
            "process_name": "python",
            "used_gpu_memory_mib": 256,
        }])
        self.assertEqual(parse_compute_app_rows(""), [])

    def test_pci_order_resolves_authorized_runtime_ordinals(self) -> None:
        rows = fixture_gpu_rows()
        binding = resolve_cuda_device_binding(rows, [], [0, 1, 2, 3], [f"GPU-{i}" for i in range(4)])
        self.assertEqual(binding["cuda_visible_devices"], "0,1,2,3")
        self.assertEqual(
            [row["cuda_pre_mask_ordinal"] for row in binding["selected_devices"]],
            [0, 1, 2, 3],
        )

    def test_nontrivial_pci_order_is_not_confused_with_host_index(self) -> None:
        rows = fixture_gpu_rows()
        rows[0]["pci_bus_id"], rows[4]["pci_bus_id"] = rows[4]["pci_bus_id"], rows[0]["pci_bus_id"]
        binding = resolve_cuda_device_binding(rows, [], [0, 1, 2, 3], [f"GPU-{i}" for i in range(4)])
        self.assertEqual(binding["cuda_visible_devices"], "4,1,2,3")

    def test_wrong_or_duplicate_gpu_uuid_is_rejected(self) -> None:
        rows = fixture_gpu_rows()
        rows[1]["uuid"] = "GPU-WRONG"
        with self.assertRaisesRegex(QualificationError, "identity mismatch"):
            resolve_cuda_device_binding(rows, [], [0, 1, 2, 3], [f"GPU-{i}" for i in range(4)])
        rows = fixture_gpu_rows()
        rows[1]["uuid"] = rows[0]["uuid"]
        with self.assertRaisesRegex(QualificationError, "duplicate GPU UUID"):
            resolve_cuda_device_binding(rows, [], [0, 1, 2, 3], [f"GPU-{i}" for i in range(4)])

    def test_busy_or_process_owned_gpu_is_rejected(self) -> None:
        rows = fixture_gpu_rows()
        rows[2]["memory_used_mib"] = 1
        with self.assertRaisesRegex(QualificationError, "occupied"):
            resolve_cuda_device_binding(rows, [], [0, 1, 2, 3], [f"GPU-{i}" for i in range(4)])
        rows = fixture_gpu_rows()
        process = [{"gpu_uuid": "GPU-3", "pid": 123, "process_name": "other", "used_gpu_memory_mib": 1}]
        with self.assertRaisesRegex(QualificationError, "compute process"):
            resolve_cuda_device_binding(rows, process, [0, 1, 2, 3], [f"GPU-{i}" for i in range(4)])

    def test_worker_tp_rank_cuda_and_nvml_uuid_must_agree(self) -> None:
        workers = fixture_worker_rows()
        visible = [{"local_cuda_index": i, "uuid": f"GPU-{i}"} for i in range(4)]
        apps = [{"pid": 1000 + i, "gpu_uuid": f"GPU-{i}", "process_name": "vllm", "used_gpu_memory_mib": 1} for i in range(4)]
        result = validate_worker_mapping(workers, visible, apps, [f"GPU-{i}" for i in range(4)])
        self.assertEqual(result["mapping_status"], "VERIFIED")
        self.assertEqual([row["logical_tp_rank"] for row in result["vllm_tensor_parallel_worker_map"]], [0, 1, 2, 3])

    def test_worker_mapping_rejects_wrong_uuid_duplicate_rank_and_missing_nvml_pid(self) -> None:
        visible = [{"local_cuda_index": i, "uuid": f"GPU-{i}"} for i in range(4)]
        apps = [{"pid": 1000 + i, "gpu_uuid": f"GPU-{i}", "process_name": "vllm", "used_gpu_memory_mib": 1} for i in range(4)]
        workers = fixture_worker_rows()
        workers[2]["cuda_uuid"] = "GPU-7"
        with self.assertRaisesRegex(QualificationError, "CUDA UUID"):
            validate_worker_mapping(workers, visible, apps, [f"GPU-{i}" for i in range(4)])
        workers = fixture_worker_rows()
        workers[3]["local_rank"] = 2
        with self.assertRaisesRegex(QualificationError, "duplicate"):
            validate_worker_mapping(workers, visible, apps, [f"GPU-{i}" for i in range(4)])
        workers = fixture_worker_rows()
        with self.assertRaisesRegex(QualificationError, "NVML"):
            validate_worker_mapping(workers, visible, apps[:3], [f"GPU-{i}" for i in range(4)])

    def test_core_call_contract_is_exact(self) -> None:
        source = """
MODEL = '/model'
MAX_INPUT_TOKENS = 36608
VLLM_HF_OVERRIDES = {}
llm = LLM(
    model=str(MODEL),
    tensor_parallel_size=4,
    dtype='bfloat16',
    hf_overrides=VLLM_HF_OVERRIDES,
    max_model_len=MAX_INPUT_TOKENS,
    gpu_memory_utilization=0.4,
    max_num_seqs=4,
    max_num_batched_tokens=4096,
    enable_chunked_prefill=True,
    enable_prefix_caching=False,
    enforce_eager=True,
    trust_remote_code=False,
)
"""
        self.assertEqual(extract_core_engine_contract(source), CORE_ENGINE_EXPR)

    def test_core_call_contract_rejects_missing_or_changed_argument(self) -> None:
        source = """
llm = LLM(model=str(MODEL), tensor_parallel_size=4, dtype='float16')
"""
        with self.assertRaisesRegex(QualificationError, "arguments changed"):
            extract_core_engine_contract(source)

    def test_only_initialization_is_reachable_no_generation_or_evaluation_api(self) -> None:
        path = Path(__file__).parents[1] / "scripts/step3_gpu_runtime_qual.py"
        tree = ast.parse(path.read_text(encoding="utf-8"))
        forbidden_calls = []
        forbidden_names = {"run_base", "generate", "run_eval", "verifier"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                name = ast.unparse(node.func).split(".")[-1]
                if name in forbidden_names:
                    forbidden_calls.append(name)
        self.assertEqual(forbidden_calls, [])
        source = path.read_text(encoding="utf-8")
        self.assertNotIn("termigen_skyrl_env", source)
        self.assertNotIn("SamplingParams", source)

    def test_config_rejects_expanded_scope_and_changed_engine_budget(self) -> None:
        path = Path(__file__).parents[1] / "configs/step3_gpu_runtime_qual_20261026.json"
        config = json.loads(path.read_text(encoding="utf-8"))
        config["safety"]["dev40_slots"] = 40
        with self.assertRaisesRegex(QualificationError, "safety contract"):
            validate_config(config)
        config = json.loads(path.read_text(encoding="utf-8"))
        config["engine"]["max_model_len"] = 4096
        with self.assertRaisesRegex(QualificationError, "engine arguments"):
            validate_config(config)

    def test_claim_is_exclusive_and_created_under_a_new_root(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "qualification"
            claim_path = root / "status/GPU_RUNTIME_QUAL_CLAIM.json"
            path, digest = _create_exclusive_claim(
                {"run_root": str(root), "claim_path": str(claim_path)},
                {"run_id": "isolated-test", "status": "CLAIMED"},
            )
            self.assertEqual(path, claim_path)
            self.assertEqual(len(digest), 64)
            self.assertTrue(claim_path.is_file())
            with self.assertRaises(FileExistsError):
                _create_exclusive_claim(
                    {"run_root": str(root), "claim_path": str(claim_path)},
                    {"run_id": "isolated-test", "status": "CLAIMED"},
                )

    def test_claim_creation_precedes_runtime_directory_creation(self) -> None:
        path = Path(__file__).parents[1] / "scripts/step3_gpu_runtime_qual.py"
        tree = ast.parse(path.read_text(encoding="utf-8"))
        function = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "_run_engine_once"
        )
        claim_lines = [
            node.lineno for node in ast.walk(function)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "_create_exclusive_claim"
        ]
        runtime_mkdir_lines = [
            node.lineno for node in ast.walk(function)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "mkdir"
        ]
        self.assertEqual(len(claim_lines), 1)
        self.assertTrue(runtime_mkdir_lines)
        self.assertLess(claim_lines[0], min(runtime_mkdir_lines))


if __name__ == "__main__":
    unittest.main()

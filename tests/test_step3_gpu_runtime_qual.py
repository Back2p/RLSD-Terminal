from __future__ import annotations

import ast
import hashlib
import importlib.metadata
import inspect
import json
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace

from scripts.step3_gpu_runtime_qual import (
    CORE_ENGINE_EXPR,
    QualificationError,
    _create_exclusive_claim,
    _assert_effective_engine_config,
    _canonical_gpu_uuid,
    _cuda_visible_uuid_map,
    _effective_engine_config,
    _require_collective_rpc,
    _worker_device_identity,
    extract_core_engine_contract,
    parse_compute_app_rows,
    parse_gpu_rows,
    resolve_cuda_device_binding,
    validate_config,
    validate_vllm_visible_device_parser,
    validate_worker_mapping,
    verify_model_metadata_identity,
)


def fixture_gpu_rows() -> list[dict]:
    return [
        {
            "index": index,
            "uuid": fixture_physical_gpu_uuid(index),
            "name": "NVIDIA GeForce RTX 4090",
            "pci_bus_id": f"00000000:{1 + index * 0x22:02X}:00.0",
            "memory_used_mib": 0,
            "utilization_percent": 0,
        }
        for index in range(8)
    ]


def fixture_physical_gpu_uuid(index: int) -> str:
    value = index + 1
    return f"GPU-{value:08x}-0000-4000-8000-{value:012x}"


def fixture_worker_rows() -> list[dict]:
    raw_uuids = [
        "76a1c4d1-4f62-4d52-081d-0d3406025924",
        "acf45575-d38e-c4f6-eff6-6eb5639971d7",
        "a5a1b54a-771d-5aaf-b0da-4d0d660d9c39",
        "73ef710e-5c90-9bda-cd02-40f0295154ec",
    ]
    return [
        {
            "pid": 1000 + rank,
            "rank": rank,
            "local_rank": rank,
            "cuda_device": rank,
            "cuda_uuid": raw_uuids[rank],
            "cuda_uuid_raw": raw_uuids[rank],
            "cuda_visible_devices": "0,1,2,3",
            "process_name": f"worker-{rank}",
        }
        for rank in range(4)
    ]


class Step3GpuRuntimeQualificationTests(unittest.TestCase):
    @staticmethod
    def _config() -> dict:
        path = Path(__file__).parents[1] / "configs/step3_gpu_runtime_qual_q3_20261026.json"
        return json.loads(path.read_text(encoding="utf-8"))

    @staticmethod
    def _q4_config() -> dict:
        path = Path(__file__).parents[1] / "configs/step3_gpu_runtime_qual_q4_20261026.json"
        return json.loads(path.read_text(encoding="utf-8"))

    @staticmethod
    def _model_fixture(config: dict, root: Path) -> dict:
        model = config["model"]
        root = root.resolve()
        model["path"] = str(root)
        root.mkdir()
        contents = {
            "added_tokens.json": b"{}\n",
            "chat_template.jinja": b"{{ messages }}\n",
            "config.json": b'{"model_type":"qwen3","architectures":["Qwen3ForCausalLM"]}\n',
            "generation_config.json": b"{}\n",
            "merges.txt": b"#version: 0.2\n",
            "special_tokens_map.json": b"{}\n",
            "tokenizer.json": b"{}\n",
            "tokenizer_config.json": b"{}\n",
            "vocab.json": b"{}\n",
        }
        metadata = {}
        for name, data in contents.items():
            (root / name).write_bytes(data)
            metadata[name] = hashlib.sha256(data).hexdigest()
        model["metadata_file_sha256"] = metadata
        manifest = {
            "schema": "TASK117_V12_STEP3_HF_EXPORT_V1",
            "global_step": 3,
            "tensor_count": 399,
            "tensor_dtype": "float32",
            "model_type": "qwen3",
            "architecture": ["Qwen3ForCausalLM"],
            "weights_file": model["weights_file"],
            "weights_sha256": model["weights_sha256"],
            "init_identity_status": model["init_identity_status"],
            "metadata_file_sha256": metadata,
        }
        manifest_bytes = json.dumps(manifest, sort_keys=True).encode("utf-8") + b"\n"
        (root / model["export_manifest_file"]).write_bytes(manifest_bytes)
        model["export_manifest_sha256"] = hashlib.sha256(manifest_bytes).hexdigest()
        weight_path = root / model["weights_file"]
        with weight_path.open("wb") as handle:
            handle.truncate(model["weights_bytes"])
        return config

    @staticmethod
    def _fake_llm(*, enforce_eager=True, top_level_eager=False):
        model_config = SimpleNamespace(
            model="/mnt/data/ywj/task117_v12_step3_export_20261025/export/global_step_3",
            dtype="torch.bfloat16",
            max_model_len=36608,
            enforce_eager=enforce_eager,
            trust_remote_code=False,
        )
        vllm_config = SimpleNamespace(
            # Deliberately conflicting top-level value: vLLM 0.9.2 stores the
            # effective flag under ModelConfig.
            enforce_eager=top_level_eager,
            model_config=model_config,
            parallel_config=SimpleNamespace(
                tensor_parallel_size=4,
                distributed_executor_backend="mp",
            ),
            scheduler_config=SimpleNamespace(
                max_num_seqs=4,
                max_num_batched_tokens=4096,
                enable_chunked_prefill=True,
            ),
            cache_config=SimpleNamespace(
                gpu_memory_utilization=0.4,
                enable_prefix_caching=False,
            ),
        )
        return SimpleNamespace(llm_engine=SimpleNamespace(vllm_config=vllm_config))

    def test_frozen_config_scope_and_authorization(self) -> None:
        path = Path(__file__).parents[1] / "configs/step3_gpu_runtime_qual_q3_20261026.json"
        validate_config(json.loads(path.read_text(encoding="utf-8")))

    def test_q4_identity_is_independent_and_binds_issue34_authorization(self) -> None:
        config = self._q4_config()
        validate_config(config)
        self.assertEqual(config["run_id"], "task117-step3-gpu-runtime-qual-r4-20261026")
        self.assertEqual(config["run_root"], "/mnt/data/ywj/task117_step3_gpu_runtime_qual_r4_20261026")
        self.assertEqual(config["authorization"]["issue_comment_id"], 6405141597)
        for field, bad_value in (
            ("run_id", "task117-step3-gpu-runtime-qual-r3-20261026"),
            ("run_root", "/mnt/data/ywj/task117_step3_gpu_runtime_qual_r3_20261026"),
            ("claim_path", "/mnt/data/ywj/task117_step3_gpu_runtime_qual_r3_20261026/status/GPU_RUNTIME_QUAL_CLAIM.json"),
            ("execution", {**config["execution"], "branch": "codex/step3-gpu-runtime-qual-q3-20261026"}),
        ):
            mutated = json.loads(json.dumps(config))
            if field == "execution":
                mutated[field] = bad_value
            else:
                mutated[field] = bad_value
            with self.subTest(field=field), self.assertRaises(QualificationError):
                validate_config(mutated)

    def test_canonicalizer_accepts_only_complete_prefixed_or_bare_uuid(self) -> None:
        bare = "76a1c4d1-4f62-4d52-081d-0d3406025924"
        self.assertEqual(_canonical_gpu_uuid(bare, "fixture"), f"GPU-{bare}")
        self.assertEqual(_canonical_gpu_uuid(f"GPU-{bare.upper()}", "fixture"), f"GPU-{bare}")
        for invalid in ("", "GPU-76a1", bare.replace("-", ""), f"gpu-{bare}", f"GPU-{bare}-extra", f" {bare}", None):
            with self.subTest(invalid=invalid), self.assertRaises(QualificationError):
                _canonical_gpu_uuid(invalid, "fixture")

    def test_q3_torch_uuid_values_map_to_authorized_physical_uuids(self) -> None:
        expected = [
            "GPU-76a1c4d1-4f62-4d52-081d-0d3406025924",
            "GPU-acf45575-d38e-c4f6-eff6-6eb5639971d7",
            "GPU-a5a1b54a-771d-5aaf-b0da-4d0d660d9c39",
            "GPU-73ef710e-5c90-9bda-cd02-40f0295154ec",
        ]
        raw = [value[4:] for value in expected]
        props = [SimpleNamespace(uuid=value, name="RTX 4090", total_memory=24, major=8, minor=9) for value in raw]
        fake_torch = SimpleNamespace(cuda=SimpleNamespace(
            device_count=lambda: 4,
            get_device_properties=lambda index: props[index],
        ))
        with patch.dict("sys.modules", {"torch": fake_torch}):
            rows = _cuda_visible_uuid_map(expected)
        self.assertEqual([row["uuid"] for row in rows], expected)
        self.assertEqual([row["uuid_raw"] for row in rows], raw)

        for actual in (raw[::-1], [raw[0], raw[1], raw[2], "00000000-0000-0000-0000-000000000001"]):
            bad_props = [SimpleNamespace(uuid=value, name="RTX 4090", total_memory=24, major=8, minor=9) for value in actual]
            fake_torch.cuda.get_device_properties = lambda index, values=bad_props: values[index]
            with patch.dict("sys.modules", {"torch": fake_torch}):
                with self.assertRaises(QualificationError):
                    _cuda_visible_uuid_map(expected)
        duplicate_props = [SimpleNamespace(uuid=value, name="RTX 4090", total_memory=24, major=8, minor=9) for value in [raw[0], raw[0], raw[2], raw[3]]]
        fake_torch.cuda.get_device_properties = lambda index: duplicate_props[index]
        with patch.dict("sys.modules", {"torch": fake_torch}):
            with self.assertRaisesRegex(QualificationError, "differs from authorized order"):
                _cuda_visible_uuid_map(expected)

    def test_worker_identity_emits_raw_and_canonical_torch_uuid(self) -> None:
        raw = "a5a1b54a-771d-5aaf-b0da-4d0d660d9c39"
        fake_torch = SimpleNamespace(cuda=SimpleNamespace(
            current_device=lambda: 2,
            get_device_properties=lambda index: SimpleNamespace(uuid=raw),
        ))
        with patch.dict("sys.modules", {"torch": fake_torch}), patch(
            "scripts.step3_gpu_runtime_qual.os.getpid", return_value=12345
        ):
            row = _worker_device_identity(SimpleNamespace(rank=2, local_rank=2))
        self.assertEqual(row["cuda_uuid_raw"], raw)
        self.assertEqual(row["cuda_uuid"], f"GPU-{raw}")
        self.assertEqual(row["pid"], 12345)

    def test_q3_identity_cannot_alias_q1_q2_or_mismatched_authorization(self) -> None:
        config = self._config()
        for field, bad_value in (
            ("run_id", "task117-step3-gpu-runtime-qual-20261026"),
            ("run_root", "/mnt/data/ywj/task117_step3_gpu_runtime_qual_20261026"),
            ("claim_path", "/mnt/data/ywj/task117_step3_gpu_runtime_qual_20261026/status/GPU_RUNTIME_QUAL_CLAIM.json"),
            ("run_id", "task117-step3-gpu-runtime-qual-r2-20261026"),
            ("run_root", "/mnt/data/ywj/task117_step3_gpu_runtime_qual_r2_20261026"),
            ("claim_path", "/mnt/data/ywj/task117_step3_gpu_runtime_qual_r2_20261026/status/GPU_RUNTIME_QUAL_CLAIM.json"),
        ):
            mutated = json.loads(json.dumps(config))
            mutated[field] = bad_value
            with self.subTest(field=field), self.assertRaises(QualificationError):
                validate_config(mutated)

        for field, bad_value in (
            ("issue_comment_id", 6401729864),
            ("issue_url", "https://github.com/Back2p/RLSD-Terminal/issues/31#issuecomment-6401729864"),
            ("issue_comment_id", 6403125813),
            ("issue_url", "https://github.com/Back2p/RLSD-Terminal/issues/32#issuecomment-6403125813"),
        ):
            mutated = json.loads(json.dumps(config))
            mutated["authorization"][field] = bad_value
            with self.subTest(field=field), self.assertRaises(QualificationError):
                validate_config(mutated)

    def test_cpu_asset_gate_matches_frozen_manifest_and_hashes_small_metadata_only(self) -> None:
        config = self._config()
        with tempfile.TemporaryDirectory() as temp_dir:
            config = self._model_fixture(config, Path(temp_dir) / "model")
            from scripts.step3_gpu_runtime_qual import sha256_file

            with patch("scripts.step3_gpu_runtime_qual.sha256_file", wraps=sha256_file) as hashed:
                receipt = verify_model_metadata_identity(config)
            self.assertEqual(receipt["status"], "GPU_QUAL_CPU_ASSET_BINDING_PASS")
            self.assertEqual(receipt["tensor_count"], 399)
            self.assertEqual(receipt["weights_full_sha256"], "NOT_RUN_IN_CPU_ASSET_BINDING_GATE")
            self.assertEqual(set(receipt["metadata_file_sha256"]), set(config["model"]["metadata_file_sha256"]))
            self.assertNotIn(str(Path(config["model"]["path"]) / "model.safetensors"), [
                str(call.args[0]) for call in hashed.call_args_list
            ])

    def test_cpu_asset_gate_rejects_exact_q2_merges_typo(self) -> None:
        config = self._config()
        with tempfile.TemporaryDirectory() as temp_dir:
            config = self._model_fixture(config, Path(temp_dir) / "model")
            config["model"]["metadata_file_sha256"]["merges.txt"] = (
                "8831e4f1a044471340f7a0c83d7bd71306a5b867e95fd870f74d0c5308a904d5"
            )
            with self.assertRaisesRegex(QualificationError, "manifest content differs"):
                verify_model_metadata_identity(config)

    def test_cpu_asset_gate_rejects_mutated_manifest_digest_and_content(self) -> None:
        config = self._config()
        with tempfile.TemporaryDirectory() as temp_dir:
            config = self._model_fixture(config, Path(temp_dir) / "model")
            config["model"]["export_manifest_sha256"] = "0" * 64
            with self.assertRaisesRegex(QualificationError, "manifest SHA256 mismatch"):
                verify_model_metadata_identity(config)

        config = self._config()
        with tempfile.TemporaryDirectory() as temp_dir:
            config = self._model_fixture(config, Path(temp_dir) / "model")
            manifest_path = Path(config["model"]["path"]) / config["model"]["export_manifest_file"]
            manifest_path.write_text(manifest_path.read_text(encoding="utf-8").replace('"global_step": 3', '"global_step": 4'), encoding="utf-8")
            with self.assertRaisesRegex(QualificationError, "manifest SHA256 mismatch"):
                verify_model_metadata_identity(config)

    def test_cpu_asset_gate_rejects_changed_or_missing_metadata(self) -> None:
        config = self._config()
        with tempfile.TemporaryDirectory() as temp_dir:
            config = self._model_fixture(config, Path(temp_dir) / "model")
            (Path(config["model"]["path"]) / "merges.txt").write_bytes(b"changed\n")
            with self.assertRaisesRegex(QualificationError, "metadata file hash mismatch: merges.txt"):
                verify_model_metadata_identity(config)

        config = self._config()
        with tempfile.TemporaryDirectory() as temp_dir:
            config = self._model_fixture(config, Path(temp_dir) / "model")
            (Path(config["model"]["path"]) / "vocab.json").unlink()
            with self.assertRaisesRegex(QualificationError, "direct-file inventory"):
                verify_model_metadata_identity(config)

    def test_cpu_asset_gate_rejects_model_and_metadata_symlinks(self) -> None:
        config = self._config()
        with tempfile.TemporaryDirectory() as temp_dir:
            base = Path(temp_dir)
            config = self._model_fixture(config, base / "model")
            link = base / "model-link"
            link.symlink_to(Path(config["model"]["path"]), target_is_directory=True)
            config["model"]["path"] = str(link)
            with self.assertRaisesRegex(QualificationError, "missing, indirect, or noncanonical"):
                verify_model_metadata_identity(config)

        config = self._config()
        with tempfile.TemporaryDirectory() as temp_dir:
            config = self._model_fixture(config, Path(temp_dir) / "model")
            root = Path(config["model"]["path"])
            (root / "vocab.json").unlink()
            (root / "vocab.json").symlink_to(root / "tokenizer.json")
            with self.assertRaisesRegex(QualificationError, "non-regular or symlinked"):
                verify_model_metadata_identity(config)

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
        binding = resolve_cuda_device_binding(rows, [], [0, 1, 2, 3], [fixture_physical_gpu_uuid(i) for i in range(4)])
        self.assertEqual(binding["cuda_visible_devices"], "0,1,2,3")
        self.assertEqual(
            [row["cuda_pre_mask_ordinal"] for row in binding["selected_devices"]],
            [0, 1, 2, 3],
        )

    def test_nontrivial_pci_order_is_not_confused_with_host_index(self) -> None:
        rows = fixture_gpu_rows()
        rows[0]["pci_bus_id"], rows[4]["pci_bus_id"] = rows[4]["pci_bus_id"], rows[0]["pci_bus_id"]
        binding = resolve_cuda_device_binding(rows, [], [0, 1, 2, 3], [fixture_physical_gpu_uuid(i) for i in range(4)])
        self.assertEqual(binding["cuda_visible_devices"], "4,1,2,3")

    def test_wrong_or_duplicate_gpu_uuid_is_rejected(self) -> None:
        rows = fixture_gpu_rows()
        rows[1]["uuid"] = "GPU-00000009-0000-4000-8000-000000000009"
        with self.assertRaisesRegex(QualificationError, "identity mismatch"):
            resolve_cuda_device_binding(rows, [], [0, 1, 2, 3], [fixture_physical_gpu_uuid(i) for i in range(4)])
        rows = fixture_gpu_rows()
        rows[1]["uuid"] = rows[0]["uuid"]
        with self.assertRaisesRegex(QualificationError, "duplicate GPU UUID"):
            resolve_cuda_device_binding(rows, [], [0, 1, 2, 3], [fixture_physical_gpu_uuid(i) for i in range(4)])

    def test_busy_or_process_owned_gpu_is_rejected(self) -> None:
        rows = fixture_gpu_rows()
        rows[2]["memory_used_mib"] = 1
        with self.assertRaisesRegex(QualificationError, "occupied"):
            resolve_cuda_device_binding(rows, [], [0, 1, 2, 3], [fixture_physical_gpu_uuid(i) for i in range(4)])
        rows = fixture_gpu_rows()
        process = [{"gpu_uuid": fixture_physical_gpu_uuid(3), "pid": 123, "process_name": "other", "used_gpu_memory_mib": 1}]
        with self.assertRaisesRegex(QualificationError, "compute process"):
            resolve_cuda_device_binding(rows, process, [0, 1, 2, 3], [fixture_physical_gpu_uuid(i) for i in range(4)])

    def test_nvml_inventory_and_compute_rows_normalize_only_representation(self) -> None:
        rows = fixture_gpu_rows()
        # Simulate NVML spelling differences while retaining the same 128-bit IDs.
        rows[0]["uuid"] = rows[0]["uuid"][4:].upper()
        authorized = [fixture_physical_gpu_uuid(i) for i in range(4)]
        process = [{"gpu_uuid": authorized[1][4:], "pid": 123, "process_name": "other", "used_gpu_memory_mib": 1}]
        with self.assertRaisesRegex(QualificationError, "compute process"):
            resolve_cuda_device_binding(rows, process, [0, 1, 2, 3], authorized)

        rows[0]["uuid"] = f"GPU-{fixture_physical_gpu_uuid(0)[4:]}"
        binding = resolve_cuda_device_binding(rows, [], [0, 1, 2, 3], authorized)
        self.assertEqual(binding["selected_devices"][0]["uuid"], authorized[0])
        self.assertEqual(binding["selected_devices"][0]["uuid_raw"], rows[0]["uuid"])

    def test_worker_tp_rank_cuda_and_nvml_uuid_must_agree(self) -> None:
        workers = fixture_worker_rows()
        authorized = [
            "GPU-76a1c4d1-4f62-4d52-081d-0d3406025924",
            "GPU-acf45575-d38e-c4f6-eff6-6eb5639971d7",
            "GPU-a5a1b54a-771d-5aaf-b0da-4d0d660d9c39",
            "GPU-73ef710e-5c90-9bda-cd02-40f0295154ec",
        ]
        visible = [{"local_cuda_index": i, "uuid": authorized[i], "uuid_raw": authorized[i][4:]} for i in range(4)]
        apps = [{"pid": 1000 + i, "gpu_uuid": authorized[i], "process_name": "vllm", "used_gpu_memory_mib": 1} for i in range(4)]
        result = validate_worker_mapping(workers, visible, apps, authorized)
        self.assertEqual(result["mapping_status"], "VERIFIED")
        self.assertEqual([row["logical_tp_rank"] for row in result["vllm_tensor_parallel_worker_map"]], [0, 1, 2, 3])
        self.assertEqual([row["cuda_uuid_canonical"] for row in result["vllm_tensor_parallel_worker_map"]], authorized)

    def test_worker_mapping_rejects_wrong_uuid_duplicate_rank_and_missing_nvml_pid(self) -> None:
        authorized = [
            "GPU-76a1c4d1-4f62-4d52-081d-0d3406025924",
            "GPU-acf45575-d38e-c4f6-eff6-6eb5639971d7",
            "GPU-a5a1b54a-771d-5aaf-b0da-4d0d660d9c39",
            "GPU-73ef710e-5c90-9bda-cd02-40f0295154ec",
        ]
        visible = [{"local_cuda_index": i, "uuid": authorized[i], "uuid_raw": authorized[i][4:]} for i in range(4)]
        apps = [{"pid": 1000 + i, "gpu_uuid": authorized[i], "process_name": "vllm", "used_gpu_memory_mib": 1} for i in range(4)]
        workers = fixture_worker_rows()
        workers[2]["cuda_uuid"] = "GPU-00000000-0000-0000-0000-000000000007"
        workers[2]["cuda_uuid_raw"] = workers[2]["cuda_uuid"]
        with self.assertRaisesRegex(QualificationError, "CUDA UUID"):
            validate_worker_mapping(workers, visible, apps, authorized)
        workers = fixture_worker_rows()
        workers[3]["local_rank"] = 2
        with self.assertRaisesRegex(QualificationError, "duplicate"):
            validate_worker_mapping(workers, visible, apps, authorized)
        workers = fixture_worker_rows()
        with self.assertRaisesRegex(QualificationError, "NVML"):
            validate_worker_mapping(workers, visible, apps[:3], authorized)

    def test_worker_mapping_rejects_missing_pid_malformed_uuid_and_reordered_crosswalk(self) -> None:
        authorized = [
            "GPU-76a1c4d1-4f62-4d52-081d-0d3406025924",
            "GPU-acf45575-d38e-c4f6-eff6-6eb5639971d7",
            "GPU-a5a1b54a-771d-5aaf-b0da-4d0d660d9c39",
            "GPU-73ef710e-5c90-9bda-cd02-40f0295154ec",
        ]
        visible = [{"local_cuda_index": i, "uuid": authorized[i], "uuid_raw": authorized[i][4:]} for i in range(4)]
        apps = [{"pid": 1000 + i, "gpu_uuid": authorized[i], "process_name": "vllm", "used_gpu_memory_mib": 1} for i in range(4)]
        workers = fixture_worker_rows()
        workers[0]["pid"] = None
        with self.assertRaisesRegex(QualificationError, "PID"):
            validate_worker_mapping(workers, visible, apps, authorized)
        workers = fixture_worker_rows()
        workers[0]["cuda_uuid_raw"] = "GPU-76a1"
        with self.assertRaisesRegex(QualificationError, "complete standard"):
            validate_worker_mapping(workers, visible, apps, authorized)
        swapped_visible = [dict(row) for row in visible]
        swapped_visible[0]["local_cuda_index"] = 1
        swapped_visible[1]["local_cuda_index"] = 0
        with self.assertRaisesRegex(QualificationError, "CUDA UUID"):
            validate_worker_mapping(fixture_worker_rows(), swapped_visible, apps, authorized)

    def test_enforce_eager_is_read_from_model_config_and_matches_frozen_value(self) -> None:
        effective = _effective_engine_config(
            self._fake_llm(enforce_eager=True, top_level_eager=False)
        )
        self.assertIs(effective["enforce_eager"], True)
        _assert_effective_engine_config(effective, self._config())

    def test_enforce_eager_missing_or_wrong_type_fails_closed(self) -> None:
        llm = self._fake_llm()
        del llm.llm_engine.vllm_config.model_config.enforce_eager
        with self.assertRaisesRegex(QualificationError, "CHECKER_CONTRACT_BLOCKED.*model_config.enforce_eager"):
            _effective_engine_config(llm)

        llm = self._fake_llm(enforce_eager="true")
        with self.assertRaisesRegex(QualificationError, "CHECKER_CONTRACT_BLOCKED.*must be bool"):
            _effective_engine_config(llm)

    def test_actual_false_and_other_effective_config_mismatches_are_rejected(self) -> None:
        effective = _effective_engine_config(self._fake_llm(enforce_eager=False))
        with self.assertRaisesRegex(QualificationError, "effective vLLM engine config differs"):
            _assert_effective_engine_config(effective, self._config())

        effective = _effective_engine_config(self._fake_llm())
        effective["max_num_seqs"] = 8
        with self.assertRaisesRegex(QualificationError, "effective vLLM engine config differs"):
            _assert_effective_engine_config(effective, self._config())

    def test_worker_identity_callback_is_serializable_and_has_worker_argument(self) -> None:
        try:
            import cloudpickle
        except ModuleNotFoundError:
            self.skipTest("cloudpickle serialization is exercised in the pinned vLLM server environment")

        signature = inspect.signature(_worker_device_identity)
        self.assertEqual(list(signature.parameters), ["worker"])
        restored = cloudpickle.loads(cloudpickle.dumps(_worker_device_identity))
        self.assertEqual(list(inspect.signature(restored).parameters), ["worker"])
        self.assertEqual(restored.__module__, _worker_device_identity.__module__)

    def test_collective_rpc_contract_is_required_without_calling_rpc(self) -> None:
        expected = lambda method, timeout=None: [method]
        self.assertIs(_require_collective_rpc(SimpleNamespace(collective_rpc=expected)), expected)
        with self.assertRaisesRegex(QualificationError, "no read-only collective_rpc"):
            _require_collective_rpc(SimpleNamespace())

    def test_pinned_vllm_092_config_and_v1_mp_rpc_contract_is_static(self) -> None:
        try:
            distribution = importlib.metadata.distribution("vllm")
        except importlib.metadata.PackageNotFoundError:
            self.skipTest("pinned vLLM source contract is checked on the authorized server")
        self.assertEqual(distribution.version, "0.9.2")
        package = Path(distribution.locate_file("vllm"))

        config_tree = ast.parse((package / "config.py").read_text(encoding="utf-8"))
        classes = {
            node.name: node for node in config_tree.body if isinstance(node, ast.ClassDef)
        }
        model_fields = {
            node.target.id: node
            for node in classes["ModelConfig"].body
            if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
        }
        eager_field = model_fields["enforce_eager"]
        self.assertEqual(ast.unparse(eager_field.annotation), "bool")
        self.assertIsInstance(eager_field.value, ast.Constant)
        self.assertIs(eager_field.value.value, False)

        def declared_fields(class_name: str) -> set[str]:
            return {
                node.target.id for node in classes[class_name].body
                if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
            }

        self.assertTrue({"model", "dtype", "max_model_len", "enforce_eager", "trust_remote_code"} <= set(model_fields))
        self.assertTrue({"gpu_memory_utilization", "enable_prefix_caching"} <= declared_fields("CacheConfig"))
        self.assertTrue({"tensor_parallel_size", "distributed_executor_backend"} <= declared_fields("ParallelConfig"))
        self.assertTrue({"max_num_seqs", "max_num_batched_tokens", "enable_chunked_prefill"} <= declared_fields("SchedulerConfig"))
        vllm_fields = {
            node.target.id for node in classes["VllmConfig"].body
            if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
        }
        self.assertNotIn("enforce_eager", vllm_fields)

        arg_utils = (package / "engine/arg_utils.py").read_text(encoding="utf-8")
        self.assertIn("enforce_eager=self.enforce_eager", arg_utils)
        legacy_engine = (package / "engine/llm_engine.py").read_text(encoding="utf-8")
        self.assertIn("LLMEngine = V1LLMEngine", legacy_engine)

        v1_tree = ast.parse((package / "v1/engine/llm_engine.py").read_text(encoding="utf-8"))
        v1_engine = next(
            node for node in v1_tree.body
            if isinstance(node, ast.ClassDef) and node.name == "LLMEngine"
        )
        rpc = next(
            node for node in v1_engine.body
            if isinstance(node, ast.FunctionDef) and node.name == "collective_rpc"
        )
        self.assertIn("method", [arg.arg for arg in rpc.args.args])
        self.assertEqual(ast.unparse(rpc.returns), "list[_R]")
        self.assertTrue(any(
            isinstance(node, ast.Call) and ast.unparse(node.func) == "self.engine_core.collective_rpc"
            for node in ast.walk(rpc)
        ))

        mp_tree = ast.parse((package / "v1/executor/multiproc_executor.py").read_text(encoding="utf-8"))
        mp_executor = next(
            node for node in ast.walk(mp_tree)
            if isinstance(node, ast.ClassDef) and node.name == "MultiprocExecutor"
        )
        mp_rpc = next(
            node for node in mp_executor.body
            if isinstance(node, ast.FunctionDef) and node.name == "collective_rpc"
        )
        self.assertIn("method", [arg.arg for arg in mp_rpc.args.args])
        self.assertEqual(ast.unparse(mp_rpc.returns), "list[Any]")
        self.assertTrue(any(
            isinstance(node, ast.Call) and ast.unparse(node.func) == "cloudpickle.dumps"
            and node.args and ast.unparse(node.args[0]) == "method"
            for node in ast.walk(mp_rpc)
        ))
        mp_source = (package / "v1/executor/multiproc_executor.py").read_text(encoding="utf-8")
        self.assertIn("cloudpickle.loads(method)", mp_source)

    def test_worker_uuid_evidence_is_written_before_engine_config_assertion(self) -> None:
        path = Path(__file__).parents[1] / "scripts/step3_gpu_runtime_qual.py"
        tree = ast.parse(path.read_text(encoding="utf-8"))
        function = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "_run_engine_once"
        )
        call_lines: dict[str, list[int]] = {}
        mapping_persist_line = None
        for node in ast.walk(function):
            if not isinstance(node, ast.Call):
                continue
            name = ast.unparse(node.func).split(".")[-1]
            call_lines.setdefault(name, []).append(node.lineno)
            if name == "_write_json_fsync" and node.args and "GPU_UUID_WORKER_MAP.json" in ast.unparse(node.args[0]):
                mapping_persist_line = node.lineno
        self.assertIsNotNone(mapping_persist_line)
        self.assertLess(max(call_lines["validate_worker_mapping"]), min(call_lines["_assert_effective_engine_config"]))
        self.assertLess(mapping_persist_line, min(call_lines["_effective_engine_config"]))
        self.assertLess(min(call_lines["_effective_engine_config"]), min(call_lines["_assert_effective_engine_config"]))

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
        path = Path(__file__).parents[1] / "configs/step3_gpu_runtime_qual_q3_20261026.json"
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

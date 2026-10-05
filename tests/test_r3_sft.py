from __future__ import annotations

import ast
import sys
import os
import subprocess
import unittest
from pathlib import Path
import tempfile
import json
import hashlib
from unittest.mock import patch

from terminal_rlsd.provenance import build_trajectory_provenance
from terminal_rlsd.r3_sft import (
    CandidateIdentity,
    GENERATION_MODE,
    LABEL_IGNORE_INDEX,
    build_projected_sft_examples,
    canonical_sha,
    causal_next_token_targets,
    collate_action_only_batch,
    deterministic_epoch_batches,
    generate_from_shared_prefix,
    global_token_loss_scale,
    project_candidate_row,
    rank_training_arrays,
    serialize_inference_prefix,
    serialize_sft_example,
    validate_projected_candidate_rows,
)

_SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(_SCRIPTS_DIR))
try:
    import r3_eval_endpoint
    import r3_freeze_endpoint_manifest
    import r3_materialize_sft_data
    import r3_sft_run_root
    import r3_train_sft
finally:
    sys.path.remove(str(_SCRIPTS_DIR))


class FakeTokenizer:
    """Deterministic chat-template stand-in; no model/tokenizer assets loaded."""

    def __init__(self):
        self.calls = []

    def apply_chat_template(self, conversation, *, tokenize, add_generation_prompt):
        self.calls.append((conversation, tokenize, add_generation_prompt))
        assert tokenize is True
        assert add_generation_prompt is False
        text = "".join(f"<{row['role']}>{row['content']}" for row in conversation)
        return [ord(char) + 1 for char in text]


def _record(task_id="t1", rollout_id="r1", response=(101, 102, 201, 202, 103), update=2, sample=0):
    return build_trajectory_provenance(
        task_id=task_id,
        rollout_id=rollout_id,
        group_id="g1",
        seed=17,
        condition="GRPO",
        terminal_reward=1.0,
        trajectory_advantage=1.0,
        response_token_ids=response,
        loss_mask=(0, 0, 1, 1, 0),
        termination_reason="stop",
        action_texts=("do",),
        observation_texts=("result",),
        metadata={"schedule_update": update, "sample_index": sample},
    )


def _prompt():
    instruction = "inspect the file and report"
    return instruction, [
        {"role": "system", "content": "You are a terminal agent."},
        {"role": "user", "content": instruction},
    ]


def _candidate_row(task_id="t1", rollout_id="r1", update=2, sample=0):
    instruction, prompt = _prompt()
    return {
        "task_id": task_id,
        "rollout_id": rollout_id,
        "schedule_update": update,
        "sample_index": sample,
        "task_instruction": instruction,
        "prompt": prompt,
        "provenance": _record(task_id, rollout_id, update=update, sample=sample).to_dict(),
    }


class R3SFTTests(unittest.TestCase):
    def test_r3_scientific_training_config_remains_frozen(self):
        self.assertEqual(
            r3_train_sft.canonical_sha(r3_train_sft.TRAINING_CONFIG),
            "45c04daf65af7ab236da9d183558f27835a5dc751b4582096f78d51b41fdbbf5",
        )

    def test_direct_training_requires_protocol190_one_shot_child_environment(self):
        names = (
            "R3_PROTOCOL190_STAGE",
            "R3_PROTOCOL190_JOB_ID",
            "R3_PROTOCOL190_CLAIM_PATH",
            "R3_PROTOCOL190_AUTHORIZATION_SHA256",
        )
        with patch.dict(os.environ, {name: "" for name in names}):
            with self.assertRaisesRegex(RuntimeError, "exact one-shot dispatched child environment"):
                r3_train_sft.require_protocol190_training_dispatch()

    def test_execution_binding_tracks_distributed_run_root_helper(self):
        bound = r3_train_sft.execution_source_hashes()
        helper = Path(r3_sft_run_root.__file__).resolve()
        self.assertEqual(bound["run_root_claim"], r3_train_sft.sha_file(helper))

    def test_train_uses_collective_claim_before_model_load_without_per_rank_root_probe(self):
        source = Path(r3_train_sft.__file__).read_text(encoding="utf-8")
        tree = ast.parse(source)
        train = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "train")

        def call_line(function_name, attribute_name=None):
            calls = [node for node in ast.walk(train) if isinstance(node, ast.Call)]
            matches = []
            for call in calls:
                function = call.func
                if isinstance(function, ast.Name) and function.id == function_name:
                    matches.append(call.lineno)
                elif (
                    attribute_name is not None
                    and isinstance(function, ast.Attribute)
                    and function.attr == attribute_name
                    and isinstance(function.value, ast.Name)
                    and function.value.id == function_name
                ):
                    matches.append(call.lineno)
            self.assertTrue(matches, f"missing call {function_name}.{attribute_name or ''}")
            return min(matches)

        per_rank_run_dir_probes = [
            node
            for node in ast.walk(train)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "exists"
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "RUN_DIR"
        ]
        self.assertEqual(per_rank_run_dir_probes, [])
        preflight = next(
            node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "preflight"
        )
        preflight_run_dir_guard = any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "exists"
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "RUN_DIR"
            for node in ast.walk(preflight)
        )
        self.assertTrue(preflight_run_dir_guard)
        init_line = call_line("dist", "init_process_group")
        claim_line = call_line("claim_shared_run_root")
        model_load_line = call_line("AutoTokenizer", "from_pretrained")
        self.assertLess(init_line, claim_line)
        self.assertLess(claim_line, model_load_line)

    def test_materializer_imports_shared_canonical_hash_contract(self):
        value = {"b": "é", "a": [1, 2]}
        expected = hashlib.sha256(
            json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
                "utf-8"
            )
        ).hexdigest()
        self.assertEqual(canonical_sha(value), expected)
        self.assertEqual(r3_materialize_sft_data.canonical_sha(value), expected)

    def test_materializer_binds_nested_frozen_n20_manifest_hashes(self):
        valid = {
            "frozen_n20_manifest_sha256": r3_materialize_sft_data.EXPECTED_N20_SOURCE_MANIFEST_SHA256,
            "frozen_n20_manifest_canonical_sha256": r3_materialize_sft_data.EXPECTED_N20_CANONICAL_SHA256,
        }
        r3_materialize_sft_data.validate_frozen_n20_manifest_identity(valid)
        for field, value, message in (
            (
                "frozen_n20_manifest_sha256",
                "0" * 64,
                "source-manifest file SHA256 mismatch",
            ),
            (
                "frozen_n20_manifest_canonical_sha256",
                "1" * 64,
                "source-manifest canonical SHA256 mismatch",
            ),
        ):
            invalid = dict(valid)
            invalid[field] = value
            with self.subTest(field=field), self.assertRaisesRegex(RuntimeError, message):
                r3_materialize_sft_data.validate_frozen_n20_manifest_identity(invalid)

    def test_materializer_flattens_nested_rollouts_and_skips_task_sidecars(self):
        first = _record(task_id="t1", rollout_id="r1").to_dict()
        second = _record(task_id="t2", rollout_id="r2").to_dict()
        sidecar = {"task_id": "t1", "role": "TRAIN36", "row_index": 0}
        update_row = {"global_step": 1, "trajectories": [first, second]}

        self.assertEqual(list(r3_materialize_sft_data.iter_trajectory_records(sidecar)), [])
        self.assertEqual(
            list(r3_materialize_sft_data.iter_trajectory_records(update_row)), [first, second]
        )
        self.assertEqual(list(r3_materialize_sft_data.iter_trajectory_records(first)), [first])
        self.assertEqual(
            r3_materialize_sft_data.PROVENANCE_CONDITION_BY_ARM,
            {
                "GRPO": "grpo",
                "HINDSIGHT": "hindsight",
                "PURE_RLSD": "pure_rlsd",
                "HINDSIGHT_RLSD": "hierarchical",
            },
        )

    def test_materializer_rejects_ambiguous_or_incomplete_nested_rollouts(self):
        trajectory = _record().to_dict()
        with self.assertRaisesRegex(RuntimeError, "both flat and nested"):
            list(
                r3_materialize_sft_data.iter_trajectory_records(
                    {"task_id": "t1", "rollout_id": "r1", "trajectories": [trajectory]}
                )
            )
        with self.assertRaisesRegex(RuntimeError, "missing task_id or rollout_id"):
            list(r3_materialize_sft_data.iter_trajectory_records({"trajectories": [{}]}))

    def test_r3_storage_estimate_accounts_for_fp32_export_and_reserve(self):
        estimate = r3_train_sft.storage_estimate(
            {
                "files": [
                    {"path": "model-00001.safetensors", "bytes": 100},
                    {"path": "config.json", "bytes": 10},
                ]
            }
        )
        self.assertEqual(estimate["final_fp32_export_upper_bound_bytes"], 210)
        self.assertEqual(estimate["intermediate_checkpoint_upper_bound_bytes"], 0)
        self.assertEqual(estimate["required_peak_reservation_bytes"], 1_000_000_210)
        self.assertLessEqual(
            estimate["required_peak_reservation_bytes"], estimate["configured_disk_reserve_bytes"]
        )

    def test_pinned_runtime_contract_is_exact_and_model_free(self):
        self.assertEqual(r3_train_sft.EXPECTED_RUNTIME_PYTHON, "3.12.14")
        self.assertEqual(r3_train_sft.EXPECTED_RUNTIME_PACKAGES["torch"], "2.7.0+cu128")
        self.assertEqual(r3_train_sft.EXPECTED_RUNTIME_PACKAGES["vllm"], "0.9.2")
        self.assertEqual(
            r3_train_sft.EXPECTED_RUNTIME_EXECUTABLE,
            "/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python",
        )

    def test_runtime_identity_accepts_only_the_exact_frozen_environment(self):
        with (
            patch.object(r3_train_sft.sys, "executable", r3_train_sft.EXPECTED_RUNTIME_EXECUTABLE),
            patch.object(r3_train_sft.sys, "prefix", r3_train_sft.EXPECTED_RUNTIME_PREFIX),
            patch.object(r3_train_sft.sys, "version_info", (3, 12, 14)),
            patch(
                "importlib.metadata.version",
                side_effect=lambda name: r3_train_sft.EXPECTED_RUNTIME_PACKAGES[name],
            ),
        ):
            identity = r3_train_sft.runtime_identity()
        self.assertEqual(identity["python_version"], "3.12.14")
        self.assertEqual(identity["packages"], r3_train_sft.EXPECTED_RUNTIME_PACKAGES)

    def test_runtime_identity_rejects_the_generic_project_venv(self):
        # Keep this regression deterministic on the pinned runtime too: it
        # must reject the generic project environment regardless of which
        # interpreter happens to execute the test suite.
        with (
            patch.object(
                r3_train_sft.sys,
                "executable",
                "/mnt/data/ywj/rlsd_reproduction_20260907/venv/bin/python",
            ),
            patch.object(
                r3_train_sft.sys,
                "prefix",
                "/mnt/data/ywj/rlsd_reproduction_20260907/venv",
            ),
            patch.object(r3_train_sft.sys, "version_info", (3, 10, 0)),
            patch("importlib.metadata.version", return_value="generic-project-version"),
        ):
            with self.assertRaisesRegex(RuntimeError, "runtime identity mismatch"):
                r3_train_sft.runtime_identity()

    def test_prior_seed_scan_includes_nested_json_and_jsonl(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "nested").mkdir()
            (root / "manifest.json").write_text(
                json.dumps({"evaluation": {"entries": [{"eval_seed": 101}]}}), encoding="utf-8"
            )
            (root / "nested" / "rows.jsonl").write_text(
                json.dumps({"result": {"eval_seed": 202}}) + "\n", encoding="utf-8"
            )
            scanned = r3_freeze_endpoint_manifest.scan_prior_eval_seeds(
                root, known_non_json={}
            )
            self.assertEqual(scanned["prior_unique_eval_seeds"], 2)
            self.assertEqual(scanned["json_files_scanned"], 1)
            self.assertEqual(scanned["jsonl_files_scanned"], 1)
            self.assertEqual(scanned["unparseable_json_files"], [])

    def test_prior_seed_scan_fails_closed_on_unknown_malformed_json(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "broken.json").write_text("not-json\n", encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "unexpected unreadable prior JSON"):
                r3_freeze_endpoint_manifest.scan_prior_eval_seeds(root, known_non_json={})

    def test_endpoint_final_seal_requires_exact_paired_grid_and_zero_training(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            manifest_path = root / "paired.json"
            run_dir = root / "run"
            run_dir.mkdir()
            entries = [
                {
                    "n20_task_order": order,
                    "task_id": f"task-{order}",
                    "eval_slot": slot,
                    "eval_seed": 830000 + order * 10 + slot,
                }
                for order in range(1, 21)
                for slot in (0, 1)
            ]
            manifest_path.write_text(json.dumps({"entries": entries}), encoding="utf-8")
            old_manifest = r3_eval_endpoint.PAIRED_MANIFEST
            r3_eval_endpoint.PAIRED_MANIFEST = manifest_path
            try:
                rows = []
                for index, entry in enumerate(entries):
                    rows.append(
                        {
                            "condition": "R3_BASE_QWEN3_8B_ZERO_UPDATE",
                            "n20_task_order": index // 2 + 1,
                            **entry,
                            "reward": int(index < 7),
                            "runtime_failure_count": 0,
                            "turns": [
                                {"turn_index": 0, "generated_token_count": 1, "finish_reason": "stop"}
                            ],
                            "target_model_generation_requests": 1,
                        }
                    )
                summary = {
                    "status": "R3_BASE_QWEN3_8B_ZERO_UPDATE_EVAL_COMPLETE",
                    "condition": "R3_BASE_QWEN3_8B_ZERO_UPDATE",
                    "scope": r3_eval_endpoint.R3_SCOPE,
                    "evaluation_manifest_sha256": "paired-manifest-sha",
                    "model_config_sha256": "model-config-sha",
                    "completed_trajectories": 40,
                    "target_trajectories": 40,
                    "success_count": 7,
                    "success_rate": 7 / 40,
                    "model_calls": 40,
                    "parser_failure_count": 0,
                    "timeout_count": 0,
                    "mean_turns": 1.0,
                    "runtime_failure_count": 0,
                    "optimizer_updates": 0,
                    "critic_calls": 0,
                    "teacher_forwards": 0,
                    "blind_evaluation_trajectories": 0,
                    "formal_evaluation_trajectories": 0,
                    "terminal_bench_trajectories": 0,
                }
                (run_dir / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
                (run_dir / "trajectories.jsonl").write_text(
                    "{\"event\":\"file_created\"}\n"
                    + "".join(json.dumps(row) + "\n" for row in rows),
                    encoding="utf-8",
                )
                (run_dir / "assistant_outputs.jsonl").write_text(
                    "{\"event\":\"file_created\"}\n"
                    + "".join(
                        json.dumps(
                            {
                                "task_id": row["task_id"],
                                "eval_slot": row["eval_slot"],
                                "eval_seed": row["eval_seed"],
                                "turn_index": 0,
                                "raw_assistant_text": "x",
                                "raw_assistant_sha256": hashlib.sha256(b"x").hexdigest(),
                                "generated_token_count": 1,
                                "finish_reason": "stop",
                            }
                        )
                        + "\n"
                        for row in rows
                    ),
                    encoding="utf-8",
                )
                seal = r3_eval_endpoint.validate_completed_endpoint(
                    "R3_BASE_QWEN3_8B_ZERO_UPDATE",
                    "paired-manifest-sha",
                    "model-config-sha",
                    {"python_version": "test"},
                    run_dir,
                )
                self.assertEqual(seal["success_count"], 7)
                self.assertEqual(seal["runtime_identity"], {"python_version": "test"})
                self.assertEqual(seal["target_trajectories"], 40)
                self.assertEqual(seal["optimizer_updates"], 0)
                summary["runtime_failure_count"] = 1
                (run_dir / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
                with self.assertRaisesRegex(RuntimeError, "zero-training evaluation"):
                    r3_eval_endpoint.validate_completed_endpoint(
                        "R3_BASE_QWEN3_8B_ZERO_UPDATE",
                        "paired-manifest-sha",
                        "model-config-sha",
                        {"python_version": "test"},
                        run_dir,
                    )
            finally:
                r3_eval_endpoint.PAIRED_MANIFEST = old_manifest

    def test_endpoint_entry_import_is_model_runtime_free(self):
        repo_root = Path(__file__).resolve().parents[1]
        env = dict(os.environ)
        env["PYTHONPATH"] = os.pathsep.join((str(repo_root / "src"), str(repo_root / "scripts")))
        check = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; import r3_eval_endpoint; "
                "blocked={'torch','ray','transformers','vllm'}; "
                "assert not blocked.intersection(sys.modules)",
            ],
            cwd=repo_root,
            env=env,
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(check.returncode, 0, check.stderr)

    def test_endpoint_generation_contract_is_exact_and_model_free(self):
        repo_root = Path(__file__).resolve().parents[1]
        env = dict(os.environ)
        env["PYTHONPATH"] = os.pathsep.join((str(repo_root / "src"), str(repo_root / "scripts")))
        check = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; import r3_eval_endpoint as endpoint; "
                "evaluation={'horizon_turns':8,'max_input_tokens':36608,"
                "'max_generate_tokens_per_turn':4096,'environment':{'max_output_length':20000},"
                "'generation_sampling':{'temperature':0,'top_p':1,'top_k':-1,'min_p':0,"
                "'stop':['</command>','</action>'],'include_stop_str_in_output':True}}; "
                "endpoint.validate_generation_contract(evaluation); "
                "evaluation['generation_sampling']['temperature']=0.1; "
                "\ntry: endpoint.validate_generation_contract(evaluation)\n"
                "except RuntimeError: pass\nelse: raise AssertionError('sampling drift accepted')\n"
                "assert not {'torch','ray','transformers','vllm'}.intersection(sys.modules)",
            ],
            cwd=repo_root,
            env=env,
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(check.returncode, 0, check.stderr)

    def test_endpoint_output_scaffolding_creates_parents_only_and_fails_closed(self):
        repo_root = Path(__file__).resolve().parents[1]
        env = dict(os.environ)
        env["PYTHONPATH"] = os.pathsep.join((str(repo_root / "src"), str(repo_root / "scripts")))
        check = subprocess.run(
            [
                sys.executable,
                "-c",
                "from pathlib import Path; import tempfile; import r3_eval_endpoint as endpoint; "
                "tmp=tempfile.TemporaryDirectory(); root=Path(tmp.name)/'r3'; root.mkdir(); "
                "run=root/'runs'/'base'; status=root/'status'; "
                "endpoint.ensure_safe_output_scaffolding(root,run,status); "
                "assert run.parent.is_dir() and status.is_dir() and not run.exists(); "
                "endpoint.ensure_safe_output_scaffolding(root,run,status); run.mkdir(); "
                "\ntry: endpoint.ensure_safe_output_scaffolding(root,run,status)\n"
                "except FileExistsError: pass\nelse: raise AssertionError('existing run root accepted')\n"
                "tmp.cleanup()",
            ],
            cwd=repo_root,
            env=env,
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(check.returncode, 0, check.stderr)

    def test_nineteen_examples_form_fifteen_updates_with_zero_loss_padding(self):
        batches = deterministic_epoch_batches(19, seed=17, epoch_index=0, global_batch_size=4)
        self.assertEqual(len(batches), 5)
        self.assertTrue(all(len(batch) == 4 for batch in batches))
        real_indices = [index for batch in batches for index in batch if index is not None]
        self.assertEqual(sorted(real_indices), list(range(19)))
        self.assertEqual(sum(index is None for batch in batches for index in batch), 1)
        self.assertEqual(
            batches,
            deterministic_epoch_batches(19, seed=17, epoch_index=0, global_batch_size=4),
        )
        self.assertNotEqual(
            batches,
            deterministic_epoch_batches(19, seed=17, epoch_index=1, global_batch_size=4),
        )

    def test_distributed_pad_rank_has_no_training_labels(self):
        example = {
            "input_ids": [11, 12, 13],
            "attention_mask": [1, 1, 1],
            "labels": [-100, -100, 13],
        }
        arrays = rank_training_arrays([example], [0, None], rank=1)
        self.assertEqual(arrays["input_ids"], [11, 12, 13])
        self.assertEqual(arrays["attention_mask"], [1, 1, 1])
        self.assertEqual(arrays["labels"], [-100, -100, -100])
        self.assertEqual(sum(label != -100 for label in arrays["labels"]), 0)

    def test_causal_target_shift_keeps_action_mask_aligned(self):
        labels = [-100, -100, 201, 202, -100]
        self.assertEqual(causal_next_token_targets(labels), [-100, 201, 202, -100])

    def test_distributed_loss_normalization_yields_global_active_token_mean(self):
        local_loss_sums = [2.0, 6.0, 12.0, 0.0]
        global_active_tokens = 2 + 3 + 7
        scale = global_token_loss_scale(4, global_active_tokens)
        fsdp_rank_average = sum(value * scale for value in local_loss_sums) / 4
        self.assertAlmostEqual(fsdp_rank_average, sum(local_loss_sums) / global_active_tokens)

    def test_r3_serializer_import_is_model_runtime_free(self):
        repo_root = Path(__file__).resolve().parents[1]
        env = dict(os.environ)
        env["PYTHONPATH"] = str(repo_root / "src")
        check = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; import terminal_rlsd.r3_sft; "
                "blocked={'torch','ray','transformers','vllm'}; "
                "assert not blocked.intersection(sys.modules)",
            ],
            cwd=repo_root,
            env=env,
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(check.returncode, 0, check.stderr)

    def test_r3_training_entry_import_is_model_runtime_free(self):
        repo_root = Path(__file__).resolve().parents[1]
        env = dict(os.environ)
        env["PYTHONPATH"] = os.pathsep.join((str(repo_root / "src"), str(repo_root / "scripts")))
        check = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; import r3_train_sft; "
                "blocked={'torch','ray','transformers','vllm'}; "
                "assert not blocked.intersection(sys.modules)",
            ],
            cwd=repo_root,
            env=env,
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(check.returncode, 0, check.stderr)

    def test_shared_prefix_is_identical_for_training_and_inference(self):
        tokenizer = FakeTokenizer()
        instruction, prompt = _prompt()
        inference_prefix = serialize_inference_prefix(tokenizer, prompt, instruction)
        example = serialize_sft_example(
            tokenizer,
            task_id="t1",
            rollout_id="r1",
            task_instruction=instruction,
            prompt=prompt,
            provenance=_record(),
            max_context_tokens=1000,
        )
        self.assertEqual(example["input_ids"][: len(inference_prefix)], inference_prefix)
        self.assertFalse(tokenizer.calls[0][2])
        self.assertFalse(tokenizer.calls[1][2])
        self.assertEqual(GENERATION_MODE, "template_default_no_override")

    def test_evaluator_seam_passes_the_same_prefix_without_model_import(self):
        tokenizer = FakeTokenizer()
        instruction, prompt = _prompt()
        seen = {}

        def fake_generator(input_ids, **kwargs):
            seen["input_ids"] = list(input_ids)
            seen["kwargs"] = kwargs
            return "synthetic-output"

        result = generate_from_shared_prefix(
            tokenizer,
            fake_generator,
            prompt,
            instruction,
            generation_kwargs={"temperature": 0.0, "max_new_tokens": 8},
        )
        self.assertEqual(result, "synthetic-output")
        self.assertEqual(seen["input_ids"], serialize_inference_prefix(tokenizer, prompt, instruction))
        self.assertEqual(seen["kwargs"], {"temperature": 0.0, "max_new_tokens": 8})

    def test_inference_serializer_supports_alternating_multi_turn_history(self):
        tokenizer = FakeTokenizer()
        instruction, prompt = _prompt()
        history = prompt + [
            {"role": "assistant", "content": "<command>ls</command>"},
            {"role": "user", "content": "file-a.txt"},
        ]
        ids = serialize_inference_prefix(tokenizer, history, instruction)
        self.assertTrue(ids)
        self.assertFalse(tokenizer.calls[-1][2])
        with self.assertRaisesRegex(ValueError, "end after an environment observation"):
            serialize_inference_prefix(
                tokenizer,
                prompt + [{"role": "user", "content": "bad"}],
                instruction,
            )

    def test_original_response_ids_and_action_only_mask_are_preserved_exactly(self):
        tokenizer = FakeTokenizer()
        instruction, prompt = _prompt()
        record = _record()
        example = serialize_sft_example(
            tokenizer,
            task_id="t1",
            rollout_id="r1",
            task_instruction=instruction,
            prompt=prompt,
            provenance=record,
            max_context_tokens=1000,
        )
        prefix_length = example["prefix_length"]
        self.assertEqual(example["input_ids"][prefix_length:], list(record.response_token_ids))
        self.assertEqual(
            example["labels"][prefix_length:],
            [LABEL_IGNORE_INDEX, LABEL_IGNORE_INDEX, 201, 202, LABEL_IGNORE_INDEX],
        )
        self.assertEqual(example["action_token_count"], 2)
        self.assertEqual(
            set(example),
            {
                "task_id",
                "rollout_id",
                "input_ids",
                "attention_mask",
                "labels",
                "action_token_count",
                "prefix_length",
                "response_length",
            },
        )

    def test_rejects_context_overflow_without_truncating(self):
        tokenizer = FakeTokenizer()
        instruction, prompt = _prompt()
        with self.assertRaisesRegex(ValueError, "no truncation"):
            serialize_sft_example(
                tokenizer,
                task_id="t1",
                rollout_id="r1",
                task_instruction=instruction,
                prompt=prompt,
                provenance=_record(),
                max_context_tokens=5,
            )

    def test_prompt_allowlist_rejects_privileged_or_unbound_content(self):
        tokenizer = FakeTokenizer()
        instruction, prompt = _prompt()
        bad_prompt = [prompt[0], {"role": "assistant", "content": "hidden"}]
        with self.assertRaisesRegex(ValueError, "does not begin with the frozen system/user prompt"):
            serialize_inference_prefix(tokenizer, bad_prompt, instruction)
        bad_prompt = [dict(prompt[0]), {"role": "user", "content": instruction, "oracle_guideline": "secret"}]
        with self.assertRaisesRegex(ValueError, "non-allowlisted"):
            serialize_inference_prefix(tokenizer, bad_prompt, instruction)
        with self.assertRaisesRegex(ValueError, "does not begin with the frozen system/user prompt"):
            serialize_inference_prefix(tokenizer, prompt, "different task")

    def test_projected_rows_require_exact_frozen_identity_order_and_allowlist(self):
        row = _candidate_row()
        expected = [CandidateIdentity("t1", "r1", 2, 0)]
        self.assertEqual(validate_projected_candidate_rows([row], expected), (row,))
        with self.assertRaisesRegex(ValueError, "identity and order"):
            validate_projected_candidate_rows([row], [CandidateIdentity("t1", "other", 2, 0)])
        with self.assertRaisesRegex(ValueError, "projection mismatch"):
            validate_projected_candidate_rows(
                [dict(row, extra_info={"oracle_guideline": "secret"})], expected
            )
        with self.assertRaisesRegex(ValueError, "duplicate"):
            validate_projected_candidate_rows([row, row], [expected[0], expected[0]])

    def test_nineteen_candidate_projection_preserves_frozen_identity_order(self):
        rows = []
        expected = []
        for index in range(19):
            task_id = f"task-{index:02d}"
            rollout_id = f"rollout-{index:02d}"
            identity = CandidateIdentity(task_id, rollout_id, index + 1, index % 4)
            expected.append(identity)
            rows.append(_candidate_row(task_id, rollout_id, index + 1, index % 4))
        tokenizer = FakeTokenizer()
        examples = build_projected_sft_examples(tokenizer, rows, expected, max_context_tokens=1000)
        self.assertEqual(len(examples), 19)
        self.assertEqual(
            [(example["task_id"], example["rollout_id"]) for example in examples],
            [(identity.task_id, identity.rollout_id) for identity in expected],
        )
        with self.assertRaisesRegex(ValueError, "identity and order"):
            validate_projected_candidate_rows(list(reversed(rows)), expected)

    def test_source_projection_does_not_forward_unallowlisted_fields(self):
        identity = CandidateIdentity("t1", "r1", 2, 0)
        instruction, prompt = _prompt()
        source_row = {
            "task_id": "t1",
            "task_instruction": instruction,
            "prompt": prompt,
            "extra_info": {"oracle_guideline": "do not copy"},
            "reward_spec": {"ground_truth": "hidden"},
        }
        projected = project_candidate_row(source_row, identity=identity, provenance=_record())
        self.assertEqual(
            set(projected),
            {
                "task_id",
                "rollout_id",
                "schedule_update",
                "sample_index",
                "task_instruction",
                "prompt",
                "provenance",
            },
        )
        self.assertNotIn("extra_info", projected)
        self.assertNotIn("reward_spec", projected)

    def test_projected_sft_builder_keeps_rewards_and_teacher_fields_out_of_model_row(self):
        tokenizer = FakeTokenizer()
        row = _candidate_row()
        expected = [CandidateIdentity("t1", "r1", 2, 0)]
        rows = build_projected_sft_examples(tokenizer, [row], expected, max_context_tokens=1000)
        self.assertEqual(len(rows), 1)
        self.assertNotIn("terminal_reward", rows[0])
        self.assertNotIn("teacher_target_response_ids", rows[0])
        self.assertNotIn("oracle_guideline", rows[0])

    def test_collator_right_pads_and_masks_padding_from_loss(self):
        tokenizer = FakeTokenizer()
        instruction, prompt = _prompt()
        first = serialize_sft_example(
            tokenizer,
            task_id="t1",
            rollout_id="r1",
            task_instruction=instruction,
            prompt=prompt,
            provenance=_record(),
            max_context_tokens=1000,
        )
        second = dict(first)
        second["input_ids"] = first["input_ids"] + [777]
        second["attention_mask"] = first["attention_mask"] + [1]
        second["labels"] = first["labels"] + [LABEL_IGNORE_INDEX]
        second["response_length"] += 1
        batch = collate_action_only_batch([first, second], pad_token_id=0)
        self.assertEqual(batch["input_ids"][0][-1], 0)
        self.assertEqual(batch["attention_mask"][0][-1], 0)
        self.assertEqual(batch["labels"][0][-1], LABEL_IGNORE_INDEX)
        self.assertEqual(batch["input_ids"][1][-1], 777)

    def test_collator_rejects_labels_that_do_not_match_the_input_token(self):
        tokenizer = FakeTokenizer()
        instruction, prompt = _prompt()
        example = serialize_sft_example(
            tokenizer,
            task_id="t1",
            rollout_id="r1",
            task_instruction=instruction,
            prompt=prompt,
            provenance=_record(),
            max_context_tokens=1000,
        )
        corrupted = dict(example)
        corrupted["labels"] = list(example["labels"])
        corrupted["labels"][-3] = 999
        with self.assertRaisesRegex(ValueError, "active labels differ"):
            collate_action_only_batch([corrupted], pad_token_id=0)

    def test_candidate_provenance_identity_mismatch_fails_closed(self):
        row = _candidate_row(rollout_id="r-other")
        row["provenance"] = _record(rollout_id="r1").to_dict()
        with self.assertRaisesRegex(ValueError, "differs from provenance"):
            validate_projected_candidate_rows([row], [CandidateIdentity("t1", "r-other", 2, 0)])

    def test_provenance_mask_span_mismatch_fails_closed(self):
        row = _candidate_row()
        corrupt = dict(row["provenance"])
        corrupt["loss_mask"] = [0, 1, 1, 0, 0]
        row["provenance"] = corrupt
        with self.assertRaisesRegex(AssertionError, "action spans do not exactly match"):
            validate_projected_candidate_rows([row], [CandidateIdentity("t1", "r1", 2, 0)])


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path

import task86_grpo_preflight as pf
import task86_grpo_runner as runner


HERE = Path(__file__).resolve().parent
M0_ROOT = pf.SFT_STATUS_ROOT / "sft_candidate1_qwen3_8b_merged_seed17"
M2_ROOT = pf.MODEL_ROOT
TRAINER_PATH = pf.N20_TRAINER.resolve(strict=True)


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class Task86RayChildTemplateTests(unittest.TestCase):
    def test_real_ray_child_runs_task83_generator_with_m2_template_fix(self):
        """Exercise the production remote-wrapper and hook in a real CPU Ray worker."""
        import ray

        original_cuda_visible = os.environ.get("CUDA_VISIBLE_DEVICES")
        os.environ["CUDA_VISIBLE_DEVICES"] = ""
        try:
            with tempfile.TemporaryDirectory(prefix="t86cf_", dir="/mnt/data/ywj") as temp:
                root = Path(temp)
                attestation_dir = root / "source_imports"
                attestation_dir.mkdir(mode=0o700)
                ipc_root = root / "ray"
                ipc_root.mkdir(mode=0o700)
                env = {
                    "PYTHONPATH": os.pathsep.join(
                        [*(str(p) for p in pf.PYTHONPATH_ENV_ROOTS), str(HERE)]
                    ),
                    "PYTHONUNBUFFERED": "1",
                    "PYTHONNOUSERSITE": "1",
                    "PYTHONDONTWRITEBYTECODE": "1",
                    "TASK83_PLAN_SHA256": "86" * 32,
                    "TASK83_SOURCE_ATTESTATION_DIR": str(attestation_dir),
                    "TASK83_SKYRL_SOURCE_ROOT": str(pf.ROW_ALIGNMENT_SKYRL_ROOT.resolve(strict=True)),
                    "TASK83_SKYRL_WORKER_SHA256": pf.SKYRL_IMPORTED_SOURCE_FILE_HASHES[
                        "skyrl_train/workers/worker.py"
                    ],
                    "TASK83_SKYRL_PPO_UTILS_SHA256": pf.SKYRL_IMPORTED_SOURCE_FILE_HASHES[
                        "skyrl_train/utils/ppo_utils.py"
                    ],
                    "RAY_TMPDIR": str(ipc_root),
                    "TASK86_RAY_CHILD_TEMPLATE_HOOK_PATH": str(
                        (HERE / "task86_ray_child_template_hook.py").resolve(strict=True)
                    ),
                    "TASK86_RAY_CHILD_TEMPLATE_HOOK_SHA256": runner.sha256_file(
                        HERE / "task86_ray_child_template_hook.py"
                    ),
                    "TASK86_RAY_CHILD_TEMPLATE_OVERRIDE_PATH": str(
                        (HERE / "task86_m2_qwen3_template_override.py").resolve(strict=True)
                    ),
                    "TASK86_RAY_CHILD_TEMPLATE_OVERRIDE_SHA256": runner.sha256_file(
                        HERE / "task86_m2_qwen3_template_override.py"
                    ),
                    "TASK86_RAY_CHILD_PREFLIGHT_PATH": str(Path(pf.__file__).resolve(strict=True)),
                    "TASK86_RAY_CHILD_PREFLIGHT_SHA256": runner.sha256_file(Path(pf.__file__)),
                    "TASK86_RAY_CHILD_MODEL_ROOT": str(M2_ROOT.resolve(strict=True)),
                    "TASK86_RAY_CHILD_BASELINE_MODEL_ROOT": str(M0_ROOT.resolve(strict=True)),
                    "TASK86_RAY_CHILD_M2_TREE_SHA256": pf.M2_TREE_SHA256,
                    "TASK86_RAY_CHILD_M2_CONFIG_SHA256": pf.M2_CONFIG_SHA256,
                    "TASK86_RAY_CHILD_SKYRL_ROOT": str(pf.ROW_ALIGNMENT_SKYRL_ROOT.resolve(strict=True)),
                    "TASK86_RAY_CHILD_UTILS_SHA256": pf.SKYRL_IMPORTED_SOURCE_FILE_HASHES[
                        "skyrl_train/generators/utils.py"
                    ],
                    "TASK86_RAY_CHILD_GENERATOR_SHA256": pf.SKYRL_IMPORTED_SOURCE_FILE_HASHES[
                        "skyrl_train/generators/skyrl_gym_generator.py"
                    ],
                    "TASK86_RAY_CHILD_TRAINER_PATH": str(TRAINER_PATH),
                    "TASK86_RAY_CHILD_TRAINER_SHA256": runner.sha256_file(TRAINER_PATH),
                }

                # This function uses the exact module/name/file identity matched
                # by the production wrapper. Its body invokes Task83's real
                # build_experiment_classes().get_generator() in the child,
                # while stopping before any engine/model/generation setup.
                source = '''\
def run(cfg):
    import hashlib, importlib.util, os, sys
    from pathlib import Path
    import task86_grpo_preflight as pf
    from omegaconf import OmegaConf
    from types import SimpleNamespace
    from transformers import AutoTokenizer
    spec = importlib.util.spec_from_file_location("task83_frozen_n20_grpo_entrypoint", pf.N20_TRAINER)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    exp_cls = module.build_experiment_classes()
    exp = exp_cls.__new__(exp_cls)
    tokenizer = AutoTokenizer.from_pretrained(pf.MODEL_ROOT, local_files_only=True)
    cfg = OmegaConf.create({
        "generator": {"max_turns": 8, "batched": False, "use_conversation_multi_turn": True},
        "environment": {"skyrl_gym": {"max_env_workers": 0}},
        "turn_credit": {"condition": "grpo"},
        "trainer": {"seed": 17, "policy": {"model": {"path": str(pf.MODEL_ROOT)}},
                    "turn_credit": {"accounting_path": os.path.join(os.environ["TASK83_SOURCE_ATTESTATION_DIR"], "unused.jsonl")}},
    })
    generator = exp.get_generator(cfg, tokenizer, SimpleNamespace())
    from skyrl_train.generators import utils
    from skyrl_train.generators import skyrl_gym_generator
    import torch
    template = generator.custom_chat_template
    return {"pid": os.getpid(), "hostname": __import__("socket").gethostname(),
            "m2_template_sha256": hashlib.sha256(template.encode()).hexdigest(),
            "same_template_as_m0": template == utils.get_custom_chat_template(str(pf.SFT_STATUS_ROOT / "sft_candidate1_qwen3_8b_merged_seed17")),
            "selector_alias_matches": utils.get_custom_chat_template is skyrl_gym_generator.get_custom_chat_template,
            "cuda_initialized": torch.cuda.is_initialized(),
            "vllm_imported": any(n == "vllm" or n.startswith("vllm.") for n in sys.modules)}
'''
                module = types.ModuleType("task83_frozen_n20_grpo_entrypoint")
                module.__file__ = str(TRAINER_PATH)
                module.__dict__["__name__"] = "task83_frozen_n20_grpo_entrypoint"
                exec(compile(source, str(TRAINER_PATH), "exec"), module.__dict__)
                target = module.run
                self.assertEqual(target.__module__, "task83_frozen_n20_grpo_entrypoint")
                self.assertEqual(Path(target.__code__.co_filename), TRAINER_PATH)

                ray.init(
                    num_cpus=1,
                    num_gpus=0,
                    include_dashboard=False,
                    _temp_dir=str(ipc_root),
                    object_store_memory=100 * 1024 * 1024,
                    runtime_env={"env_vars": env},
                    log_to_driver=False,
                )
                runner.install_ray_remote_task_wrapper(ray, env)
                remote_target = ray.remote(num_cpus=1)(target)
                result = ray.get(remote_target.remote({"cpu_only": True}), timeout=180)

                self.assertGreater(result["pid"], 0)
                self.assertNotEqual(result["pid"], os.getpid())
                self.assertTrue(result["same_template_as_m0"])
                self.assertTrue(result["selector_alias_matches"])
                self.assertFalse(result["cuda_initialized"])
                self.assertFalse(result["vllm_imported"])
                child_attestations = list(attestation_dir.glob("raychild.*.json"))
                self.assertEqual(len(child_attestations), 1)
                child_attestation = json.loads(child_attestations[0].read_text(encoding="utf-8"))
                self.assertEqual(child_attestation["status"], "TASK86_RAY_CHILD_M2_QWEN3_TEMPLATE_PASS")
                self.assertTrue(child_attestation["same_template_bytes_as_m0"])
                self.assertFalse(child_attestation["cuda_initialized"])
                self.assertFalse(child_attestation["vllm_imported"])
                self.assertEqual(child_attestation["model_loads"], 0)
                self.assertEqual(child_attestation["generation_requests"], 0)
                self.assertEqual(child_attestation["optimizer_updates"], 0)
                source_attestations = list(
                    attestation_dir.glob("skyrl_train_utils_ppo_utils.*.json")
                )
                self.assertEqual(len(source_attestations), 1)
                source_attestation = json.loads(source_attestations[0].read_text(encoding="utf-8"))
                self.assertEqual(source_attestation["status"], "TASK83_SKYRL_SOURCE_IMPORT_ATTESTED")
                self.assertEqual(
                    source_attestation["actual_file_sha256"],
                    pf.SKYRL_IMPORTED_SOURCE_FILE_HASHES["skyrl_train/utils/ppo_utils.py"],
                )
                self.assertEqual(source_attestation["plan_sha256"], "86" * 32)
                self.assertFalse((attestation_dir / "unused.jsonl").exists())
                self.assertFalse(any((root / name).exists() for name in ("TASK86_GRPO_CLAIM.json", "RUN_STARTED")))

                evidence_output = os.environ.get("TASK86_RAY_CHILD_TEST_EVIDENCE_PATH")
                if evidence_output:
                    evidence_path = Path(evidence_output)
                    if evidence_path.exists() or evidence_path.is_symlink() or not evidence_path.parent.is_dir():
                        raise AssertionError(f"unsafe or pre-existing evidence output path: {evidence_path}")
                    evidence = {
                        "status": "TASK86_RAY_CHILD_CPU_TEST_PASS",
                        "runner_sha256": runner.sha256_file(Path(runner.__file__)),
                        "hook_sha256": runner.sha256_file(HERE / "task86_ray_child_template_hook.py"),
                        "preflight_sha256": runner.sha256_file(Path(pf.__file__)),
                        "override_sha256": runner.sha256_file(HERE / "task86_m2_qwen3_template_override.py"),
                        "trainer_path": str(TRAINER_PATH),
                        "trainer_sha256": runner.sha256_file(TRAINER_PATH),
                        "m2_model_tree_sha256_from_pinned_preflight": pf.M2_TREE_SHA256,
                        "m2_config_sha256": pf.M2_CONFIG_SHA256,
                        "ray_child_result": result,
                        "ray_child_attestation": child_attestation,
                        "skyrl_ppo_utils_import_attestation": source_attestation,
                        "rollouts": 0,
                        "model_loads": 0,
                        "forward_calls": 0,
                        "generation_requests": 0,
                        "optimizer_updates": 0,
                        "endpoint_evaluations": 0,
                    }
                    raw = (json.dumps(evidence, indent=2, sort_keys=True) + "\n").encode("utf-8")
                    fd = os.open(evidence_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                    try:
                        with os.fdopen(fd, "wb", closefd=False) as stream:
                            stream.write(raw)
                            stream.flush()
                            os.fsync(fd)
                    finally:
                        os.close(fd)
                    dir_fd = os.open(evidence_path.parent, os.O_RDONLY)
                    try:
                        os.fsync(dir_fd)
                    finally:
                        os.close(dir_fd)
        finally:
            if ray.is_initialized():
                ray.shutdown()
            if original_cuda_visible is None:
                os.environ.pop("CUDA_VISIBLE_DEVICES", None)
            else:
                os.environ["CUDA_VISIBLE_DEVICES"] = original_cuda_visible


if __name__ == "__main__":
    unittest.main(verbosity=2)

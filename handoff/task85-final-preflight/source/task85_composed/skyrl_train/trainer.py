import asyncio
import math
import os
import shutil
from typing import Any, List, Optional, Dict, Tuple
from jaxtyping import Float
from pathlib import Path
import ray
import uuid
import torch
from loguru import logger
from omegaconf import DictConfig
from ray.util.placement_group import PlacementGroup, placement_group
from torchdata.stateful_dataloader import StatefulDataLoader
from tqdm import tqdm
from transformers import AutoTokenizer

from skyrl_train.dataset import PromptDataset
from skyrl_train.utils.tracking import Tracking
from skyrl_train.utils.trainer_utils import ResumeMode
from skyrl_train.training_batch import TrainingInputBatch, TrainingOutputBatch
from skyrl_train.generators.base import (
    GeneratorInput,
    GeneratorOutput,
    GeneratorInterface,
)
from skyrl_train.generators.utils import concatenate_generator_outputs, get_metrics_from_generator_output
from skyrl_train.dataset.preprocess import (
    convert_prompts_responses_to_batch_tensors,
)
from skyrl_train import utils
from skyrl_train.utils import (
    Timer,
    compute_approx_kl,
    masked_mean,
    normalize_advantages_dict,
    get_ray_pg_ready_with_timeout,
)
from skyrl_train.distributed.dispatch import MeshRank, concatenate_outputs_after_mesh_dispatch, ActorInfo
from skyrl_train.workers.worker import PPORayActorGroup
from skyrl_train.weights_manager import InferenceWeightsManager
from skyrl_train.task84_diagnostics import (
    B0U1B1RolloutBudget,
    append_jsonl_fsync,
    b0_u1_b1_guard_enabled,
    diagnostics_root,
    frozen_task_ids_from_env,
    task_id_from_env_extra,
    validate_task84_worker_guard_status,
    validate_task84_worker_update_status,
)
from skyrl_train.task85_diagnostic_sampler import (
    Task85FixedTwoBatchSampler,
    manifest_binding_from_env,
    task85_fixed_sampler_enabled,
)
from skyrl_train.inference_engines.inference_engine_client import InferenceEngineClient
from skyrl_train.inference_engines.utils import get_sampling_params_for_backend
from skyrl_train.utils.trainer_utils import (
    cleanup_old_checkpoints,
    run_on_each_node,
    get_node_ids,
    extract_step_from_path,
    validate_consistency_for_latest_checkpoint,
    calculate_per_dataset_metrics,
    dump_per_dataset_eval_results,
    GLOBAL_STEP_PREFIX,
)


class RayPPOTrainer:
    def __init__(
        self,
        cfg: DictConfig,
        tracker: Tracking,
        tokenizer: AutoTokenizer,
        train_dataset: PromptDataset,
        inference_engine_client: InferenceEngineClient,
        generator: GeneratorInterface,
        colocate_pg: Optional[PlacementGroup] = None,
        eval_dataset: Optional[PromptDataset] = None,
    ):
        self.cfg = cfg
        self.tracker = tracker
        self.tokenizer = tokenizer
        self.train_dataset = train_dataset
        self.eval_dataset = eval_dataset
        self.inference_engine_client = inference_engine_client
        self.generator = generator
        # Set diagnostic switches before constructing the train loader.
        self._task84_b0_u1_b1_enabled = b0_u1_b1_guard_enabled()
        self._task85_fixed_sampler_enabled = task85_fixed_sampler_enabled()
        if self._task85_fixed_sampler_enabled and not self._task84_b0_u1_b1_enabled:
            raise RuntimeError("Task85 fixed sampler cannot run without the Task84 diagnostic guard")
        self._task85_fixed_sampler = None
        self._task84_rollout_budget = None
        self._task84_b1_complete = False
        if self._task84_b0_u1_b1_enabled:
            self._task84_rollout_budget = B0U1B1RolloutBudget(
                {
                    0: frozen_task_ids_from_env(0),
                    1: frozen_task_ids_from_env(1),
                }
            )
        if self._task85_fixed_sampler_enabled:
            if int(cfg.trainer.epochs) != 1:
                raise RuntimeError("Task85 fixed sampler requires the frozen single epoch")
            b0_task_ids = frozen_task_ids_from_env(0)
            b1_task_ids = frozen_task_ids_from_env(1)
            manifest_path, manifest_sha256 = manifest_binding_from_env()
            self._task85_fixed_sampler = Task85FixedTwoBatchSampler(
                train_dataset,
                b0_task_ids,
                b1_task_ids,
                manifest_path,
                manifest_sha256,
            )

        self.train_dataloader = self.build_dataloader(train_dataset, is_train=True)
        self.eval_dataloader = self.build_dataloader(eval_dataset, is_train=False) if eval_dataset is not None else None
        self.colocate_pg = colocate_pg

        self.resume_mode = ResumeMode(cfg.trainer.resume_mode)

        self.all_metrics = {}
        self.all_timings = {}

        # initialized in `build_models`
        self.policy_model: PPORayActorGroup = None
        self.critic_model: Optional[PPORayActorGroup] = None
        self.ref_model: Optional[PPORayActorGroup] = None
        self.reward_model: Optional[PPORayActorGroup] = None
        # used for checkpoint cleanup
        self._node_ids: Optional[List[str]] = None

        self.weights_manager: InferenceWeightsManager = None
        self.eval_weights_manager: InferenceWeightsManager = None
    def build_dataloader(self, dataset: PromptDataset, is_train=True):
        """
        Build the dataloader for the training or evaluation dataset
        """
        # prepare dataloader
        batch_size = self.cfg.trainer.train_batch_size if is_train else self.cfg.trainer.eval_batch_size

        # Seed the dataloader for reproducibility.
        seeded_generator = torch.Generator()
        seeded_generator.manual_seed(self.cfg.trainer.seed)

        loader_kwargs = {
            "batch_size": batch_size,
            "shuffle": True if is_train else False,
            "collate_fn": dataset.collate_fn,
            "num_workers": 8,
            "drop_last": True if is_train else False,
            "generator": seeded_generator,
        }
        if is_train and self._task85_fixed_sampler_enabled:
            if batch_size != 4:
                raise RuntimeError(f"Task85 fixed sampler requires batch_size=4, got {batch_size}")
            if self._task85_fixed_sampler is None or self._task85_fixed_sampler.dataset is not dataset:
                raise RuntimeError("Task85 fixed sampler was not bound to the active training dataset")
            loader_kwargs["sampler"] = self._task85_fixed_sampler
            loader_kwargs["shuffle"] = False
            self._task85_fixed_sampler = loader_kwargs["sampler"]
        dataloader = StatefulDataLoader(dataset, **loader_kwargs)
        if is_train:
            self.total_training_steps = len(dataloader) * self.cfg.trainer.epochs
            print(f"Total steps: {self.total_training_steps}")
        else:
            print(f"Validation set size: {len(dataloader)}")

        return dataloader

    @torch.no_grad()
    async def eval(self) -> Dict[str, float]:
        """
        Run generation and scoring on the evaluation dataset.

        The eval metrics are recorded after having finished training `self.global_step` steps.
        Metrics recorded in global_step 0 corresponds to evaluations before training.

        Returns:
            A dictionary of evaluation metrics.
        """
        # 0. Make a copy of self.all_metrics (will restore at the end)
        # eval() might accidentally mutate `self.all_metrics` since it is mutated in
        # methods like `self.generate()`.
        all_metrics_copy = self.all_metrics.copy()

        # 1. Get all generator outputs
        generator_outputs: List[GeneratorOutput] = []
        concat_all_envs: List[str] = []
        concat_env_extras: List[Dict[str, Any]] = []
        concat_uids: List[str] = []
        sampling_params = self.cfg.generator.eval_sampling_params
        pbar = tqdm(total=len(self.eval_dataloader), initial=0, desc="Evaluation Progress")
        for _, prompts in enumerate(self.eval_dataloader):
            pbar.update(1)
            generator_input, uids = self._prepare_generator_input(
                self.cfg.generator.eval_n_samples_per_prompt, prompts, sampling_params
            )
            generator_output: GeneratorOutput = await self.generate(generator_input)
            generator_outputs.append(generator_output)
            concat_all_envs.extend(generator_input["env_classes"])
            concat_env_extras.extend(generator_input["env_extras"])
            concat_uids.extend(uids)
        concat_generator_outputs: GeneratorOutput = concatenate_generator_outputs(generator_outputs)

        # Extract data_sources from env_extras
        concat_data_sources = [env_extra.get("data_source") for env_extra in concat_env_extras]

        # 2. Group data by data source and calculate per-dataset metrics
        eval_metrics = calculate_per_dataset_metrics(
            concat_generator_outputs, concat_uids, concat_data_sources, self.cfg.generator.eval_n_samples_per_prompt
        )

        # 3. Calculate overall metrics across all datasets
        overall_avg_score, overall_pass_at_n = get_metrics_from_generator_output(concat_generator_outputs, concat_uids)
        eval_metrics.update(
            {
                "eval/all/avg_score": overall_avg_score,
                f"eval/all/pass_at_{self.cfg.generator.eval_n_samples_per_prompt}": overall_pass_at_n,
            }
        )

        # 4. Prepare dumping data
        if self.cfg.trainer.dump_eval_results:
            with Timer("dump_eval_results"):
                data_save_dir = (
                    Path(self.cfg.trainer.export_path) / "dumped_evals" / f"global_step_{self.global_step}_evals"
                )
                data_save_dir.mkdir(parents=True, exist_ok=True)
                dump_per_dataset_eval_results(
                    data_save_dir,
                    self.tokenizer,
                    concat_generator_outputs,
                    concat_data_sources,
                    concat_all_envs,
                    concat_env_extras,
                    eval_metrics,
                )

        # 5. Restore self.all_metrics
        self.all_metrics = all_metrics_copy

        return eval_metrics

    def train(self):
        """
        Main training loop for PPO
        """

        self.global_step = 0
        self.weights_manager = InferenceWeightsManager(
            self.policy_model, self.inference_engine_client, self.cfg.trainer.placement.colocate_all
        )
        self.eval_weights_manager = InferenceWeightsManager(
            self.policy_model, self.inference_engine_client, self.cfg.trainer.placement.colocate_all, no_sync=True
        )

        if self._task84_b0_u1_b1_enabled:
            if self.resume_mode != ResumeMode.NONE:
                raise RuntimeError("Task84 B0/U1/B1 diagnostic forbids resume")
            if self.cfg.trainer.eval_before_train or self.cfg.trainer.eval_interval > 0:
                raise RuntimeError("Task84 B0/U1/B1 diagnostic forbids implicit evaluation")

        # Load checkpoint state if resumption is enabled
        if self.resume_mode != ResumeMode.NONE:
            with Timer("load_checkpoints"):
                self.load_checkpoints()
                logger.info(f"Resumed training from global_step {self.global_step}")

        # create rank0 policy model and inference_engines groups, then broadcast weights to inference_engines
        with Timer("setup_policy_and_generator"):
            self.setup_policy_and_generator()
            if self.cfg.trainer.placement.colocate_all:
                self.policy_model.backload_to_gpu()

        if self._task84_b0_u1_b1_enabled:
            guard_refs = self.policy_model.async_run_ray_method(
                "pass_through", "task84_guard_status"
            )
            guard_records = validate_task84_worker_guard_status(
                ray.get(guard_refs), expected_workers=len(self.policy_model.actor_infos)
            )
            append_jsonl_fsync(
                diagnostics_root() / "b0_u1_b1_worker_guard_preflight.jsonl",
                {
                    "schema": "task84-worker-guard-preflight-v1",
                    "event": "all_policy_workers_guard_ready_before_rollout",
                    "expected_workers": len(self.policy_model.actor_infos),
                    "workers": guard_records,
                },
            )

        # Eval before training
        if self.cfg.trainer.eval_interval > 0 and self.cfg.trainer.eval_before_train:
            with self.eval_weights_manager:
                with Timer("eval", self.all_timings):
                    eval_metrics = asyncio.run(self.eval())
                    self.tracker.log(eval_metrics, step=self.global_step)
            # Policy model is backloaded to GPU after eval
            if self.cfg.trainer.placement.colocate_all:
                self.policy_model.backload_to_gpu()

        # main training loop
        pbar = tqdm(total=self.total_training_steps, initial=self.global_step, desc="Training Step Progress")
        self.global_step += 1  # start training at global_step 1
        for epoch in range(self.cfg.trainer.epochs):
            for iter, rand_prompts in enumerate(self.train_dataloader):
                with Timer("step", self.all_timings):

                    # 0. truncate data to have even shards
                    rand_prompts = self._remove_tail_data(rand_prompts)
                    if self._task85_fixed_sampler_enabled:
                        version = int(self.weights_manager._task84_next_policy_version)
                        evidence_path = diagnostics_root() / "task85_fixed_batch_inputs.jsonl"
                        try:
                            sampler_evidence = self._task85_fixed_sampler.attest_batch(
                                rand_prompts, version
                            )
                        except Exception as exc:
                            append_jsonl_fsync(
                                evidence_path,
                                {
                                    "schema": "task85-fixed-batch-input-attestation-v1",
                                    "event": "fixed_batch_input_verification_failed",
                                    "policy_version": version,
                                    "error_type": type(exc).__name__,
                                    "error": str(exc),
                                },
                            )
                            raise
                        append_jsonl_fsync(evidence_path, sampler_evidence)
                    generator_input, uids = self._prepare_generator_input(
                        self.cfg.generator.n_samples_per_prompt, rand_prompts
                    )
                    terminal_rlsd_cfg = self.cfg.trainer.get("terminal_rlsd", {})
                    terminal_rlsd_enabled = bool(terminal_rlsd_cfg.get("enabled", False))
                    teacher_prompts = generator_input["prompts"] if terminal_rlsd_enabled else None
                    oracle_guidelines = None
                    if terminal_rlsd_enabled:
                        oracle_guidelines = []
                        for env_extra in generator_input.get("env_extras") or []:
                            extra_info = env_extra.get("extra_info") or {}
                            oracle_guidelines.append(
                                env_extra.get("oracle_guideline")
                                or extra_info.get("oracle_guideline")
                            )
                        missing_oracle = sum(
                            not isinstance(guideline, str) or not guideline.strip()
                            for guideline in oracle_guidelines
                        )
                        if missing_oracle:
                            if not bool(terminal_rlsd_cfg.get("oracle_required", True)):
                                raise ValueError(
                                    "Terminal-RLSD partial-oracle skipping is not implemented; "
                                    "provide a guideline for every sample"
                                )
                            raise ValueError(
                                f"Terminal-RLSD requires oracle_guideline for every sample; "
                                f"missing {missing_oracle}/{len(oracle_guidelines)}"
                            )

                    if self._task84_b0_u1_b1_enabled:
                        version = int(self.weights_manager._task84_next_policy_version)
                        self._task84_rollout_budget.assert_rollout_version_allowed(version)
                        task_ids = [
                            task_id_from_env_extra(env_extra)
                            for env_extra in (generator_input.get("env_extras") or [])
                        ]
                        self._task84_rollout_budget.validate_task_group(version, task_ids)

                    if self._task85_fixed_sampler_enabled:
                        version = int(self.weights_manager._task84_next_policy_version)
                        roots_path = diagnostics_root() / "task85_runtime_roots.jsonl"
                        try:
                            roots_evidence = self._task85_fixed_sampler.prepare_generator_runtime_roots(
                                generator_input,
                                version,
                                diagnostics_root(),
                            )
                        except Exception as exc:
                            append_jsonl_fsync(
                                roots_path,
                                {
                                    "schema": "task85-runtime-root-binding-v1",
                                    "event": "fresh_rollout_runtime_root_binding_failed",
                                    "policy_version": version,
                                    "error_type": type(exc).__name__,
                                    "error": str(exc),
                                },
                            )
                            raise
                        append_jsonl_fsync(roots_path, roots_evidence)

                    # NOTE: Policy model is on GPU at the beginning of each training step
                    # After exiting the context manager, policy model is on CPU with `colocate_all` enabled.
                    # Policy model stays on cpu because the training loop will carefully backload different models depending on colocation strategy
                    with self.weights_manager:
                        # 1.1 generation phase
                        with Timer("generate", self.all_timings):
                            generator_output: GeneratorOutput = asyncio.run(self.generate(generator_input))

                    if self._task85_fixed_sampler_enabled:
                        version = int(self.weights_manager._task84_next_policy_version)
                        binding_path = diagnostics_root() / "task85_slot_runtime_uuid_bindings.jsonl"
                        try:
                            binding_evidence = self._task85_fixed_sampler.attest_runtime_rollouts(
                                generator_output.get("turn_metadata") or [],
                                version,
                            )
                        except Exception as exc:
                            append_jsonl_fsync(
                                binding_path,
                                {
                                    "schema": "task85-slot-runtime-uuid-binding-v1",
                                    "event": "frozen_slot_runtime_uuid_binding_failed",
                                    "policy_version": version,
                                    "error_type": type(exc).__name__,
                                    "error": str(exc),
                                },
                            )
                            raise
                        append_jsonl_fsync(binding_path, binding_evidence)

                    if self._task84_b1_complete:
                        # B1 observes policy version 1 only; never score it or train on it.
                        del generator_output
                        break

                    # 1.2 postprocess rewards
                    with Timer("postprocess_generator_output", self.all_timings):
                        generator_output = self.postprocess_generator_output(generator_output, uids)

                    # 2. print example just for debugging
                    vis = self.tokenizer.decode(generator_output["response_ids"][0])
                    print("example: ", vis)

                    with Timer("convert_to_training_input", self.all_timings):
                        training_input: TrainingInputBatch = self.convert_to_training_input(
                            generator_output,
                            uids,
                            teacher_prompts=teacher_prompts,
                            oracle_guidelines=oracle_guidelines,
                        )
                        logger.info(f"Number of sequences: {len(training_input['sequences'])}")

                    # 1.4 inference and calculate values, log probs, rewards, kl divergence
                    with Timer("fwd_logprobs_values_reward", self.all_timings):
                        training_input = self.fwd_logprobs_values_reward(training_input)

                    # 1.5 apply kl divergence penalty to rewards
                    if self.cfg.trainer.algorithm.use_kl_in_reward:
                        with Timer("apply_reward_kl_penalty", self.all_timings):
                            training_input = self.apply_reward_kl_penalty(training_input)

                    # 3. calculate advantages and returns
                    with Timer("compute_advantages_and_returns", self.all_timings):
                        training_input = self.compute_advantages_and_returns(training_input)
                        # remove some unwanted keys
                        for key in ["custom_rewards", "rm_rewards"]:
                            training_input.pop(key)
                        training_input.metadata.pop("uids")

                        if self.cfg.trainer.algorithm.advantage_batch_normalize:
                            training_input = normalize_advantages_dict(training_input)

                    if self.cfg.trainer.dump_data_batch:
                        # dump data to file
                        with Timer("dump_data_batch"):
                            self.dump_data(training_input, file_name=f"global_step_{self.global_step}_training_input")

                    # 4. train policy/critic model
                    # Policy model is backloaded to GPU during training
                    with Timer("train_critic_and_policy", self.all_timings):
                        status = self.train_critic_and_policy(training_input)

                    if self._task84_b0_u1_b1_enabled:
                        update_refs = self.policy_model.async_run_ray_method(
                            "pass_through", "task84_guard_status"
                        )
                        update_records = validate_task84_worker_update_status(
                            ray.get(update_refs), expected_workers=len(self.policy_model.actor_infos)
                        )
                        append_jsonl_fsync(
                            diagnostics_root() / "optimizer_update_all_workers.jsonl",
                            {
                                "schema": "task84-worker-update-aggregate-v1",
                                "event": "all_policy_workers_one_update_verified",
                                "expected_workers": len(self.policy_model.actor_infos),
                                "workers": update_records,
                                "at_least_one_local_parameter_manifest_changed": True,
                                "every_local_shard_required_to_change": False,
                            },
                        )
                        self._task84_rollout_budget.record_optimizer_result(attempts=1, applied=1)

                # 5. set logs
                logger.info(status)
                # log epoch info
                self.all_metrics.update({"trainer/epoch": epoch, "trainer/global_step": self.global_step})
                if self.cfg.trainer.eval_interval > 0 and (
                    self.global_step % self.cfg.trainer.eval_interval == 0
                    or self.global_step == self.total_training_steps
                ):
                    with self.eval_weights_manager:
                        with Timer("eval", self.all_timings):
                            eval_metrics = asyncio.run(self.eval())
                            self.all_metrics.update(eval_metrics)
                    # Policy model is backloaded to GPU after eval
                    if self.cfg.trainer.placement.colocate_all:
                        self.policy_model.backload_to_gpu()

                self.tracker.log(self.all_metrics, step=self.global_step)
                self.all_metrics = {}

                if self.cfg.trainer.ckpt_interval > 0 and self.global_step % self.cfg.trainer.ckpt_interval == 0:
                    with Timer("save_checkpoints", self.all_timings):
                        self.save_checkpoints()
                if self.cfg.trainer.hf_save_interval > 0 and self.global_step % self.cfg.trainer.hf_save_interval == 0:
                    with Timer("save_hf_model", self.all_timings):
                        self.save_models()

                self.tracker.log({"timing/" + k: v for k, v in self.all_timings.items()}, step=self.global_step)
                self.all_timings = {}

                # update progress bar after logging
                pbar.update(1)

                self.global_step += 1

                del training_input, generator_output

            if self._task84_b1_complete:
                break

            if self.cfg.trainer.update_ref_every_epoch and self.ref_model is not None:
                with Timer("update_ref_with_policy", self.all_timings):
                    self.update_ref_with_policy()

        pbar.close()
        if self._task84_b0_u1_b1_enabled and self._task84_b1_complete:
            append_jsonl_fsync(
                diagnostics_root() / "b0_u1_b1_status.jsonl",
                {
                    "schema": "task84-b0-u1-b1-status-v1",
                    "event": "diagnostic_complete_before_b1_scoring",
                    "batch_versions": sorted(self._task84_rollout_budget.batches),
                    "optimizer_attempted": self._task84_rollout_budget.optimizer_attempted,
                    "optimizer_applied": self._task84_rollout_budget.optimizer_applied,
                    "total_trajectories": sum(
                        item["rollout_count"] for item in self._task84_rollout_budget.batches.values()
                    ),
                    "total_action_turns": sum(
                        item["turn_count"] for item in self._task84_rollout_budget.batches.values()
                    ),
                    "total_new_tokens": sum(
                        item["new_token_count"] for item in self._task84_rollout_budget.batches.values()
                    ),
                    "total_generation_requests": sum(
                        item["generation_request_count"]
                        for item in self._task84_rollout_budget.batches.values()
                    ),
                    "b1_scored": False,
                    "second_optimizer_update": False,
                },
            )
            return
        if self.cfg.trainer.ckpt_interval > 0:
            with Timer("save_checkpoints", self.all_timings):
                self.save_checkpoints()
                logger.info("Saved final checkpoint.")
        if self.cfg.trainer.hf_save_interval > 0:
            with Timer("save_hf_model", self.all_timings):
                self.save_models()
                logger.info("Saved final model.")
        logger.info("Training done!")

    def _remove_tail_data(self, entries: List[Any]) -> List[Any]:
        """Remove tail data to have even shards"""
        dp_size = self.policy_model.actor_infos[0].rank.dp_size
        if self.critic_model is not None:
            dp_size = math.lcm(dp_size, self.critic_model.actor_infos[0].rank.dp_size)
        if self.ref_model is not None:
            dp_size = math.lcm(dp_size, self.ref_model.actor_infos[0].rank.dp_size)
        if self.reward_model is not None:
            dp_size = math.lcm(dp_size, self.reward_model.actor_infos[0].rank.dp_size)
        return entries[: (len(entries) // dp_size) * dp_size]

    def _prepare_generator_input(
        self, n_samples_per_prompt: int, rand_prompts: List[Any], sampling_params: Optional[Dict[str, Any]] = None
    ) -> Tuple[GeneratorInput, List[str]]:
        """
        Replicate prompts if needed and generate uids.
        """
        all_prompts = sum([[prompt["prompt"]] * n_samples_per_prompt for prompt in rand_prompts], [])

        all_envs = sum(
            [
                [prompt["env_class"] if prompt["env_class"] is not None else self.cfg.environment.env_class]
                * self.cfg.generator.n_samples_per_prompt
                for prompt in rand_prompts
            ],
            [],
        )

        # all the other columns are env_extras
        env_extras = sum(
            [[prompt["env_extras"]] * n_samples_per_prompt for prompt in rand_prompts],
            [],
        )
        request_sampling_params = (
            get_sampling_params_for_backend(self.cfg.generator.backend, sampling_params)
            if sampling_params is not None
            else None
        )
        generator_input: GeneratorInput = {
            "prompts": all_prompts,
            "env_classes": all_envs,
            "env_extras": env_extras,
            "sampling_params": request_sampling_params,
        }

        # uids for each sample - NOTE: we assume that generate returns samples in the same order as passed in
        uids = sum([[str(uuid.uuid4())] * n_samples_per_prompt for _ in rand_prompts], [])
        return generator_input, uids

    def build_models(self, PolicyWorker, CriticWorker, RefWorker, RewardWorker=None):
        """
        Initialize the actors for training, and handle colocation logic
        """
        cfg = self.cfg
        pg = None

        if RewardWorker is not None and cfg.trainer.reward.model.path:
            raise NotImplementedError("reward models are not supported yet")

        use_ref_model = cfg.trainer.algorithm.use_kl_loss or cfg.trainer.algorithm.use_kl_in_reward

        if cfg.trainer.placement.colocate_all:
            num_policy_gpus = cfg.trainer.placement.policy_num_gpus_per_node * cfg.trainer.placement.policy_num_nodes
            num_critic_gpus = cfg.trainer.placement.critic_num_gpus_per_node * cfg.trainer.placement.critic_num_nodes
            num_ref_gpus = cfg.trainer.placement.ref_num_gpus_per_node * cfg.trainer.placement.ref_num_nodes
            num_rollout_gpus = cfg.generator.num_inference_engines * cfg.generator.inference_engine_tensor_parallel_size
            assert (
                num_policy_gpus == num_rollout_gpus
            ), "num_policy_gpus and num_rollout_gpus must be the same when colocating all models"
            pg = self.colocate_pg

            policy_model = PPORayActorGroup(
                cfg,
                cfg.trainer.placement.policy_num_nodes,
                cfg.trainer.placement.policy_num_gpus_per_node,
                PolicyWorker,
                pg=pg,
                num_gpus_per_actor=0.2 if pg else 1,
                colocate_all=True,
                sequence_parallel_size=cfg.trainer.policy.sequence_parallel_size,
                record_memory=cfg.trainer.policy.record_memory,
            )
            if use_ref_model:
                assert (
                    num_policy_gpus == num_ref_gpus
                ), "num_policy_gpus and num_ref_gpus must be the same when colocating policy and ref model"
                ref_model = PPORayActorGroup(
                    cfg,
                    cfg.trainer.placement.ref_num_nodes,
                    cfg.trainer.placement.ref_num_gpus_per_node,
                    RefWorker,
                    pg=pg,
                    num_gpus_per_actor=0.2 if pg else 1,
                    colocate_all=True,
                    sequence_parallel_size=cfg.trainer.ref.sequence_parallel_size,
                )
            else:
                ref_model = None

            if cfg.trainer.critic.model.path:
                assert (
                    num_policy_gpus == num_critic_gpus
                ), "num_policy_gpus and num_critic_gpus must be the same when colocating policy and critic model"
                critic_model = PPORayActorGroup(
                    cfg,
                    cfg.trainer.placement.critic_num_nodes,
                    cfg.trainer.placement.critic_num_gpus_per_node,
                    CriticWorker,
                    pg=pg,
                    num_gpus_per_actor=0.2,
                    colocate_all=True,
                    sequence_parallel_size=cfg.trainer.critic.sequence_parallel_size,
                )
            else:
                critic_model = None

            # reward model
            if RewardWorker is not None and cfg.trainer.reward.model.path:
                reward_model = PPORayActorGroup(
                    cfg,
                    cfg.trainer.placement.reward_num_nodes,
                    cfg.trainer.placement.reward_num_gpus_per_node,
                    RewardWorker,
                    pg=pg,
                    num_gpus_per_actor=0.2,
                    colocate_all=True,
                    sequence_parallel_size=cfg.trainer.reward.sequence_parallel_size,
                )
            else:
                reward_model = None

        else:
            if cfg.trainer.placement.colocate_policy_ref and use_ref_model:
                assert (
                    cfg.trainer.placement.policy_num_nodes == cfg.trainer.placement.ref_num_nodes
                    and cfg.trainer.placement.policy_num_gpus_per_node == cfg.trainer.placement.ref_num_gpus_per_node
                ), "num_nodes and num_gpus_per_node must be the same when colocate policy and ref model."

                bundles = [
                    {
                        "GPU": cfg.trainer.placement.policy_num_gpus_per_node,
                        "CPU": cfg.trainer.placement.policy_num_gpus_per_node,
                    }
                    for _ in range(cfg.trainer.placement.policy_num_nodes)
                ]
                pg = placement_group(bundles, strategy="PACK")
                get_ray_pg_ready_with_timeout(pg, timeout=30)

            policy_model = PPORayActorGroup(
                cfg,
                cfg.trainer.placement.policy_num_nodes,
                cfg.trainer.placement.policy_num_gpus_per_node,
                PolicyWorker,
                pg=pg,
                num_gpus_per_actor=0.75 if pg else 1,
                colocate_all=False,
                sequence_parallel_size=cfg.trainer.policy.sequence_parallel_size,
            )
            if use_ref_model:
                ref_model = PPORayActorGroup(
                    cfg,
                    cfg.trainer.placement.ref_num_nodes,
                    cfg.trainer.placement.ref_num_gpus_per_node,
                    RefWorker,
                    pg=pg,
                    num_gpus_per_actor=0.25 if pg else 1,
                    colocate_all=False,
                    sequence_parallel_size=cfg.trainer.ref.sequence_parallel_size,
                )
            else:
                ref_model = None

            # if colocated, create placement group for critic and reward model explicitly.
            pg = None
            if cfg.trainer.placement.colocate_critic_reward:
                assert (
                    cfg.trainer.placement.critic_num_nodes == cfg.trainer.placement.reward_num_nodes
                    and cfg.trainer.placement.critic_num_gpus_per_node == cfg.trainer.placement.reward_num_gpus_per_node
                ), "num_nodes and num_gpus_per_node must be the same when colocate critic and reward model."

                bundles = [
                    {
                        "GPU": cfg.trainer.placement.critic_num_gpus_per_node,
                        "CPU": cfg.trainer.placement.critic_num_gpus_per_node,
                    }
                    for _ in range(cfg.trainer.placement.critic_num_nodes)
                ]
                pg = placement_group(bundles, strategy="PACK")
                get_ray_pg_ready_with_timeout(pg, timeout=30)

            if cfg.trainer.critic.model.path:
                critic_model = PPORayActorGroup(
                    cfg,
                    cfg.trainer.placement.critic_num_nodes,
                    cfg.trainer.placement.critic_num_gpus_per_node,
                    CriticWorker,
                    pg=pg,
                    num_gpus_per_actor=0.75 if pg else 1,
                    colocate_all=False,
                    sequence_parallel_size=cfg.trainer.critic.sequence_parallel_size,
                )
            else:
                critic_model = None

            # reward model
            if RewardWorker is not None and cfg.trainer.reward.model.path:
                reward_model = PPORayActorGroup(
                    cfg,
                    cfg.trainer.placement.reward_num_nodes,
                    cfg.trainer.placement.reward_num_gpus_per_node,
                    RewardWorker,
                    pg=pg,
                    num_gpus_per_actor=0.25 if pg else 1,
                    colocate_all=False,
                    sequence_parallel_size=cfg.trainer.reward.sequence_parallel_size,
                )
            else:
                reward_model = None

        if not cfg.trainer.placement.colocate_all:
            refs = []
            if ref_model is not None:
                refs.extend(ref_model.async_init_model(cfg.trainer.policy.model.path))
            refs.extend(policy_model.async_init_model(cfg.trainer.policy.model.path))
            if cfg.trainer.critic.model.path:
                refs.extend(critic_model.async_init_model(cfg.trainer.critic.model.path))
            if cfg.trainer.reward.model.path:
                refs.extend(reward_model.async_init_model(cfg.trainer.reward.model.path))
            ray.get(refs)
            ray.get(policy_model.async_run_ray_method("pass_through", "_set_pad_token_id", self.tokenizer.pad_token_id))
        else:
            if ref_model is not None:
                ray.get(ref_model.async_init_model(cfg.trainer.policy.model.path))
                ref_model.offload_to_cpu()
            ray.get(policy_model.async_init_model(cfg.trainer.policy.model.path))
            ray.get(policy_model.async_run_ray_method("pass_through", "_set_pad_token_id", self.tokenizer.pad_token_id))
            policy_model.offload_to_cpu()
            if cfg.trainer.critic.model.path:
                ray.get(critic_model.async_init_model(cfg.trainer.critic.model.path))
                critic_model.offload_to_cpu()
            if cfg.trainer.reward.model.path:
                ray.get(reward_model.async_init_model(cfg.trainer.reward.model.path))
                reward_model.offload_to_cpu()

        self.policy_model: PPORayActorGroup = policy_model
        self.critic_model: Optional[PPORayActorGroup] = critic_model
        self.ref_model: Optional[PPORayActorGroup] = ref_model
        self.reward_model: Optional[PPORayActorGroup] = reward_model

        logger.info("init policy/ref/critic/reward models done")

    def setup_policy_and_generator(self):
        """
        Setup the connection between policy model and inference engine for weight syncing.
        """
        ray.get(
            self.policy_model.async_run_ray_method(
                "pass_through", "init_weight_sync_state", self.inference_engine_client
            )
        )
        logger.info("Initialized weight sync state for policy model and inference engines.")

    def convert_to_training_input(
        self,
        generator_output: GeneratorOutput,
        uids: List[str],
        teacher_prompts=None,
        oracle_guidelines=None,
    ) -> TrainingInputBatch:
        """Converts lists to a padded batch of tensors for training"""
        prompt_ids: List[List[int]] = generator_output["prompt_token_ids"]
        response_ids: List[List[int]] = generator_output["response_ids"]
        custom_rewards: List[List[float]] = generator_output["rewards"]
        loss_masks: List[List[int]] = generator_output["loss_masks"]

        (
            sequences_tensor,
            attention_masks_tensor,
            response_masks_tensor,
            custom_rewards_tensor,
            loss_masks_tensor,
        ) = convert_prompts_responses_to_batch_tensors(
            self.tokenizer,
            prompt_ids,
            response_ids,
            custom_rewards,
            loss_masks,
        )
        training_input_data = {
            "sequences": sequences_tensor,  # Full trajectories (padded and concatenated prompts and responses)
            "attention_mask": attention_masks_tensor,
            "response_mask": response_masks_tensor,
            "custom_rewards": custom_rewards_tensor,
            "loss_mask": loss_masks_tensor,
        }
        if teacher_prompts is not None or oracle_guidelines is not None:
            if teacher_prompts is None or oracle_guidelines is None:
                raise ValueError("teacher_prompts and oracle_guidelines must be provided together")
            from terminal_rlsd.alignment import build_teacher_batch

            teacher_batch = build_teacher_batch(
                self.tokenizer,
                teacher_prompts,
                response_ids,
                oracle_guidelines,
            )
            training_input_data["teacher_sequences"] = teacher_batch.input_ids
            training_input_data["teacher_attention_mask"] = teacher_batch.attention_mask
        training_input = TrainingInputBatch(training_input_data)
        training_input.metadata = {
            "uids": uids,
        }
        task84_rollouts = generator_output.get("task84_rollouts")
        if diagnostics_root() is not None:
            if task84_rollouts is None or len(task84_rollouts) != len(response_ids):
                raise RuntimeError("Task84 diagnostic rollout sidecar missing or row count differs")
            task84_policy_version = generator_output.get("task84_policy_version")
            input_env_extras = generator_output.get("task84_env_extras")
            if input_env_extras is None or len(input_env_extras) != len(response_ids):
                raise RuntimeError("Task84 diagnostic environment identity rows are missing")
            row_records = []
            response_width = response_masks_tensor.shape[1]
            for row, trace in enumerate(task84_rollouts):
                if trace is None:
                    raise RuntimeError(f"Task84 diagnostic trace missing for rollout row {row}")
                tensor_response = sequences_tensor[row, -response_width:].tolist()
                tensor_response = [
                    int(token_id)
                    for token_id, valid in zip(tensor_response, response_masks_tensor[row].tolist())
                    if bool(valid)
                ]
                record = {
                    "schema": "task84-rollout-input-v1",
                    "rollout_uid": trace.get("rollout_uid"),
                    "task_id": task_id_from_env_extra(input_env_extras[row]),
                    "policy_version": task84_policy_version,
                    "training_prompt_token_ids": [int(x) for x in prompt_ids[row]],
                    "sampling_turns": trace.get("turns", []),
                    "training_response_token_ids": [int(x) for x in response_ids[row]],
                    "response_mask": [int(x) for x in response_masks_tensor[row].tolist()],
                    "loss_mask": [int(x) for x in loss_masks_tensor[row].tolist()],
                    "token_regions": trace.get("token_regions", []),
                    "turn_span_mapping_valid": trace.get("turn_span_mapping_valid"),
                    "turn_identity_checks": trace.get("turn_identity_checks", []),
                    "template_mirror_exact": trace.get("template_mirror_exact"),
                    "rendered_token_ids_equal_training_response": trace.get(
                        "rendered_token_ids_equal_training_response"
                    ),
                    "template_mapping_error": trace.get("template_mapping_error"),
                    "independent_region_mapping_status": trace.get("independent_region_mapping_status"),
                    "tensor_response_ids": tensor_response,
                    "prompt_identity_equal": trace.get("initial_training_prompt_token_ids")
                    == [int(x) for x in prompt_ids[row]],
                    "tensor_response_identity_equal": tensor_response == [int(x) for x in response_ids[row]],
                }
                row_records.append(record)
                append_jsonl_fsync(diagnostics_root() / "rollout_input.jsonl", record)
            training_input.metadata["task84_row_records"] = row_records
        # padded response length
        training_input.metadata["response_length"] = response_masks_tensor.shape[1]
        training_input.metadata["avg_response_length"] = sum(
            len(sample_response_ids) for sample_response_ids in response_ids
        ) / len(response_ids)
        if oracle_guidelines is not None:
            missing_oracle = sum(
                not isinstance(guideline, str) or not guideline.strip()
                for guideline in oracle_guidelines
            )
            training_input.metadata["terminal_rlsd_missing_oracle_ratio"] = missing_oracle / len(oracle_guidelines)
        return training_input

    @torch.no_grad()
    async def generate(
        self,
        input_batch: GeneratorInput,
    ) -> GeneratorOutput:
        """
        Generate rollouts.

        If colocate_all is enabled:
        - before calling this method, the policy model should be on CPU and inference engine should
            be awake (i.e. on GPU).
        - after calling this method, the same model placement still holds.
        """
        generator_output: GeneratorOutput = await self.generator.generate(input_batch)
        if diagnostics_root() is not None:
            generator_output["task84_policy_version"] = getattr(
                self.weights_manager, "last_synced_policy_version", None
            )
            generator_output["task84_env_extras"] = input_batch.get("env_extras")

        if self._task84_b0_u1_b1_enabled:
            version = generator_output.get("task84_policy_version")
            traces = generator_output.get("task84_rollouts")
            env_extras = input_batch.get("env_extras") or []
            if version is None or traces is None or len(traces) != len(env_extras):
                raise RuntimeError("Task84 B0/U1/B1 requires versioned rollout traces and env identity")
            rows = []
            for trace, env_extra in zip(traces, env_extras):
                if trace is None:
                    raise RuntimeError("Task84 B0/U1/B1 rollout trace is missing")
                turns = trace.get("turns") or []
                turn_token_counts = [len(turn.get("sampled_token_ids") or []) for turn in turns]
                rows.append(
                    {
                        "rollout_uid": trace.get("rollout_uid"),
                        "task_id": task_id_from_env_extra(env_extra),
                        "turn_count": len(turns),
                        "new_token_count": sum(turn_token_counts),
                        "max_turn_new_tokens": max(turn_token_counts, default=0),
                        "generation_request_count": len(turns),
                    }
                )
            self._task84_rollout_budget.record_rollout_batch(int(version), rows)
            append_jsonl_fsync(
                diagnostics_root() / "b0_u1_b1_batches.jsonl",
                {
                    "schema": "task84-b0-u1-b1-rollout-batch-v1",
                    "event": "fresh_rollout_batch_recorded",
                    "policy_version": int(version),
                    "rows": rows,
                    "rollout_count": len(rows),
                    "action_turn_count": sum(row["turn_count"] for row in rows),
                    "new_token_count": sum(row["new_token_count"] for row in rows),
                    "generation_request_count": sum(row["generation_request_count"] for row in rows),
                    "batch1_is_rollout_only": int(version) == 1,
                },
            )
            if int(version) == 1:
                self._task84_b1_complete = True

        # add rollout metrics to self.all_metrics
        if generator_output["rollout_metrics"] is not None:
            self.all_metrics.update(generator_output["rollout_metrics"])

        if len(generator_output["response_ids"]) <= 0:
            raise RuntimeError("No outputs generated")

        assert len(input_batch["prompts"]) == len(
            generator_output["response_ids"]
        ), f"generate objects number must be equal to all inputs number, got {len(input_batch['prompts'])} and {len(generator_output['response_ids'])}"

        return generator_output

    @torch.no_grad()
    def postprocess_generator_output(self, generator_output: GeneratorOutput, uids: List[str]) -> GeneratorOutput:
        """
        Converts to per token rewards and computes pass@N.

        In the future algorithm specific reward or loss mask post processing should be done here.
        """
        # TODO (tgriggs): This assumes response-level rewards. Should support per-token rewards from generator
        mean_raw_reward, pass_at_n = get_metrics_from_generator_output(
            generator_output,
            uids,
        )

        rewards: List[float] = generator_output["rewards"]
        responses: List[List[int]] = generator_output["response_ids"]
        per_token_rewards: List[List[float]] = []
        for reward, response in zip(rewards, responses):
            per_token_reward = [0] * len(response)
            per_token_reward[-1] = float(reward)
            per_token_rewards.append(per_token_reward)

        n_samples_per_prompt = self.cfg.generator.n_samples_per_prompt

        reward_metrics = {
            f"reward/avg_pass_at_{n_samples_per_prompt}": pass_at_n,
            "reward/avg_raw_reward": mean_raw_reward,
        }
        self.all_metrics.update(reward_metrics)
        logger.info(f"reward/avg_pass_at_{n_samples_per_prompt}: {pass_at_n}, reward/avg_raw_reward: {mean_raw_reward}")

        # re-assign reward but now it's per token rewards
        generator_output["rewards"] = per_token_rewards
        return generator_output

    @torch.no_grad()
    def compute_advantages_and_returns(self, data: TrainingInputBatch) -> TrainingInputBatch:
        """Calculate advantages and returns for the data batch.

        Expects:
            - `["sequences"]`: Integer[torch.Tensor, "batch_size seqlen"]
            - `["response_mask"]`: Integer[torch.Tensor, "batch_size seqlen"]
            - `["loss_mask"]`: Integer[torch.Tensor, "batch_size seqlen"]
            - `["values"]`: Float[torch.Tensor, "batch_size"]
            - `["rm_rewards"]`: Float[torch.Tensor, "batch_size"]
            - `["custom_rewards"]`: Float[torch.Tensor, "batch_size seqlen"]
            - `.metadata["uids"]`: List[str]

        Adds:
            - `["advantages"]`: Float[torch.Tensor, "batch_size seqlen"]
            - `["returns"]`: Float[torch.Tensor, "batch_size seqlen"]
        """
        # TODO (erictang000): we are just supporting custom rewards for now
        token_level_rewards = data["custom_rewards"]

        advantages, returns = utils.compute_advantages_and_returns(
            token_level_rewards=token_level_rewards,
            response_mask=data["response_mask"],
            index=data.metadata["uids"],
            adv_estimator=self.cfg.trainer.algorithm.advantage_estimator,
            values=data["values"],
            gamma=self.cfg.trainer.algorithm.gamma,
            lambd=self.cfg.trainer.algorithm.lambd,
        )
        data["returns"] = returns
        data["advantages"] = advantages

        return_sums = token_level_rewards.sum(dim=-1)
        avg_rewards: float = return_sums.mean().item()

        avg_response_length = data.metadata["avg_response_length"]
        data = data.to("cpu")

        valid_advantages = torch.masked_select(data["advantages"], data["response_mask"].bool())
        avg_advantages: float = valid_advantages.mean().item()
        avg_advantages_abs: float = valid_advantages.abs().mean().item()

        if "metrics" not in data.metadata:
            data.metadata["metrics"] = {}
        data.metadata["metrics"].update(
            {
                "avg_rewards": avg_rewards,
                "avg_response_length": avg_response_length,
                "avg_advantages": avg_advantages,
                "avg_advantages_abs": avg_advantages_abs,
            }
        )

        logger.info(f"avg_raw_rewards: {avg_rewards}, avg_response_length: {avg_response_length}")
        self.all_metrics.update(
            {
                "loss/avg_raw_rewards": avg_rewards,
                "loss/avg_raw_advantages": avg_advantages,
                "loss/avg_raw_advantages_abs": avg_advantages_abs,
            }
        )
        return data

    def dump_data(self, data: TrainingInputBatch, file_name: str):
        """
        Dump data to pickle file
        """
        data_save_dir = Path(self.cfg.trainer.export_path) / "dumped_data"
        data_save_dir.mkdir(parents=True, exist_ok=True)
        data.save(data_save_dir / f"{file_name}.pkl")

    @torch.no_grad()
    def fwd_logprobs_values_reward(
        self,
        training_input: TrainingInputBatch,
    ):
        """
        Calculate values from the critic, log probs from the policy and ref model, and rewards from the reward model
        and then calculate the kl divergence between the action log probs and the base action log probs.

        Expects:
            - `["sequences"]`: Integer[torch.Tensor, "batch_size seqlen"]
            - `["attention_mask"]`: Integer[torch.Tensor, "batch_size seqlen"]
            - `.metadata["response_length"]`: Int

        Adds:
            - `["base_action_log_probs"]`: Float[torch.Tensor, "batch_size seqlen"]
            - `["action_log_probs"]`: Float[torch.Tensor, "batch_size seqlen"]
            - `["values"]`: Float[torch.Tensor, "batch_size"]
            - `["rm_rewards"]`: Float[torch.Tensor, "batch_size"]
        """
        data_fwd_pass = training_input.select(keys=["sequences", "attention_mask"], metadata_keys=["response_length"])

        def collect_results(actor_infos, results, key):
            ret_outputs: TrainingOutputBatch = concatenate_outputs_after_mesh_dispatch(actor_infos, results)
            return ret_outputs[key]

        base_log_probs = None
        action_log_probs = None
        values = None

        # calculate critic values
        if self.cfg.trainer.placement.colocate_all and self.critic_model is not None:
            self.critic_model.backload_to_gpu()

        if self.critic_model is not None:
            value_refs = self.critic_model.async_run_ray_method("mesh", "forward", data=data_fwd_pass)
            if self.cfg.trainer.placement.colocate_all:
                all_rank_values = ray.get(value_refs)
                values = collect_results(self.critic_model.actor_infos, all_rank_values, key="output")
                self.critic_model.offload_to_cpu()

        # calculate ref log probs
        if self.ref_model is not None:
            if self.cfg.trainer.placement.colocate_policy_ref or self.cfg.trainer.placement.colocate_all:
                self.ref_model.backload_to_gpu()

            base_action_log_probs_refs = self.ref_model.async_run_ray_method("mesh", "forward", data=data_fwd_pass)

        # handle colocate critic and reward model
        if (
            self.cfg.trainer.placement.colocate_critic_reward
            and not self.cfg.trainer.placement.colocate_all
            and self.critic_model is not None
        ):
            all_rank_values = ray.get(value_refs)
            values = collect_results(self.critic_model.actor_infos, all_rank_values, key="output")
            ray.get(self.critic_model.async_run_ray_method("pass_through", "empty_cache"))

        if self.ref_model is not None:
            # handle colocate policy and ref model
            if self.cfg.trainer.placement.colocate_policy_ref or self.cfg.trainer.placement.colocate_all:
                all_rank_base_log_probs: List[TrainingOutputBatch] = ray.get(base_action_log_probs_refs)
                base_log_probs = collect_results(self.ref_model.actor_infos, all_rank_base_log_probs, key="output")
                self.ref_model.offload_to_cpu()
                ray.get(self.ref_model.async_run_ray_method("pass_through", "empty_cache"))
        else:
            base_log_probs = None

        # calculate rewards
        rewards = None
        if self.cfg.trainer.use_orm_score and self.reward_model:
            reward_refs = self.reward_model.async_run_ray_method("mesh", "forward")

            if self.cfg.trainer.placement.colocate_all:
                all_rank_rewards = ray.get(reward_refs)
                rewards = collect_results(self.reward_model.actor_infos, all_rank_rewards, key="output")

        # calculate action log probs
        if self.cfg.trainer.placement.colocate_all:
            self.policy_model.backload_to_gpu()

        action_log_probs_refs = self.policy_model.async_run_ray_method("mesh", "forward", data=data_fwd_pass)
        if self.cfg.trainer.placement.colocate_all:
            all_rank_action_log_probs: List[TrainingOutputBatch] = ray.get(action_log_probs_refs)
            action_log_probs = collect_results(self.policy_model.actor_infos, all_rank_action_log_probs, key="output")
            self.policy_model.offload_to_cpu()

        # wait all models done
        # if not colocate_policy_ref, then need to gather base_log_probs
        # if not colocate_critic_reward and self.critic_model is not None, then need to gather value
        # reward_refs is always handled at last
        if not self.cfg.trainer.placement.colocate_all:
            if not self.cfg.trainer.placement.colocate_policy_ref:
                if not self.cfg.trainer.placement.colocate_critic_reward and self.critic_model is not None:
                    all_rank_values = ray.get(value_refs)
                    values = collect_results(self.critic_model.actor_infos, all_rank_values, key="output")

                if self.ref_model is not None:
                    all_rank_base_log_probs: List[TrainingOutputBatch] = ray.get(base_action_log_probs_refs)
                    base_log_probs = collect_results(self.ref_model.actor_infos, all_rank_base_log_probs, key="output")
                else:
                    base_log_probs = None

            elif not self.cfg.trainer.placement.colocate_critic_reward and self.critic_model is not None:
                all_rank_values = ray.get(value_refs)
                values = collect_results(self.critic_model.actor_infos, all_rank_values, key="output")

            all_rank_action_log_probs: List[TrainingOutputBatch] = ray.get(action_log_probs_refs)
            action_log_probs = collect_results(self.policy_model.actor_infos, all_rank_action_log_probs, key="output")

            if self.cfg.trainer.use_orm_score and self.reward_model:
                all_rank_rewards: List[TrainingOutputBatch] = ray.get(reward_refs)
                rewards = collect_results(self.reward_model.actor_infos, all_rank_rewards, key="output")

        if not self.cfg.trainer.placement.colocate_all:
            empty_cache_refs = self.policy_model.async_run_ray_method("pass_through", "empty_cache")
            if self.ref_model is not None:
                empty_cache_refs.extend(self.ref_model.async_run_ray_method("pass_through", "empty_cache"))
            if self.critic_model is not None:
                empty_cache_refs.extend(self.critic_model.async_run_ray_method("pass_through", "empty_cache"))
            if self.reward_model is not None:
                empty_cache_refs.extend(self.reward_model.async_run_ray_method("pass_through", "empty_cache"))
            ray.get(empty_cache_refs)

        sequences_all: torch.Tensor = training_input["sequences"]
        # NOTE (sumanthrh): The slicing is needed to make sure that the batch dimension doesn't change for the tensordict.
        rewards = rewards[: len(sequences_all)] if rewards is not None else None
        base_log_probs = base_log_probs[: len(sequences_all)] if base_log_probs is not None else None
        action_log_probs = action_log_probs[: len(sequences_all)]
        values = values[: len(sequences_all)] if values is not None else None

        training_input["base_action_log_probs"] = base_log_probs
        training_input["action_log_probs"] = action_log_probs
        training_input["values"] = values
        # rewards from the reward model
        training_input["rm_rewards"] = rewards  # `None` or torch.Tensor
        if diagnostics_root() is not None:
            row_records = training_input.metadata.get("task84_row_records") or []
            if len(row_records) != len(sequences_all):
                raise RuntimeError("Task84 logprob sidecar row count differs from training batch")
            old_rows = action_log_probs.detach().cpu().tolist()
            reference_rows = base_log_probs.detach().cpu().tolist() if base_log_probs is not None else None
            for row, record in enumerate(row_records):
                record["old_logprobs"] = old_rows[row]
                record["reference_logprobs"] = reference_rows[row] if reference_rows is not None else None
                append_jsonl_fsync(
                    diagnostics_root() / "pre_update_logprobs.jsonl",
                    {
                        "schema": "task84-pre-update-logprobs-v1",
                        "rollout_uid": record.get("rollout_uid"),
                        "task_id": record.get("task_id"),
                        "policy_version": record.get("policy_version"),
                        "old_logprobs": record["old_logprobs"],
                        "reference_logprobs": record["reference_logprobs"],
                        "training_response_token_ids": record.get("training_response_token_ids"),
                        "loss_mask": record.get("loss_mask"),
                    },
                )
        return training_input

    def apply_reward_kl_penalty(
        self,
        data: TrainingInputBatch,
    ) -> TrainingInputBatch:
        """Applies a penalty for KL divergence between the policy log probs and the base model log probs to the rewards."""
        loss_masks_all: torch.Tensor = data["loss_mask"]
        custom_rewards: torch.Tensor = data["custom_rewards"]
        base_action_log_probs: torch.Tensor = data["base_action_log_probs"]
        action_log_probs: torch.Tensor = data["action_log_probs"]

        # single batched computation
        kl: Float[torch.Tensor, "batch_size seqlen"] = compute_approx_kl(  # type: ignore
            action_log_probs,
            base_action_log_probs,
            loss_mask=loss_masks_all,
            use_kl_estimator_k3=self.cfg.trainer.algorithm.use_kl_estimator_k3,
            use_abs_kl=self.cfg.trainer.algorithm.use_abs_kl,
        )
        kl_max: Float[torch.Tensor, "batch_size"] = torch.max(kl.abs(), dim=-1)[0]  # noqa: F821
        kl_mean: Float[torch.Tensor, "batch_size"] = masked_mean(kl, loss_masks_all, dim=-1)  # noqa: F821

        # NOTE (erictang000): only supporting custom rewards currently
        custom_rewards = custom_rewards - kl * max(0, self.cfg.trainer.algorithm.kl_loss_coef)
        data["custom_rewards"] = custom_rewards

        avg_kl: float = kl_mean.mean().item()
        avg_kl_max: float = kl_max.mean().item()
        if "metrics" not in data.metadata:
            data.metadata["metrics"] = {}

        data.metadata["metrics"].update(
            {
                "avg_kl": avg_kl,
                "avg_kl_max": avg_kl_max,
            }
        )

        self.all_metrics.update(
            {
                "loss/avg_kl": avg_kl,
                "loss/avg_kl_max": avg_kl_max,
            }
        )

        return data

    def train_critic_and_policy(self, data: TrainingInputBatch):
        """
        Run the training step for the policy and critic models (this is overlapped if colocate_all is False).
        """
        data.metadata["global_step"] = self.global_step
        if self.cfg.trainer.placement.colocate_all:
            if self.critic_model is not None:
                with Timer("critic_train", self.all_timings):
                    self.critic_model.backload_to_gpu()
                    critic_statuses = ray.get(self.critic_model.async_run_ray_method("mesh", "ppo_train", data))
                    self.critic_model.offload_to_cpu()
            with Timer("policy_train", self.all_timings):
                self.policy_model.backload_to_gpu()
                policy_statuses = ray.get(self.policy_model.async_run_ray_method("mesh", "ppo_train", data))
        else:
            if self.critic_model is not None:
                with Timer("policy_critic_overlap_train", self.all_timings):
                    policy_refs = self.policy_model.async_run_ray_method("mesh", "ppo_train", data)
                    critic_refs = self.critic_model.async_run_ray_method("mesh", "ppo_train", data)
                    policy_statuses = ray.get(policy_refs)
                    critic_statuses = ray.get(critic_refs)
            else:
                with Timer("policy_train", self.all_timings):
                    policy_statuses = ray.get(self.policy_model.async_run_ray_method("mesh", "ppo_train", data))

        empty_cache_refs = []
        if self.critic_model is not None:
            critic_status = critic_statuses[0].metadata["train_status"]
            for k, v in critic_status.items():
                self.all_metrics.update({f"critic/{k}": v})
            empty_cache_refs += self.critic_model.async_run_ray_method("pass_through", "empty_cache")

        policy_status = policy_statuses[0].metadata["train_status"]
        for k, v in policy_status.items():
            self.all_metrics.update({f"policy/{k}": v})
        empty_cache_refs += self.policy_model.async_run_ray_method("pass_through", "empty_cache")
        ray.get(empty_cache_refs)

        return policy_status

    def _get_dp_group_models(self, rank: int, model_type: str = ""):
        model = getattr(self, model_type)
        if model_type == "reward_model":
            model = model[0]
        return model._actor_handlers[rank]

    def _get_mesh_rank(self, rank: int, model_type: str = "") -> MeshRank:
        model: PPORayActorGroup = getattr(self, model_type)
        actor_info: ActorInfo = model.actor_infos[rank]
        return actor_info.rank

    def save_checkpoints(self):
        """
        Save the model, optimizer, and training states to disk.
        """
        # Create global step folder structure
        global_step_folder = os.path.join(self.cfg.trainer.ckpt_path, f"global_step_{self.global_step}")
        policy_save_dir = os.path.join(global_step_folder, "policy")
        critic_save_dir = os.path.join(global_step_folder, "critic")
        # TODO(tgriggs): Add reward model checkpointing.

        os.makedirs(global_step_folder, exist_ok=True)

        # Save policy checkpoint
        ray.get(
            self.policy_model.async_run_ray_method(
                "pass_through",
                "save_ckpt",
                global_step=self.global_step,
                ckpt_dir=policy_save_dir,
            )
        )

        # Save critic checkpoint (if it exists)
        if self.critic_model is not None:
            if self.cfg.trainer.placement.colocate_all:
                self.policy_model.offload_to_cpu()
                self.critic_model.backload_to_gpu()

            ray.get(
                self.critic_model.async_run_ray_method(
                    "pass_through",
                    "save_ckpt",
                    global_step=self.global_step,
                    ckpt_dir=critic_save_dir,
                )
            )

            if self.cfg.trainer.placement.colocate_all:
                self.critic_model.offload_to_cpu()
                self.policy_model.backload_to_gpu()

        # Save dataloader state
        dataloader_save_path = os.path.join(global_step_folder, "data.pt")
        try:
            dataloader_state_dict = self.train_dataloader.state_dict()
            torch.save(dataloader_state_dict, dataloader_save_path)
            logger.info(f"Saved dataloader state to {dataloader_save_path}")
        except Exception as e:
            logger.warning(f"Failed to save dataloader state: {e}")

        # Save additional trainer state
        trainer_state = {
            "global_step": self.global_step,
            "config": self.cfg,
        }
        trainer_state_path = os.path.join(global_step_folder, "trainer_state.pt")
        torch.save(trainer_state, trainer_state_path)
        logger.info(f"Saved trainer state to {trainer_state_path}")

        # Atomic tracking - write this last after all saves succeed
        latest_checkpoint_file = os.path.join(self.cfg.trainer.ckpt_path, "latest_ckpt_global_step.txt")
        with open(latest_checkpoint_file, "w") as f:
            f.write(str(self.global_step))

        logger.info(f"Successfully saved checkpoint for global_step_{self.global_step} to: {global_step_folder}")

        # Clean up old checkpoints after successful save
        with Timer("cleanup_old_checkpoints", self.all_timings):
            self._cleanup_old_checkpoints()

    def _cleanup_old_checkpoints(self):
        if not self._node_ids:
            self._node_ids = get_node_ids(self.policy_model, self.critic_model, self.ref_model)
        run_on_each_node(
            self._node_ids,
            cleanup_old_checkpoints,
            self.cfg.trainer.ckpt_path,
            self.cfg.trainer.max_ckpts_to_keep,
            self.global_step,
        )
        # run on driver as well
        # NOTE (sumanthrh): the function will get called twice on the node with driver process, but it's ok because it's idempotent
        cleanup_old_checkpoints(self.cfg.trainer.ckpt_path, self.cfg.trainer.max_ckpts_to_keep, self.global_step)

    def load_checkpoints(self) -> int:
        """
        Load complete checkpoint state and return the global_step to resume from.
        Returns 0 if no checkpoint is loaded.
        """
        checkpoint_path = None
        # Check if resumption is enabled
        if self.resume_mode == ResumeMode.NONE:
            logger.info("Checkpoint resumption disabled, starting training from scratch")
            return 0
        # first, let's get resume_path
        elif self.resume_mode == ResumeMode.LATEST:
            latest_checkpoint_file = Path(self.cfg.trainer.ckpt_path) / "latest_ckpt_global_step.txt"
            if not latest_checkpoint_file.exists():
                logger.info("No checkpoint found, starting training from scratch")
                return 0
            with open(latest_checkpoint_file, "r") as f:
                ckpt_iteration = int(f.read())
            checkpoint_path = Path(self.cfg.trainer.ckpt_path) / f"{GLOBAL_STEP_PREFIX}{ckpt_iteration}"
            # Run validation: Make sure ckpt folder is consistent with latest_ckpt_global_step.txt
            validate_consistency_for_latest_checkpoint(
                self.cfg.trainer.ckpt_path,
                ckpt_iteration,
                checkpoint_path,
                latest_checkpoint_file,
                self.cfg.trainer.ckpt_interval,
            )
        else:
            # Get and validate resume path
            checkpoint_path = Path(self.cfg.trainer.resume_path)
            if not checkpoint_path:
                raise ValueError("`trainer.resume_path` must be specified when resume_mode is 'from_path'")

            # Validate that it's a global_step directory
            if GLOBAL_STEP_PREFIX not in checkpoint_path.name:
                raise ValueError(
                    f"`trainer.resume_path` must point to a directory whose name starting with {GLOBAL_STEP_PREFIX}, got: {checkpoint_path}"
                )

        # Validate that the path exists
        if not checkpoint_path.exists():
            raise FileNotFoundError(f"Checkpoint path not found: {checkpoint_path}")

        logger.info(f"Loading checkpoint from: {checkpoint_path}")

        # Make path absolute if it's relative
        checkpoint_path = checkpoint_path.resolve()

        # Extract global step from checkpoint path
        global_step = extract_step_from_path(checkpoint_path)
        if global_step == -1:
            raise ValueError(f"Checkpoint path {checkpoint_path} is not a valid checkpoint path")
        self.global_step = global_step
        logger.info(f"Resuming from global_step: {global_step}")

        # Define paths for different checkpoint components
        policy_ckpt_dir = checkpoint_path / "policy"
        critic_ckpt_dir = checkpoint_path / "critic"
        trainer_state_path = checkpoint_path / "trainer_state.pt"
        dataloader_state_path = checkpoint_path / "data.pt"

        # Validate that required checkpoint files exist
        if not trainer_state_path.exists():
            raise FileNotFoundError(f"Trainer state file not found: {trainer_state_path}")

        # 1. Load and validate trainer state
        trainer_state = torch.load(trainer_state_path, map_location="cpu", weights_only=False)
        saved_global_step = trainer_state.get("global_step", global_step)
        logger.info("Successfully loaded trainer state")
        if saved_global_step != global_step:
            logger.warning(f"Global step mismatch: path={global_step}, saved={saved_global_step}. Using path value.")

        # 2. Load dataloader state if available
        if dataloader_state_path.exists():
            try:
                dataloader_state = torch.load(dataloader_state_path, map_location="cpu", weights_only=False)
                self.train_dataloader.load_state_dict(dataloader_state)
                logger.info("Successfully loaded dataloader state")
            except Exception as e:
                logger.warning(f"Failed to load dataloader state: {e}. Dataloader will start from beginning.")
        else:
            logger.warning(
                f"No dataloader state found at {dataloader_state_path}. Dataloader will start from beginning."
            )

        # 3. Load policy checkpoint
        logger.info(f"Loading policy checkpoint from {policy_ckpt_dir}")
        _ = ray.get(
            self.policy_model.async_run_ray_method(
                "pass_through",
                "load_ckpt",
                ckpt_dir=policy_ckpt_dir,
                load_optimizer_states=True,
                load_lr_scheduler_states=True,
            )
        )
        logger.info("Successfully loaded policy checkpoint")

        # 4. Load critic checkpoint if it exists and we have a critic model
        if self.critic_model is not None:
            logger.info(f"Loading critic checkpoint from {critic_ckpt_dir}")
            _ = ray.get(
                self.critic_model.async_run_ray_method(
                    "pass_through",
                    "load_ckpt",
                    ckpt_dir=critic_ckpt_dir,
                    load_optimizer_states=True,
                    load_lr_scheduler_states=True,
                )
            )
            logger.info("Successfully loaded critic checkpoint")

        logger.info(f"Successfully loaded complete checkpoint state from global_step_{global_step}")
        return global_step

    def save_models(self):
        """
        Save the model parameters in HF format at `cfg.trainer.export_path`.
        """
        policy_export_dir = os.path.join(self.cfg.trainer.export_path, f"global_step_{self.global_step}", "policy")
        ray.get(
            self.policy_model.async_run_ray_method("pass_through", "save_hf_model", policy_export_dir, self.tokenizer)
        )
        if self.critic_model is not None:
            critic_export_dir = os.path.join(self.cfg.trainer.export_path, f"global_step_{self.global_step}", "critic")
            ray.get(
                self.critic_model.async_run_ray_method(
                    "pass_through", "save_hf_model", critic_export_dir, self.tokenizer
                )
            )
        logger.info("Successfully saved model weights.")

    def update_ref_with_policy(self):
        """
        Update the reference model with the policy model weights (required by some algorithms)

        If colocate_all is enabled:
        - before calling this method, the policy model should be on GPU, and inference engine should be asleep / on CPU.
        - after calling this method, the same model placement still holds.
        """
        # TODO(tgriggs): Make policy-to-ref sync faster.
        policy_export_dir = os.path.join(self.cfg.trainer.export_path, f"global_step_{self.global_step}", "policy")
        ray.get(
            self.policy_model.async_run_ray_method("pass_through", "save_hf_model", policy_export_dir, self.tokenizer)
        )
        # NOTE (sumanthrh): This is for the memory efficient case where we can't keep policy and ref model state on GPU together
        # We thus offload the policy model to CPU and then load the ref model from the policy model checkpoint, and then backload the policy model to GPU
        if self.cfg.trainer.placement.colocate_all:
            self.policy_model.offload_to_cpu()
        ray.get(self.ref_model.async_init_model(policy_export_dir))
        if self.cfg.trainer.placement.colocate_all:
            self.ref_model.offload_to_cpu()
            self.policy_model.backload_to_gpu()

        # Clean up temporary saved model files
        try:
            shutil.rmtree(policy_export_dir)
            logger.info(f"Cleaned up temporary policy export directory: {policy_export_dir}")
        except Exception as e:
            logger.warning(f"Failed to clean up temporary policy export directory {policy_export_dir}: {e}")

        logger.info("Successfully update ref model with policy model, training continue.")

from __future__ import annotations

import unittest

from scripts.materialize_monday_n36_pilot_configs import STAGE_B1_RUNTIME_OVERRIDES


class MondayStageB1ProfileTests(unittest.TestCase):
    def test_stage_b1_changes_only_the_frozen_policy_sp_profile(self) -> None:
        self.assertEqual(
            STAGE_B1_RUNTIME_OVERRIDES,
            (
                "trainer.policy.sequence_parallel_size=2",
                "trainer.sequence_parallel_backend=ulysses",
                "trainer.policy.fsdp_config.cpu_offload=true",
                "trainer.policy.fsdp_config.reshard_after_forward=true",
                "+trainer.policy.gradient_checkpointing=true",
                "trainer.gradient_checkpointing=true",
            ),
        )

    def test_stage_b1_does_not_change_vllm_tensor_parallelism(self) -> None:
        self.assertFalse(
            any("inference_engine_tensor_parallel_size" in item for item in STAGE_B1_RUNTIME_OVERRIDES)
        )
        self.assertFalse(any("train_batch_size" in item for item in STAGE_B1_RUNTIME_OVERRIDES))
        self.assertFalse(any("max_prompt_length" in item for item in STAGE_B1_RUNTIME_OVERRIDES))


if __name__ == "__main__":
    unittest.main()

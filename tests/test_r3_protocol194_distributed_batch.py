from __future__ import annotations

import unittest

from terminal_rlsd.r3_distributed_batch import expand_global_batch_for_world_size
from terminal_rlsd.r3_sft import deterministic_epoch_batches, global_token_loss_scale


class Protocol194DistributedBatchTests(unittest.TestCase):
    def test_world_size_eight_preserves_the_four_real_row_slots(self) -> None:
        source = (12, 4, 18, 3)
        expanded = expand_global_batch_for_world_size(
            source, world_size=8, global_batch_size=4
        )
        self.assertEqual(expanded, (12, 4, 18, 3, None, None, None, None))

    def test_short_final_batch_keeps_its_existing_zero_loss_slots(self) -> None:
        source = (15, 8, None, None)
        expanded = expand_global_batch_for_world_size(
            source, world_size=8, global_batch_size=4
        )
        self.assertEqual(expanded, (15, 8, None, None, None, None, None, None))

    def test_world_size_four_is_byte_for_byte_schedule_identity(self) -> None:
        source = (7, 2, None, None)
        self.assertEqual(
            expand_global_batch_for_world_size(
                source, world_size=4, global_batch_size=4
            ),
            source,
        )

    def test_nineteen_examples_remain_fifteen_updates_and_fifty_seven_exposures(self) -> None:
        total_exposures: list[int] = []
        total_updates = 0
        for epoch in range(3):
            batches = deterministic_epoch_batches(
                19, seed=17, epoch_index=epoch, global_batch_size=4
            )
            for global_rows in batches:
                ranks = expand_global_batch_for_world_size(
                    global_rows, world_size=8, global_batch_size=4
                )
                self.assertEqual(ranks[:4], global_rows)
                self.assertEqual(ranks[4:], (None, None, None, None))
                total_exposures.extend(index for index in ranks if index is not None)
                total_updates += 1
        self.assertEqual(total_updates, 15)
        self.assertEqual(len(total_exposures), 57)
        self.assertEqual(
            [total_exposures.count(index) for index in range(19)], [3] * 19
        )

    def test_world_size_mean_scaling_matches_global_token_mean_gradient(self) -> None:
        # Each row contains token-level scalar-regression terms. Dummy ranks
        # contribute an exact zero local sum. FSDP's rank mean of the scaled
        # local sums must equal the frozen global active-token mean.
        theta = 0.37
        rows = (
            ((1.0, 0.2), (0.5, -0.1)),
            ((-0.7, 0.3),),
            ((0.2, 0.4), (1.2, -0.5), (-0.3, 0.1)),
            ((0.9, 0.8), (0.4, -0.2)),
        )
        total_tokens = sum(len(row) for row in rows)
        scale = global_token_loss_scale(8, total_tokens)

        def local_gradient(row: tuple[tuple[float, float], ...]) -> float:
            return sum(2.0 * x * (theta * x - target) for x, target in row)

        global_gradient = sum(local_gradient(row) for row in rows) / total_tokens
        rank_local_scaled = [local_gradient(row) * scale for row in rows] + [0.0] * 4
        rank_mean = sum(rank_local_scaled) / 8
        self.assertAlmostEqual(rank_mean, global_gradient, places=12)

        learning_rate = 0.01
        reference_after_update = theta - learning_rate * global_gradient
        distributed_after_update = theta - learning_rate * rank_mean
        self.assertAlmostEqual(distributed_after_update, reference_after_update, places=12)

    def test_rejects_invalid_batch_or_mesh_dimensions(self) -> None:
        for bad_world_size in (0, -1, 3, True):
            with self.subTest(world_size=bad_world_size):
                with self.assertRaises(ValueError):
                    expand_global_batch_for_world_size(
                        (1, 2, 3, 4),
                        world_size=bad_world_size,  # type: ignore[arg-type]
                        global_batch_size=4,
                    )
        for bad_batch in ((1, 2, 3), (1, 2, 3, -1), (1, 2, 3, True)):
            with self.subTest(batch=bad_batch):
                with self.assertRaises(ValueError):
                    expand_global_batch_for_world_size(
                        bad_batch,  # type: ignore[arg-type]
                        world_size=8,
                        global_batch_size=4,
                    )


if __name__ == "__main__":
    unittest.main()

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.task40_cleanup_guard import assess_candidate


def safe_record(**overrides):
    record = {
        "absolute_path": "/mnt/data/ywj/.cache/pip/http-v2/example.whl",
        "owner_uid": 1002,
        "is_symlink": False,
        "parents_no_symlink": True,
        "mount_boundary": False,
        "hardlink_count": 1,
        "open_handles": 0,
        "referenced": False,
        "protected": False,
        "regenerable": True,
        "explicitly_whitelisted": True,
        "allocated_bytes": 4096,
        "inode": 12345,
        "device": 64768,
    }
    record.update(overrides)
    return record


class Task40CleanupGuardTests(unittest.TestCase):
    def test_synthetic_fully_proven_cache_candidate_is_eligible(self):
        self.assertEqual(assess_candidate(safe_record()), (True, "eligible"))

    def test_actual_unknowable_cache_record_fails_closed(self):
        self.assertEqual(
            assess_candidate({
                "absolute_path": "/mnt/data/ywj/.cache/huggingface",
                "owner_uid": 1002,
            }),
            (False, "symlink_or_unknown"),
        )

    def test_a_arm_and_r0_are_protected(self):
        for path in (
            "/mnt/data/ywj/task39_rebuilt_environment_20261026/runs/"
            "task39-a-grpo-seed17-three-updates/run/exports/global_step_4/policy",
            "/mnt/data/ywj/task36_r0_preservation_20261026/model",
        ):
            with self.subTest(path=path):
                self.assertEqual(
                    assess_candidate(safe_record(absolute_path=path)),
                    (False, "protected_path"),
                )

    def test_denies_symlink_mount_hardlink_open_or_referenced(self):
        negatives = (
            ({"is_symlink": True}, "symlink_or_unknown"),
            ({"parents_no_symlink": False}, "symlink_parent_or_unknown"),
            ({"parents_no_symlink": None}, "symlink_parent_or_unknown"),
            ({"mount_boundary": True}, "mount_boundary_or_unknown"),
            ({"hardlink_count": 2}, "shared_or_unknown_inode"),
            ({"open_handles": 1}, "open_or_unknown_handles"),
            ({"referenced": True}, "referenced_or_unknown"),
        )
        for overrides, reason in negatives:
            with self.subTest(reason=reason):
                self.assertEqual(assess_candidate(safe_record(**overrides)), (False, reason))

    def test_denies_wrong_owner_unregenerable_or_unapproved(self):
        negatives = (
            ({"owner_uid": 1003}, "wrong_owner"),
            ({"regenerable": False}, "not_proven_regenerable"),
            ({"explicitly_whitelisted": False}, "not_explicitly_whitelisted"),
        )
        for overrides, reason in negatives:
            with self.subTest(reason=reason):
                self.assertEqual(assess_candidate(safe_record(**overrides)), (False, reason))

    def test_denies_paths_outside_user_root_and_parent_traversal(self):
        for path in ("/mnt/data/ywx/cache", "/mnt/data/ywj/../other/cache"):
            with self.subTest(path=path):
                self.assertEqual(
                    assess_candidate(safe_record(absolute_path=path)),
                    (False, "path_outside_user_root"),
                )


if __name__ == "__main__":
    unittest.main()

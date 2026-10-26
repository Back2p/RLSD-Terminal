"""Fail-closed policy check for Task40 cleanup candidates.

This module only evaluates a candidate manifest record. It deliberately has no
filesystem deletion operation; Task40 found no live candidate safe to delete.
"""

from pathlib import PurePosixPath

USER_ROOT = PurePosixPath("/mnt/data/ywj")
PROTECTED_PREFIXES = (
    PurePosixPath("/mnt/data/ywj/task36_r0_preservation_20261026"),
    PurePosixPath(
        "/mnt/data/ywj/task39_rebuilt_environment_20261026/runs/"
        "task39-a-grpo-seed17-three-updates"
    ),
    PurePosixPath("/mnt/data/ywj/task39_rebuilt_environment_20261026/claims"),
)


def assess_candidate(record: dict, expected_uid: int = 1002) -> tuple[bool, str]:
    """Return whether a fully evidenced disposable cache record is eligible."""
    raw_path = record.get("absolute_path")
    if not isinstance(raw_path, str) or not raw_path.startswith("/"):
        return False, "path_not_absolute"

    path = PurePosixPath(raw_path)
    if ".." in path.parts or path == USER_ROOT or USER_ROOT not in path.parents:
        return False, "path_outside_user_root"
    if any(path == prefix or prefix in path.parents for prefix in PROTECTED_PREFIXES):
        return False, "protected_path"
    if record.get("owner_uid") != expected_uid:
        return False, "wrong_owner"
    if record.get("is_symlink") is not False:
        return False, "symlink_or_unknown"
    if record.get("parents_no_symlink") is not True:
        return False, "symlink_parent_or_unknown"
    if record.get("mount_boundary") is not False:
        return False, "mount_boundary_or_unknown"
    if record.get("hardlink_count") != 1:
        return False, "shared_or_unknown_inode"
    if record.get("open_handles") != 0:
        return False, "open_or_unknown_handles"
    if record.get("referenced") is not False:
        return False, "referenced_or_unknown"
    if record.get("protected") is not False:
        return False, "protected_or_unknown"
    if record.get("regenerable") is not True:
        return False, "not_proven_regenerable"
    if record.get("explicitly_whitelisted") is not True:
        return False, "not_explicitly_whitelisted"
    if not isinstance(record.get("allocated_bytes"), int) or record["allocated_bytes"] <= 0:
        return False, "no_positive_allocated_size"
    if not record.get("inode") or not record.get("device"):
        return False, "missing_inode_identity"
    return True, "eligible"

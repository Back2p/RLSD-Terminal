from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path

from handoff.task152.runtime.task152_canary_runner import (
    CanaryError,
    _frozen_dependency_tree_identity,
)


def frozen_task130_tree_sha256(root: Path) -> str:
    """Independent fixture implementation of Task130's frozen tree contract."""
    digest = hashlib.sha256()
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        relative = path.relative_to(root).as_posix().encode("utf-8")
        data = path.read_bytes()
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        digest.update(len(data).to_bytes(8, "big"))
        digest.update(data)
    return digest.hexdigest()


class Task152DependencyIdentityTests(unittest.TestCase):
    def test_matches_frozen_task130_identity_and_ignores_mode_bits(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "a.txt").write_bytes(b"A")
            (root / "nested").mkdir()
            (root / "nested" / "b.txt").write_bytes(b"BC")

            expected = frozen_task130_tree_sha256(root)
            first = _frozen_dependency_tree_identity(root)
            (root / "a.txt").chmod(0o600)
            second = _frozen_dependency_tree_identity(root)

            self.assertEqual(first, (expected, 2, 3))
            self.assertEqual(second, first)

    def test_rejects_symlinked_dependency_entries(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "deps"
            root.mkdir()
            target = Path(temporary) / "target"
            target.write_text("not part of dependency tree", encoding="utf-8")
            (root / "linked").symlink_to(target)

            with self.assertRaises(CanaryError):
                _frozen_dependency_tree_identity(root)


if __name__ == "__main__":
    unittest.main()

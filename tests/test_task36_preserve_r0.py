from __future__ import annotations

import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch


REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import preserve_task36_r0 as preserve  # noqa: E402


class Task36R0PreservationTests(unittest.TestCase):
    def test_tree_hash_contract_reproduces_historical_task117_receipt(self):
        receipt_path = (
            REPO_ROOT
            / "handoff"
            / "task35_20261026"
            / "evidence"
            / "raw"
            / "TASK117_MERGE_RECEIPT.json"
        )
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        rows = [
            {
                "path": row["path"],
                "size_bytes": row["size_bytes"],
                "sha256": row["sha256"],
            }
            for row in receipt["merged_files"]
        ]
        self.assertEqual(
            preserve.tree_sha256_from_rows(rows), receipt["merged_tree_sha256"]
        )
        self.assertEqual(
            receipt["merged_tree_sha256"], preserve.HISTORICAL_TASK117_TREE_SHA256
        )

    def test_copy_is_content_preserving_and_publishes_manifest(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source"
            destination = root / "snapshot"
            source.mkdir(mode=0o700)
            (source / "config.json").write_bytes(b'{"model":"qwen3"}\n')
            (source / "weights.bin").write_bytes(bytes(range(256)) * 500)

            with patch.object(preserve, "_check_lsof_clear"):
                with redirect_stdout(io.StringIO()):
                    result = preserve.preserve(
                        source,
                        destination,
                        expected_file_count=2,
                        minimum_free_after_bytes=0,
                    )

            target_root = destination / "model"
            self.assertEqual(result["status"], "CURRENT_SNAPSHOT_IDENTIFIED")
            self.assertTrue(result["source_stable_across_copy"])
            self.assertEqual(result["source_before_copy"]["tree_sha256"], result["snapshot_after_copy"]["tree_sha256"])
            self.assertEqual(
                (source / "weights.bin").read_bytes(),
                (target_root / "weights.bin").read_bytes(),
            )
            self.assertEqual(
                hashlib.sha256((source / "weights.bin").read_bytes()).hexdigest(),
                next(row["sha256"] for row in result["snapshot_after_copy"]["files"] if row["path"] == "weights.bin"),
            )
            self.assertTrue((destination / "R0_BYTE_IDENTITY_MANIFEST.json").is_file())
            self.assertEqual(os.stat(target_root).st_mode & 0o777, 0o700)

    def test_existing_destination_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source"
            destination = root / "snapshot"
            source.mkdir()
            destination.mkdir()
            sentinel = destination / "keep.txt"
            sentinel.write_text("untouched", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                preserve.preserve(
                    source,
                    destination,
                    expected_file_count=0,
                    minimum_free_after_bytes=0,
                )
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "untouched")

    def test_symlink_in_source_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source"
            source.mkdir()
            external = root / "external.bin"
            external.write_bytes(b"not part of source")
            (source / "linked.bin").symlink_to(external)
            with self.assertRaisesRegex(ValueError, "symlink/non-regular"):
                preserve.inventory(source, with_hashes=False)


if __name__ == "__main__":
    unittest.main()

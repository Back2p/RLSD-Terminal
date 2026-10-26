import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path


HELPER_DIR = Path(__file__).resolve().parents[1] / "handoff" / "task38_20261026" / "scripts"
sys.path.insert(0, str(HELPER_DIR))

from sif_identity import SIFIdentityError, verify_sif_identity  # noqa: E402


class SIFIdentityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.payload = b"SIF identity fixture\x00with bytes\n"
        self.path = self.root / "fixture.sif"
        self.path.write_bytes(self.payload)

    def test_exact_size_and_digest_pass(self):
        result = verify_sif_identity(
            self.path, len(self.payload), hashlib.sha256(self.payload).hexdigest()
        )
        self.assertEqual(result, {
            "bytes": len(self.payload),
            "sha256": hashlib.sha256(self.payload).hexdigest(),
        })

    def test_wrong_digest_is_rejected(self):
        with self.assertRaisesRegex(SIFIdentityError, "SHA256 mismatch"):
            verify_sif_identity(self.path, len(self.payload), "0" * 64)

    def test_wrong_size_is_rejected(self):
        with self.assertRaisesRegex(SIFIdentityError, "byte count mismatch"):
            verify_sif_identity(
                self.path, len(self.payload) + 1, hashlib.sha256(self.payload).hexdigest()
            )

    def test_symlink_source_is_rejected(self):
        link = self.root / "fixture-link.sif"
        link.symlink_to(self.path)
        with self.assertRaises(SIFIdentityError):
            verify_sif_identity(link, len(self.payload), hashlib.sha256(self.payload).hexdigest())

    def test_recovery_inventory_matches_frozen_manifest(self):
        repo_root = Path(__file__).resolve().parents[1]
        frozen = json.loads(
            (repo_root / "docs/evidence/formal_v23/phase_a/blind_primary_16.json").read_text()
        )
        inventory = json.loads(
            (repo_root / "handoff/task38_20261026/EXPECTED_AND_DISCOVERED_SIF_INVENTORY.json").read_text()
        )
        expected = {
            row["task_id"]: (row["sif"]["bytes"], row["sif"]["sha256"], row["sif"]["path"])
            for row in frozen["records"]
        }
        observed = {
            row["task_id"]: (row["bytes"], row["sha256"], row["frozen_path"])
            for row in inventory["items"]
        }
        self.assertEqual(observed, expected)
        self.assertEqual(inventory["frozen_manifest"]["expected_total_bytes"], sum(r[0] for r in expected.values()))


if __name__ == "__main__":
    unittest.main()

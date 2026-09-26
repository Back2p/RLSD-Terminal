from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LAUNCHER = ROOT / "scripts/launch_monday_protocol147_hindsight_gate.sh"


class MondayProtocol147LauncherConfigIdentityTests(unittest.TestCase):
    def test_frozen_manifest_is_read_from_source_config_directory(self) -> None:
        text = LAUNCHER.read_text(encoding="utf-8")
        expected = 'sha256sum "$ROOT/configs/dev4_common_worker_identity_74c5b8e/config_manifest.json"'
        self.assertIn(expected, text)
        self.assertNotIn('sha256sum "$CONFIG_DIR/config_manifest.json"', text)

    def test_attempt_outputs_use_a_fresh_retry_namespace(self) -> None:
        text = LAUNCHER.read_text(encoding="utf-8")
        self.assertIn("protocol147_hindsight_critic1024_retry1", text)
        self.assertIn("hindsight_critic1024_retry1", text)
        self.assertIn("m147h_retry1", text)


if __name__ == "__main__":
    unittest.main()

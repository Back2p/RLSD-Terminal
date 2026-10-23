from __future__ import annotations

import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from handoff.task151.runtime import task151_preliminary_eval as pilot


ROOT = Path(__file__).resolve().parents[3]


class Task151PreliminaryEvalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.protocol, cls.protocol_sha = pilot.load_frozen_protocol(ROOT)

    def _synthetic_rows(self):
        rows = []
        condition_index = {name: index for index, name in enumerate(pilot.MODEL_ORDER)}
        for ordinal, key in enumerate(self.protocol["execution_schedule"]):
            reward = (ordinal + condition_index[key["condition"]]) % 2
            rows.append({
                **key,
                "stage": "VERIFIER",
                "status": "TASK_SUCCESS" if reward else "TASK_FAILURE",
                "reward": reward,
                "evidence_class": "SYNTHETIC_FIXTURE",
                "fixture_id": f"fixture:task151:{ordinal:02d}",
            })
        return rows

    def test_protocol_is_bound_to_actual_task122_manifest_and_two_qualified_envs(self):
        protocol = self.protocol
        self.assertEqual(protocol["selection"]["ordered_indices"], [135, 136])
        self.assertEqual([row["task_id"] for row in protocol["environments"]],
                         ["task_000000_77c55706", "task_000000_edfab650"])
        self.assertEqual([row["qualification_status"] for row in protocol["environments"]],
                         ["TASK140_PRIMARY_ENV_QUALIFIED", "TASK142_PRIMARY_ENV_QUALIFIED"])
        self.assertFalse(protocol["claim_creation_authorized"])
        self.assertEqual(len(protocol["execution_schedule"]), 24)

    def test_pilot_builder_rejects_mutated_protocol_even_with_matching_caller_digest(self):
        altered = copy.deepcopy(self.protocol)
        altered["generation_parameters"]["temperature"] = 0.01
        with self.assertRaises(pilot.Task151PilotError):
            pilot.build_pilot_run(
                protocol=altered, protocol_sha256="a" * 64,
                records=self._synthetic_rows(), evidence_class="SYNTHETIC_FIXTURE",
            )

    def test_schedule_is_unique_exact_24_keys_and_model_order_balanced_by_fixed_rule(self):
        schedule = self.protocol["execution_schedule"]
        self.assertEqual(len(schedule), 24)
        keys = [(row["condition"], row["task_id"], row["seed"], row["slot"]) for row in schedule]
        self.assertEqual(len(keys), len(set(keys)))
        per_model = {condition: sum(row["condition"] == condition for row in schedule)
                     for condition in pilot.MODEL_ORDER}
        self.assertEqual(per_model, {"M0": 8, "M3": 8, "M2_POSTHOC_CANDIDATE": 8})

    def test_synthetic_fixture_builder_validator_and_descriptive_summary_roundtrip(self):
        run = pilot.build_pilot_run(
            protocol=self.protocol, protocol_sha256=self.protocol_sha,
            records=self._synthetic_rows(), evidence_class="SYNTHETIC_FIXTURE",
        )
        result = pilot.validate_pilot_run(
            protocol=self.protocol, protocol_sha256=self.protocol_sha, run=run,
        )
        summary = pilot.summarize_pilot(protocol=self.protocol, run=run)
        self.assertEqual(result["status"], "PILOT_CONTRACT_VALID")
        self.assertEqual(result["record_count"], 24)
        self.assertEqual(summary["inferential_status"], "DESCRIPTIVE_ONLY_TWO_TASK_CLUSTERS_NO_CI")
        self.assertEqual(summary["task_clusters"], 2)
        self.assertNotIn("ci_95", json.dumps(summary))

    def test_missing_or_reordered_pilot_key_is_rejected(self):
        rows = self._synthetic_rows()
        with self.assertRaises(pilot.Task151PilotError):
            pilot.build_pilot_run(
                protocol=self.protocol, protocol_sha256=self.protocol_sha,
                records=rows[:-1], evidence_class="SYNTHETIC_FIXTURE",
            )
        rows[0], rows[1] = rows[1], rows[0]
        with self.assertRaises(pilot.Task151PilotError):
            pilot.build_pilot_run(
                protocol=self.protocol, protocol_sha256=self.protocol_sha,
                records=rows, evidence_class="SYNTHETIC_FIXTURE",
            )

    def test_duplicate_key_cannot_replace_an_expected_record(self):
        rows = self._synthetic_rows()
        rows[1] = dict(rows[0])
        with self.assertRaises(pilot.Task151PilotError):
            pilot.build_pilot_run(
                protocol=self.protocol, protocol_sha256=self.protocol_sha,
                records=rows, evidence_class="SYNTHETIC_FIXTURE",
            )

    def test_non_scored_not_run_is_explicit_and_never_imputed_as_zero(self):
        rows = self._synthetic_rows()
        rows[0].update({"stage": "NOT_STARTED", "status": "NOT_RUN", "reward": None})
        run = pilot.build_pilot_run(
            protocol=self.protocol, protocol_sha256=self.protocol_sha,
            records=rows, evidence_class="SYNTHETIC_FIXTURE",
        )
        summary = pilot.summarize_pilot(protocol=self.protocol, run=run)
        self.assertEqual(summary["per_model"]["M0"]["scored_slots"], 7)
        self.assertEqual(summary["per_model"]["M0"]["task_success_rates"]["task_000000_77c55706"], None)
        self.assertEqual(summary["per_model"]["M0"]["non_scored_status_counts"], {"NOT_RUN": 1})

    def test_non_scored_status_with_zero_reward_is_rejected(self):
        rows = self._synthetic_rows()
        rows[0].update({"stage": "GENERATION", "status": "TIMEOUT", "reward": 0})
        with self.assertRaises(pilot.Task151PilotError):
            pilot.build_pilot_run(
                protocol=self.protocol, protocol_sha256=self.protocol_sha,
                records=rows, evidence_class="SYNTHETIC_FIXTURE",
            )

    def test_missing_stage_phase_is_rejected_not_interpreted_as_task_failure(self):
        rows = self._synthetic_rows()
        rows[0].pop("stage")
        with self.assertRaises(pilot.Task151PilotError):
            pilot.build_pilot_run(
                protocol=self.protocol, protocol_sha256=self.protocol_sha,
                records=rows, evidence_class="SYNTHETIC_FIXTURE",
            )

    def test_pilot_run_persistence_reread_and_tamper_detection(self):
        run = pilot.build_pilot_run(
            protocol=self.protocol, protocol_sha256=self.protocol_sha,
            records=self._synthetic_rows(), evidence_class="SYNTHETIC_FIXTURE",
        )
        with tempfile.TemporaryDirectory(prefix="task151-persist-") as temp:
            target = Path(temp) / "pilot-run.json"
            raw_sha = pilot.persist_pilot_run(target, run)
            reread, checked_sha = pilot.read_pilot_run(
                target, protocol=self.protocol, protocol_sha256=self.protocol_sha,
            )
            self.assertEqual(raw_sha, checked_sha)
            self.assertEqual(reread, run)
            with self.assertRaises(pilot.Task151PilotError):
                pilot.persist_pilot_run(target, run)
            target.write_bytes(target.read_bytes().replace(b"TASK_FAILURE", b"TASK_SUCCESS", 1))
            with self.assertRaises(pilot.Task151PilotError):
                pilot.read_pilot_run(
                    target, protocol=self.protocol, protocol_sha256=self.protocol_sha,
                )

    def test_exploratory_artifacts_are_hash_checked_and_remain_unauthenticated(self):
        with tempfile.TemporaryDirectory(prefix="task151-pilot-evidence-") as temp:
            root = Path(temp)
            rows = self._synthetic_rows()
            for index, row in enumerate(rows):
                payload = json.dumps({"event": "fixture-data-only", "index": index}).encode()
                name = f"evidence-{index:02d}.json"
                (root / name).write_bytes(payload)
                row.pop("fixture_id")
                row["evidence_class"] = "EXPLORATORY_UNAUTHENTICATED"
                row["evidence_refs"] = [{
                    "path": name, "sha256": hashlib.sha256(payload).hexdigest(),
                }]
            run = pilot.build_pilot_run(
                protocol=self.protocol, protocol_sha256=self.protocol_sha,
                records=rows, evidence_class="EXPLORATORY_UNAUTHENTICATED",
                artifact_root=root,
            )
            self.assertEqual(run["evidence_class"], "EXPLORATORY_UNAUTHENTICATED")
            tampered = root / rows[0]["evidence_refs"][0]["path"]
            tampered.write_bytes(b"changed")
            with self.assertRaises(pilot.Task151PilotError):
                pilot.validate_pilot_run(
                    protocol=self.protocol, protocol_sha256=self.protocol_sha,
                    run=run, artifact_root=root,
                )

    def test_unsigned_capture_cannot_be_upgraded_by_changing_class_label(self):
        rows = self._synthetic_rows()
        for row in rows:
            row.pop("fixture_id")
            row["evidence_class"] = "EXPLORATORY_UNAUTHENTICATED"
            row["evidence_refs"] = [{"path": "unused", "sha256": "a" * 64}]
        with self.assertRaises(pilot.Task151PilotError):
            pilot.build_pilot_run(
                protocol=self.protocol, protocol_sha256=self.protocol_sha,
                records=rows, evidence_class="OBSERVED_AUTHENTICATED",
            )

    def test_production_label_requires_independent_production_trust_verifier(self):
        with tempfile.TemporaryDirectory(prefix="task151-auth-gate-") as temp:
            root = Path(temp)
            rows = self._synthetic_rows()
            for index, row in enumerate(rows):
                payload = f"row-{index}".encode()
                evidence_name, auth_name = f"e-{index}.bin", f"a-{index}.bin"
                (root / evidence_name).write_bytes(payload)
                (root / auth_name).write_bytes(payload + b"-receipt")
                row.pop("fixture_id")
                row["evidence_class"] = "OBSERVED_AUTHENTICATED"
                row["evidence_refs"] = [{"path": evidence_name, "sha256": hashlib.sha256(payload).hexdigest()}]
                auth_payload = payload + b"-receipt"
                row["auth_receipt_refs"] = [{"path": auth_name, "sha256": hashlib.sha256(auth_payload).hexdigest()}]
            with self.assertRaises(pilot.Task151PilotError):
                pilot.build_pilot_run(
                    protocol=self.protocol, protocol_sha256=self.protocol_sha,
                    records=rows, evidence_class="OBSERVED_AUTHENTICATED", artifact_root=root,
                )

    def test_unknown_evidence_class_is_rejected(self):
        with self.assertRaises(pilot.Task151PilotError):
            pilot.build_pilot_run(
                protocol=self.protocol, protocol_sha256=self.protocol_sha,
                records=self._synthetic_rows(), evidence_class="OBSERVED",
            )

    def test_envelope_digest_tampering_is_rejected(self):
        run = pilot.build_pilot_run(
            protocol=self.protocol, protocol_sha256=self.protocol_sha,
            records=self._synthetic_rows(), evidence_class="SYNTHETIC_FIXTURE",
        )
        broken = copy.deepcopy(run)
        broken["records"][0]["reward"] = 1 - broken["records"][0]["reward"]
        with self.assertRaises(pilot.Task151PilotError):
            pilot.validate_pilot_run(
                protocol=self.protocol, protocol_sha256=self.protocol_sha, run=broken,
            )


if __name__ == "__main__":
    unittest.main()

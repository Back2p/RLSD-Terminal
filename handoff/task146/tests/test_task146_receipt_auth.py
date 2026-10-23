from __future__ import annotations

import copy
import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from handoff.task145.runtime import task145_eval_contract as task145
from handoff.task146.runtime import task146_receipt_auth as auth


ROOT = Path(__file__).resolve().parents[3]
RUN_ID = "TASK146-CPU-FIXTURE-ONLY"
PRODUCERS = {
    "environment_authority", *auth.STAGE_PRODUCERS.values()
}


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def write_artifact(root: Path, relative: str, raw: bytes) -> dict[str, str]:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    return {"path": relative, "sha256": sha(raw)}


def make_event_log(root: Path) -> tuple[dict[str, str], int, str, list[dict]]:
    response_a = write_artifact(root, "shared/response-a.txt", b"synthetic action response")
    response_b = write_artifact(root, "shared/response-b.txt", b"synthetic done response")
    stdout = write_artifact(root, "shared/tool.stdout", b"fixture output\n")
    stderr = write_artifact(root, "shared/tool.stderr", b"")
    observation = write_artifact(root, "shared/observation.txt", b"fixture observation\n")
    input_a_ref = write_artifact(root, "shared/input-a.json", b"synthetic input one")
    input_b_bytes = b"synthetic input two\nfixture observation\n"
    input_b_ref = write_artifact(root, "shared/input-b.json", input_b_bytes)
    command = write_artifact(root, "shared/command.txt", b"echo fixture")
    input_a, input_b = input_a_ref["sha256"], input_b_ref["sha256"]
    events_data = [
        ("generation_request", {"request_id": "req-0", "input_sha256": input_a,
                                "input_artifact": input_a_ref, "observation_refs": []}),
        ("generation_response", {"request_id": "req-0", "output_sha256": response_a["sha256"], "response_artifact": response_a}),
        ("tool_action", {
            "action_id": "action-0", "command_sha256": command["sha256"], "command_artifact": command,
            "stdout_artifact": stdout, "stderr_artifact": stderr,
            "returncode": 0, "timed_out": False,
        }),
        ("observation", {"action_id": "action-0", "observation_sha256": observation["sha256"], "artifact": observation}),
        ("generation_request", {
            "request_id": "req-1", "input_sha256": input_b, "input_artifact": input_b_ref,
            "observation_refs": [observation["sha256"]],
        }),
        ("generation_response", {"request_id": "req-1", "output_sha256": response_b["sha256"], "response_artifact": response_b}),
    ]
    rows, previous = [], auth.GENESIS
    for seq, (event_type, payload) in enumerate(events_data):
        event = {"seq": seq, "event_type": event_type, "payload": payload, "prev_hash": previous}
        event["hash"] = auth._event_hash(event)
        previous = event["hash"]
        rows.append(event)
    raw = b"".join(auth.canonical_bytes(row) + b"\n" for row in rows)
    event_ref = write_artifact(root, "shared/events.jsonl", raw)
    return event_ref, len(rows), previous, [
        {"request_id": "req-0", "input_sha256": input_a, "input_artifact": input_a_ref,
         "output_sha256": response_a["sha256"],
         "response_artifact": response_a, "observation_refs": []},
        {"request_id": "req-1", "input_sha256": input_b, "input_artifact": input_b_ref,
         "output_sha256": response_b["sha256"],
         "response_artifact": response_b, "observation_refs": [observation["sha256"]]},
    ]


def source_hashes(contract):
    manifest = json.loads((ROOT / "handoff/task122/TASK122_FROZEN_EVAL_MANIFEST.json").read_text())
    return {
        row["task_id"]: row["environment_source"]["source_tree_sha256_expected"]
        for row in manifest["candidates"] if row["task_id"] in contract["task_ids"]
    }


def fixture_keys():
    result = {}
    for producer in sorted(PRODUCERS):
        key_id = "fixture-" + producer
        result[key_id] = {
            "secret": ("task146-test-secret-" + producer).encode(),
            "producers": [producer],
            "trust_domain": "FIXTURE_ONLY",
        }
    return result


def build_registry(contract, keys):
    source = source_hashes(contract)
    entries = {}
    for task_id in contract["task_ids"]:
        entries[task_id] = {
            "source_tree_sha256": source[task_id],
            "environment_image_id": "sha256:" + sha(("image:" + task_id).encode()),
            "environment_manifest_sha256": sha(("env-manifest:" + task_id).encode()),
            "verifier_sha256": sha(("verifier:" + task_id).encode()),
            "qualification_status": "SYNTHETIC_FIXTURE_ONLY",
        }
    key_id = "fixture-environment_authority"
    return auth.issue_environment_registry(entries, key_id=key_id, secret=keys[key_id]["secret"])


def append_signed(receipts, payload, producer, keys):
    key_id = "fixture-" + producer
    receipt = auth.issue_receipt(
        payload, producer=producer, key_id=key_id, secret=keys[key_id]["secret"]
    )
    receipts.append(receipt)
    return auth.signed_receipt_digest(receipt)


def make_terminal_bundle(root, contract, registry, keys, *, condition, key, reward, run_id=RUN_ID):
    registry_payload = registry["payload"]
    registry_sha = auth.signed_receipt_digest(registry)
    task_id, seed, slot = key
    env = registry_payload["entries"][task_id]
    model = next(row for row in contract["model_conditions"] if row["name"] == condition)
    common = {
        "run_id": run_id, "condition": condition,
        "model_tree_sha256": model["model_tree_sha256"], "task_id": task_id,
        "source_tree_sha256": env["source_tree_sha256"], "seed": seed, "slot": slot,
        "environment_image_id": env["environment_image_id"],
        "environment_manifest_sha256": env["environment_manifest_sha256"],
        "protocol_sha256": contract["protocol_sha256"],
        "environment_registry_sha256": registry_sha,
    }
    _, _, event_tip, requests = make_event_log(root)
    receipts = []
    previous = auth.GENESIS
    gen = {**common, "stage": "GENERATION", "previous_receipt_sha256": previous,
           "request_count": len(requests), "requests": requests}
    previous = append_signed(receipts, gen, auth.STAGE_PRODUCERS["GENERATION"], keys)
    event_ref = {"path": "shared/events.jsonl", "sha256": sha((root / "shared/events.jsonl").read_bytes())}
    interaction = {
        **common, "stage": "INTERACTION", "previous_receipt_sha256": previous,
        "event_log_artifact": event_ref, "event_log_sha256": event_ref["sha256"],
        "event_count": 6, "event_chain_tip_sha256": event_tip,
    }
    previous = append_signed(receipts, interaction, auth.STAGE_PRODUCERS["INTERACTION"], keys)
    episode_id = f"episode-{condition}-{task_id}-{seed}-{slot}"
    environment = {
        **common, "stage": "ENVIRONMENT", "previous_receipt_sha256": previous,
        "episode_id": episode_id, "executed": True, "action_ids": ["action-0"], "action_count": 1,
    }
    previous = append_signed(receipts, environment, auth.STAGE_PRODUCERS["ENVIRONMENT"], keys)
    verifier_artifact = write_artifact(root, "shared/verifier-result.json", b'{"synthetic":true}')
    total, passed, failed = (4, 4, 0) if reward == 1 else (4, 2, 2)
    verifier = {
        **common, "stage": "VERIFIER", "previous_receipt_sha256": previous,
        "verifier_sha256": env["verifier_sha256"],
        "environment_receipt_sha256": previous,
        "verdict": "VALID_POSITIVE" if reward else "VALID_NEGATIVE",
        "reward": reward, "test_count": total, "passed": passed,
        "failed": failed, "errors": 0, "skipped": 0,
        "result_artifact": verifier_artifact,
    }
    previous = append_signed(receipts, verifier, auth.STAGE_PRODUCERS["VERIFIER"], keys)
    closeout = {
        **common, "stage": "CLOSEOUT", "previous_receipt_sha256": previous,
        "outcome_status": "TASK_SUCCESS" if reward else "TASK_FAILURE",
        "outcome_stage": "VERIFIER", "reward": reward,
        "request_count": len(requests),
        "receipt_chain_sha256s": [auth.signed_receipt_digest(row) for row in receipts],
    }
    append_signed(receipts, closeout, auth.STAGE_PRODUCERS["CLOSEOUT"], keys)
    return {"schema": auth.BUNDLE_SCHEMA, "receipts": receipts}


class Task146AuthenticatedReceiptPipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.contract = task145.load_frozen_contract()
        cls.keys = fixture_keys()
        cls.registry = build_registry(cls.contract, cls.keys)
        cls.temp = tempfile.TemporaryDirectory(prefix="task146-receipt-fixtures-")
        cls.root = Path(cls.temp.name)
        cls.paths = {}
        for condition_index, condition in enumerate(task145.EXPECTED_CONDITIONS):
            paths = []
            for ordinal, key in enumerate(cls.contract["ordered_keys"]):
                task_position, slot_position = divmod(ordinal, 4)
                successes_for_task = (task_position + condition_index) % 5
                reward = int(slot_position < successes_for_task)
                bundle = make_terminal_bundle(
                    cls.root, cls.contract, cls.registry, cls.keys,
                    condition=condition, key=key, reward=reward,
                )
                relative = f"bundles/{condition}/{ordinal:03d}.json"
                target = cls.root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(auth.canonical_bytes(bundle))
                paths.append(relative)
            cls.paths[condition] = paths
        cls.payload = auth.build_authenticated_eval_run(
            cls.contract, run_id=RUN_ID, evidence_root=cls.root,
            bundles_by_condition=cls.paths, environment_registry=cls.registry,
            trusted_keys=cls.keys,
        )

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def validate(self, payload=None, *, root=None, keys=None, registry=None):
        return auth.validate_authenticated_eval_run(
            payload or self.payload, self.contract, evidence_root=root or self.root,
            environment_registry=registry or self.registry, trusted_keys=keys or self.keys,
        )

    def test_builder_validator_authenticates_full_frozen_3_by_96_grid(self):
        result = self.validate()
        self.assertEqual(self.payload["schema"], "TASK146_AUTHENTICATED_EVAL_RUN_V1")
        self.assertEqual(self.payload["evidence_class"], "SYNTHETIC_AUTHENTICATION_FIXTURE")
        self.assertEqual(result["recorded_records"], 288)
        self.assertTrue(result["all_frozen_keys_present_once"])
        self.assertFalse(result["claim_created"])
        self.assertFalse(result["model_loaded"])
        self.assertFalse(result["gpu_used"])
        self.assertEqual(len(result["paired_comparisons"]), 3)

    def test_fixture_signature_cannot_be_relabelled_as_observed(self):
        changed = copy.deepcopy(self.payload)
        changed["evidence_class"] = "OBSERVED_AUTHENTICATED"
        changed.pop("content_sha256")
        changed["content_sha256"] = auth.canonical_sha256(changed)
        with self.assertRaisesRegex(auth.Task146ReceiptError, "evidence class"):
            self.validate(changed)

    def test_receipt_tampering_is_rejected_by_hmac(self):
        with tempfile.TemporaryDirectory(prefix="task146-tamper-") as tmp:
            root = Path(tmp)
            shutil.copytree(self.root / "shared", root / "shared")
            bundle = json.loads((self.root / self.paths["M0"][0]).read_text())
            bundle["receipts"][0]["payload"]["requests"][0]["output_sha256"] = "0" * 64
            path = root / "one.json"
            path.write_bytes(auth.canonical_bytes(bundle))
            with self.assertRaisesRegex(auth.Task146ReceiptError, "HMAC"):
                auth._validate_slot_bundle(
                    bundle, contract=self.contract, evidence_root=root, trusted_keys=self.keys,
                    registry_entries=self.registry["payload"]["entries"],
                    registry_sha256=auth.signed_receipt_digest(self.registry), run_id=RUN_ID,
                    condition="M0", key=self.contract["ordered_keys"][0],
                )

    def test_artifact_bytes_and_bundle_hash_are_rechecked(self):
        with tempfile.TemporaryDirectory(prefix="task146-artifact-tamper-") as tmp:
            root = Path(tmp)
            shutil.copytree(self.root / "shared", root / "shared")
            (root / "shared/observation.txt").write_bytes(b"changed observation")
            bundle = json.loads((self.root / self.paths["M0"][0]).read_text())
            with self.assertRaisesRegex(auth.Task146ReceiptError, "SHA256"):
                auth._validate_slot_bundle(
                    bundle, contract=self.contract, evidence_root=root, trusted_keys=self.keys,
                    registry_entries=self.registry["payload"]["entries"],
                    registry_sha256=auth.signed_receipt_digest(self.registry), run_id=RUN_ID,
                    condition="M0", key=self.contract["ordered_keys"][0],
                )

    def test_duplicate_or_missing_slot_bundle_is_rejected(self):
        broken = dict(self.paths)
        broken["M0"] = list(self.paths["M0"])
        broken["M0"][1] = broken["M0"][0]
        with self.assertRaisesRegex(auth.Task146ReceiptError, "identity mismatch|reused"):
            auth.build_authenticated_eval_run(
                self.contract, run_id=RUN_ID, evidence_root=self.root,
                bundles_by_condition=broken, environment_registry=self.registry, trusted_keys=self.keys,
            )
        broken["M0"] = list(self.paths["M0"][:-1])
        with self.assertRaisesRegex(auth.Task146ReceiptError, "96"):
            auth.build_authenticated_eval_run(
                self.contract, run_id=RUN_ID, evidence_root=self.root,
                bundles_by_condition=broken, environment_registry=self.registry, trusted_keys=self.keys,
            )

    def test_environment_registry_and_verifier_identity_are_bound(self):
        with tempfile.TemporaryDirectory(prefix="task146-wrong-registry-") as tmp:
            entries = copy.deepcopy(self.registry["payload"]["entries"])
            entries[self.contract["task_ids"][0]]["verifier_sha256"] = "f" * 64
            key_id = "fixture-environment_authority"
            wrong = auth.issue_environment_registry(entries, key_id=key_id, secret=self.keys[key_id]["secret"])
            with self.assertRaisesRegex(auth.Task146ReceiptError, "identity mismatch|Verifer|Verifier"):
                auth.build_authenticated_eval_run(
                    self.contract, run_id=RUN_ID, evidence_root=self.root,
                    bundles_by_condition=self.paths, environment_registry=wrong, trusted_keys=self.keys,
                )

    def test_stdout_returncode_does_not_determine_reward(self):
        result = self.validate()
        failures = [row for row in self.payload["records"] if row["status"] == "TASK_FAILURE"]
        self.assertTrue(failures)
        self.assertTrue(all(row["reward"] == 0 for row in failures))
        # The signed tool receipt reports returncode=0; the Verifier, not shell RC, supplies reward.
        first = json.loads((self.root / failures[0]["receipt_bundle_path"]).read_text())
        env_result = next(row for row in first["receipts"] if row["producer"] == "environment_adapter")
        self.assertTrue(env_result["payload"]["executed"])
        self.assertEqual(failures[0]["reward"], 0)
        self.assertEqual(result["recorded_records"], 288)

    def test_next_generation_input_is_bound_to_prior_observation(self):
        raw = (self.root / "shared/events.jsonl").read_bytes()
        generation = json.loads((self.root / self.paths["M0"][0]).read_text())["receipts"][0]["payload"]
        rows = [json.loads(line) for line in raw.splitlines()]
        rows[4]["payload"]["observation_refs"] = []
        previous = auth.GENESIS
        for index, event in enumerate(rows):
            event["seq"] = index
            event["prev_hash"] = previous
            event["hash"] = auth._event_hash(event)
            previous = event["hash"]
        with self.assertRaisesRegex(auth.Task146ReceiptError, "observation linkage"):
            auth._validate_event_log(
                b"".join(auth.canonical_bytes(row) + b"\n" for row in rows),
                generation_payload=generation, root=self.root,
            )

    def test_non_scored_statuses_remain_distinct_and_unrewarded(self):
        rows = self.payload["records"]
        altered = copy.deepcopy(rows)
        statuses = [
            ("PARSER_FAILURE", "PARSER", None),
            ("RUNTIME_FAILURE", "ENVIRONMENT", None),
            ("TIMEOUT", "GENERATION", None),
            ("INVALID_ENVIRONMENT", "PREFLIGHT", None),
            ("NOT_RUN", "NOT_STARTED", None),
        ]
        # Task145's status contract itself is exercised on the exact non-scored tuples.
        for status, stage, reward in statuses:
            task145._validate_outcome_fields(stage, status, reward)
        with self.assertRaises(task145.Task145ContractError):
            task145._validate_outcome_fields("GENERATION", "TIMEOUT", 0)
        self.assertEqual(len(altered), 288)

    def test_task_cluster_bootstrap_is_deterministic_and_uses_tasks(self):
        validated = self.validate()
        first = validated["task_cluster_bootstrap"]
        second = auth.task_cluster_bootstrap(
            self.payload["records"], self.contract["task_ids"], self.contract["slot_order"]
        )
        self.assertEqual(first, second)
        self.assertEqual(first["resampling_unit"], "task")
        self.assertEqual(first["replicates"], 10_000)
        self.assertEqual(first["seed"], 20261023)
        self.assertEqual(first["per_model"]["M0"]["complete_task_clusters"], 24)
        self.assertIsNotNone(first["per_model"]["M0"]["ci_95_percentile"])
        low, high = first["per_model"]["M0"]["ci_95_percentile"]
        self.assertLess(low, high)
        self.assertEqual(first["per_model"]["M0"]["task_equal_macro_rate_on_complete_tasks"], 23 / 48)
        self.assertEqual(first["paired_differences"][1]["complete_paired_task_clusters"], 24)
        self.assertNotEqual(first["paired_differences"][1]["task_equal_difference_left_minus_right"], 0.0)

    def test_incomplete_task_slots_are_reported_not_zero_filled(self):
        rows = copy.deepcopy(self.payload["records"])
        target = rows[0]
        target.update(stage="GENERATION", status="NOT_RUN", reward=None)
        report = auth.task_cluster_bootstrap(
            rows, self.contract["task_ids"], self.contract["slot_order"]
        )
        m0 = report["per_model"]["M0"]
        self.assertEqual(m0["complete_task_clusters"], 23)
        self.assertIn(self.contract["task_ids"][0], m0["incomplete_tasks"])
        self.assertEqual(m0["incomplete_tasks"][self.contract["task_ids"][0]]["scored_slots"], 3)
        self.assertEqual(m0["incomplete_tasks"][self.contract["task_ids"][0]]["non_scored_status_counts"], {"NOT_RUN": 1})

    def test_fewer_than_ten_clusters_is_descriptive_only(self):
        subset_tasks = self.contract["task_ids"][:2]
        subset = [
            row for row in self.payload["records"]
            if row["task_id"] in subset_tasks
        ]
        report = auth.task_cluster_bootstrap(subset, subset_tasks, self.contract["slot_order"])
        self.assertEqual(report["per_model"]["M0"]["complete_task_clusters"], 2)
        self.assertEqual(report["per_model"]["M0"]["ci_status"], "DESCRIPTIVE_ONLY_TOO_FEW_TASK_CLUSTERS")
        self.assertIsNone(report["per_model"]["M0"]["ci_95_percentile"])

    def test_untrusted_keyset_or_changed_trust_domain_fail_closed(self):
        changed = dict(self.keys)
        changed.pop("fixture-verifier")
        with self.assertRaises(auth.Task146ReceiptError):
            self.validate(keys=changed)
        changed = copy.deepcopy(self.keys)
        changed["fixture-generator"]["trust_domain"] = "PRODUCTION"
        with self.assertRaisesRegex(auth.Task146ReceiptError, "keyset changed"):
            self.validate(keys=changed)


if __name__ == "__main__":
    unittest.main(verbosity=2)

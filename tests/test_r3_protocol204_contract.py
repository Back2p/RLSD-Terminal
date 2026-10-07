from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import r3_protocol204_contract as contract
sys.path.remove(str(SCRIPTS))


def temporary_directory():
    candidate = Path("/private/tmp")
    if candidate.is_symlink() or not candidate.is_dir():
        candidate = Path(tempfile.gettempdir()).resolve()
    return tempfile.TemporaryDirectory(dir=str(candidate))


class Protocol204ContractTests(unittest.TestCase):
    def make_authority(self):
        return contract.authorization_payload(
            review_sha256="a" * 64,
            protocol_sha256="b" * 64,
            execution_binding_sha256="c" * 64,
            source_bindings={"executor": "d" * 64},
            input_bindings={"manifest": "e" * 64},
            gate_bindings={"A": "f" * 64, "B": "1" * 64, "C": "2" * 64, "D": "3" * 64},
        )

    def make_claim(self, root: Path, stage: str = "training"):
        job_id, session = {
            "training": (contract.TRAIN_JOB, contract.TRAIN_SESSION),
            "endpoint": (contract.ENDPOINT_JOB, contract.ENDPOINT_SESSION),
        }[stage]
        claim_path = root / f"{job_id}.claim.json"
        log_path = root / f"{job_id}.log"
        dispatch_path = root / f"{job_id}.dispatch.json"
        environment = {"PATH": "/usr/bin", "R3_PROTOCOL204_STAGE": stage}
        return contract.build_claim(
            stage=stage,
            job_id=job_id,
            session_name=session,
            argv=["/usr/bin/python3", "worker.py"],
            cwd=str(root),
            environment=environment,
            claim_path=claim_path,
            log_path=log_path,
            dispatch_path=dispatch_path,
            authorization_sha256="a" * 64,
            execution_binding_sha256="b" * 64,
            supervisor_sha256="c" * 64,
            fresh_host_audit={"host": contract.EXPECTED_HOST, "model_calls": 0},
        )

    def test_authorization_is_exact_protocol204_not_a_legacy_or_review_token(self):
        auth = self.make_authority()
        self.assertEqual(auth["status"], "R3_PROTOCOL204_MODEL_CALL_AUTHORIZED")
        self.assertEqual(auth["dispatch_budget"], {"training": 1, "endpoint": 1})
        self.assertTrue(auth["one_shot"]["no_retry_or_resume"])
        contract.validate_authorization(auth, expected=auth)
        for field, value in (("protocol", "Protocol198"), ("status", "R3_PROTOCOL204_REVIEW_AND_CONDITIONAL_REPLACEMENT_AUTHORIZED")):
            changed = dict(auth)
            changed[field] = value
            with self.subTest(field=field), self.assertRaises(RuntimeError):
                contract.validate_authorization(changed, expected=auth)

    def test_binding_rejects_any_changed_source_input_or_gate(self):
        expected = {"protocol": "Protocol204", "source": {"a": "b"}, "gate": {"A": "c"}}
        contract.validate_binding(expected, expected=expected)
        altered = {**expected, "gate": {"A": "d"}}
        with self.assertRaisesRegex(RuntimeError, "execution binding"):
            contract.validate_binding(altered, expected=expected)

    def test_claim_is_protocol_specific_one_shot_and_validates_exact_environment(self):
        with temporary_directory() as directory:
            root = Path(directory)
            claim = self.make_claim(root)
            contract.validate_claim(claim, stage="training", expected=claim)
            self.assertFalse(claim["retry_permitted"])
            self.assertFalse(claim["resume_permitted"])
            self.assertEqual(claim["session_name"].split("_")[0], "r3")
            for field, value in (("retry_permitted", True), ("job_id", "other"), ("environment_sha256", "0" * 64)):
                changed = dict(claim)
                changed[field] = value
                with self.subTest(field=field), self.assertRaises(RuntimeError):
                    contract.validate_claim(changed, stage="training", expected=claim)

    def test_claim_builder_rejects_wrong_job_or_session_identity(self):
        with temporary_directory() as directory:
            root = Path(directory)
            claim = self.make_claim(root)
            with self.assertRaisesRegex(RuntimeError, "unknown stage/job/session"):
                contract.build_claim(
                    stage="training", job_id=contract.ENDPOINT_JOB,
                    session_name=contract.TRAIN_SESSION, argv=["python"], cwd=directory,
                    environment={"A": "B"}, claim_path=root / "c", log_path=root / "l",
                    dispatch_path=root / "d", authorization_sha256="a" * 64,
                    execution_binding_sha256="b" * 64, supervisor_sha256="c" * 64,
                    fresh_host_audit={},
                )

    def test_exclusive_json_record_cannot_be_overwritten(self):
        with temporary_directory() as directory:
            root = Path(directory)
            path = root / "sealed.json"
            digest = contract.write_new_json(path, {"status": "first"})
            original = path.read_bytes()
            self.assertEqual(digest, contract.sha_file(path))
            with self.assertRaises(FileExistsError):
                contract.write_new_json(path, {"status": "second"})
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(json.loads(original), {"status": "first"})

    def test_canonical_hash_is_order_independent_for_json_objects(self):
        self.assertEqual(contract.canonical_sha({"a": 1, "b": 2}), contract.canonical_sha({"b": 2, "a": 1}))


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Read-only replay of the immutable Task138 Pristine evidence.

This tool verifies the previously recorded bytes before parsing them, then
calls Task137's production ``classify_result``. It never writes to Task138 and
will only persist its redacted result under the new Task139 state root.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT / "handoff/task137/runtime") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "handoff/task137/runtime"))
if str(REPO_ROOT / "handoff/task132/runtime") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "handoff/task132/runtime"))

import task137_runner
from task137_contract import _expected_pristine, classify_result
import task132_verifier_contract as base_contract


TASK138_ROOT = Path("/mnt/data/ywj/task138_index135_primary_20261023/tasks/index135-77c55706")
TASK138_PREFLIGHT_ROOT = Path(
    "/mnt/data/ywj/task138_index135_primary_20261023/preflight/index135/"
    "20261022T165248Z-42ec5c85ef-a7372444"
)
TASK139_STATE_ROOT = Path("/mnt/data/ywj/task139_v2_replay_20261023")
TASK138_CODE_COMMIT = "42ec5c85ef8c46b133f03d5939e4a5e38dc5c595"

# These digests are the accepted Task138 evidence-index identities. Raw test
# output stays on the controlled server; only hashes and counts are emitted.
EXPECTED_SHA256 = {
    "task/TASK138_QUALIFICATION_CLAIM.json": "63f7549e2b6458f9d95fd21af71e15a1df73652bee6723a8da2f3fed8042dc23",
    "task/TASK138_FAILURE.json": "828f72bff6b7cc6e4e9fd638b6681d86e0f980cd27f453da200094bf4e2756e5",
    "task/TASK138_FINAL_CLAIM.json": "6cb2dd2f3ac98ce87b2cb214772695d0dc10605c7882b7a16a6bb5f4afe8ce01",
    "task/run/RUN_STARTED.json": "ed5a1a5c0d69f039fbf322135ddfa20eed671ca793fcb503c80790bfd4ae059e",
    "task/run/events.jsonl": "4a246c0569441785d10baacb5aa21e79f1dc901045a57daabf6ea2679216d2e1",
    "task/run/runs/pristine/evidence/initial_snapshot.json": "980141a511bab34eade9abe2bd27aa5d9dbeff3b9d42b54860224c839f987558",
    "task/run/runs/pristine/evidence/initial_state.junit.xml": "97b3d95a267646eb17b717a940a3a36752f4b746c7da46aadf6b6e966d5782e7",
    "task/run/runs/pristine/evidence/initial_state.returncode.txt": "9a271f2a916b0b6ee6cecb2426f0b3206ef074578be55d9bc94f6f3fe3ab86aa",
    "task/run/runs/pristine/evidence/initial_state.stderr.txt": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "task/run/runs/pristine/evidence/initial_state.stdout.txt": "de0ba263e5ced51c712e5a4a48dd18754016c126d367cfe2eec5312603c51596",
    "task/run/runs/pristine/evidence/initial_state.validation.json": "c8fb327ed81a31f797fdb9bbb0e2fa88d71c8a185ff4a959e83881afbfd98019",
    "task/run/runs/pristine/evidence/pytest.call_reports.jsonl": "b9ea07dba9c7975af0fc987db80fd29cc9d039e33c8c3b8b96f4e9ab1d62e280",
    "task/run/runs/pristine/evidence/pytest.returncode.txt": "4355a46b19d348dc2f57c046f8ef63d4538ebb936000f3c9ee954a27460dd865",
    "task/run/runs/pristine/evidence/verifier.junit.xml": "1cd67569f03bb51cab5dba0af4da10ce5a88903cdaed8d7bb66f2d39bd4a2227",
    "task/run/runs/pristine/evidence/verifier.stderr.txt": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "task/run/runs/pristine/evidence/verifier.stdout.txt": "b7462e6c0231786a82a95d26d9f1b711222f353492e2c2c15449a86510d419dc",
    "task/run/runs/pristine/evidence/verifier_adapter.stderr.txt": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "task/run/runs/pristine/evidence/verifier_adapter.stdout.txt": "626966c544d0b3e715755cb152b9aea07405b2908a4e7c03718819ad01330f26",
    "task/run/runs/pristine/evidence/verifier_adapter_result.json": "ebbe4931a206c8cff973427946c2d69eb5899437b22caf1e5c17af0a2318b8b8",
    "task/run/runs/pristine/evidence/verifier_script.returncode.txt": "53c234e5e8472b6ac51c1ae1cab3fe06fad053beb8ebfd8977b010655bfdd3c3",
    "preflight/TASK138_PREFLIGHT.json": "c89d0ca5937b45687a1ad9b776413701d216f1b6caf3bf73d5a38d14277db350",
    "preflight/task_config.json": "69d6125b061a181dff5abbb15d47865cfdf131b130041b420c37c4b6692d2d91",
    "preflight/runtime_bundle/task_config.json": "69d6125b061a181dff5abbb15d47865cfdf131b130041b420c37c4b6692d2d91",
    "preflight/runtime_bundle/TASK137_INDEX135_SEMANTIC_POLICY_V2.json": "a9a83ecbbd2c77a8ea8726be22dfc90519bf70d13c9d887ae8ca7e760246d54f",
    "preflight/runtime_bundle/TASK137_STATIC_COVERAGE_EVIDENCE_V2.json": "c8c586fc58e2b778a3800e86836277c5d1173ecd8f1277a7f7c01a28974460d4",
    "preflight/runtime_bundle/TASK135_INDEX135_FROZEN_POLICY.json": "9c37b41aacac182c962523d2adca7bb2fded14747339d2d1d400ad62605f5c03",
    "preflight/runtime_bundle/TASK135_STATIC_COVERAGE_EVIDENCE.json": "817b6f2b7e3d09d48c64c8b696d8ea9cef8f6ecc6d5dd0e227c199f6337c4b8a",
    "preflight/runtime_bundle/TASK137_SOURCE_HASH_RECHECK.json": "ffbb6b11e443a4f253bf9ae80d32c30fd18c89895a76615e65413b52b6a0a533",
    "preflight/runtime_bundle/TASK137_RUNTIME_SHA256SUMS.txt": "60918fcf21c2b43be7ab8ef4ae02cc99950b9851756ed78eda4604e0b481f974",
    "preflight/task_tests/test_final_state.py": "3d52ff12500f2b928efd07433dc85725b67f645a6609c40b2285a53a78537424",
    "preflight/reference_bundle/solve.sh": "7caf15f46cd584ca3fac038b251d0125b4dfb3922a73877614fbe8573b28f56c",
    "preflight/runtime_bundle/test_initial_state.py": "8dc6b1d9a2a680ff60a918b5b41a5dd7433e91d5db3ff385fd53468795a6cc70",
}


class ReplayBlocked(RuntimeError):
    pass


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ReplayBlocked("a hash-verified JSON evidence file is unreadable") from exc
    if not isinstance(value, dict):
        raise ReplayBlocked("a hash-verified JSON evidence file has an invalid shape")
    return value


def _verify_hashes(task_root: Path, preflight_root: Path) -> dict[str, str]:
    observed: dict[str, str] = {}
    for logical, expected in EXPECTED_SHA256.items():
        namespace, relative = logical.split("/", 1)
        root = task_root if namespace == "task" else preflight_root
        path = root / relative
        if not path.is_file():
            raise ReplayBlocked(f"required evidence file is missing: {logical}")
        observed[logical] = _sha256(path)
        if observed[logical] != expected:
            raise ReplayBlocked(f"evidence SHA256 mismatch: {logical}")
    return observed


def replay(task_root: Path, preflight_root: Path) -> dict[str, Any]:
    if task_root.resolve() != TASK138_ROOT or preflight_root.resolve() != TASK138_PREFLIGHT_ROOT:
        raise ReplayBlocked("replay is restricted to the frozen Task138 evidence roots")
    hashes = _verify_hashes(task_root, preflight_root)
    evidence = task_root / "run/runs/pristine/evidence"
    preflight_doc = _read_json(preflight_root / "TASK138_PREFLIGHT.json")
    config_path = preflight_root / "runtime_bundle/task_config.json"
    config = _read_json(config_path)
    claim = _read_json(task_root / "TASK138_QUALIFICATION_CLAIM.json")
    failure = _read_json(task_root / "TASK138_FAILURE.json")
    terminal = _read_json(task_root / "TASK138_FINAL_CLAIM.json")
    run_started = _read_json(task_root / "run/RUN_STARTED.json")
    adapter = _read_json(evidence / "verifier_adapter_result.json")
    initial_validation = _read_json(evidence / "initial_state.validation.json")
    snapshot = _read_json(evidence / "initial_snapshot.json")

    config_sha = hashes["preflight/runtime_bundle/task_config.json"]
    claim_sha = hashes["task/TASK138_QUALIFICATION_CLAIM.json"]
    if (preflight_doc.get("status") != "TASK138_PREFLIGHT_PASS"
            or preflight_doc.get("code_commit") != TASK138_CODE_COMMIT
            or preflight_doc.get("config_sha256") != config_sha
            or claim.get("status") != "CONSUMED"
            or claim.get("retry_allowed") is not False
            or claim.get("task_id") != "task_000000_77c55706"
            or claim.get("ordered_index") != 135
            or claim.get("code_commit") != TASK138_CODE_COMMIT
            or claim.get("config_sha256") != config_sha
            or claim.get("preflight_sha256") != hashes["preflight/TASK138_PREFLIGHT.json"]):
        raise ReplayBlocked("Task138 preflight or consumed-claim identity is inconsistent")
    if (failure.get("status") != "FAILED / ONE_SHOT_CONSUMED"
            or failure.get("retry_allowed") is not False
            or failure.get("failure_type") != "GateError"
            or failure.get("failure_message_sha256") != "199bfd0b713472d7954098ce3a094676ae07408a7b26f49460cda1f5278b9529"
            or failure.get("run_started_present") is not True
            or failure.get("claim_sha256") != claim_sha
            or terminal.get("status") != "FAILED / ONE_SHOT_CONSUMED"
            or terminal.get("retry_allowed") is not False
            or terminal.get("claim_sha256") != claim_sha
            or terminal.get("failure_sha256") != hashes["task/TASK138_FAILURE.json"]):
        raise ReplayBlocked("Task138 terminal failure receipts do not agree")
    if (run_started.get("claim_sha256") != claim_sha
            or run_started.get("task_id") != claim.get("task_id")
            or run_started.get("ordered_index") != claim.get("ordered_index")):
        raise ReplayBlocked("Task138 RUN_STARTED identity does not match its consumed claim")

    chain = task137_runner._validate_event_chain(task_root / "run/events.jsonl")
    if (chain.get("status") != "PASS" or chain.get("event_count") != 3
            or chain.get("final_event_sha256") != failure.get("last_event_sha256")):
        raise ReplayBlocked("Task138 event journal does not reconcile with the failure receipt")
    event_names = [json.loads(line).get("event") for line in
                   (task_root / "run/events.jsonl").read_text(encoding="utf-8").splitlines() if line]
    if event_names != ["claim_consumed", "run_started", "phase_started"]:
        raise ReplayBlocked("Task138 event sequence differs from the sealed failed run")

    if (adapter.get("schema") != "TASK137_VERIFIER_ADAPTER_RESULT_V1"
            or adapter.get("status") != "INVALID_INITIAL_PATH_STATE"
            or adapter.get("classification") != {
                "reason": "frozen Pristine expectation is unsupported",
                "reward": None,
                "status": "INVALID_INITIAL_PATH_STATE",
            }
            or adapter.get("reward") is not None
            or adapter.get("reward_written") is not False
            or adapter.get("timed_out") is not False
            or adapter.get("phase") != "pristine"
            or adapter.get("pytest_returncode") != 1
            or adapter.get("task_id") != claim.get("task_id")
            or adapter.get("ordered_index") != claim.get("ordered_index")
            or adapter.get("config_sha256") != config_sha
            or adapter.get("test_sha256") != config["verifier"]["sha256"]
            or adapter.get("stdout_sha256") != hashes["task/run/runs/pristine/evidence/verifier.stdout.txt"]
            or adapter.get("stderr_sha256") != hashes["task/run/runs/pristine/evidence/verifier.stderr.txt"]
            or adapter.get("junit_sha256") != hashes["task/run/runs/pristine/evidence/verifier.junit.xml"]
            or adapter.get("call_report_sha256") != hashes["task/run/runs/pristine/evidence/pytest.call_reports.jsonl"]):
        raise ReplayBlocked("Task138 adapter receipt does not bind to the frozen raw outputs")

    if config.get("task_id") != claim["task_id"] or config.get("ordered_index") != 135:
        raise ReplayBlocked("Task138 runtime config is bound to a different task")
    if config.get("semantic_audit", {}).get("policy_sha256") != hashes[
            "preflight/runtime_bundle/TASK137_INDEX135_SEMANTIC_POLICY_V2.json"]:
        raise ReplayBlocked("Task137 V2 policy identity differs from the runtime config")
    if config["semantic_audit"].get("policy_evidence_sha256") != hashes[
            "preflight/runtime_bundle/TASK137_STATIC_COVERAGE_EVIDENCE_V2.json"]:
        raise ReplayBlocked("Task137 V2 evidence identity differs from the runtime config")
    if preflight_doc.get("source_identity", {}).get("tree_sha256") != config["source"]["tree_sha256"]:
        raise ReplayBlocked("Task138 preflight source-tree identity differs from the frozen task config")
    staged = preflight_doc.get("staged_inputs", {})
    staged_paths = staged.get("paths", {})
    if not isinstance(staged_paths, dict):
        raise ReplayBlocked("Task138 staged-input path manifest is malformed")
    for key, inventory_key in (("runtime", "runtime_files_sha256"),
                               ("tests", "test_files_sha256"),
                               ("reference", "reference_files_sha256")):
        path_value = staged_paths.get(key)
        if not isinstance(path_value, str):
            raise ReplayBlocked("Task138 staged-input path is absent")
        staged_path = Path(path_value).resolve()
        if not staged_path.is_relative_to(preflight_root.resolve()):
            raise ReplayBlocked("Task138 staged input resolves outside its frozen preflight root")
        if key == "runtime":
            matches = task137_runner.runtime_bundle_matches(
                staged_path, staged.get(inventory_key, {}), staged.get("runtime_manifest_sha256", ""))
        else:
            matches = task137_runner.file_manifest(staged_path) == staged.get(inventory_key)
        if not matches:
            raise ReplayBlocked("Task138 staged file manifest differs from the sealed preflight")

    source_matches = [path for path in preflight_root.rglob("test_final_state.py")
                      if _sha256(path) == config["verifier"]["sha256"]]
    if len(source_matches) != 1:
        raise ReplayBlocked("frozen Verifier source is missing or not uniquely identified")
    reference_sha = config["reference"]["sha256"]
    reference_matches = [path for path in preflight_root.rglob("solve.sh")
                         if _sha256(path) == reference_sha]
    if len(reference_matches) != 1:
        raise ReplayBlocked("frozen Reference source is missing or not uniquely identified")
    if config["initial_state"]["sha256"] != "8dc6b1d9a2a680ff60a918b5b41a5dd7433e91d5db3ff385fd53468795a6cc70":
        raise ReplayBlocked("frozen initial-state source identity differs")
    initial_matches = [path for path in preflight_root.rglob("test_initial_state.py")
                       if _sha256(path) == config["initial_state"]["sha256"]]
    if len(initial_matches) != 1:
        raise ReplayBlocked("frozen initial-state source is missing or not uniquely identified")

    initial_junit = base_contract.parse_junit_xml(
        (evidence / "initial_state.junit.xml").read_text(encoding="utf-8"))
    initial_stdout = base_contract.parse_console_summary(
        (evidence / "initial_state.stdout.txt").read_text(encoding="utf-8"))
    initial_rc = int((evidence / "initial_state.returncode.txt").read_text(encoding="ascii").strip())
    if (initial_validation.get("status") != "INITIAL_STATE_PASS"
            or initial_rc != 0 or initial_junit["tests"] != 5
            or initial_junit["passed"] != 5 or initial_junit["failures"] != 0
            or initial_junit["errors"] != 0 or initial_junit["skipped"] != 0
            or initial_junit["case_id_sha256"] != sorted(config["initial_state"]["expected_case_id_sha256"])
            or initial_stdout["passed"] != 5 or initial_stdout["failed"] != 0
            or initial_stdout["errors"] != 0 or initial_stdout["skipped"] != 0):
        raise ReplayBlocked("Task138 initial-state proof is incomplete or internally inconsistent")
    path_state = adapter.get("initial_path_state")
    snapshot_path_state = snapshot.get("task_path_state")
    if not isinstance(path_state, dict) or snapshot_path_state != path_state:
        raise ReplayBlocked("Task138 initial snapshot and adapter path-state receipts disagree")

    stdout = (evidence / "verifier.stdout.txt").read_text(encoding="utf-8")
    junit_xml = (evidence / "verifier.junit.xml").read_text(encoding="utf-8")
    call_report = (evidence / "pytest.call_reports.jsonl").read_text(encoding="utf-8")
    pytest_rc = int((evidence / "pytest.returncode.txt").read_text(encoding="ascii").strip())
    verifier_script_rc = int(
        (evidence / "verifier_script.returncode.txt").read_text(encoding="ascii").strip())
    expected_script_rc = 0 if adapter.get("reward_written") is True else 2
    if pytest_rc != adapter["pytest_returncode"] or verifier_script_rc != expected_script_rc:
        raise ReplayBlocked("pytest exit code or adapter process outcome is inconsistent")
    classifier_result = classify_result(
        config=config,
        junit_xml=junit_xml,
        returncode=pytest_rc,
        stdout=stdout,
        phase="pristine",
        call_report_jsonl=call_report,
        path_state=path_state,
        directory_state=path_state.get("directory_state"),
        verifier_source_path=str(source_matches[0]),
        source_frame_path="/tests/test_final_state.py",
    )
    if (classifier_result.get("status") != "VALID_NEGATIVE"
            or classifier_result.get("reward") != "0"
            or len(classifier_result.get("per_case_outcomes", {})) != 5):
        raise ReplayBlocked("production classifier did not accept the historical suite as a source-bound negative")
    policy_cases = config["semantic_audit"]["policy"]["verifier"]["cases"]
    fixed_negative = [case for case in policy_cases
                      if isinstance(case.get("pristine_expectation"), dict)
                      and case["pristine_expectation"].get("mode") == "TASK_NEGATIVE"]
    fixed_pass = [case for case in policy_cases
                  if isinstance(case.get("pristine_expectation"), dict)
                  and case["pristine_expectation"].get("mode") == "PASS"]
    conditional = [case for case in policy_cases
                   if isinstance(case.get("pristine_expectation"), dict)
                   and case["pristine_expectation"].get("mode") == "CONDITIONAL_ON_INITIAL_STATE"]
    if (len(fixed_negative), len(fixed_pass), len(conditional)) != (3, 1, 1):
        raise ReplayBlocked("frozen V2 policy no longer has the audited 3/1/1 expectation split")
    actual_outcomes = classifier_result["per_case_outcomes"]
    for case in policy_cases:
        expected = _expected_pristine(case, path_state["directory_state"])
        expected_record = "FAILED_TASK_NEGATIVE" if expected == "TASK_NEGATIVE" else "PASSED"
        if actual_outcomes.get(case["case_id_sha256"]) != expected_record:
            raise ReplayBlocked("production per-case outcome differs from its frozen V2 expectation")
    if (_expected_pristine(conditional[0], path_state["directory_state"]) != "TASK_NEGATIVE"
            or classifier_result["junit"]["failures"] != 4
            or classifier_result["junit"]["passed"] != 1):
        raise ReplayBlocked("historical directory branch or expected 4-fail/1-pass result differs")
    if ("TASK138_SUMMARY.json" in os.listdir(task_root)
            or any(path.name.lower().startswith("reward") for path in task_root.rglob("*"))):
        raise ReplayBlocked("Task138 contains a reward or success summary that contradicts its sealed failure")
    if _verify_hashes(task_root, preflight_root) != hashes:
        raise ReplayBlocked("Task138 immutable evidence changed during the read-only replay")

    event_ids = sorted(classifier_result["per_case_outcomes"])
    return {
        "schema": "TASK139_TASK138_READONLY_REPLAY_V1",
        "status": "TASK139_HISTORICAL_PRISTINE_REPLAY_PASS",
        "replay_scope": "Task139 engineering replay only; no historical Task138 reward or completion",
        "task138_original_status": "FAILED / ONE_SHOT_CONSUMED",
        "task138_claim_consumed": True,
        "task138_reward_written": False,
        "task138_summary_present": False,
        "task138_modified": False,
        "root_cause": {
            "original_adapter_status": "INVALID_INITIAL_PATH_STATE",
            "original_adapter_reason": "frozen Pristine expectation is unsupported",
            "failure_receipt_type": "GateError",
        },
        "production_classifier": {
            "function": "task137_contract.classify_result",
            "status": classifier_result["status"],
            "reward_interpretation": classifier_result["reward"],
            "junit": {key: classifier_result["junit"][key]
                      for key in ("tests", "passed", "failures", "errors", "skipped")},
            "console": {key: classifier_result["console"][key]
                        for key in ("passed", "failed", "errors", "skipped")},
            "case_outcomes_by_sha256": classifier_result["per_case_outcomes"],
            "case_identity_count": len(event_ids),
            "fixed_output_negative_cases": len(fixed_negative),
            "fixed_pass_cases": len(fixed_pass),
            "conditional_directory_cases": len(conditional),
            "conditional_directory_outcome": "TASK_NEGATIVE",
            "directory_state": classifier_result["directory_state"],
        },
        "initial_state": {
            "status": initial_validation["status"],
            "tests": initial_junit["tests"], "passed": initial_junit["passed"],
            "returncode": initial_rc,
            "directory_state_matches_verifier": True,
        },
        "evidence_integrity": {"status": "PASS", "file_sha256": hashes,
                               "event_count": chain["event_count"],
                               "event_chain_sha256": chain["final_event_sha256"]},
        "formal_claim_created": False,
    }


def _write_exclusive(path: Path, data: bytes) -> None:
    task139_root = TASK139_STATE_ROOT.resolve()
    resolved = path.resolve()
    if not resolved.is_relative_to(task139_root) or task139_root == resolved:
        raise ReplayBlocked("replay result must be written only below the new Task139 state root")
    if not path.parent.is_dir():
        raise ReplayBlocked("Task139 result directory must already exist")
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only replay of sealed Task138 Pristine evidence")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        result = replay(TASK138_ROOT, TASK138_PREFLIGHT_ROOT)
    except Exception as exc:
        result = {
            "schema": "TASK139_TASK138_READONLY_REPLAY_V1",
            "status": "REPLAY_BLOCKED",
            "reason_type": type(exc).__name__,
            "formal_claim_created": False,
            "task138_modified": False,
        }
        status = 1
    else:
        status = 0
    encoded = (json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")
    _write_exclusive(args.output, encoded)
    print(json.dumps({"status": result["status"], "output_sha256": hashlib.sha256(encoded).hexdigest(),
                      "formal_claim_created": False, "task138_modified": False}, sort_keys=True))
    return status


if __name__ == "__main__":
    raise SystemExit(main())

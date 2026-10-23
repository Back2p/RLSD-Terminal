"""Task137 fail-closed contract for source-bound pytest failures."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Mapping

import task132_verifier_contract as base
from task137_policy import (Task137PolicyError, assertion_inventory,
                            observe_pristine_path_state, sha256_file,
                            testcase_function_inventory)
from task137_policy_contract import Task137PolicyError as Task137LineageError, validate_v2_lineage


SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
PHASES = ("pristine", "reference", "reset-01", "reset-02")
CALL_REPORT_SCHEMA = "TASK137_PYTEST_CALL_REPORT_V1"


class Task137ContractError(ValueError):
    pass


def pytest_trace_lineno_to_source_line(lineno: Any) -> int:
    """Convert pytest's zero-based traceback offset to a one-based source line."""
    if type(lineno) is not int or lineno < 0:
        raise Task137ContractError("pytest traceback line offset is invalid")
    return lineno + 1


def _digest(value: Any, label: str) -> None:
    if not isinstance(value, str) or not SHA256_RE.fullmatch(value):
        raise Task137ContractError(f"invalid {label} SHA256")


def _policy(config: Mapping[str, Any]) -> Mapping[str, Any]:
    semantic = config.get("semantic_audit")
    if not isinstance(semantic, Mapping) or not isinstance(semantic.get("policy"), Mapping):
        raise Task137ContractError("Task137 semantic policy is absent")
    return semantic["policy"]


_VALID_DIRECTORY_STATES = {"ABSENT", "PRESENT_WITHOUT_REFERENCE_ARTIFACTS"}
_VALID_PRISTINE_OUTCOMES = {"PASS", "TASK_NEGATIVE"}


def _validate_pristine_expectation(expectation: Any) -> tuple[str, dict[str, str] | None]:
    """Validate the frozen expectation shape and return its fixed mode or branches."""
    if isinstance(expectation, str):
        if expectation in _VALID_PRISTINE_OUTCOMES:
            return expectation, None
        raise Task137ContractError("frozen Pristine expectation string is unsupported")
    if not isinstance(expectation, Mapping):
        raise Task137ContractError("frozen Pristine expectation must be a string or mapping")

    mode = expectation.get("mode")
    keys = set(expectation.keys())
    if isinstance(mode, str) and mode in _VALID_PRISTINE_OUTCOMES:
        if (keys != {"mode", "basis"}
                or not isinstance(expectation.get("basis"), str)
                or not expectation["basis"].strip()):
            raise Task137ContractError("fixed Pristine expectation requires only mode and non-empty basis")
        return mode, None

    if mode != "CONDITIONAL_ON_INITIAL_STATE":
        raise Task137ContractError("frozen Pristine expectation mode is unsupported")
    allowed_keys = {"mode", "branches"}
    if "other_states" in expectation:
        allowed_keys.add("other_states")
        if expectation.get("other_states") != "INVALID":
            raise Task137ContractError("conditional Pristine other_states must be INVALID")
    if keys != allowed_keys:
        raise Task137ContractError("conditional Pristine expectation fields are incomplete or unexpected")

    branches = expectation.get("branches")
    if not isinstance(branches, list) or len(branches) != len(_VALID_DIRECTORY_STATES):
        raise Task137ContractError("conditional Pristine expectation must enumerate both directory states")
    resolved: dict[str, str] = {}
    for branch in branches:
        if not isinstance(branch, Mapping) or set(branch.keys()) != {"condition", "outcome"}:
            raise Task137ContractError("conditional Pristine branch fields are malformed")
        condition = branch.get("condition")
        if not isinstance(condition, Mapping) or set(condition.keys()) != {"policy_directory_state"}:
            raise Task137ContractError("conditional Pristine branch condition is malformed")
        state = condition.get("policy_directory_state")
        outcome = branch.get("outcome")
        if (not isinstance(state, str) or state not in _VALID_DIRECTORY_STATES
                or not isinstance(outcome, str) or outcome not in _VALID_PRISTINE_OUTCOMES):
            raise Task137ContractError("conditional Pristine branch contains an unknown state or outcome")
        if state in resolved:
            raise Task137ContractError("conditional Pristine branches contain a duplicate or conflict")
        resolved[state] = outcome
    if set(resolved) != _VALID_DIRECTORY_STATES:
        raise Task137ContractError("conditional Pristine expectation omits a valid directory state")
    return mode, resolved


def validate_config(config: Mapping[str, Any]) -> None:
    config_schema = config.get("schema")
    if config_schema == "TASK148_TASK_ENV_CONFIG_V1":
        try:
            try:
                import task148_policy
            except ModuleNotFoundError:
                from handoff.task148.runtime import task148_policy
            mounted_root = Path("/task137")
            task148_policy.validate_runtime_config(
                dict(config), mounted_root if (mounted_root / "task_config.json").is_file() else None)
        except (ImportError, ValueError, TypeError, KeyError, OSError) as exc:
            if isinstance(exc, Task137ContractError):
                raise
            raise Task137ContractError("Task148 frozen policy/config validation failed") from exc
        return
    task141 = config_schema == "TASK141_TASK_ENV_CONFIG_V1"
    task142 = config_schema == "TASK142_TASK_ENV_CONFIG_V1"
    if config_schema not in {"TASK137_TASK_ENV_CONFIG_V1", "TASK141_TASK_ENV_CONFIG_V1",
                             "TASK142_TASK_ENV_CONFIG_V1"}:
        raise Task137ContractError("Task137 config schema mismatch")
    synthetic = config.get("synthetic_only") is True
    if (task141 or task142) and synthetic:
        raise Task137ContractError("Task141/142 task config cannot be marked synthetic")
    if task141:
        if (config.get("task_id") != "task_000000_b4502202"
                or type(config.get("ordered_index")) is not int
                or config.get("ordered_index") != 133
                or config.get("task_role") != "PRIMARY_CANDIDATE"
                or config.get("execution_namespace") != "TASK141"):
            raise Task137ContractError("formal config is not frozen Task141 index133")
    if task142:
        if (config.get("task_id") != "task_000000_edfab650"
                or type(config.get("ordered_index")) is not int
                or config.get("ordered_index") != 136
                or config.get("task_role") != "PRIMARY_CANDIDATE"
                or config.get("execution_namespace") != "TASK142"):
            raise Task137ContractError("formal config is not frozen Task142 index136")
    if synthetic:
        if (config.get("task_id") != "synthetic-task137-four-phase"
                or type(config.get("ordered_index")) is not int
                or config.get("ordered_index") != 0
                or config.get("formal_claim_created") is not False):
            raise Task137ContractError("synthetic Task137 identity is invalid")
    elif (not task141 and not task142 and (config.get("task_id") != "task_000000_77c55706"
          or type(config.get("ordered_index")) is not int
          or config.get("ordered_index") != 135
          or config.get("task_role") != "PRIMARY_CANDIDATE")):
        raise Task137ContractError("formal config is not frozen index135")

    for key in ("source", "verifier", "initial_state", "reference", "semantic_audit",
                "container_identity", "build", "reset", "runtime_path_bindings"):
        if not isinstance(config.get(key), Mapping):
            raise Task137ContractError(f"Task137 config omits {key}")
    source, verifier = config["source"], config["verifier"]
    initial, reference, semantic = config["initial_state"], config["reference"], config["semantic_audit"]
    identity, build = config["container_identity"], config["build"]
    for label, value in (("source tree", source.get("tree_sha256")),
                         ("Verifier", verifier.get("sha256")),
                         ("initial-state tests", initial.get("sha256")),
                         ("Reference", reference.get("sha256"))):
        _digest(value, label)
    expected_identity = {
        "uid": 0, "gid": 0, "home": "/home/user", "capabilities": ["DAC_OVERRIDE"],
        "capability_masks": {"CapEff": "0x2", "CapPrm": "0x2",
                             "CapInh": "0x0", "CapBnd": "0x2"},
        "privilege_mode": "container-root-single-capability",
    }
    if synthetic and config.get("execution_namespace") == "TASK142":
        expected_identity = {
            "uid": 1002, "gid": 1002, "home": "/home/user", "capabilities": [],
            "capability_masks": {"CapEff": "0x0", "CapPrm": "0x0",
                                 "CapInh": "0x0", "CapBnd": "0x0"},
            "privilege_mode": "unprivileged-nonroot-no-capabilities",
        }
    if synthetic and config.get("execution_namespace") in {"TASK148", "TASK149"}:
        zero_caps = {"CapEff": "0x0", "CapPrm": "0x0",
                     "CapInh": "0x0", "CapBnd": "0x0"}
        if (not isinstance(identity, Mapping) or type(identity.get("uid")) is not int
                or identity["uid"] < 0 or type(identity.get("gid")) is not int
                or identity["gid"] < 0 or identity.get("home") != "/home/user"
                or identity.get("capabilities") != []
                or identity.get("capability_masks") != zero_caps
                or identity.get("privilege_mode") != "container-default-no-capabilities"):
            raise Task137ContractError(
                "synthetic Task148/149 identity must preserve the capability-free production contract"
            )
        expected_identity = {
            "uid": identity["uid"], "gid": identity["gid"], "home": "/home/user",
            "capabilities": [], "capability_masks": zero_caps,
            "privilege_mode": "container-default-no-capabilities",
        }
    if task142:
        expected_identity = {
            "uid": 1002, "gid": 1002, "home": "/home/user", "capabilities": [],
            "capability_masks": {"CapEff": "0x0", "CapPrm": "0x0",
                                 "CapInh": "0x0", "CapBnd": "0x0"},
            "privilege_mode": "unprivileged-nonroot-no-capabilities",
        }
    if identity != expected_identity:
        raise Task137ContractError("container identity differs from its frozen restricted capability contract")
    if build.get("platform") != "linux/amd64" or build.get("container_python_version_prefix") != "3.10.":
        raise Task137ContractError("Task137 build/runtime identity is incomplete")
    if not isinstance(build.get("required_debian_packages"), list) or not build["required_debian_packages"]:
        raise Task137ContractError("Task137 package inventory is missing")
    if config["reset"].get("fresh_instances") != 2:
        raise Task137ContractError("Task137 requires two independent Reset instances")

    expected_ids = verifier.get("expected_case_id_sha256")
    count = verifier.get("expected_case_count")
    if (type(count) is not int or count < 1 or not isinstance(expected_ids, list)
            or len(expected_ids) != count or len(set(expected_ids)) != count
            or any(not isinstance(item, str) or not SHA256_RE.fullmatch(item) for item in expected_ids)):
        raise Task137ContractError("Task137 Verifier testcase identities are incomplete")
    initial_ids = initial.get("expected_case_id_sha256")
    initial_count = initial.get("expected_case_count")
    if (type(initial_count) is not int or not isinstance(initial_ids, list)
            or len(initial_ids) != initial_count or len(set(initial_ids)) != initial_count
            or any(not isinstance(item, str) or not SHA256_RE.fullmatch(item) for item in initial_ids)):
        raise Task137ContractError("Task137 initial-state testcase identities are incomplete")

    policy = _policy(config)
    if synthetic:
        if policy.get("schema") != "TASK137_SYNTHETIC_POLICY_V1":
            raise Task137ContractError("synthetic policy namespace is invalid")
        cases = policy.get("verifier_cases")
        if not isinstance(cases, list) or {x.get("case_id_sha256") for x in cases} != set(expected_ids):
            raise Task137ContractError("synthetic policy does not enumerate its exact testcases")
        for case in cases:
            try:
                _validate_pristine_expectation(case.get("pristine_expectation"))
            except Task137ContractError as exc:
                raise Task137ContractError("synthetic case expectation is invalid") from exc
            _digest(case.get("case_id_sha256"), "synthetic testcase")
            if not isinstance(case.get("assertion_sites"), list):
                raise Task137ContractError("synthetic assertion inventory is missing")
            if (not isinstance(case.get("test_function"), str)
                    or not case["test_function"].startswith("test_")):
                raise Task137ContractError("synthetic testcase function identity is missing")
            for site in case["assertion_sites"]:
                if (not isinstance(site, Mapping) or type(site.get("line")) is not int
                        or site["line"] < 1):
                    raise Task137ContractError("synthetic assertion site is malformed")
                _digest(site.get("sha256"), "synthetic assertion site")
            if not isinstance(case.get("allowed_failure_modes"), list):
                raise Task137ContractError("synthetic failure-mode inventory is missing")
    elif task141:
        semantic = config["semantic_audit"]
        evidence = semantic.get("policy_evidence")
        if not isinstance(evidence, Mapping):
            raise Task137ContractError("Task141 static policy evidence is absent")
        try:
            import task141_policy
            task141_policy.validate_policy_structure(policy, evidence, config)
        except (ImportError, ValueError, TypeError, KeyError) as exc:
            raise Task137ContractError("Task141 frozen semantic policy is invalid") from exc
    elif task142:
        semantic = config["semantic_audit"]
        evidence = semantic.get("policy_evidence")
        if not isinstance(evidence, Mapping):
            raise Task137ContractError("Task142 static policy evidence is absent")
        try:
            import task142_policy
            task142_policy.validate_policy_structure(policy, evidence, config)
        except (ImportError, ValueError, TypeError, KeyError) as exc:
            raise Task137ContractError("Task142 frozen semantic policy is invalid") from exc
    else:
        policy_evidence = semantic.get("policy_evidence")
        policy_v1 = semantic.get("policy_v1")
        evidence_v1 = semantic.get("policy_evidence_v1")
        source_recheck = semantic.get("source_recheck")
        if not all(isinstance(item, Mapping) for item in
                   (policy_evidence, policy_v1, evidence_v1, source_recheck)):
            raise Task137ContractError("Task137 versioned policy lineage evidence is absent")
        try:
            validate_v2_lineage(
                policy_v1=policy_v1, evidence_v1=evidence_v1,
                policy_v2=policy, evidence_v2=policy_evidence,
                source_recheck=source_recheck,
                policy_v1_sha256=semantic.get("policy_v1_sha256"),
                evidence_v1_sha256=semantic.get("policy_evidence_v1_sha256"),
                source_recheck_sha256=semantic.get("source_recheck_sha256"),
                source_recheck_code_sha256=semantic.get("source_recheck_code_sha256"),
            )
        except Task137LineageError as exc:
            raise Task137ContractError("Task135 V1 to Task137 V2 lineage validation failed") from exc
        verifier_cases = policy["verifier"]["cases"]
        if (policy.get("task_id") != config["task_id"]
                or policy.get("ordered_index") != config["ordered_index"]
                or policy.get("source_tree_sha256") != source.get("tree_sha256")
                or policy["verifier"].get("sha256") != verifier.get("sha256")
                or policy["verifier"].get("expected_case_count") != count
                or sorted(item["case_id_sha256"] for item in verifier_cases) != sorted(expected_ids)
                or policy["initial_state"].get("sha256") != initial.get("sha256")
                or policy["reference"].get("sha256") != reference.get("sha256")):
            raise Task137ContractError("Task135 policy identities differ from Task137 config")
        _digest(semantic.get("policy_sha256"), "Task137 V2 policy")
        _digest(semantic.get("policy_evidence_sha256"), "Task137 V2 policy evidence")
        _digest(semantic.get("policy_v1_sha256"), "Task135 V1 policy")
        _digest(semantic.get("policy_evidence_v1_sha256"), "Task135 V1 policy evidence")
        _digest(semantic.get("source_recheck_sha256"), "Task137 source recheck")
        _digest(semantic.get("source_recheck_code_sha256"), "Task137 source checker")
        if semantic.get("policy_source") != "Task137 V2 corrected source-bound policy with Task135 V1 lineage":
            raise Task137ContractError("Task137 is not using the versioned corrected policy")
        if config.get("runtime_verifier_source_path") != "/tests/test_final_state.py":
            raise Task137ContractError("Task137 mounted Verifier source path is not fixed")

    path_bindings = config["runtime_path_bindings"]
    required = (set(policy["reference"]["created_file_path_sha256"])
                | set(policy["reference"]["created_directory_path_sha256"]))
    if task141:
        required |= set(policy["initial_state"]["required_present_directory_path_sha256"])
    if task142:
        required |= set(policy["reference"]["modified_file_path_sha256"])
        required |= set(policy["initial_state"]["required_present_directory_path_sha256"])
        required |= set(policy["initial_state"]["required_present_file_path_sha256"])
    if set(path_bindings) != required:
        raise Task137ContractError("runtime path bindings do not exactly cover frozen outputs")
    values = list(path_bindings.values())
    allowed_prefix = "/tmp/task137-synthetic-" if synthetic else "/home/user/"
    if (len(set(values)) != len(values)
            or any(not isinstance(path, str) or not path.startswith(allowed_prefix)
                   for path in values)):
        raise Task137ContractError("runtime task-output paths are duplicate or outside the task home")
    for key in required:
        _digest(key, "runtime path binding")


def classify_initial_state(*, config: Mapping[str, Any], junit_xml: str | None,
                           returncode: int, stdout: str) -> dict[str, Any]:
    validate_config(config)
    if junit_xml is None:
        return {"status": "INVALID_XML_MISSING", "reason": "initial-state JUnit XML missing"}
    try:
        junit = base.parse_junit_xml(junit_xml)
        console = base.parse_console_summary(stdout)
    except base.VerifierContractError as exc:
        return {"status": "INVALID_INITIAL_STATE_RESULT", "reason": str(exc)}
    expected = config["initial_state"]
    passed = (
        junit["tests"] == expected["expected_case_count"]
        and junit["unique_testcases"] == expected["expected_case_count"]
        and junit["case_id_sha256"] == sorted(expected["expected_case_id_sha256"])
        and junit["passed"] == expected["expected_case_count"]
        and not junit["failures"] and not junit["errors"] and not junit["skipped"]
        and console["passed"] == expected["expected_case_count"]
        and not console["failed"] and not console["errors"] and not console["skipped"]
        and not console["xfailed"] and not console["xpassed"] and returncode == 0
    )
    return {"status": "INITIAL_STATE_PASS" if passed else "INVALID_INITIAL_STATE_RESULT",
            "junit": junit, "console": console, "returncode": returncode}


def _call_records(text: str | None) -> dict[str, dict[str, Any]]:
    if text is None:
        raise Task137ContractError("structured pytest call-report file is missing")
    records: dict[str, dict[str, Any]] = {}
    for line in text.splitlines():
        if not line:
            raise Task137ContractError("structured pytest call-report contains an empty record")
        try:
            item = json.loads(line)
        except json.JSONDecodeError as exc:
            raise Task137ContractError("structured pytest call-report JSON is invalid") from exc
        if not isinstance(item, dict) or item.get("schema") != CALL_REPORT_SCHEMA:
            raise Task137ContractError("structured pytest call-report schema is invalid")
        case_id = item.get("case_id_sha256")
        if not isinstance(case_id, str) or not SHA256_RE.fullmatch(case_id) or case_id in records:
            raise Task137ContractError("structured pytest call-report testcase identity is invalid")
        identity = item.get("case_identity")
        if (not isinstance(identity, str) or hashlib_sha256(identity) != case_id
                or item.get("test_function") != identity.rsplit("::", 1)[-1]
                or item.get("when") != "call"
                or item.get("outcome") not in {"passed", "failed"}):
            raise Task137ContractError("structured pytest call-report identity or outcome is invalid")
        frames = item.get("source_frames")
        if not isinstance(frames, list):
            raise Task137ContractError("structured pytest call-report frames are malformed")
        if item["outcome"] == "passed":
            if item.get("exception_type") is not None or frames:
                raise Task137ContractError("passing pytest call-report contains exception evidence")
        elif (not isinstance(item.get("exception_type"), str) or not item["exception_type"]
              or not frames):
            raise Task137ContractError("failed pytest call-report omits exception evidence")
        records[case_id] = item
    return records


def hashlib_sha256(value: str) -> str:
    import hashlib
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _expected_pristine(case: Mapping[str, Any], directory_state: str) -> str:
    expectation = case.get("pristine_expectation")
    mode, branches = _validate_pristine_expectation(expectation)
    if mode in _VALID_PRISTINE_OUTCOMES:
        return mode
    if directory_state not in _VALID_DIRECTORY_STATES:
        raise Task137ContractError("observed initial directory state is not permitted")
    if branches is None or directory_state not in branches:
        raise Task137ContractError("observed initial directory state has no frozen branch")
    return branches[directory_state]


def _failure_matches(*, record: Mapping[str, Any], case: Mapping[str, Any],
                     assertion_hashes: Mapping[int, str], test_source_path: str,
                     expected_function: str) -> bool:
    if record.get("when") != "call" or record.get("outcome") != "failed":
        return False
    if (record.get("test_function") != expected_function
            or record.get("case_identity", "").rsplit("::", 1)[-1] != expected_function):
        return False
    frames = record.get("source_frames")
    if not isinstance(frames, list):
        return False
    exception_type = record.get("exception_type")
    if exception_type == "FileNotFoundError":
        # Task141's two missing-output reads are the only non-AssertionError
        # negative paths accepted. Bind the traceback frame and the exact
        # frozen read call; the caller/testcase identity is checked above.
        for mode in case.get("allowed_failure_modes", []):
            if mode.get("exception_type") != "FileNotFoundError":
                continue
            line = mode.get("frame_line")
            function = mode.get("frame_function")
            access_line = mode.get("access_line", line)
            if (type(line) is not int or not isinstance(function, str)
                    or mode.get("trigger_path_sha256") not in case.get("task_output_path_sha256", [])):
                continue
            matching_frames = [frame for frame in frames if isinstance(frame, Mapping)
                               and frame.get("filename") == test_source_path
                               and frame.get("lineno") == line
                               and frame.get("function") == function]
            accesses = [access for access in case.get("file_accesses", [])
                        if isinstance(access, Mapping)
                        and access.get("line") == access_line
                        and access.get("operation") == mode.get("access_operation")
                        and access.get("function") == mode.get("access_function")
                        and access.get("call_sha256") == mode.get("access_call_sha256")
                        and access.get("path_sha256") == mode.get("trigger_path_sha256")]
            if len(matching_frames) == 1 and len(accesses) == 1:
                return True
        return False
    if exception_type != "AssertionError":
        return False
    relevant = [frame for frame in frames if isinstance(frame, Mapping)
                and frame.get("filename") == test_source_path]
    if len(relevant) != 1:
        return False
    frame = relevant[0]
    line = frame.get("lineno")
    if type(line) is not int or frame.get("function") != expected_function:
        return False
    observed_assertion = assertion_hashes.get(line)
    if observed_assertion is None:
        return False
    for mode in case.get("allowed_failure_modes", []):
        trigger_path = mode.get("trigger_path_sha256")
        access_line = mode.get("access_line", line)
        source_paths = {
            access.get("path_sha256")
            for access in case.get("file_accesses", [])
            if isinstance(access, Mapping) and access.get("line") == access_line
        }
        exact_access = True
        if "access_line" in mode:
            exact_access = sum(
                1 for access in case.get("file_accesses", [])
                if isinstance(access, Mapping)
                and access.get("line") == access_line
                and access.get("operation") == mode.get("access_operation")
                and access.get("function") == mode.get("access_function")
                and access.get("call_sha256") == mode.get("access_call_sha256")
                and access.get("path_sha256") == trigger_path
            ) == 1
        if (mode.get("exception_type") == "AssertionError"
                and mode.get("line") == line
                and mode.get("assertion_sha256") == observed_assertion
                and trigger_path in case.get("task_output_path_sha256", [])
                and trigger_path in source_paths and exact_access):
            return True
    return False


def classify_result(*, config: Mapping[str, Any], junit_xml: str | None, returncode: int,
                    stdout: str, phase: str, call_report_jsonl: str | None = None,
                    directory_state: str | None = None,
                    path_state: Mapping[str, Any] | None = None,
                    verifier_source_path: str = "/tests/test_final_state.py",
                    source_frame_path: str | None = None) -> dict[str, Any]:
    """Classify only exact, source-bound test outcomes; failures fail closed."""
    if config.get("schema") == "TASK148_TASK_ENV_CONFIG_V1":
        try:
            try:
                from task148_contract import classify_result as classify_task148
            except ModuleNotFoundError:
                from handoff.task148.runtime.task148_contract import classify_result as classify_task148
            semantic = config["semantic_audit"]
            return classify_task148(
                policy=semantic["policy"], evidence=semantic["evidence"],
                junit_xml=junit_xml, stdout=stdout, returncode=returncode,
                phase=phase, call_report_jsonl=call_report_jsonl,
                source_path=Path(verifier_source_path), directory_state=directory_state,
                path_state=path_state,
            )
        except (ImportError, KeyError, TypeError, ValueError, OSError) as exc:
            return {"status": "INVALID_TASK148_CONTRACT", "reason": str(exc), "reward": None}
    try:
        validate_config(config)
    except (Task137ContractError, Task137PolicyError) as exc:
        return {"status": "INVALID_CONFIG", "reason": str(exc), "reward": None}
    if phase not in {"pristine", "reference"}:
        return {"status": "INVALID_PHASE", "reason": "unsupported verifier phase", "reward": None}
    if junit_xml is None:
        return {"status": "INVALID_XML_MISSING", "reason": "JUnit XML is missing", "reward": None}
    try:
        junit = base.parse_junit_xml(junit_xml)
        console = base.parse_console_summary(stdout)
        call_records = _call_records(call_report_jsonl)
    except (base.VerifierContractError, Task137ContractError) as exc:
        return {"status": "INVALID_STRUCTURED_RESULT", "reason": str(exc), "reward": None}

    console_counts = {"passed": console["passed"], "failures": console["failed"],
                      "errors": console["errors"], "skipped": console["skipped"]}
    junit_counts = {key: junit[key] for key in console_counts}
    expected_ids = sorted(config["verifier"]["expected_case_id_sha256"])
    if console_counts != junit_counts:
        return {"status": "INVALID_RESULT_MISMATCH", "reason": "console and JUnit counters differ", "reward": None}
    if (junit["tests"] != config["verifier"]["expected_case_count"]
            or junit["unique_testcases"] != config["verifier"]["expected_case_count"]
            or junit["case_id_sha256"] != expected_ids or not junit["identity_complete"]
            or set(call_records) != set(expected_ids)):
        return {"status": "INVALID_TEST_IDENTITY_OR_COUNT", "reason": "JUnit/call-report testcase inventory differs", "reward": None}
    if (junit["errors"] or junit["skipped"] or console["xfailed"] or console["xpassed"]
            or returncode not in {0, 1}):
        return {"status": "INVALID_EXECUTION_ERROR_OR_SKIP", "reason": "pytest execution error, skip, xfail or xpass", "reward": None}

    try:
        if sha256_file(Path(verifier_source_path)) != config["verifier"]["sha256"]:
            return {"status": "INVALID_VERIFIER_SOURCE", "reason": "mounted Verifier source SHA differs from frozen config", "reward": None}
    except (OSError, KeyError, Task137PolicyError) as exc:
        return {"status": "INVALID_VERIFIER_SOURCE", "reason": str(exc), "reward": None}

    policy = _policy(config)
    if config.get("synthetic_only") is True:
        cases_list = policy["verifier_cases"]
    else:
        cases_list = policy["verifier"]["cases"]
    cases = {case["case_id_sha256"]: case for case in cases_list}
    failed_ids = set(item["case_id_sha256"] for item in junit["failure_records"])
    if len(failed_ids) != junit["failures"]:
        return {"status": "INVALID_FAILURE_IDENTITY", "reason": "JUnit failure identity is duplicated or missing", "reward": None}
    try:
        expected_functions = testcase_function_inventory(Path(verifier_source_path))
    except (OSError, SyntaxError, Task137PolicyError) as exc:
        return {"status": "INVALID_ASSERTION_INVENTORY", "reason": str(exc), "reward": None}
    if (set(expected_functions) != set(expected_ids)
            or any(call_records[case_id].get("test_function") != expected_functions[case_id]
                   for case_id in expected_ids)):
        return {"status": "INVALID_CALL_REPORT_IDENTITY",
                "reason": "pytest call report function identity differs from mounted source", "reward": None}

    if phase == "reference":
        if (junit["passed"] == config["verifier"]["expected_case_count"] and not failed_ids
                and returncode == 0 and console["passed"] == config["verifier"]["expected_case_count"]
                and all(item.get("outcome") == "passed" and item.get("when") == "call"
                        for item in call_records.values())):
            return {"status": "VALID_POSITIVE", "reason": "all frozen Verifier cases passed",
                    "reward": "1", "junit": junit, "console": console}
        return {"status": "INVALID_REFERENCE_NOT_ALL_PASS", "reason": "Reference did not pass every frozen case", "reward": None,
                "junit": junit, "console": console}
    failure_by_id = {item["case_id_sha256"]: item for item in junit["failure_records"]}
    for case_id, record in call_records.items():
        expected_outcome = "failed" if case_id in failed_ids else "passed"
        if record.get("outcome") != expected_outcome:
            return {"status": "INVALID_CALL_REPORT_MISMATCH",
                    "reason": "pytest call report outcome differs from JUnit testcase outcome", "reward": None}
        if case_id in failed_ids:
            junit_exception = failure_by_id[case_id].get("exception_type")
            if junit_exception is not None and junit_exception != record.get("exception_type"):
                return {"status": "INVALID_CALL_REPORT_MISMATCH",
                        "reason": "pytest call report exception type differs from JUnit", "reward": None}
    if path_state is not None or directory_state is not None:
        if path_state is None:
            return {"status": "INVALID_INITIAL_PATH_STATE",
                    "reason": "host-side Pristine classification requires the complete path-state receipt", "reward": None}
        policy_initial = policy.get("initial_state", {})
        policy_reference = policy.get("reference", {})
        expected_outputs = set(policy_reference.get("created_file_path_sha256", []))
        output_states = path_state.get("output_states")
        observed_state = path_state.get("directory_state")
        permitted_states = policy_initial.get("policy_directory_valid_states",
                            ["ABSENT", "PRESENT_WITHOUT_REFERENCE_ARTIFACTS"])
        if config.get("schema") == "TASK142_TASK_ENV_CONFIG_V1":
            try:
                import task142_policy
                path_state_invalid = not task142_policy.validate_path_state(path_state, policy)
            except (ImportError, AttributeError, TypeError, ValueError):
                path_state_invalid = True
        elif config.get("schema") == "TASK141_TASK_ENV_CONFIG_V1":
            expected_dirs = set(policy_reference.get("created_directory_path_sha256", []))
            expected_required = set(policy_initial.get("required_present_directory_path_sha256", []))
            dir_states = path_state.get("created_directory_states")
            required_states = path_state.get("required_directory_states")
            path_state_invalid = (
                not isinstance(output_states, Mapping)
                or set(output_states) != expected_outputs
                or any(value != "ABSENT" for value in output_states.values())
                or not isinstance(dir_states, Mapping) or set(dir_states) != expected_dirs
                or any(value != "ABSENT" for value in dir_states.values())
                or not isinstance(required_states, Mapping) or set(required_states) != expected_required
                or any(value != "PRESENT" for value in required_states.values())
                or observed_state != "PRESENT_WITHOUT_REFERENCE_ARTIFACTS"
            )
        else:
            path_state_invalid = (
                not isinstance(output_states, Mapping)
                or set(output_states) != expected_outputs
                or any(value != "ABSENT" for value in output_states.values())
                or observed_state not in permitted_states
            )
        if (path_state.get("status") != "PASS" or path_state_invalid
                or (directory_state is not None and observed_state != directory_state)):
            return {"status": "INVALID_INITIAL_PATH_STATE",
                    "reason": "path-state receipt does not match the frozen clean-state contract", "reward": None}
        path_snapshot = dict(path_state)
    else:
        try:
            path_snapshot = observe_pristine_path_state(config)
        except (OSError, KeyError, Task137PolicyError) as exc:
            return {"status": "INVALID_INITIAL_PATH_STATE", "reason": str(exc), "reward": None}
        observed_state = path_snapshot.get("directory_state")
        if path_snapshot.get("status") != "PASS":
            return {"status": "INVALID_INITIAL_PATH_STATE", "reason": "task output or directory state is invalid", "reward": None}
        if config.get("synthetic_only") is True and observed_state not in {"ABSENT", "PRESENT_WITHOUT_REFERENCE_ARTIFACTS"}:
            return {"status": "INVALID_INITIAL_PATH_STATE", "reason": "synthetic initial directory state is invalid", "reward": None}

    expected_outcomes: dict[str, str] = {}
    try:
        for case_id, case in cases.items():
            expected_outcomes[case_id] = _expected_pristine(case, str(observed_state))
    except Task137ContractError as exc:
        return {"status": "INVALID_INITIAL_PATH_STATE", "reason": str(exc), "reward": None}
    expected_failed_ids = {case_id for case_id, value in expected_outcomes.items() if value == "TASK_NEGATIVE"}
    if not expected_failed_ids or failed_ids != expected_failed_ids or returncode != 1:
        return {"status": "INVALID_PRISTINE_CASE_OUTCOME", "reason": "observed failures differ from frozen Pristine branch", "reward": None,
                "junit": junit, "console": console, "directory_state": observed_state}

    try:
        inventory = assertion_inventory_from_config(config, verifier_source_path)
    except (Task137ContractError, Task137PolicyError, OSError, SyntaxError) as exc:
        return {"status": "INVALID_ASSERTION_INVENTORY", "reason": str(exc), "reward": None}
    expected_frame_path = source_frame_path or config.get("runtime_verifier_source_path")
    if not isinstance(expected_frame_path, str) or not expected_frame_path.startswith("/"):
        return {"status": "INVALID_ASSERTION_INVENTORY",
                "reason": "pytest source-frame path is not a frozen absolute path", "reward": None}
    for case_id in expected_failed_ids:
        record = call_records.get(case_id, {})
        if not _failure_matches(record=record, case=cases[case_id],
                                assertion_hashes=inventory.get(case_id, {}),
                                test_source_path=expected_frame_path,
                                expected_function=expected_functions[case_id]):
            return {"status": "INVALID_UNEXPECTED_FAILURE_SEMANTICS",
                    "reason": "failure is not bound to an approved frozen assertion frame", "reward": None,
                    "junit": junit, "console": console, "directory_state": observed_state}
    for case_id in set(expected_ids) - expected_failed_ids:
        if call_records[case_id].get("outcome") != "passed":
            return {"status": "INVALID_UNEXPECTED_CASE_FAILURE", "reason": "expected passing case did not pass", "reward": None}
    return {"status": "VALID_NEGATIVE", "reason": "complete suite matches exact source-bound Pristine policy",
            "reward": "0", "junit": junit, "console": console,
            "directory_state": observed_state,
            "initial_path_state": path_snapshot,
            "per_case_outcomes": {case_id: ("FAILED_TASK_NEGATIVE" if case_id in expected_failed_ids else "PASSED")
                                  for case_id in expected_ids}}


def assertion_inventory_from_config(config: Mapping[str, Any],
                                    source_path: str | Path | None = None) -> dict[str, dict[int, str]]:
    """Use raw mounted source when available; synthetic policy carries its AST inventory."""
    if config.get("synthetic_only") is True:
        result = {}
        for case in _policy(config)["verifier_cases"]:
            result[case["case_id_sha256"]] = {
                item["line"]: item["sha256"] for item in case.get("assertion_sites", [])
            }
        return result
    selected = source_path if source_path is not None else config.get("runtime_verifier_source_path")
    if not isinstance(selected, (str, Path)):
        raise Task137ContractError("runtime Verifier source path is absent")
    return assertion_inventory(Path(selected))

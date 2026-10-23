"""HMAC-authenticated receipt adapter for the frozen Task145 96-key contract.

No model, environment, Verifier, or GPU is launched here. CPU fixtures use a
separate trust domain and therefore cannot be labelled as observed evidence.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
from collections import Counter
from pathlib import Path, PurePosixPath
from typing import Any, Mapping, Sequence

from handoff.task145.runtime import task145_eval_contract as task145

RECEIPT_SCHEMA = "TASK146_STAGE_RECEIPT_V1"
BUNDLE_SCHEMA = "TASK146_SLOT_EVIDENCE_BUNDLE_V1"
RUN_SCHEMA = "TASK146_AUTHENTICATED_EVAL_RUN_V1"
REGISTRY_SCHEMA = "TASK146_ENVIRONMENT_REGISTRY_V1"
GENESIS = "0" * 64
HEX64 = re.compile(r"^[0-9a-f]{64}$")
IMAGE_ID = re.compile(r"^sha256:[0-9a-f]{64}$")
MAX_REQUESTS_PER_SLOT = 8
BOOTSTRAP_REPLICATES = 10_000
BOOTSTRAP_SEED = 20261023
MIN_TASK_CLUSTERS_FOR_CI = 10

STAGE_PRODUCERS = {
    "GENERATION": "generator",
    "INTERACTION": "interaction_recorder",
    "ENVIRONMENT": "environment_adapter",
    "VERIFIER": "verifier",
    "PARSER": "parser",
    "FAILURE": "execution_controller",
    "CLOSEOUT": "evaluation_orchestrator",
}
TERMINAL_STATUSES = {"TASK_SUCCESS", "TASK_FAILURE"}


class Task146ReceiptError(ValueError):
    """A receipt is unauthenticated, inconsistent, or incomplete."""


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical_sha256(value: Any) -> str:
    return sha256_bytes(canonical_bytes(value))


def signed_receipt_digest(receipt: Mapping[str, Any]) -> str:
    return canonical_sha256(dict(receipt))


def issue_receipt(payload: Mapping[str, Any], *, producer: str, key_id: str, secret: bytes) -> dict[str, Any]:
    """Signing primitive for trusted producers and explicitly synthetic fixtures."""
    unsigned = {"schema": RECEIPT_SCHEMA, "producer": producer, "key_id": key_id, "payload": dict(payload)}
    signature = hmac.new(secret, canonical_bytes(unsigned), hashlib.sha256).hexdigest()
    return {**unsigned, "signature_hmac_sha256": signature}


def issue_environment_registry(entries: Mapping[str, Mapping[str, Any]], *, key_id: str, secret: bytes) -> dict[str, Any]:
    unsigned = {
        "schema": REGISTRY_SCHEMA,
        "producer": "environment_authority",
        "key_id": key_id,
        "payload": {"entries": {key: dict(value) for key, value in entries.items()}},
    }
    signature = hmac.new(secret, canonical_bytes(unsigned), hashlib.sha256).hexdigest()
    return {**unsigned, "signature_hmac_sha256": signature}


def _key_record(trusted_keys: Mapping[str, Mapping[str, Any]], key_id: Any) -> Mapping[str, Any]:
    record = trusted_keys.get(key_id) if isinstance(key_id, str) else None
    if not isinstance(record, Mapping):
        raise Task146ReceiptError("receipt uses an untrusted key_id")
    if not isinstance(record.get("secret"), bytes) or not record["secret"]:
        raise Task146ReceiptError("trusted key has no secret material")
    if not isinstance(record.get("producers"), (tuple, list, set)) or not record["producers"]:
        raise Task146ReceiptError("trusted key producer allowlist is invalid")
    if record.get("trust_domain") not in {"PRODUCTION", "FIXTURE_ONLY"}:
        raise Task146ReceiptError("trusted key trust_domain is invalid")
    return record


def _verify_signed(
    receipt: Any, *, trusted_keys: Mapping[str, Mapping[str, Any]],
    expected_producer: str | None = None, schema: str = RECEIPT_SCHEMA,
) -> tuple[dict[str, Any], str, str]:
    fields = {"schema", "producer", "key_id", "payload", "signature_hmac_sha256"}
    if not isinstance(receipt, dict) or set(receipt) != fields:
        raise Task146ReceiptError("signed receipt envelope fields are invalid")
    producer, key_id = receipt.get("producer"), receipt.get("key_id")
    record = _key_record(trusted_keys, key_id)
    if receipt.get("schema") != schema:
        raise Task146ReceiptError("signed receipt schema mismatch")
    if expected_producer is not None and producer != expected_producer:
        raise Task146ReceiptError("receipt producer does not match its stage")
    if producer not in record["producers"]:
        raise Task146ReceiptError("key is not authorized for receipt producer")
    payload = receipt.get("payload")
    if not isinstance(payload, dict):
        raise Task146ReceiptError("receipt payload must be an object")
    unsigned = {key: receipt[key] for key in ("schema", "producer", "key_id", "payload")}
    expected = hmac.new(record["secret"], canonical_bytes(unsigned), hashlib.sha256).hexdigest()
    if not isinstance(receipt.get("signature_hmac_sha256"), str) or not hmac.compare_digest(
        expected, receipt["signature_hmac_sha256"]
    ):
        raise Task146ReceiptError("receipt HMAC authentication failed")
    return payload, signed_receipt_digest(receipt), str(record["trust_domain"])


def _keyset_sha256(trusted_keys: Mapping[str, Mapping[str, Any]]) -> str:
    public = []
    for key_id, record in sorted(trusted_keys.items()):
        _key_record(trusted_keys, key_id)
        public.append({
            "key_id": key_id, "producers": sorted(record["producers"]),
            "trust_domain": record["trust_domain"],
        })
    return canonical_sha256(public)


def _is_hex64(value: Any) -> bool:
    return isinstance(value, str) and HEX64.fullmatch(value) is not None


def _safe_artifact(root: Path, ref: Any) -> tuple[bytes, str]:
    if not isinstance(ref, dict) or set(ref) != {"path", "sha256"}:
        raise Task146ReceiptError("artifact reference shape is invalid")
    rel = ref.get("path")
    if not isinstance(rel, str) or not rel or "\\" in rel:
        raise Task146ReceiptError("artifact path is invalid")
    posix = PurePosixPath(rel)
    if posix.is_absolute() or ".." in posix.parts or not _is_hex64(ref.get("sha256")):
        raise Task146ReceiptError("artifact path or SHA256 is invalid")
    if root.is_symlink() or not root.is_dir():
        raise Task146ReceiptError("evidence root must be a real directory")
    base = root.resolve(strict=True)
    path = root.joinpath(*posix.parts)
    cursor = path
    while cursor != root:
        if cursor.is_symlink():
            raise Task146ReceiptError("artifact path contains a symlink")
        cursor = cursor.parent
    try:
        resolved = path.resolve(strict=True)
        resolved.relative_to(base)
    except (OSError, ValueError) as exc:
        raise Task146ReceiptError("artifact is absent or escapes evidence root") from exc
    if not resolved.is_file():
        raise Task146ReceiptError("artifact is not a regular file")
    raw = resolved.read_bytes()
    if sha256_bytes(raw) != ref["sha256"]:
        raise Task146ReceiptError("artifact SHA256 mismatch")
    return raw, ref["sha256"]


def _expected_task_source_shas(contract: Mapping[str, Any]) -> dict[str, str]:
    root = Path(task145.__file__).resolve().parents[3]
    manifest = task145._read_json(
        root / "handoff/task122/TASK122_FROZEN_EVAL_MANIFEST.json",
        task145.EXPECTED_MANIFEST_SHA256, "Task122 manifest",
    )
    result = {}
    for row in manifest["candidates"]:
        source_sha = row.get("environment_source", {}).get("source_tree_sha256_expected")
        if row.get("task_id") in contract["task_ids"] and _is_hex64(source_sha):
            result[row["task_id"]] = source_sha
    if set(result) != set(contract["task_ids"]):
        raise Task146ReceiptError("frozen Task122 task source identities are incomplete")
    return result


def _verify_registry(
    registry: Any, *, contract: Mapping[str, Any],
    trusted_keys: Mapping[str, Mapping[str, Any]],
) -> tuple[dict[str, dict[str, Any]], str, str]:
    payload, digest, domain = _verify_signed(
        registry, trusted_keys=trusted_keys, expected_producer="environment_authority",
        schema=REGISTRY_SCHEMA,
    )
    entries = payload.get("entries")
    if not isinstance(entries, dict) or not entries:
        raise Task146ReceiptError("environment registry entries are absent")
    expected_source = _expected_task_source_shas(contract)
    required = {
        "source_tree_sha256", "environment_image_id", "environment_manifest_sha256",
        "verifier_sha256", "qualification_status",
    }
    checked = {}
    for task_id, row in entries.items():
        if task_id not in expected_source or not isinstance(row, dict) or set(row) != required:
            raise Task146ReceiptError("environment registry contains an unknown task or fields")
        if row["source_tree_sha256"] != expected_source[task_id]:
            raise Task146ReceiptError("environment source identity differs from Task122")
        for field in ("source_tree_sha256", "environment_manifest_sha256", "verifier_sha256"):
            if not _is_hex64(row[field]):
                raise Task146ReceiptError(f"environment registry {field} is invalid")
        if not isinstance(row["environment_image_id"], str) or not IMAGE_ID.fullmatch(row["environment_image_id"]):
            raise Task146ReceiptError("environment registry image ID is invalid")
        expected_qualification = "TASK_ENV_QUALIFIED" if domain == "PRODUCTION" else "SYNTHETIC_FIXTURE_ONLY"
        if row["qualification_status"] != expected_qualification:
            raise Task146ReceiptError("environment qualification status/trust domain mismatch")
        checked[task_id] = dict(row)
    return checked, digest, domain


def _common_identity(payload: Mapping[str, Any], expected: Mapping[str, Any]) -> None:
    for field, value in expected.items():
        if payload.get(field) != value:
            raise Task146ReceiptError(f"receipt identity mismatch: {field}")


def _event_hash(event: Mapping[str, Any]) -> str:
    return canonical_sha256({
        "seq": event["seq"], "event_type": event["event_type"],
        "payload": event["payload"], "prev_hash": event["prev_hash"],
    })


def _validate_event_log(
    raw: bytes, *, generation_payload: Mapping[str, Any], root: Path,
) -> tuple[list[dict[str, Any]], str]:
    try:
        rows = [json.loads(line) for line in raw.decode("utf-8").splitlines() if line.strip()]
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise Task146ReceiptError("interaction event log is not valid JSONL") from exc
    previous = GENESIS
    events = []
    for index, event in enumerate(rows):
        if not isinstance(event, dict) or set(event) != {"seq", "event_type", "payload", "prev_hash", "hash"}:
            raise Task146ReceiptError("interaction event fields are invalid")
        if type(event["seq"]) is not int or event["seq"] != index or event["prev_hash"] != previous:
            raise Task146ReceiptError("interaction event sequence/predecessor mismatch")
        if not isinstance(event["payload"], dict) or event["hash"] != _event_hash(event):
            raise Task146ReceiptError("interaction event hash mismatch")
        previous = event["hash"]
        events.append(event)

    request_rows = generation_payload.get("requests")
    if not isinstance(request_rows, list):
        raise Task146ReceiptError("generation request inventory is absent")
    request_by_id = {row["request_id"]: row for row in request_rows}
    request_events, response_events, actions, observations, observation_bytes, positions = {}, {}, {}, {}, {}, {}
    for event in events:
        kind, data = event["event_type"], event["payload"]
        if kind == "generation_request":
            if set(data) != {"request_id", "input_sha256", "input_artifact", "observation_refs"}:
                raise Task146ReceiptError("generation_request event schema mismatch")
            rid = data["request_id"]
            if rid in request_events or rid not in request_by_id or not _is_hex64(data["input_sha256"]):
                raise Task146ReceiptError("generation_request identity mismatch")
            expected = request_by_id[rid]
            input_raw, input_sha = _safe_artifact(root, data["input_artifact"])
            if (
                data["input_sha256"] != expected["input_sha256"]
                or data["input_artifact"] != expected["input_artifact"]
                or input_sha != data["input_sha256"]
                or data["observation_refs"] != expected["observation_refs"]
            ):
                raise Task146ReceiptError("generation input/observation linkage mismatch")
            request_events[rid] = data
            positions[("request", rid)] = event["seq"]
        elif kind == "generation_response":
            if set(data) != {"request_id", "output_sha256", "response_artifact"}:
                raise Task146ReceiptError("generation_response event schema mismatch")
            rid = data["request_id"]
            if rid in response_events or rid not in request_by_id:
                raise Task146ReceiptError("generation_response identity mismatch")
            _safe_artifact(root, data["response_artifact"])
            expected = request_by_id[rid]
            if data["output_sha256"] != expected["output_sha256"] or data["response_artifact"] != expected["response_artifact"]:
                raise Task146ReceiptError("generation response differs from signed generation receipt")
            response_events[rid] = data
            positions[("response", rid)] = event["seq"]
        elif kind == "tool_action":
            required = {
                "action_id", "command_sha256", "command_artifact",
                "stdout_artifact", "stderr_artifact", "returncode", "timed_out",
            }
            if set(data) != required:
                raise Task146ReceiptError("tool_action event schema mismatch")
            aid = data["action_id"]
            if not isinstance(aid, str) or not aid or aid in actions or not _is_hex64(data["command_sha256"]):
                raise Task146ReceiptError("tool_action identity is invalid")
            if type(data["returncode"]) is not int or type(data["timed_out"]) is not bool:
                raise Task146ReceiptError("tool_action returncode/timeout types are invalid")
            _, command_sha = _safe_artifact(root, data["command_artifact"])
            if command_sha != data["command_sha256"]:
                raise Task146ReceiptError("captured command bytes differ from command digest")
            _safe_artifact(root, data["stdout_artifact"])
            _safe_artifact(root, data["stderr_artifact"])
            actions[aid] = data
            positions[("action", aid)] = event["seq"]
        elif kind == "observation":
            if set(data) != {"action_id", "observation_sha256", "artifact"}:
                raise Task146ReceiptError("observation event schema mismatch")
            aid = data["action_id"]
            if aid in observations or aid not in actions or not _is_hex64(data["observation_sha256"]):
                raise Task146ReceiptError("observation/action identity mismatch")
            obs_raw, obs_sha = _safe_artifact(root, data["artifact"])
            if obs_sha != data["observation_sha256"]:
                raise Task146ReceiptError("observation artifact digest mismatch")
            observations[aid] = data
            observation_bytes[data["observation_sha256"]] = obs_raw
            positions[("observation", aid)] = event["seq"]
        else:
            raise Task146ReceiptError("unknown interaction event type")
    request_order = [row["request_id"] for row in request_rows]
    if list(request_events) != request_order or list(response_events) != request_order:
        raise Task146ReceiptError("generation request/response events incomplete or out of order")
    if set(actions) != set(observations):
        raise Task146ReceiptError("tool action lacks an observation")
    for action_id in actions:
        if positions[("observation", action_id)] <= positions[("action", action_id)]:
            raise Task146ReceiptError("observation did not follow its tool action")
    all_observations = {row["observation_sha256"] for row in observations.values()}
    for request_id in request_order:
        request_pos = positions[("request", request_id)]
        prior = {
            row["observation_sha256"] for aid, row in observations.items()
            if positions[("observation", aid)] < request_pos
        }
        refs = request_by_id[request_id]["observation_refs"]
        input_raw, _ = _safe_artifact(root, request_by_id[request_id]["input_artifact"])
        if not set(refs).issubset(all_observations) or not set(refs).issubset(prior):
            raise Task146ReceiptError("model input references an absent or future observation")
        if prior and request_id != request_order[0] and not prior.intersection(refs):
            raise Task146ReceiptError("next generation input omitted preceding tool observation")
        if any(observation_bytes[ref] not in input_raw for ref in refs):
            raise Task146ReceiptError("recorded next-round input bytes omit referenced observation")
    if not events:
        raise Task146ReceiptError("interaction event log is empty")
    return events, previous


def _verify_bundle_chain(
    bundle: Any, *, trusted_keys: Mapping[str, Mapping[str, Any]],
    expected_identity: Mapping[str, Any],
) -> tuple[list[tuple[str, dict[str, Any], str]], str]:
    if not isinstance(bundle, dict) or set(bundle) != {"schema", "receipts"} or bundle.get("schema") != BUNDLE_SCHEMA:
        raise Task146ReceiptError("slot evidence bundle schema mismatch")
    receipts = bundle.get("receipts")
    if not isinstance(receipts, list) or not receipts:
        raise Task146ReceiptError("slot evidence bundle has no receipts")
    verified, domains, previous, stages = [], set(), GENESIS, []
    for receipt in receipts:
        if not isinstance(receipt, dict):
            raise Task146ReceiptError("stage receipt is not an object")
        producer = receipt.get("producer")
        stage = next((name for name, value in STAGE_PRODUCERS.items() if value == producer), None)
        if stage is None:
            raise Task146ReceiptError("unknown receipt producer")
        payload, digest, domain = _verify_signed(receipt, trusted_keys=trusted_keys, expected_producer=producer)
        if payload.get("stage") != stage:
            raise Task146ReceiptError("receipt producer and stage disagree")
        _common_identity(payload, expected_identity)
        if payload.get("previous_receipt_sha256") != previous:
            raise Task146ReceiptError("receipt chain predecessor mismatch")
        if stage in stages:
            raise Task146ReceiptError("duplicate stage receipt")
        stages.append(stage)
        verified.append((stage, payload, digest))
        domains.add(domain)
        previous = digest
    if len(domains) != 1 or stages[-1] != "CLOSEOUT":
        raise Task146ReceiptError("mixed trust domains or missing final closeout")
    return verified, next(iter(domains))


def _validate_slot_bundle(
    bundle: Any, *, contract: Mapping[str, Any], evidence_root: Path,
    trusted_keys: Mapping[str, Mapping[str, Any]],
    registry_entries: Mapping[str, Mapping[str, Any]], registry_sha256: str,
    run_id: str, condition: str, key: tuple[str, int, int],
) -> tuple[dict[str, Any], str, str]:
    task_id, seed, slot = key
    registry = registry_entries.get(task_id)
    if registry is None:
        raise Task146ReceiptError("no qualified environment identity for task")
    model = next(row for row in contract["model_conditions"] if row["name"] == condition)
    expected = {
        "run_id": run_id, "condition": condition,
        "model_tree_sha256": model["model_tree_sha256"],
        "task_id": task_id, "source_tree_sha256": registry["source_tree_sha256"],
        "seed": seed, "slot": slot,
        "environment_image_id": registry["environment_image_id"],
        "environment_manifest_sha256": registry["environment_manifest_sha256"],
        "protocol_sha256": contract["protocol_sha256"],
        "environment_registry_sha256": registry_sha256,
    }
    verified, domain = _verify_bundle_chain(bundle, trusted_keys=trusted_keys, expected_identity=expected)
    stages = [row[0] for row in verified]
    by_stage = {stage: (payload, digest) for stage, payload, digest in verified}
    closeout = by_stage["CLOSEOUT"][0]
    status, stage, reward = closeout.get("outcome_status"), closeout.get("outcome_stage"), closeout.get("reward")
    task145._validate_outcome_fields(stage, status, reward)
    request_count = closeout.get("request_count")
    if type(request_count) is not int or not 0 <= request_count <= MAX_REQUESTS_PER_SLOT:
        raise Task146ReceiptError("generation request count exceeds per-slot limit")
    generation = by_stage.get("GENERATION")
    actual_requests = 0
    if generation:
        requests = generation[0].get("requests")
        if not isinstance(requests, list) or not requests or len(requests) > MAX_REQUESTS_PER_SLOT:
            raise Task146ReceiptError("generation request inventory is invalid")
        if generation[0].get("request_count") != len(requests) or request_count != len(requests):
            raise Task146ReceiptError("generation request counts disagree")
        ids = set()
        for row in requests:
            if not isinstance(row, dict) or set(row) != {
                "request_id", "input_sha256", "input_artifact", "output_sha256",
                "response_artifact", "observation_refs"
            }:
                raise Task146ReceiptError("generation request fields are invalid")
            rid = row["request_id"]
            if not isinstance(rid, str) or not rid or rid in ids:
                raise Task146ReceiptError("generation request IDs are empty or repeated")
            ids.add(rid)
            if not _is_hex64(row["input_sha256"]) or not _is_hex64(row["output_sha256"]):
                raise Task146ReceiptError("generation input/output SHA is invalid")
            _, input_sha = _safe_artifact(evidence_root, row["input_artifact"])
            if input_sha != row["input_sha256"]:
                raise Task146ReceiptError("generation input artifact SHA mismatch")
            if not isinstance(row["observation_refs"], list) or any(not _is_hex64(x) for x in row["observation_refs"]):
                raise Task146ReceiptError("generation observation references are invalid")
            _, response_sha = _safe_artifact(evidence_root, row["response_artifact"])
            if response_sha != row["output_sha256"]:
                raise Task146ReceiptError("generation response artifact SHA mismatch")
        actual_requests = len(requests)
    elif request_count:
        raise Task146ReceiptError("generation count is nonzero without generation receipt")

    if status in TERMINAL_STATUSES:
        if stages != ["GENERATION", "INTERACTION", "ENVIRONMENT", "VERIFIER", "CLOSEOUT"]:
            raise Task146ReceiptError("scored slot lacks a complete ordered receipt chain")
        gen = by_stage["GENERATION"][0]
        interaction = by_stage["INTERACTION"][0]
        environment = by_stage["ENVIRONMENT"][0]
        verifier = by_stage["VERIFIER"][0]
        event_raw, event_sha = _safe_artifact(evidence_root, interaction.get("event_log_artifact"))
        if event_sha != interaction.get("event_log_sha256"):
            raise Task146ReceiptError("interaction log SHA mismatch")
        events, tip = _validate_event_log(event_raw, generation_payload=gen, root=evidence_root)
        if interaction.get("event_count") != len(events) or interaction.get("event_chain_tip_sha256") != tip:
            raise Task146ReceiptError("interaction event count/tip mismatch")
        actions = [row["payload"] for row in events if row["event_type"] == "tool_action"]
        action_ids = [row["action_id"] for row in actions]
        if (
            not isinstance(environment.get("episode_id"), str) or not environment["episode_id"]
            or environment.get("executed") is not True
            or environment.get("action_ids") != action_ids
            or environment.get("action_count") != len(action_ids)
        ):
            raise Task146ReceiptError("environment action/episode receipt mismatch")
        if any(row["timed_out"] for row in actions):
            raise Task146ReceiptError("timed-out tool action cannot yield a scored terminal result")
        if verifier.get("verifier_sha256") != registry["verifier_sha256"]:
            raise Task146ReceiptError("Verifier SHA differs from qualified environment registry")
        if verifier.get("environment_receipt_sha256") != by_stage["ENVIRONMENT"][1]:
            raise Task146ReceiptError("Verifier receipt is not bound to environment receipt")
        if verifier.get("reward") != reward:
            raise Task146ReceiptError("Verifier reward differs from closeout")
        if verifier.get("verdict") != ("VALID_POSITIVE" if reward == 1 else "VALID_NEGATIVE"):
            raise Task146ReceiptError("Verifier verdict and reward conflict")
        count_names = ("test_count", "passed", "failed", "errors", "skipped")
        counts = [verifier.get(name) for name in count_names]
        if any(type(value) is not int or value < 0 for value in counts):
            raise Task146ReceiptError("Verifier counts are invalid")
        total, passed, failed, errors, skipped = counts
        if total <= 0 or passed + failed + errors + skipped != total or errors or skipped:
            raise Task146ReceiptError("Verifier did not complete the registered suite cleanly")
        if reward == 1 and (passed != total or failed):
            raise Task146ReceiptError("positive result is not an all-passed Verifier run")
        if reward == 0 and (failed <= 0 or passed + failed != total):
            raise Task146ReceiptError("negative result is not a complete task-negative Verifier run")
        _safe_artifact(evidence_root, verifier.get("result_artifact"))
        if closeout.get("receipt_chain_sha256s") != [row[2] for row in verified[:-1]]:
            raise Task146ReceiptError("closeout child-receipt digest list mismatch")
    else:
        if reward is not None or closeout.get("receipt_chain_sha256s") != [row[2] for row in verified[:-1]]:
            raise Task146ReceiptError("non-scored outcome has reward or invalid receipt list")
        if status == "NOT_RUN":
            if stages != ["CLOSEOUT"] or stage != "NOT_STARTED" or actual_requests:
                raise Task146ReceiptError("NOT_RUN must be a zero-request closeout only")
        elif status == "PARSER_FAILURE":
            if stages != ["GENERATION", "PARSER", "CLOSEOUT"] or stage != "PARSER":
                raise Task146ReceiptError("parser failure stage chain is invalid")
            if not _is_hex64(by_stage["PARSER"][0].get("parser_sha256")):
                raise Task146ReceiptError("parser failure receipt lacks parser identity")
        else:
            if len(stages) < 2 or stages[-2:] != ["FAILURE", "CLOSEOUT"]:
                raise Task146ReceiptError("runtime/environment failure lacks signed failure receipt")
            failure = by_stage["FAILURE"][0]
            if failure.get("failure_kind") != status or failure.get("failure_stage") != stage:
                raise Task146ReceiptError("failure receipt classification differs from closeout")
            if actual_requests != request_count:
                raise Task146ReceiptError("failure and generation request counts disagree")
    if closeout.get("request_count") != request_count:
        raise Task146ReceiptError("closeout request count mismatch")
    return {
        "condition": condition, "task_id": task_id, "seed": seed, "slot": slot,
        "stage": stage, "status": status, "reward": reward, "request_count": request_count,
        "model_tree_sha256": expected["model_tree_sha256"],
        "environment_image_id": expected["environment_image_id"],
    }, by_stage["CLOSEOUT"][1], domain


def _bundle_ref(root: Path, relative: str, expected_sha: str | None = None) -> tuple[dict[str, Any], str]:
    if not isinstance(relative, str) or not relative:
        raise Task146ReceiptError("bundle path is invalid")
    posix = PurePosixPath(relative)
    if posix.is_absolute() or ".." in posix.parts or "\\" in relative:
        raise Task146ReceiptError("bundle path escapes evidence root")
    if root.is_symlink() or not root.is_dir():
        raise Task146ReceiptError("bundle root must be a real directory")
    base = root.resolve(strict=True)
    path = root.joinpath(*posix.parts)
    cursor = path
    while cursor != root:
        if cursor.is_symlink():
            raise Task146ReceiptError("bundle path contains a symlink")
        cursor = cursor.parent
    try:
        resolved = path.resolve(strict=True)
        resolved.relative_to(base)
    except (OSError, ValueError) as exc:
        raise Task146ReceiptError("bundle is absent or escapes evidence root") from exc
    if not resolved.is_file():
        raise Task146ReceiptError("slot bundle is absent or symlinked")
    raw = resolved.read_bytes()
    digest = sha256_bytes(raw)
    if expected_sha is not None and digest != expected_sha:
        raise Task146ReceiptError("slot bundle SHA256 mismatch")
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise Task146ReceiptError("slot bundle is invalid JSON") from exc
    if not isinstance(value, dict):
        raise Task146ReceiptError("slot bundle root is not an object")
    return value, digest


def _run_identity_fields(contract: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "runtime_contract_sha256": contract["runtime_contract_sha256"],
        "manifest_sha256": contract["manifest_sha256"],
        "protocol_sha256": contract["protocol_sha256"],
        "task121_normalizer_sha256": contract["task121_normalizer_sha256"],
        "task122_key_helper_sha256": contract["task122_key_helper_sha256"],
        "key_order_sha256": contract["key_order_sha256"],
        "task_ids": list(contract["task_ids"]),
        "slot_order": list(contract["slot_order"]),
        "model_conditions": list(contract["model_conditions"]),
        "generation_parameters": dict(contract["generation_parameters"]),
        "request_budget": dict(contract["request_budget"]),
    }


def build_authenticated_eval_run(
    contract: Mapping[str, Any], *, run_id: str, evidence_root: Path,
    bundles_by_condition: Mapping[str, Sequence[str]],
    environment_registry: Mapping[str, Any],
    trusted_keys: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """Authenticate all 288 slot bundles before creating an observed envelope."""
    task145._assert_frozen_contract(contract)
    if not isinstance(run_id, str) or not run_id.strip():
        raise Task146ReceiptError("run_id must be non-empty")
    root = Path(evidence_root)
    registry_entries, registry_sha, registry_domain = _verify_registry(
        environment_registry, contract=contract, trusted_keys=trusted_keys
    )
    if set(bundles_by_condition) != set(task145.EXPECTED_CONDITIONS):
        raise Task146ReceiptError("bundle conditions differ from frozen model conditions")
    records, domains, episode_ids = [], {registry_domain}, set()
    for condition in task145.EXPECTED_CONDITIONS:
        paths = bundles_by_condition[condition]
        if not isinstance(paths, Sequence) or isinstance(paths, (str, bytes)) or len(paths) != task145.EXPECTED_KEYS_PER_MODEL:
            raise Task146ReceiptError("each model condition requires exactly 96 bundle paths")
        for key, relative in zip(contract["ordered_keys"], paths, strict=True):
            bundle, bundle_sha = _bundle_ref(root, relative)
            record, closeout_sha, domain = _validate_slot_bundle(
                bundle, contract=contract, evidence_root=root, trusted_keys=trusted_keys,
                registry_entries=registry_entries, registry_sha256=registry_sha,
                run_id=run_id, condition=condition, key=key,
            )
            domains.add(domain)
            if record["status"] in TERMINAL_STATUSES:
                env_receipt = next(
                    item for item in bundle["receipts"]
                    if item["producer"] == STAGE_PRODUCERS["ENVIRONMENT"]
                )
                episode_id = env_receipt["payload"].get("episode_id")
                if not isinstance(episode_id, str) or not episode_id or episode_id in episode_ids:
                    raise Task146ReceiptError("scored episode identity is empty or reused")
                episode_ids.add(episode_id)
            records.append({
                **record, "receipt_bundle_path": relative,
                "receipt_bundle_sha256": bundle_sha, "closeout_receipt_sha256": closeout_sha,
            })
    if len(domains) != 1:
        raise Task146ReceiptError("run mixes fixture and production trust domains")
    trust_domain = next(iter(domains))
    evidence_class = "OBSERVED_AUTHENTICATED" if trust_domain == "PRODUCTION" else "SYNTHETIC_AUTHENTICATION_FIXTURE"
    payload = {
        "schema": RUN_SCHEMA, "run_id": run_id, "evidence_class": evidence_class,
        "trust_domain": trust_domain, "trusted_keyset_sha256": _keyset_sha256(trusted_keys),
        "environment_registry_sha256": registry_sha, **_run_identity_fields(contract),
        "records": records,
    }
    payload["content_sha256"] = canonical_sha256(payload)
    return payload


def validate_authenticated_eval_run(
    payload: Mapping[str, Any], contract: Mapping[str, Any], *,
    evidence_root: Path, environment_registry: Mapping[str, Any],
    trusted_keys: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """Re-authenticate persisted bundles, then derive receipt-backed statistics."""
    task145._assert_frozen_contract(contract)
    if not isinstance(payload, Mapping):
        raise Task146ReceiptError("evaluation envelope must be an object")
    required = {
        "schema", "run_id", "evidence_class", "trust_domain", "trusted_keyset_sha256",
        "environment_registry_sha256", "records", "content_sha256", *_run_identity_fields(contract),
    }
    if set(payload) != required or payload.get("schema") != RUN_SCHEMA:
        raise Task146ReceiptError("Task146 evaluation envelope schema mismatch")
    unsigned = dict(payload)
    if unsigned.pop("content_sha256") != canonical_sha256(unsigned):
        raise Task146ReceiptError("evaluation envelope content SHA256 mismatch")
    if not isinstance(payload.get("run_id"), str) or not payload["run_id"].strip():
        raise Task146ReceiptError("evaluation run_id is invalid")
    for field, value in _run_identity_fields(contract).items():
        if payload.get(field) != value:
            raise Task146ReceiptError(f"frozen contract identity mismatch: {field}")
    if payload.get("trusted_keyset_sha256") != _keyset_sha256(trusted_keys):
        raise Task146ReceiptError("trusted signing keyset changed")
    registry_entries, registry_sha, registry_domain = _verify_registry(
        environment_registry, contract=contract, trusted_keys=trusted_keys
    )
    if payload.get("environment_registry_sha256") != registry_sha:
        raise Task146ReceiptError("environment registry digest changed")
    expected_class = "OBSERVED_AUTHENTICATED" if registry_domain == "PRODUCTION" else "SYNTHETIC_AUTHENTICATION_FIXTURE"
    if payload.get("evidence_class") != expected_class or payload.get("trust_domain") != registry_domain:
        raise Task146ReceiptError("evidence class does not match authenticated trust domain")
    expected = [
        (condition, key) for condition in task145.EXPECTED_CONDITIONS for key in contract["ordered_keys"]
    ]
    records = payload.get("records")
    if not isinstance(records, list) or len(records) != len(expected):
        raise Task146ReceiptError("authenticated run must contain exactly 288 slot records")
    observed, episodes = [], set()
    record_fields = {
        "condition", "task_id", "seed", "slot", "stage", "status", "reward", "request_count",
        "model_tree_sha256", "environment_image_id", "receipt_bundle_path",
        "receipt_bundle_sha256", "closeout_receipt_sha256",
    }
    for row, (condition, key) in zip(records, expected, strict=True):
        if not isinstance(row, dict) or set(row) != record_fields:
            raise Task146ReceiptError("authenticated slot record fields are invalid")
        try:
            normalized = task145.normalize_key((row["task_id"], row["seed"], row["slot"]))
        except task145.Task145ContractError as exc:
            raise Task146ReceiptError("slot key is invalid") from exc
        if (row["condition"], normalized) != (condition, key):
            raise Task146ReceiptError("slot sequence contains missing, duplicate, foreign, or reordered keys")
        bundle, _ = _bundle_ref(Path(evidence_root), row["receipt_bundle_path"], row["receipt_bundle_sha256"])
        source, closeout_sha, _ = _validate_slot_bundle(
            bundle, contract=contract, evidence_root=Path(evidence_root), trusted_keys=trusted_keys,
            registry_entries=registry_entries, registry_sha256=registry_sha,
            run_id=payload["run_id"], condition=condition, key=key,
        )
        if row["closeout_receipt_sha256"] != closeout_sha:
            raise Task146ReceiptError("closeout digest differs from signed receipt")
        for field in record_fields - {"receipt_bundle_path", "receipt_bundle_sha256", "closeout_receipt_sha256"}:
            if row[field] != source[field]:
                raise Task146ReceiptError(f"record differs from signed producer receipt: {field}")
        task145._validate_outcome_fields(row["stage"], row["status"], row["reward"])
        if row["status"] in TERMINAL_STATUSES:
            env_receipt = next(item for item in bundle["receipts"] if item["producer"] == STAGE_PRODUCERS["ENVIRONMENT"])
            episode_id = env_receipt["payload"].get("episode_id")
            if episode_id in episodes:
                raise Task146ReceiptError("episode ID is reused")
            episodes.add(episode_id)
        observed.append((condition, normalized))
    if observed != expected or len(set(observed)) != len(expected):
        raise Task146ReceiptError("run is not the exact frozen 3x96 key grid")
    metrics = {
        condition: task145._metric_for_condition(condition, records, contract["task_ids"])
        for condition in task145.EXPECTED_CONDITIONS
    }
    pairs = [
        task145._paired_summary(left, right, records, contract["ordered_keys"], contract["task_ids"])
        for left, right in task145.PAIRWISE_NAMES
    ]
    return {
        "schema": "TASK146_AUTHENTICATED_VALIDATION_V1",
        "run_id": payload["run_id"], "evidence_class": payload["evidence_class"],
        "trust_domain": payload["trust_domain"], "recorded_records": len(records),
        "all_frozen_keys_present_once": True, "metrics_by_condition": metrics,
        "paired_comparisons": pairs,
        "task_cluster_bootstrap": task_cluster_bootstrap(
            records, contract["task_ids"], contract["slot_order"]
        ),
        "claim_created": False, "model_loaded": False, "gpu_used": False,
    }


def _splitmix64(seed: int):
    state = seed & ((1 << 64) - 1)
    while True:
        state = (state + 0x9E3779B97F4A7C15) & ((1 << 64) - 1)
        z = state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & ((1 << 64) - 1)
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & ((1 << 64) - 1)
        yield z ^ (z >> 31)


def _sample_indices(seed: int, n: int, count: int) -> list[list[int]]:
    stream = _splitmix64(seed)
    limit = (1 << 64) - ((1 << 64) % n)
    rows = []
    for _ in range(count):
        sample = []
        while len(sample) < n:
            value = next(stream)
            if value < limit:
                sample.append(value % n)
        rows.append(sample)
    return rows


def _percentile(sorted_values: Sequence[float], quantile: float) -> float:
    position = (len(sorted_values) - 1) * quantile
    low = int(position)
    high = min(low + 1, len(sorted_values) - 1)
    fraction = position - low
    return sorted_values[low] * (1 - fraction) + sorted_values[high] * fraction


def _bootstrap_mean_ci(values: Sequence[float], seed: int) -> list[float]:
    estimates = [
        sum(values[index] for index in sample) / len(values)
        for sample in _sample_indices(seed, len(values), BOOTSTRAP_REPLICATES)
    ]
    estimates.sort()
    return [_percentile(estimates, 0.025), _percentile(estimates, 0.975)]


def task_cluster_bootstrap(
    records: Sequence[Mapping[str, Any]], task_ids: Sequence[str],
    slot_order: Sequence[Sequence[int]],
) -> dict[str, Any]:
    """Task-equal bootstrap; incomplete and non-scored slots are never zero-filled."""
    expected_slots = {tuple(pair) for pair in slot_order}
    if len(expected_slots) != 4 or any(
        len(pair) != 2 or any(type(value) is not int for value in pair) for pair in slot_order
    ):
        raise Task146ReceiptError("bootstrap slot order must contain four unique seed/slot pairs")
    grouped = {
        condition: {task: [] for task in task_ids}
        for condition in task145.EXPECTED_CONDITIONS
    }
    for row in records:
        condition, task = row.get("condition"), row.get("task_id")
        if condition not in grouped or task not in grouped[condition]:
            raise Task146ReceiptError("bootstrap received unknown condition/task")
        grouped[condition][task].append(row)
    rates, per_model = {}, {}
    for condition in task145.EXPECTED_CONDITIONS:
        complete, incomplete = {}, {}
        for task in task_ids:
            rows = grouped[condition][task]
            scored = [row for row in rows if row.get("status") in TERMINAL_STATUSES]
            observed_slots = {(row.get("seed"), row.get("slot")) for row in rows}
            if len(rows) == 4 and len(scored) == 4 and observed_slots == expected_slots:
                complete[task] = sum(row["reward"] for row in scored) / 4
            else:
                counts = Counter(row.get("status", "MALFORMED") for row in rows)
                incomplete[task] = {
                    "recorded_slots": len(rows), "scored_slots": len(scored),
                    "non_scored_status_counts": {
                        name: count for name, count in sorted(counts.items()) if name not in TERMINAL_STATUSES
                    },
                }
        rates[condition] = complete
        n = len(complete)
        result = {
            "complete_task_clusters": n, "incomplete_tasks": incomplete,
            "task_equal_macro_rate_on_complete_tasks": sum(complete.values()) / n if n else None,
            "ci_status": "DESCRIPTIVE_ONLY_TOO_FEW_TASK_CLUSTERS" if n < MIN_TASK_CLUSTERS_FOR_CI else "BOOTSTRAP_95_PERCENTILE_CI",
            "ci_95_percentile": None,
        }
        if n >= MIN_TASK_CLUSTERS_FOR_CI:
            seed_offset = int(hashlib.sha256(condition.encode()).hexdigest()[:16], 16)
            result["ci_95_percentile"] = _bootstrap_mean_ci(list(complete.values()), BOOTSTRAP_SEED ^ seed_offset)
        per_model[condition] = result
    paired = []
    for index, (left, right) in enumerate(task145.PAIRWISE_NAMES):
        common = [task for task in task_ids if task in rates[left] and task in rates[right]]
        differences = [rates[left][task] - rates[right][task] for task in common]
        n = len(common)
        result = {
            "left_condition": left, "right_condition": right,
            "complete_paired_task_clusters": n,
            "task_equal_difference_left_minus_right": sum(differences) / n if n else None,
            "ci_status": "DESCRIPTIVE_ONLY_TOO_FEW_TASK_CLUSTERS" if n < MIN_TASK_CLUSTERS_FOR_CI else "BOOTSTRAP_95_PERCENTILE_CI",
            "ci_95_percentile": None,
        }
        if n >= MIN_TASK_CLUSTERS_FOR_CI:
            result["ci_95_percentile"] = _bootstrap_mean_ci(differences, BOOTSTRAP_SEED ^ (0xA5A5A5A5 + index))
        paired.append(result)
    return {
        "schema": "TASK146_TASK_CLUSTER_BOOTSTRAP_V1", "resampling_unit": "task",
        "replicates": BOOTSTRAP_REPLICATES, "seed": BOOTSTRAP_SEED,
        "prng": "SplitMix64 fixed-width stream",
        "interval": "95% percentile with linear interpolation",
        "minimum_complete_task_clusters_for_ci": MIN_TASK_CLUSTERS_FOR_CI,
        "per_model": per_model, "paired_differences": paired,
    }

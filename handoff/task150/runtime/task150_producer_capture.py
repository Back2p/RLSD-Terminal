"""Unsigned capture hooks for the real Stage0A and TermiGen producers.

This module records bytes emitted by the existing generation/environment
components. It deliberately has no signing key and cannot mint an OBSERVED
receipt; deployment provenance remains pending an independently isolated
producer signer.
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import math
import os
import re
from pathlib import Path, PurePosixPath
from typing import Any, Mapping, Sequence


SCHEMA = "TASK150_UNSIGNED_PRODUCER_CAPTURE_V1"
EVENT_GENESIS = "0" * 64
HEX64 = re.compile(r"^[0-9a-f]{64}$")
IMAGE_ID = re.compile(r"^sha256:[0-9a-f]{64}$")
CONDITIONS = {"M0", "M3", "M2_POSTHOC_CANDIDATE"}


class Task150CaptureError(ValueError):
    pass


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _validate_identity(identity: Mapping[str, Any]) -> dict[str, Any]:
    required = {
        "run_id", "condition", "model_tree_sha256", "task_id",
        "source_tree_sha256", "seed", "slot", "environment_image_id",
        "environment_manifest_sha256", "protocol_sha256",
        "environment_registry_sha256",
    }
    if set(identity) != required:
        raise Task150CaptureError("capture identity fields differ from the frozen receipt contract")
    if not isinstance(identity["run_id"], str) or not identity["run_id"].strip():
        raise Task150CaptureError("run_id is invalid")
    if identity["condition"] not in CONDITIONS:
        raise Task150CaptureError("model condition is not in Task145 frozen order")
    if not isinstance(identity["task_id"], str) or not identity["task_id"].startswith("task_"):
        raise Task150CaptureError("task_id is invalid")
    if type(identity["seed"]) is not int or type(identity["slot"]) is not int or identity["slot"] < 0:
        raise Task150CaptureError("seed/slot types are invalid")
    for field in ("model_tree_sha256", "source_tree_sha256", "environment_manifest_sha256",
                  "protocol_sha256", "environment_registry_sha256"):
        if not isinstance(identity[field], str) or not HEX64.fullmatch(identity[field]):
            raise Task150CaptureError(f"{field} is not a SHA256")
    if not isinstance(identity["environment_image_id"], str) or not IMAGE_ID.fullmatch(
            identity["environment_image_id"]):
        raise Task150CaptureError("environment image identity is invalid")
    return dict(identity)


def _event_hash(event: Mapping[str, Any]) -> str:
    return sha256_bytes(canonical_bytes({
        "seq": event["seq"], "event_type": event["event_type"],
        "payload": event["payload"], "prev_hash": event["prev_hash"],
    }))


class Task150ProducerCapture:
    """Append-only byte capture shared by the real generator and env hooks."""

    def __init__(self, root: Path, identity: Mapping[str, Any], *, create: bool = False):
        self.root = Path(root)
        self.identity = _validate_identity(identity)
        self._episode_artifact: dict[str, str] | None = None
        self._verifier_artifact: dict[str, str] | None = None
        if create:
            self.root.mkdir(mode=0o700, parents=True, exist_ok=False)
            (self.root / "artifacts").mkdir(mode=0o700)
            self._write_exclusive(self.root / "identity.json", canonical_bytes({
                "schema": SCHEMA, "evidence_class": "UNSIGNED_PENDING_PRODUCER_AUTH",
                "identity": self.identity,
            }) + b"\n")
            self._write_exclusive(self.root / "events.jsonl", b"")
        self._validate_root()

    @classmethod
    def create(cls, root: Path, identity: Mapping[str, Any]) -> "Task150ProducerCapture":
        return cls(root, identity, create=True)

    @classmethod
    def open(cls, root: Path, identity: Mapping[str, Any]) -> "Task150ProducerCapture":
        return cls(root, identity, create=False)

    @staticmethod
    def _write_exclusive(path: Path, raw: bytes) -> None:
        with path.open("xb") as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())

    def _validate_root(self) -> None:
        if self.root.is_symlink() or not self.root.is_dir():
            raise Task150CaptureError("capture root is absent or symlinked")
        identity_path = self.root / "identity.json"
        events_path = self.root / "events.jsonl"
        if any(path.is_symlink() or not path.is_file() for path in (identity_path, events_path)):
            raise Task150CaptureError("capture identity or event log is absent/symlinked")
        stored = json.loads(identity_path.read_text(encoding="utf-8"))
        if (stored.get("schema") != SCHEMA
                or stored.get("evidence_class") != "UNSIGNED_PENDING_PRODUCER_AUTH"
                or stored.get("identity") != self.identity):
            raise Task150CaptureError("capture identity differs from the caller's frozen slot")

    @staticmethod
    def _safe_token(value: str, label: str) -> str:
        if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,160}", value):
            raise Task150CaptureError(f"{label} is not a safe artifact token")
        return value

    def _artifact(self, relative: str, raw: bytes) -> dict[str, str]:
        posix = PurePosixPath(relative)
        if posix.is_absolute() or ".." in posix.parts or "\\" in relative:
            raise Task150CaptureError("artifact path is unsafe")
        if self.root.is_symlink() or not self.root.is_dir():
            raise Task150CaptureError("capture root changed or became a symlink")
        path = self.root.joinpath(*posix.parts)
        if path.exists() or path.is_symlink():
            raise Task150CaptureError("producer artifact already exists; refusing overwrite")
        parent = self.root
        for component in posix.parts[:-1]:
            parent = parent / component
            if parent.is_symlink():
                raise Task150CaptureError("artifact parent contains a symlink")
            if parent.exists() and not parent.is_dir():
                raise Task150CaptureError("artifact parent is not a directory")
            parent.mkdir(mode=0o700, exist_ok=True)
        try:
            path.resolve(strict=False).relative_to(self.root.resolve(strict=True))
        except (OSError, ValueError) as exc:
            raise Task150CaptureError("artifact path escapes capture root") from exc
        self._write_exclusive(path, raw)
        return {"path": posix.as_posix(), "sha256": sha256_bytes(raw)}

    def _append_event(self, event_type: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        path = self.root / "events.jsonl"
        with path.open("r+b") as handle:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            raw = handle.read()
            previous, count = EVENT_GENESIS, 0
            for line in raw.splitlines():
                row = json.loads(line)
                if (row.get("seq") != count or row.get("prev_hash") != previous
                        or row.get("hash") != _event_hash(row)):
                    raise Task150CaptureError("existing producer event chain is corrupt")
                previous, count = row["hash"], count + 1
            event = {"seq": count, "event_type": event_type,
                     "payload": dict(payload), "prev_hash": previous}
            event["hash"] = _event_hash(event)
            handle.seek(0, os.SEEK_END)
            encoded = canonical_bytes(event) + b"\n"
            if handle.write(encoded) != len(encoded):
                raise OSError("short producer event write")
            handle.flush()
            os.fsync(handle.fileno())
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        return event

    def observation_refs(self) -> list[str]:
        rows = [json.loads(line) for line in (self.root / "events.jsonl").read_text(
            encoding="utf-8").splitlines() if line]
        return [row["payload"]["observation_sha256"]
                for row in rows if row.get("event_type") == "observation"]

    def record_generation_request(self, request_id: str, *, input_ids: Sequence[int],
                                  chat_history: Sequence[Mapping[str, str]],
                                  sampling: Mapping[str, Any],
                                  observation_refs: Sequence[str]) -> dict[str, Any]:
        request_id = self._safe_token(request_id, "request_id")
        refs = list(observation_refs)
        if refs != self.observation_refs() or any(not HEX64.fullmatch(ref) for ref in refs):
            raise Task150CaptureError("generation input references do not match prior observations")
        input_payload = {"input_ids": [int(item) for item in input_ids],
                         "chat_history": [dict(row) for row in chat_history],
                         "sampling": dict(sampling)}
        # Task146 validates byte-level observation inclusion. Preserve a JSON
        # snapshot of the actual engine input and append framed, exact prior
        # observation bytes so JSON escaping cannot obscure that evidence.
        input_raw = b"TASK150_GENERATION_INPUT_V1\n" + canonical_bytes(input_payload)
        if refs:
            input_raw += b"\n--TASK150-EXACT-OBSERVATION-BYTES-V1--\n"
            rows = [json.loads(line) for line in (self.root / "events.jsonl").read_text(
                encoding="utf-8").splitlines() if line]
            artifacts_by_sha = {
                row["payload"]["observation_sha256"]: row["payload"]["artifact"]
                for row in rows if row.get("event_type") == "observation"
            }
            for ref in refs:
                artifact_ref = artifacts_by_sha.get(ref)
                if not isinstance(artifact_ref, Mapping):
                    raise Task150CaptureError("generation input references an unknown observation")
                observation_path = self.root / artifact_ref["path"]
                observation_raw = observation_path.read_bytes()
                if sha256_bytes(observation_raw) != ref:
                    raise Task150CaptureError("prior observation changed before generation")
                frame = canonical_bytes({"sha256": ref, "length": len(observation_raw)})
                input_raw += str(len(frame)).encode("ascii") + b"\n" + frame + b"\n"
                input_raw += observation_raw + b"\n"
        input_ref = self._artifact(f"artifacts/requests/{request_id}.input.bin", input_raw)
        self._append_event("generation_request", {
            "request_id": request_id, "input_sha256": input_ref["sha256"],
            "input_artifact": input_ref, "observation_refs": refs,
        })
        return input_ref

    def record_generation_response(self, request_id: str, response: str) -> dict[str, str]:
        request_id = self._safe_token(request_id, "request_id")
        ref = self._artifact(f"artifacts/responses/{request_id}.txt", response.encode("utf-8"))
        self._append_event("generation_response", {
            "request_id": request_id, "output_sha256": ref["sha256"],
            "response_artifact": ref,
        })
        return ref

    def record_tool_result(self, action_id: str, *, command: str, stdout: str, stderr: str,
                           returncode: int, timed_out: bool, observation: str) -> dict[str, str]:
        action_id = self._safe_token(action_id, "action_id")
        if type(returncode) is not int or type(timed_out) is not bool:
            raise Task150CaptureError("tool returncode/timeout types are invalid")
        command_ref = self._artifact(f"artifacts/actions/{action_id}.command.txt", command.encode("utf-8"))
        stdout_ref = self._artifact(f"artifacts/actions/{action_id}.stdout.txt", stdout.encode("utf-8"))
        stderr_ref = self._artifact(f"artifacts/actions/{action_id}.stderr.txt", stderr.encode("utf-8"))
        obs_ref = self._artifact(f"artifacts/observations/{action_id}.txt", observation.encode("utf-8"))
        self._append_event("tool_action", {
            "action_id": action_id, "command_sha256": command_ref["sha256"],
            "command_artifact": command_ref, "stdout_artifact": stdout_ref,
            "stderr_artifact": stderr_ref, "returncode": returncode,
            "timed_out": timed_out,
        })
        self._append_event("observation", {
            "action_id": action_id, "observation_sha256": obs_ref["sha256"],
            "artifact": obs_ref,
        })
        return obs_ref

    def record_episode(self, episode_id: str | None) -> None:
        if not isinstance(episode_id, str) or not episode_id.strip():
            raise Task150CaptureError("TermiGen did not expose a stable episode identity")
        if self._episode_artifact is not None:
            raise Task150CaptureError("TermiGen episode identity was already recorded")
        self._episode_artifact = self._artifact(
            "artifacts/episode.json", canonical_bytes({"episode_id": episode_id})
        )

    def record_verifier(self, verification: Any) -> dict[str, str]:
        value = verification.to_dict() if hasattr(verification, "to_dict") else dict(verification)
        required = {"stdout", "stderr", "returncode", "timed_out", "reward", "observation"}
        if not required.issubset(value) or type(value["returncode"]) is not int or type(value["timed_out"]) is not bool:
            raise Task150CaptureError("TermiGen verifier result is incomplete")
        if self._verifier_artifact is not None:
            raise Task150CaptureError("Verifier result was already recorded")
        self._verifier_artifact = self._artifact(
            "artifacts/verifier/result.json", canonical_bytes(value)
        )
        return self._verifier_artifact

    def finalize(self, *, rollout_id: str, reward: float,
                 verifier_artifact: Mapping[str, str] | None) -> dict[str, Any]:
        # Stage0A owns the run-level capture object while TermiGen opens the
        # same directory through its environment producer. Rebind the two
        # producer-owned artifacts from their fixed, exclusive paths here.
        if self._episode_artifact is None:
            self._episode_artifact = self._existing_artifact_ref("artifacts/episode.json")
        if self._verifier_artifact is None:
            self._verifier_artifact = self._existing_artifact_ref("artifacts/verifier/result.json")
        rows = [json.loads(line) for line in (self.root / "events.jsonl").read_text(
            encoding="utf-8").splitlines() if line]
        previous = EVENT_GENESIS
        for seq, row in enumerate(rows):
            if row.get("seq") != seq or row.get("prev_hash") != previous or row.get("hash") != _event_hash(row):
                raise Task150CaptureError("producer event chain failed final verification")
            previous = row["hash"]
        requests = {}
        for row in rows:
            payload = row["payload"]
            if row["event_type"] == "generation_request":
                if payload["request_id"] in requests:
                    raise Task150CaptureError("duplicate generation request")
                requests[payload["request_id"]] = {
                    **payload, "observation_refs": list(payload["observation_refs"]),
                }
            elif row["event_type"] == "generation_response":
                request = requests.get(payload["request_id"])
                if request is None or "output_sha256" in request:
                    raise Task150CaptureError("response is missing a unique preceding request")
                request["output_sha256"] = payload["output_sha256"]
                request["response_artifact"] = payload["response_artifact"]
        if not requests or any("output_sha256" not in row for row in requests.values()):
            raise Task150CaptureError("generation request/response pairs are incomplete")
        if self._episode_artifact is None or self._verifier_artifact is None:
            raise Task150CaptureError("episode identity or actual Verifier result is missing")
        if (not isinstance(reward, (int, float)) or isinstance(reward, bool)
                or not math.isfinite(float(reward))):
            raise Task150CaptureError("terminal verifier reward is not numeric")
        if (not isinstance(verifier_artifact, Mapping)
                or dict(verifier_artifact) != self._verifier_artifact):
            raise Task150CaptureError("finalize Verifier artifact differs from producer capture")
        verifier_path = self.root / self._verifier_artifact["path"]
        verifier_value = json.loads(verifier_path.read_text(encoding="utf-8"))
        if float(verifier_value["reward"]) != float(reward):
            raise Task150CaptureError("episode reward differs from captured Verifier result")
        # Reuse the production interaction-log validator so the next model
        # request must demonstrably contain the preceding tool observation.
        from handoff.task146.runtime.task146_receipt_auth import (
            Task146ReceiptError, _validate_event_log,
        )

        generation_rows = []
        for request_id, row in requests.items():
            generation_rows.append({
                "request_id": request_id,
                "input_sha256": row["input_sha256"],
                "input_artifact": row["input_artifact"],
                "output_sha256": row["output_sha256"],
                "response_artifact": row["response_artifact"],
                "observation_refs": row["observation_refs"],
            })
        try:
            _validate_event_log(
                (self.root / "events.jsonl").read_bytes(),
                generation_payload={"requests": generation_rows}, root=self.root,
            )
        except Task146ReceiptError as exc:
            raise Task150CaptureError("production interaction contract rejected capture") from exc
        manifest = {
            "schema": SCHEMA,
            "evidence_class": "UNSIGNED_PENDING_PRODUCER_AUTH",
            "signing_status": "PRODUCTION_PROVENANCE_PENDING",
            "identity": self.identity,
            "rollout_id": rollout_id,
            "generation_requests": list(requests.values()),
            "request_count": len(requests),
            "event_log_path": "events.jsonl",
            "event_log_sha256": sha256_bytes((self.root / "events.jsonl").read_bytes()),
            "event_count": len(rows), "event_chain_tip_sha256": previous,
            "episode_artifact": dict(self._episode_artifact),
            "tool_action_count": sum(row["event_type"] == "tool_action" for row in rows),
            "observation_count": sum(row["event_type"] == "observation" for row in rows),
            "verifier_artifact": dict(self._verifier_artifact),
            "verifier_reward": float(reward),
            "claim_created": False, "model_loaded_by_test": False,
            "gpu_used": False, "signatures": None,
        }
        manifest["capture_manifest_sha256"] = sha256_bytes(canonical_bytes(manifest) + b"\n")
        self._write_exclusive(
            self.root / "capture_manifest.json", canonical_bytes(manifest) + b"\n"
        )
        return manifest

    def _existing_artifact_ref(self, relative: str) -> dict[str, str]:
        path = self.root / relative
        if path.is_symlink() or not path.is_file():
            raise Task150CaptureError(f"producer artifact is missing: {relative}")
        raw = path.read_bytes()
        if relative == "artifacts/episode.json":
            payload = json.loads(raw.decode("utf-8"))
            if not isinstance(payload.get("episode_id"), str) or not payload["episode_id"]:
                raise Task150CaptureError("captured episode identity is malformed")
        elif relative == "artifacts/verifier/result.json":
            payload = json.loads(raw.decode("utf-8"))
            required = {"stdout", "stderr", "returncode", "timed_out", "reward", "observation"}
            if (not required.issubset(payload) or type(payload["returncode"]) is not int
                    or type(payload["timed_out"]) is not bool):
                raise Task150CaptureError("captured Verifier result is malformed")
        return {"path": relative, "sha256": sha256_bytes(raw)}


def _read_artifact_ref(root: Path, ref: Any, *, label: str) -> bytes:
    if not isinstance(ref, dict) or set(ref) != {"path", "sha256"}:
        raise Task150CaptureError(f"capture {label} artifact reference is malformed")
    relative = ref.get("path")
    posix = PurePosixPath(relative) if isinstance(relative, str) else None
    if (posix is None or not relative or posix.is_absolute() or ".." in posix.parts
            or "\\" in relative or not HEX64.fullmatch(str(ref.get("sha256")))):
        raise Task150CaptureError(f"capture {label} artifact path or digest is invalid")
    if root.is_symlink() or not root.is_dir():
        raise Task150CaptureError("capture root is absent or symlinked")
    base = root.resolve(strict=True)
    path = root.joinpath(*posix.parts)
    cursor = path
    while cursor != root:
        if cursor.is_symlink():
            raise Task150CaptureError(f"capture {label} artifact contains a symlink")
        cursor = cursor.parent
    try:
        resolved = path.resolve(strict=True)
        resolved.relative_to(base)
    except (OSError, ValueError) as exc:
        raise Task150CaptureError(f"capture {label} artifact escapes or is absent") from exc
    if not resolved.is_file():
        raise Task150CaptureError(f"capture {label} artifact is not a file")
    raw = resolved.read_bytes()
    if sha256_bytes(raw) != ref["sha256"]:
        raise Task150CaptureError(f"capture {label} artifact digest mismatch")
    return raw


def validate_capture(root: Path, expected_identity: Mapping[str, Any]) -> dict[str, Any]:
    """Re-read an unsigned capture; this never authorizes OBSERVED evidence."""
    capture = Task150ProducerCapture.open(root, expected_identity)
    path = capture.root / "capture_manifest.json"
    if path.is_symlink() or not path.is_file():
        raise Task150CaptureError("capture manifest is missing")
    manifest = json.loads(path.read_text(encoding="utf-8"))
    claimed = manifest.pop("capture_manifest_sha256", None)
    if claimed != sha256_bytes(canonical_bytes(manifest) + b"\n"):
        raise Task150CaptureError("capture manifest digest mismatch")
    manifest["capture_manifest_sha256"] = claimed
    expected_fields = {
        "schema", "evidence_class", "signing_status", "identity", "rollout_id",
        "generation_requests", "request_count", "event_log_path", "event_log_sha256",
        "event_count", "event_chain_tip_sha256", "episode_artifact", "tool_action_count",
        "observation_count", "verifier_artifact", "verifier_reward", "claim_created",
        "model_loaded_by_test", "gpu_used", "signatures", "capture_manifest_sha256",
    }
    if (manifest.get("schema") != SCHEMA
            or manifest.get("identity") != capture.identity
            or manifest.get("evidence_class") != "UNSIGNED_PENDING_PRODUCER_AUTH"
            or manifest.get("signing_status") != "PRODUCTION_PROVENANCE_PENDING"
            or manifest.get("signatures") is not None
            or set(manifest) != expected_fields
            or manifest.get("claim_created") is not False
            or manifest.get("model_loaded_by_test") is not False
            or manifest.get("gpu_used") is not False
            or not isinstance(manifest.get("rollout_id"), str)
            or not manifest["rollout_id"]):
        raise Task150CaptureError("capture cannot be represented as authenticated observed evidence")
    event_path = capture.root / "events.jsonl"
    if event_path.is_symlink() or not event_path.is_file():
        raise Task150CaptureError("capture event log is absent or symlinked")
    event_raw = event_path.read_bytes()
    if sha256_bytes(event_raw) != manifest.get("event_log_sha256"):
        raise Task150CaptureError("capture event bytes changed")
    rows = [json.loads(line) for line in event_raw.decode("utf-8").splitlines() if line]
    previous = EVENT_GENESIS
    for seq, row in enumerate(rows):
        if (row.get("seq") != seq or row.get("prev_hash") != previous
                or row.get("hash") != _event_hash(row)):
            raise Task150CaptureError("capture event chain is invalid")
        previous = row["hash"]
    requests = manifest.get("generation_requests")
    if (not isinstance(requests, list) or manifest.get("request_count") != len(requests)
            or manifest.get("event_count") != len(rows)
            or manifest.get("event_chain_tip_sha256") != previous):
        raise Task150CaptureError("capture manifest counters or chain tip are invalid")
    if (len(requests) == 0 or len(requests) > 8
            or manifest.get("tool_action_count") != sum(row.get("event_type") == "tool_action" for row in rows)
            or manifest.get("observation_count") != sum(row.get("event_type") == "observation" for row in rows)
            or not isinstance(manifest.get("verifier_reward"), (int, float))
            or isinstance(manifest.get("verifier_reward"), bool)
            or not math.isfinite(float(manifest["verifier_reward"]))):
        raise Task150CaptureError("capture manifest request, event, or reward counters are invalid")
    from handoff.task146.runtime.task146_receipt_auth import (
        Task146ReceiptError, _validate_event_log,
    )

    try:
        _validate_event_log(event_raw, generation_payload={"requests": requests}, root=capture.root)
    except Task146ReceiptError as exc:
        raise Task150CaptureError("production interaction contract rejected capture") from exc
    for request in manifest.get("generation_requests", []):
        for artifact_field in ("input_artifact", "response_artifact"):
            ref = request.get(artifact_field)
            _read_artifact_ref(capture.root, ref, label=f"generation {artifact_field}")
    for ref, label in ((manifest.get("episode_artifact"), "episode"),
                       (manifest.get("verifier_artifact"), "Verifier")):
        artifact_raw = _read_artifact_ref(capture.root, ref, label=label)
        if label == "episode":
            episode_value = json.loads(artifact_raw.decode("utf-8"))
            if not isinstance(episode_value.get("episode_id"), str) or not episode_value["episode_id"]:
                raise Task150CaptureError("capture episode identity is malformed")
    verifier_raw = _read_artifact_ref(capture.root, manifest["verifier_artifact"], label="Verifier")
    verifier_value = json.loads(verifier_raw.decode("utf-8"))
    if float(verifier_value.get("reward")) != manifest.get("verifier_reward"):
        raise Task150CaptureError("Verifier artifact and manifest reward differ")
    return {"status": "UNSIGNED_CAPTURE_VALID", "evidence_class": manifest["evidence_class"],
            "signing_status": manifest["signing_status"], "request_count": manifest["request_count"],
            "event_count": manifest["event_count"], "claim_created": False,
            "observed_receipt_issued": False, "manifest_sha256": claimed}

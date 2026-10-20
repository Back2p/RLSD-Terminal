"""Fail-closed, append-only receipts for one terminal-agent episode.

This module is intentionally model/runtime agnostic.  A generator integration
must call :meth:`record_model_input` immediately before its inference request
and :meth:`record_generator_feedback` with the exact observation value it
received from ``env.step``.  Every event is fsynced before control returns.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, is_dataclass
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import threading
from typing import Any, Mapping


_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_.-]{1,128}$")


class InteractionRecorderError(RuntimeError):
    """Base class for invalid evidence contracts or failed persistence."""


class InteractionRecorderContractError(InteractionRecorderError):
    """An identity or event cannot satisfy the evidence contract."""


class InteractionRecorderWriteError(InteractionRecorderError):
    """Evidence could not be durably appended; the episode must stop."""


def _json_value(value: Any) -> Any:
    """Convert supported values to strict JSON without lossy string fallback."""

    if is_dataclass(value) and not isinstance(value, type):
        return _json_value(asdict(value))
    if isinstance(value, Mapping):
        if any(not isinstance(key, str) for key in value):
            raise InteractionRecorderContractError("JSON object keys must be strings")
        return {key: _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    if isinstance(value, Path):
        return str(value)
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise InteractionRecorderContractError("non-finite numbers are not valid evidence")
        return value
    raise InteractionRecorderContractError(
        f"unsupported evidence value type: {type(value).__name__}"
    )


def canonical_json_bytes(value: Any) -> bytes:
    """Canonical UTF-8 JSON used for equality and event hashes."""

    try:
        return json.dumps(
            _json_value(value),
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise InteractionRecorderContractError(f"cannot encode evidence as JSON: {exc}") from exc


def sha256_json(value: Any) -> str:
    return hashlib.sha256(canonical_json_bytes(value)).hexdigest()


def _required_text(mapping: Mapping[str, Any], key: str, label: str) -> str:
    value = mapping.get(key)
    if not isinstance(value, str) or not value.strip():
        raise InteractionRecorderContractError(f"{label}.{key} must be non-empty text")
    return value


def _required_sha256(mapping: Mapping[str, Any], key: str, label: str) -> str:
    value = _required_text(mapping, key, label).lower()
    if not _SHA256_RE.fullmatch(value):
        raise InteractionRecorderContractError(f"{label}.{key} must be a lowercase SHA256")
    return value


@dataclass(frozen=True)
class EpisodeIdentity:
    """Frozen identity bound to each event in an episode receipt."""

    run_id: str
    task_id: str
    seed: int | str
    slot_id: int | str
    environment: Mapping[str, Any]
    code: Mapping[str, Any]
    trajectory_id: str

    @classmethod
    def from_mapping(cls, values: Mapping[str, Any], trajectory_id: str) -> "EpisodeIdentity":
        if not isinstance(values, Mapping):
            raise InteractionRecorderContractError("identity must be an object")
        run_id = _required_text(values, "run_id", "identity")
        task_id = _required_text(values, "task_id", "identity")
        seed = values.get("seed")
        slot_id = values.get("slot_id")
        if seed is None or isinstance(seed, (dict, list, bool)):
            raise InteractionRecorderContractError("identity.seed must be an integer or text value")
        if not isinstance(seed, (int, str)):
            raise InteractionRecorderContractError("identity.seed must be an integer or text value")
        if slot_id is None or isinstance(slot_id, (dict, list, bool)):
            raise InteractionRecorderContractError("identity.slot_id must be an integer or text value")
        if not isinstance(slot_id, (int, str)):
            raise InteractionRecorderContractError("identity.slot_id must be an integer or text value")
        if not _SAFE_ID_RE.fullmatch(trajectory_id):
            raise InteractionRecorderContractError("trajectory_id contains unsafe characters")

        environment = values.get("environment")
        code = values.get("code")
        if not isinstance(environment, Mapping) or not isinstance(code, Mapping):
            raise InteractionRecorderContractError("environment and code identities must be objects")
        _required_text(environment, "env_class", "identity.environment")
        _required_sha256(environment, "sif_sha256", "identity.environment")
        if "verifier_sha256" not in environment:
            raise InteractionRecorderContractError(
                "identity.environment.verifier_sha256 must be present or explicitly unavailable"
            )
        verifier_sha = environment.get("verifier_sha256")
        if isinstance(verifier_sha, str):
            if not _SHA256_RE.fullmatch(verifier_sha.lower()):
                raise InteractionRecorderContractError(
                    "identity.environment.verifier_sha256 must be SHA256 or explicit unavailable status"
                )
        elif not (
            isinstance(verifier_sha, Mapping)
            and verifier_sha.get("status") in {"NOT_CAPTURED", "UNKNOWN"}
            and verifier_sha.get("value") is None
        ):
            raise InteractionRecorderContractError(
                "identity.environment.verifier_sha256 must be SHA256 or explicit unavailable status"
            )
        _required_text(code, "source_commit", "identity.code")
        _required_sha256(code, "source_sha256", "identity.code")
        _required_text(code, "parser_source", "identity.code")
        _required_sha256(code, "parser_sha256", "identity.code")
        return cls(
            run_id=run_id,
            task_id=task_id,
            seed=seed,
            slot_id=slot_id,
            environment=_json_value(environment),
            code=_json_value(code),
            trajectory_id=trajectory_id,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "task_id": self.task_id,
            "seed": self.seed,
            "slot_id": self.slot_id,
            "environment": _json_value(self.environment),
            "code": _json_value(self.code),
            "trajectory_id": self.trajectory_id,
        }


def available(value: Any, *, detail: str | None = None) -> dict[str, Any]:
    result: dict[str, Any] = {"status": "AVAILABLE", "value": _json_value(value)}
    if detail is not None:
        result["detail"] = detail
    return result


def unavailable(status: str, *, detail: str | None = None) -> dict[str, Any]:
    if status not in {"NOT_CAPTURED", "NOT_APPLICABLE", "NOT_EXPOSED", "UNKNOWN"}:
        raise InteractionRecorderContractError(f"unsupported unavailable status: {status}")
    result: dict[str, Any] = {"status": status, "value": None}
    if detail is not None:
        result["detail"] = detail
    return result


def _captured_or_missing(value: Any, *, detail: str | None = None) -> dict[str, Any]:
    if value is None:
        return unavailable("NOT_CAPTURED", detail=detail)
    return available(value, detail=detail)


class InteractionEvidenceRecorder:
    """Append-only JSONL evidence writer with per-event fsync and hash chaining.

    The episode file is created with ``O_EXCL`` and mode 0600.  It is never
    overwritten.  Any write/fsync failure poisons the writer; later calls fail
    too, so a caller cannot accidentally continue an episode after an uncertain
    evidence write.
    """

    SCHEMA_VERSION = 1

    def __init__(self, path: str | os.PathLike[str], identity: EpisodeIdentity):
        self.path = Path(path)
        self.identity = identity
        self._lock = threading.Lock()
        self._event_index = 0
        self._previous_hash: str | None = None
        self._poisoned = False
        self.path.parent.mkdir(parents=True, exist_ok=True)
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        try:
            fd = os.open(self.path, flags, 0o600)
        except OSError as exc:
            raise InteractionRecorderWriteError(f"cannot create new receipt {self.path}: {exc}") from exc
        try:
            os.fchmod(fd, 0o600)
            os.fsync(fd)
        except OSError as exc:
            self._poisoned = True
            raise InteractionRecorderWriteError(f"cannot initialize receipt {self.path}: {exc}") from exc
        finally:
            os.close(fd)
        self._fsync_directory()
        self._append("episode_started", {"identity": self.identity.to_dict()})

    def _fsync_directory(self) -> None:
        flags = os.O_RDONLY
        if hasattr(os, "O_DIRECTORY"):
            flags |= os.O_DIRECTORY
        try:
            fd = os.open(self.path.parent, flags)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        except OSError as exc:
            self._poisoned = True
            raise InteractionRecorderWriteError(
                f"cannot fsync receipt directory {self.path.parent}: {exc}"
            ) from exc

    def _append(self, event_type: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        with self._lock:
            if self._poisoned:
                raise InteractionRecorderWriteError("recorder is poisoned after a previous write failure")
            base = {
                "schema_version": self.SCHEMA_VERSION,
                "event_index": self._event_index,
                "event_type": event_type,
                "recorded_at": datetime.now(timezone.utc).isoformat(),
                "identity": self.identity.to_dict(),
                "previous_event_sha256": self._previous_hash,
                "payload": _json_value(payload),
            }
            event_hash = hashlib.sha256(canonical_json_bytes(base)).hexdigest()
            record = {**base, "event_sha256": event_hash}
            line = canonical_json_bytes(record) + b"\n"
            fd: int | None = None
            try:
                fd = os.open(self.path, os.O_WRONLY | os.O_APPEND)
                view = memoryview(line)
                written = 0
                while written < len(view):
                    count = os.write(fd, view[written:])
                    if count <= 0:
                        raise OSError("short write while appending interaction receipt")
                    written += count
                os.fsync(fd)
            except OSError as exc:
                self._poisoned = True
                raise InteractionRecorderWriteError(
                    f"could not durably append {event_type} to {self.path}: {exc}"
                ) from exc
            finally:
                if fd is not None:
                    os.close(fd)
            self._event_index += 1
            self._previous_hash = event_hash
            return record

    def record_model_input(self, *, turn_index: int, input_kind: str, model_input: Any) -> dict[str, Any]:
        if input_kind not in {"conversation", "token_ids"}:
            raise InteractionRecorderContractError("input_kind must be conversation or token_ids")
        return self._append(
            "model_input",
            {
                "turn_index": int(turn_index),
                "input_kind": input_kind,
                "model_input": _json_value(model_input),
                "model_input_sha256": sha256_json(model_input),
            },
        )

    def record_action(self, *, turn_index: int, raw_action: str, parser_result: Mapping[str, Any]) -> dict[str, Any]:
        return self._append(
            "assistant_action",
            {
                "turn_index": int(turn_index),
                "raw_action": raw_action,
                "parser_result": _json_value(parser_result),
            },
        )

    def record_tool_feedback(
        self,
        *,
        turn_index: int,
        stdout: Any,
        stderr: Any,
        returncode: Any,
        timed_out: Any,
        next_observation: Any,
        command: Any,
        cwd: Any = None,
        tool_status: str = "EXECUTED",
    ) -> dict[str, Any]:
        if tool_status not in {"EXECUTED", "NOT_APPLICABLE", "FAILED_BEFORE_EXECUTION"}:
            raise InteractionRecorderContractError(f"unsupported tool status: {tool_status}")
        if tool_status == "EXECUTED":
            fields = {
                "command": _captured_or_missing(command),
                "stdout": _captured_or_missing(
                    stdout, detail="environment adapter capture; may be bounded"
                ),
                "stderr": _captured_or_missing(
                    stderr, detail="environment adapter capture; may be bounded"
                ),
                "returncode": _captured_or_missing(returncode),
                "timed_out": _captured_or_missing(timed_out),
                "cwd": _captured_or_missing(cwd),
            }
        else:
            fields = {
                "command": unavailable("NOT_APPLICABLE"),
                "stdout": unavailable("NOT_APPLICABLE"),
                "stderr": unavailable("NOT_APPLICABLE"),
                "returncode": unavailable("NOT_APPLICABLE"),
                "timed_out": unavailable("NOT_APPLICABLE"),
                "cwd": unavailable("NOT_APPLICABLE"),
            }
        fields["next_observation"] = available(
            next_observation,
            detail="exact environment value returned to the pinned generator boundary",
        )
        fields["next_observation_sha256"] = sha256_json(next_observation)
        fields["tool_status"] = tool_status
        fields["turn_index"] = int(turn_index)
        return self._append("tool_feedback", fields)

    def record_generator_feedback(self, *, turn_index: int, observation: Any) -> dict[str, Any]:
        return self._append(
            "generator_feedback",
            {
                "turn_index": int(turn_index),
                "observation": _json_value(observation),
                "observation_sha256": sha256_json(observation),
            },
        )

    def record_verifier_result(
        self,
        *,
        result: Mapping[str, Any],
        evidence_origin: str,
        status: str = "COMPLETED",
    ) -> dict[str, Any]:
        if not evidence_origin:
            raise InteractionRecorderContractError("evidence_origin must be explicit")
        normalized_result: dict[str, Any] = {}
        for key, value in result.items():
            if isinstance(value, Mapping) and value.get("status") in {
                "AVAILABLE",
                "NOT_CAPTURED",
                "NOT_APPLICABLE",
                "NOT_EXPOSED",
                "UNKNOWN",
            }:
                normalized_result[key] = _json_value(value)
            else:
                normalized_result[key] = _captured_or_missing(value)
        return self._append(
            "verifier_result",
            {
                "status": status,
                "evidence_origin": evidence_origin,
                "result": normalized_result,
                "hidden_assertions": unavailable(
                    "NOT_EXPOSED",
                    detail="receipt records only fields returned by the runtime verifier API",
                ),
            },
        )

    def record_verifier_error(self, *, error_type: str, message: str, evidence_origin: str) -> dict[str, Any]:
        return self.record_verifier_result(
            result={"error_type": error_type, "message": message},
            evidence_origin=evidence_origin,
            status="ERROR",
        )

    def record_episode_end(
        self,
        *,
        termination_reason: str,
        reward: Any = None,
        environment_done: Any,
        generation_result: Mapping[str, Any],
    ) -> dict[str, Any]:
        """Mark that the generator constructed and is returning its full result.

        This is deliberately later than ``env.close()``: the response token IDs,
        prompt IDs, and loss mask must already have been postprocessed.  A
        length stop is still a completed *generator result*, not proof that the
        task succeeded or that the environment reached its terminal verifier.
        """

        if not isinstance(generation_result, Mapping):
            raise InteractionRecorderContractError("generation_result must be an object")
        reward_field = available(reward) if reward is not None else unavailable("NOT_CAPTURED")
        return self._append(
            "generator_result_completed",
            {
                "termination_reason": termination_reason,
                "reward": reward_field,
                "environment_done": _captured_or_missing(environment_done),
                "generation_result": _json_value(generation_result),
            },
        )

    def record_episode_abort(
        self, *, stage: str, error_type: str
    ) -> dict[str, Any]:
        """Mark a known generator exception without claiming result completion."""

        if not stage or not isinstance(stage, str):
            raise InteractionRecorderContractError("abort stage must be non-empty text")
        if not error_type or not isinstance(error_type, str):
            raise InteractionRecorderContractError("abort error_type must be non-empty text")
        return self._append(
            "generator_result_aborted",
            {"stage": stage, "error_type": error_type},
        )


__all__ = [
    "EpisodeIdentity",
    "InteractionEvidenceRecorder",
    "InteractionRecorderContractError",
    "InteractionRecorderError",
    "InteractionRecorderWriteError",
    "available",
    "canonical_json_bytes",
    "sha256_json",
    "unavailable",
]

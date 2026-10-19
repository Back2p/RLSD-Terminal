from __future__ import annotations

import hashlib
import json
import re
import unittest

from task90_action_parser import (
    RULE_ID,
    TRAIN_VALID_COMMAND_HEADS,
    TRAIN_VALID_COMMAND_HEADS_SHA256,
    recover_terminal_action,
    wrap_strict_parser,
)


DONE_RE = re.compile(r"<action>\s*done\s*</action>", re.IGNORECASE)
COMMAND_RE = re.compile(r"<command>\s*(.*?)\s*</command>", re.IGNORECASE | re.DOTALL)


def strict_reference(response: str) -> dict[str, str | None]:
    """Exact frozen implementation semantics from the pinned env source."""
    if DONE_RE.search(response):
        return {"type": "done", "command": None}
    matches = COMMAND_RE.findall(response)
    if matches:
        command = matches[-1].strip()
        if command.lower() == "done":
            return {"type": "done", "command": None}
        return {"type": "command", "command": command}
    return {"type": "invalid", "command": None}


# The command suffix is byte-for-byte from Task89 TRAIN provenance:
# update 4, task_000000_ed4f1aa3, rollout 12cf9979611e4e119077df10ddb19a32,
# turn 2. The model's preceding free-form thought is intentionally redacted.
TRAIN_DERIVED_SUFFIX = (
    "\n\nmkdir -p /mnt/data/ywj/home/user/doc_compressed "
    "/mnt/data/ywj/home/user/doc_extracted<|im_end|>"
)
TRAIN_DERIVED_RESPONSE = "<think>[TRAIN THOUGHT REDACTED]</think>" + TRAIN_DERIVED_SUFFIX
EXPECTED_RECOVERED_COMMAND = (
    "mkdir -p /mnt/data/ywj/home/user/doc_compressed "
    "/mnt/data/ywj/home/user/doc_extracted"
)

# Exact shell suffix from the frozen Task86 M3 TRAIN provenance record:
# U1, task_000000_86043975, rollout fcdc51a89370463ab3432ac86d8b322f,
# turn 5. Only preceding model thought is redacted.
M3_TRAIN_DERIVED_COMMAND = (
    'mkdir -p /mnt/data/ywj/home/user/web_project && '
    'python3 -m venv /mnt/data/ywj/home/user/web_project/venv && '
    'echo -e "OK\\n" > /mnt/data/ywj/home/user/web_project/.venv_created'
)
M3_TRAIN_DERIVED_RESPONSE = (
    "<think>[TRAIN THOUGHT REDACTED]</think>"
    + M3_TRAIN_DERIVED_COMMAND
    + "<|im_end|>"
)


class Task90ParserTests(unittest.TestCase):
    def test_allowlist_hash_uses_canonical_sorted_json(self) -> None:
        canonical = json.dumps(
            sorted(TRAIN_VALID_COMMAND_HEADS),
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
        self.assertEqual(
            hashlib.sha256(canonical).hexdigest(),
            TRAIN_VALID_COMMAND_HEADS_SHA256,
        )

    def test_strict_valid_and_done_outputs_are_byte_behavior_identical(self) -> None:
        valid = [
            "<think>x</think><command>mkdir -p /tmp/a</command>",
            "<think>x</think><command>echo hi > /tmp/a</command>",
            "<think>x</think><action>done</action>",
            "<think>x</think><command> echo hi </command> trailing",
            "<command>first</command><command>second</command>",
            "<think><action>done</action></think><command>ignored</command>",
        ]
        parser = wrap_strict_parser(strict_reference)
        for response in valid:
            self.assertEqual(parser(response), strict_reference(response))


    def test_real_train_derived_unambiguous_raw_action_is_recovered_exactly(self) -> None:
        events: list[dict] = []
        result = recover_terminal_action(
            TRAIN_DERIVED_RESPONSE, strict_reference, on_recovery=events.append
        )
        self.assertEqual(
            strict_reference(TRAIN_DERIVED_RESPONSE),
            {"type": "invalid", "command": None},
        )
        self.assertEqual(
            result, {"type": "command", "command": EXPECTED_RECOVERED_COMMAND}
        )
        self.assertEqual(
            events,
            [
                {
                    "rule_id": RULE_ID,
                    "raw_response_sha256": hashlib.sha256(
                        TRAIN_DERIVED_RESPONSE.encode()
                    ).hexdigest(),
                    "candidate_command_sha256": hashlib.sha256(
                        EXPECTED_RECOVERED_COMMAND.encode()
                    ).hexdigest(),
                    "candidate_command_length": len(EXPECTED_RECOVERED_COMMAND),
                    "command_head": "mkdir",
                }
            ],
        )


    def test_task86_m3_train_format_error_is_recovered_without_rewriting_command(self) -> None:
        self.assertEqual(
            strict_reference(M3_TRAIN_DERIVED_RESPONSE),
            {"type": "invalid", "command": None},
        )
        recovered = recover_terminal_action(
            M3_TRAIN_DERIVED_RESPONSE, strict_reference
        )
        self.assertEqual(
            recovered,
            {"type": "command", "command": M3_TRAIN_DERIVED_COMMAND},
        )


    def test_recovery_is_stateless_over_2048_identical_cpu_calls(self) -> None:
        observed: list[tuple[str | None, str | None]] = []
        parser = wrap_strict_parser(
            strict_reference,
            on_recovery=lambda event: observed.append(
                (event["raw_response_sha256"], event["candidate_command_sha256"])
            ),
        )
        expected = parser(TRAIN_DERIVED_RESPONSE)
        for _ in range(2048):
            self.assertEqual(parser(TRAIN_DERIVED_RESPONSE), expected)
        self.assertEqual(len(observed), 2049)
        self.assertEqual(len(set(observed)), 1)


    def test_fail_closed_for_prose_ambiguous_multiline_and_markup(self) -> None:
        rejected = [
            "plain prose without an action",
            "</think>Here is the command: mkdir -p /tmp/a",
            "</think>mkdir -p /tmp/a\necho done",
            "</think>```bash\nmkdir -p /tmp/a\n```",
            "</think><command>mkdir -p /tmp/a",
            "</think><action>continue</action> mkdir -p /tmp/a",
            "</think><|im_start|>mkdir -p /tmp/a",
            "</think>mkdir -p /tmp/a<|im_end|>; rm -rf /tmp/b<|im_end|>",
            "</think>unknown_tool --help",
            "</think>mkdir 'unterminated",
            "</think>mkdir -p /tmp/a",
            "</think>mkdir -p /tmp/a &&",
            "</think>Answer: mkdir -p /tmp/a",
            "</think>mkdir -p /tmp/a\n[tool output]",
        ]
        for response in rejected:
            with self.subTest(response=response):
                self.assertEqual(
                    recover_terminal_action(response, strict_reference),
                    {"type": "invalid", "command": None},
                )


    def test_existing_multiple_tag_strict_parser_behavior_is_not_reinterpreted(self) -> None:
        response = "<command>first</command><command>second</command>"
        self.assertEqual(
            recover_terminal_action(response, strict_reference),
            {"type": "command", "command": "second"},
        )


if __name__ == "__main__":
    unittest.main()

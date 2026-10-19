"""Task90-only, fail-closed recovery for one raw shell action after </think>.

This module does not replace or edit the frozen strict parser.  Production
integration injects ``wrap_strict_parser`` around that exact function.
"""

from __future__ import annotations

import hashlib
import re
import shlex
from collections.abc import Callable, Mapping
from typing import Any


RULE_ID = "task90_raw_single_line_command_after_final_think_v1"
TRAIN_VALID_COMMAND_HEADS = frozenset(
    {
        "cd",
        "mkdir",
        "python3",
    }
)
TRAIN_VALID_COMMAND_HEADS_SHA256 = (
    "69ffb3d258c4eccfa84bab556b342749a4b52cd7b988ffbcda8bca904f4f50a6"
)

_THINK_CLOSE = "</think>"
_MESSAGE_END = "<|im_end|>"
_STRUCTURAL_TOKEN_RE = re.compile(
    r"<\|(?:im_start|im_sep|im_end|endoftext)\|>|</?(?:command|action|think)(?:\s|>)",
    flags=re.IGNORECASE,
)


def _candidate_from_invalid_response(
    response: str,
    *,
    known_command_heads: frozenset[str] = TRAIN_VALID_COMMAND_HEADS,
) -> str | None:
    """Return an exact, uniquely delimited shell payload or ``None``.

    Rule order is intentional:
      1. The caller gives strict parsing priority.
      2. Use only bytes after the final literal ``</think>``.
      3. Strip outer whitespace as the strict parser would strip a tag body.
      4. Require and strip exactly one terminal serialized ``<|im_end|>`` boundary token.
      5. Reject multiline text, fences, structural tokens and unrecognized heads.
      6. Require shell tokenization and a command head observed in eligible
         malformed TRAIN positives (a strict subset of valid M3 TRAIN heads).

    No text is searched for an embedded command, rewritten, shell-expanded, or
    selected from multiple candidates. The returned command is the original
    single-line suffix (apart from outer whitespace and the message-end token).
    """
    if not isinstance(response, str) or _THINK_CLOSE not in response:
        return None

    suffix = response.rsplit(_THINK_CLOSE, 1)[1].strip()
    if not suffix.endswith(_MESSAGE_END):
        return None
    suffix = suffix[: -len(_MESSAGE_END)].rstrip()

    if not suffix or "\n" in suffix or "\r" in suffix or "```" in suffix:
        return None
    if _STRUCTURAL_TOKEN_RE.search(suffix):
        return None

    try:
        tokens = shlex.split(suffix, posix=True)
    except ValueError:
        return None
    if not tokens:
        return None

    command_head = tokens[0].rsplit("/", 1)[-1].casefold()
    if command_head not in known_command_heads:
        return None

    # This narrow allowlist is the intersection of heads observed in strict-
    # valid M3 TRAIN commands and the malformed TRAIN positives selected for
    # this rule. The entire suffix must be a single line and is returned
    # unchanged; this is not a prose-to-command extractor. Shell controls and
    # redirections remain part of the original action payload, not rewrites.
    if suffix.endswith((";", "&&", "||", "|", "&", "\\")):
        return None

    return suffix


def recover_terminal_action(
    response: str,
    strict_parser: Callable[[str], dict[str, Any]],
    *,
    on_recovery: Callable[[Mapping[str, Any]], None] | None = None,
    known_command_heads: frozenset[str] = TRAIN_VALID_COMMAND_HEADS,
) -> dict[str, Any]:
    """Apply the Task90 recovery only after the frozen strict parser rejects."""
    strict_result = strict_parser(response)
    if strict_result.get("type") != "invalid":
        return strict_result

    candidate = _candidate_from_invalid_response(
        response, known_command_heads=known_command_heads
    )
    if candidate is None:
        return strict_result

    recovered = strict_parser(f"<command>{candidate}</command>")
    if recovered.get("type") != "command" or recovered.get("command") != candidate.strip():
        return strict_result

    if on_recovery is not None:
        on_recovery(
            {
                "rule_id": RULE_ID,
                "raw_response_sha256": hashlib.sha256(response.encode("utf-8")).hexdigest(),
                "candidate_command_sha256": hashlib.sha256(candidate.encode("utf-8")).hexdigest(),
                "candidate_command_length": len(candidate),
                "command_head": candidate.split(None, 1)[0].rsplit("/", 1)[-1].casefold(),
            }
        )
    return recovered


def wrap_strict_parser(
    strict_parser: Callable[[str], dict[str, Any]],
    *,
    on_recovery: Callable[[Mapping[str, Any]], None] | None = None,
) -> Callable[[str], dict[str, Any]]:
    """Create a Task90 wrapper without modifying the frozen parser function."""
    def task90_parser(response: str) -> dict[str, Any]:
        return recover_terminal_action(
            response, strict_parser, on_recovery=on_recovery
        )

    task90_parser.__name__ = "task90_parser_wrapper"
    task90_parser.__qualname__ = "task90_parser_wrapper"
    return task90_parser


def install_task90_parser(
    parser_module: Any,
    *,
    on_recovery: Callable[[Mapping[str, Any]], None] | None = None,
) -> Callable[[str], dict[str, Any]]:
    """Patch only the imported parser symbol used by the pinned env class.

    The original function is returned for provenance and is not overwritten in
    place; the module attribute is rebound to a wrapper around that function.
    """
    strict_parser = getattr(parser_module, "extract_terminal_action", None)
    if not callable(strict_parser):
        raise TypeError("pinned parser module has no callable extract_terminal_action")
    wrapper = wrap_strict_parser(strict_parser, on_recovery=on_recovery)
    parser_module.extract_terminal_action = wrapper
    return strict_parser

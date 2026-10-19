"""Task86-only, hash-bound repair for SkyRL's path-name Qwen3 heuristic.

This module does not change the frozen SkyRL package. The runner installs the
selector only in its isolated Task86 driver process, after verifying the exact
M2 model tree/config and the pinned selector/template source bytes.
"""

from __future__ import annotations

import hashlib
import importlib
import json
from pathlib import Path
from typing import Any, Callable


class TemplateOverrideError(RuntimeError):
    pass


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _canonical_path(value: Any) -> Path | None:
    try:
        return Path(str(value)).expanduser().resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        return None


def make_path_scoped_selector(
    original_selector: Callable[[str], str | None],
    *,
    model_root: Path,
    qwen3_template: str,
) -> Callable[[str], str | None]:
    """Return the existing Qwen3 template only for one exact verified model path."""
    root = model_root.resolve(strict=True)
    if not isinstance(qwen3_template, str) or not qwen3_template:
        raise TemplateOverrideError("the pinned qwen3_thinking template is missing")

    def select(model_name: str) -> str | None:
        if _canonical_path(model_name) == root:
            return qwen3_template
        return original_selector(model_name)

    return select


def install_m2_qwen3_template_override(
    *,
    model_root: Path,
    baseline_model_root: Path,
    expected_model_tree_sha256: str,
    observed_model_tree_sha256: str,
    expected_config_sha256: str,
    expected_utils_sha256: str,
    expected_generator_sha256: str,
    expected_utils_path: Path,
    expected_generator_path: Path,
) -> dict[str, Any]:
    """Verify the frozen runtime/M2 identity, then patch only this process.

    The original heuristic must still reproduce the defect (M0 selects a
    template, M2 does not); otherwise this narrowly scoped recovery fails
    closed instead of masking a changed runtime.
    """
    root = model_root.resolve(strict=True)
    baseline = baseline_model_root.resolve(strict=True)
    config_path = root / "config.json"
    if observed_model_tree_sha256 != expected_model_tree_sha256:
        raise TemplateOverrideError("M2 model tree does not match its frozen identity")
    config_sha = sha256_file(config_path)
    if config_sha != expected_config_sha256:
        raise TemplateOverrideError("M2 config.json does not match its frozen SHA256")
    config = json.loads(config_path.read_text(encoding="utf-8"))
    if config.get("model_type") != "qwen3":
        raise TemplateOverrideError("hash-bound M2 config is not model_type=qwen3")

    utils = importlib.import_module("skyrl_train.generators.utils")
    generator_module = importlib.import_module("skyrl_train.generators.skyrl_gym_generator")
    utils_path = Path(utils.__file__).resolve(strict=True)
    generator_path = Path(generator_module.__file__).resolve(strict=True)
    if utils_path != expected_utils_path.resolve(strict=True):
        raise TemplateOverrideError(f"unexpected SkyRL selector import path: {utils_path}")
    if generator_path != expected_generator_path.resolve(strict=True):
        raise TemplateOverrideError(f"unexpected SkyRL generator import path: {generator_path}")
    utils_sha = sha256_file(utils_path)
    generator_sha = sha256_file(generator_path)
    if utils_sha != expected_utils_sha256 or generator_sha != expected_generator_sha256:
        raise TemplateOverrideError("pinned SkyRL template-selection source hashes changed")

    original = utils.get_custom_chat_template
    generator_original = generator_module.get_custom_chat_template
    if original is not generator_original:
        raise TemplateOverrideError("SkyRL selector aliases differ; refusing ambiguous patch")
    baseline_template = original(str(baseline))
    m2_template_before = original(str(root))
    templates = getattr(utils, "CUSTOM_CHAT_TEMPLATES", None)
    if not isinstance(templates, dict) or not isinstance(templates.get("qwen3_thinking"), str):
        raise TemplateOverrideError("the exact pinned qwen3_thinking template is unavailable")
    qwen3_template = templates["qwen3_thinking"]
    if baseline_template != qwen3_template:
        raise TemplateOverrideError("baseline M0 no longer selects the pinned Qwen3 template")
    if m2_template_before is not None:
        raise TemplateOverrideError("the path-name failure no longer reproduces for frozen M2")

    selector = make_path_scoped_selector(original, model_root=root, qwen3_template=qwen3_template)
    utils.get_custom_chat_template = selector
    generator_module.get_custom_chat_template = selector
    if utils.get_custom_chat_template(str(root)) != baseline_template:
        raise TemplateOverrideError("M2 did not resolve to the byte-identical M0 Qwen3 template")
    if generator_module.get_custom_chat_template(str(root)) != baseline_template:
        raise TemplateOverrideError("SkyRL generator module did not receive the patched selector")

    return {
        "status": "TASK98_M2PRIME_QWEN3_TEMPLATE_OVERRIDE_INSTALLED",
        "scope": "current Task98 Ray worker only; exact M2-prime model root only",
        "model_root": str(root),
        "baseline_model_root": str(baseline),
        "m2_model_type": config["model_type"],
        "m2_config_sha256": config_sha,
        "m2_model_tree_sha256": observed_model_tree_sha256,
        "selector_source_path": str(utils_path),
        "selector_source_sha256": utils_sha,
        "generator_source_path": str(generator_path),
        "generator_source_sha256": generator_sha,
        "m2_template_before_override": None,
        "baseline_template_sha256": hashlib.sha256(baseline_template.encode("utf-8")).hexdigest(),
        "m2_template_sha256": hashlib.sha256(utils.get_custom_chat_template(str(root)).encode("utf-8")).hexdigest(),
        "same_template_bytes_as_m0": utils.get_custom_chat_template(str(root)) == baseline_template,
        "non_m2_paths_delegate_to_original_selector": True,
        "model_loads": 0,
        "forward_calls": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
    }

"""Run the frozen TASK03 trainer with a TASK04 LR-LOW checkpoint contract.

Protocol 166 avoids the historical task03_optimizer_contract module name
entirely. The frozen TASK03 source is hash-verified, then exactly two import
sites are rewritten in memory to the unique TASK04 LR-LOW contract module.
No loss, optimizer, rollout, reward, or model code is otherwise changed.
"""

from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path


EXPECTED_TRAINER_SHA256 = "fbd06f09062680a70f6a5f98b5d339978ae6343bc4138a1348a45f45909a456d"
LEGACY_IMPORT = b"from task03_optimizer_contract import"
LR_LOW_IMPORT = b"from task04_lr_low_optimizer_contract import"
EXPECTED_IMPORT_REPLACEMENTS = 2


def build_lr_low_compat_trainer_bytes(trainer_bytes: bytes) -> bytes:
    """Return the exact frozen trainer with only the contract import name changed."""
    observed = trainer_bytes.count(LEGACY_IMPORT)
    if observed != EXPECTED_IMPORT_REPLACEMENTS:
        raise RuntimeError(
            "unexpected frozen trainer contract-import count: "
            f"expected={EXPECTED_IMPORT_REPLACEMENTS}, observed={observed}"
        )
    patched = trainer_bytes.replace(LEGACY_IMPORT, LR_LOW_IMPORT)
    if LEGACY_IMPORT in patched:
        raise RuntimeError("legacy TASK03 optimizer-contract import remains after patch")
    if patched.count(LR_LOW_IMPORT) != EXPECTED_IMPORT_REPLACEMENTS:
        raise RuntimeError("TASK04 LR-LOW optimizer-contract import count is not exact")
    return patched


def main() -> None:
    trainer_path = Path(os.environ["TASK03_TRAINER_SOURCE"]).resolve(strict=True)
    arm = os.environ.get("TASK04_LR_ARM")
    if arm != "LR-LOW":
        raise RuntimeError("Protocol 166 bootstrap is LR-LOW-only; LR-HIGH is not authorized")

    common_runtime = Path(__file__).resolve().parent
    contract_path = common_runtime / "task04_lr_low_optimizer_contract.py"
    if not contract_path.is_file() or contract_path.is_symlink():
        raise RuntimeError(f"unique TASK04 LR-LOW contract is missing or symlinked: {contract_path}")
    sys.path.insert(0, str(common_runtime))

    import task04_lr_low_optimizer_contract as contract

    if Path(contract.__file__).resolve() != contract_path.resolve():
        raise RuntimeError("unique TASK04 LR-LOW optimizer contract resolved from the wrong path")
    if tuple(contract.MILESTONE_STEPS) != (10,):
        raise RuntimeError(f"TASK04 checkpoint schedule is not final-only: {contract.MILESTONE_STEPS}")
    if contract.FUTURE_ARM_PAIRS != 1:
        raise RuntimeError("TASK04 LR-LOW disk reservation contract must reserve one future arm")

    trainer_bytes = trainer_path.read_bytes()
    trainer_sha = hashlib.sha256(trainer_bytes).hexdigest()
    if trainer_sha != EXPECTED_TRAINER_SHA256:
        raise RuntimeError(f"frozen TASK03 trainer SHA256 mismatch: {trainer_sha}")
    compat_bytes = build_lr_low_compat_trainer_bytes(trainer_bytes)
    compat_sha = hashlib.sha256(compat_bytes).hexdigest()
    print(f"TASK04_LR_LOW_COMPAT_TRAINER_SHA256={compat_sha}", flush=True)

    # Ray workers inherit PYTHONPATH from the launcher. Because the patched
    # trainer imports a globally unique module name, TASK03 runtime path order
    # can no longer select the (5,10,20) contract by name collision.
    sys.argv = [str(trainer_path), *sys.argv[1:]]
    namespace = {
        "__name__": "__main__",
        "__file__": str(trainer_path),
        "__package__": None,
        "__cached__": None,
    }
    exec(compile(compat_bytes, str(trainer_path), "exec"), namespace, namespace)


if __name__ == "__main__":
    main()

"""Run the exact frozen TASK03 trainer with a TASK04-only checkpoint contract."""

from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path


EXPECTED_TRAINER_SHA256 = "fbd06f09062680a70f6a5f98b5d339978ae6343bc4138a1348a45f45909a456d"


def main() -> None:
    trainer_path = Path(os.environ["TASK03_TRAINER_SOURCE"]).resolve(strict=True)
    contract_dir = Path(os.environ["TASK04_ARM_CONTRACT_DIR"]).resolve(strict=True)
    arm = os.environ.get("TASK04_LR_ARM")
    if arm not in {"LR-LOW", "LR-HIGH"}:
        raise RuntimeError("TASK04_LR_ARM must be exactly LR-LOW or LR-HIGH")
    expected_future_pairs = 1 if arm == "LR-LOW" else 0
    contract_path = contract_dir / "task03_optimizer_contract.py"
    if not contract_path.is_file() or contract_path.is_symlink():
        raise RuntimeError(f"arm-local TASK04 contract shim is missing or symlinked: {contract_path}")

    # Resolve the driver import from the arm directory before loading any code.
    sys.path.insert(0, str(contract_dir))
    common_runtime = str(Path(__file__).resolve().parent)
    if common_runtime not in sys.path:
        sys.path.insert(1, common_runtime)
    import task03_optimizer_contract as contract

    if Path(contract.__file__).resolve() != contract_path.resolve():
        raise RuntimeError("TASK04 arm-local optimizer contract did not win Python import resolution")
    if tuple(contract.MILESTONE_STEPS) != (10,):
        raise RuntimeError(f"TASK04 checkpoint schedule is not final-only: {contract.MILESTONE_STEPS}")
    if contract.FUTURE_ARM_PAIRS != expected_future_pairs:
        raise RuntimeError("TASK04 arm disk reservation contract does not match the selected arm")

    trainer_bytes = trainer_path.read_bytes()
    trainer_sha = hashlib.sha256(trainer_bytes).hexdigest()
    if trainer_sha != EXPECTED_TRAINER_SHA256:
        raise RuntimeError(f"frozen TASK03 trainer SHA256 mismatch: {trainer_sha}")

    # Keep this bootstrap directory and both arm/common runtime roots on
    # PYTHONPATH so Ray workers resolve the same shim independently.
    if contract_dir not in map(Path, (entry for entry in sys.path if entry)):
        sys.path.insert(0, str(contract_dir))
    sys.argv = [str(trainer_path), *sys.argv[1:]]
    namespace = {
        "__name__": "__main__",
        "__file__": str(trainer_path),
        "__package__": None,
        "__cached__": None,
    }
    exec(compile(trainer_bytes, str(trainer_path), "exec"), namespace, namespace)


if __name__ == "__main__":
    main()

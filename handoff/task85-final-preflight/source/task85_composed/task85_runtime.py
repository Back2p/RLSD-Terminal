"""Task85-only integration for the frozen Task83 training entrypoint."""

from __future__ import annotations

from types import ModuleType
from typing import Any


def install_task85_experiment_builder(pilot_module: ModuleType) -> None:
    """Install the Task85 trainer mixin before the real Task83 class is built.

    Task83's ``TurnCreditTrainerMixin`` precedes ``RayPPOTrainer`` in the
    concrete trainer MRO and overrides ``build_dataloader``. This narrowly
    scoped wrapper substitutes a Task85-only subclass while the real
    ``build_experiment_classes`` function constructs ``TurnCreditTrainer``.
    In diagnostic mode the wrapper delegates past the historical mixin to the
    accepted RayPPOTrainer SamplerFix; otherwise ``super()`` preserves the
    Task83 Mixin implementation unchanged.
    """
    from skyrl_train.task85_diagnostic_sampler import task85_fixed_sampler_enabled

    original_mixin = pilot_module.TurnCreditTrainerMixin
    original_builder = pilot_module.build_experiment_classes

    class Task85DiagnosticTrainerMixin(original_mixin):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            cfg = kwargs.get("cfg", args[0] if args else None)
            diagnostic_enabled = task85_fixed_sampler_enabled()
            if diagnostic_enabled:
                if cfg is None:
                    raise RuntimeError("Task85 diagnostic trainer requires its resolved config")
                turn_credit_cfg = cfg.trainer.get("turn_credit")
                if turn_credit_cfg is None or "save_final_export" not in turn_credit_cfg:
                    raise RuntimeError(
                        "Task85 requires explicit trainer.turn_credit.save_final_export configuration"
                    )
                # This is a Task85-only artifact policy. It does not change
                # model, sampling, loss, optimizer, or training data.
                turn_credit_cfg.save_final_export = False
                if bool(turn_credit_cfg.save_final_export):
                    raise RuntimeError("Task85 final HF export must be disabled")
            super().__init__(*args, **kwargs)

        def build_dataloader(self, dataset, is_train=True):
            if task85_fixed_sampler_enabled():
                # Skip TurnCreditTrainerMixin's historical sequential loader
                # and delegate to the accepted SamplerFix in RayPPOTrainer.
                return super(original_mixin, self).build_dataloader(dataset, is_train=is_train)
            # With the Task85 guard off, preserve Task83 Mixin behavior exactly.
            return super().build_dataloader(dataset, is_train=is_train)

    def build_task85_experiment_classes():
        pilot_module.TurnCreditTrainerMixin = Task85DiagnosticTrainerMixin
        try:
            # This is the actual Task83 class builder; its nested trainer now
            # receives the Task85-only Mixin in the original class position.
            return original_builder()
        finally:
            pilot_module.TurnCreditTrainerMixin = original_mixin

    pilot_module.build_experiment_classes = build_task85_experiment_classes

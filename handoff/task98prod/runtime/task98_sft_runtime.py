"""Task98 SFT data path used by the production Trainer integration.

This module contains no model factory. Callers must validate frozen inputs and
inject an already-created model; the Task98-R qualification path never does so.
"""
from __future__ import annotations

from typing import Any, Mapping, Sequence


class Task98ActionDataset:
    """Map validated Task97 Action rows plus explicit zero-weight pads."""

    def __init__(self, rows: Sequence[Mapping[str, Any]]) -> None:
        if not rows:
            raise ValueError("Task98 SFT dataset cannot be empty")
        self._rows = list(rows)
        ids = [str(row.get("example_id", "")) for row in self._rows]
        if not all(ids) or len(ids) != len(set(ids)):
            raise ValueError("Task98 SFT rows require unique nonempty example_id values")
        for row in self._rows:
            weight = float(row.get("task98_sample_weight", -1))
            padding = bool(row.get("task98_padding", False))
            if weight not in (0.0, 1.0) or padding != (weight == 0.0):
                raise ValueError("Task98 padding flag and sample weight disagree")
            ids_row = row.get("input_ids") or []
            labels = row.get("labels") or []
            action_mask = row.get("action_loss_mask") or []
            attention = row.get("attention_mask") or []
            if not ids_row or not (len(ids_row) == len(labels) == len(action_mask) == len(attention)):
                raise ValueError("Task98 token, label, action-mask and attention lengths differ")
            if any((int(label) != -100) != bool(mask)
                   for label, mask in zip(labels, action_mask)):
                raise ValueError("Task98 labels are not exactly the independent Action mask")
            if bool(action_mask[0]):
                raise ValueError("Task98 causal loss would drop an Action target at sequence position zero")
            if not any(int(mask) for mask in action_mask):
                raise ValueError("Task98 rows, including zero-weight padding, need Action targets")

    def __len__(self) -> int:
        return len(self._rows)

    def __getitem__(self, index: int) -> dict[str, Any]:
        row = self._rows[index]
        return {
            "input_ids": [int(x) for x in row["input_ids"]],
            "attention_mask": [int(x) for x in row["attention_mask"]],
            "labels": [int(x) for x in row["labels"]],
            "action_loss_mask": [int(x) for x in row["action_loss_mask"]],
            "sample_weight": float(row["task98_sample_weight"]),
            "example_id": str(row["example_id"]),
            "is_padding": bool(row["task98_padding"]),
        }


def build_task98_training_dataset(rows: Sequence[Mapping[str, Any]], world_size: int = 8
                                 ) -> tuple[Task98ActionDataset, dict[str, Any]]:
    """Production data-path constructor: frozen rows -> zero-weight pad -> Dataset.

    Padding is metadata, not a duplicate positive example. The function is
    pure Python and does not import torch or initialize a model.
    """
    from task98_sft_batch import with_zero_weight_padding

    padded = with_zero_weight_padding([dict(row) for row in rows], world_size=world_size)
    dataset = Task98ActionDataset(padded)
    weights = [float(dataset[index]["sample_weight"]) for index in range(len(dataset))]
    summary = {
        "real_examples": sum(weight == 1.0 for weight in weights),
        "padding_rows": sum(weight == 0.0 for weight in weights),
        "dataset_rows": len(dataset),
        "unique_example_ids": len({dataset[index]["example_id"] for index in range(len(dataset))}),
        "action_tokens": sum(sum(int(value) for value in dataset[index]["action_loss_mask"])
                              for index in range(len(dataset)) if weights[index] == 1.0),
        "world_size": int(world_size),
    }
    if summary["real_examples"] != len(rows):
        raise AssertionError("Task98 production dataset lost a positive Action example")
    if summary["unique_example_ids"] != summary["dataset_rows"]:
        raise AssertionError("Task98 production dataset has duplicate identities")
    return dataset, summary


class Task98ActionCollator:
    """Pad a Trainer batch while preserving every row's weight and identity."""

    def __init__(self, pad_token_id: int) -> None:
        self.pad_token_id = int(pad_token_id)

    def __call__(self, features: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        if not features:
            raise ValueError("Task98 collator received an empty batch")
        import torch

        lengths = [len(row["input_ids"]) for row in features]
        if any(length <= 0 for length in lengths):
            raise ValueError("Task98 collator received an empty token sequence")
        width = max(lengths)
        batch_size = len(features)
        input_ids = torch.full((batch_size, width), self.pad_token_id, dtype=torch.long)
        attention_mask = torch.zeros((batch_size, width), dtype=torch.long)
        labels = torch.full((batch_size, width), -100, dtype=torch.long)
        weights = torch.empty((batch_size,), dtype=torch.float32)
        padding_flags = torch.empty((batch_size,), dtype=torch.bool)
        example_ids: list[str] = []

        for index, row in enumerate(features):
            ids = [int(x) for x in row["input_ids"]]
            row_attention = [int(x) for x in row["attention_mask"]]
            row_labels = [int(x) for x in row["labels"]]
            action_mask = [int(x) for x in row["action_loss_mask"]]
            if not (len(ids) == len(row_attention) == len(row_labels) == len(action_mask)):
                raise ValueError("Task98 collator found misaligned token fields")
            if any((label != -100) != bool(mask)
                   for label, mask in zip(row_labels, action_mask)):
                raise ValueError("Task98 collator found a label outside the Action mask")
            if bool(action_mask[0]):
                raise ValueError("Task98 collator found an Action target at unscoreable position zero")
            size = len(ids)
            input_ids[index, :size] = torch.tensor(ids, dtype=torch.long)
            attention_mask[index, :size] = torch.tensor(row_attention, dtype=torch.long)
            labels[index, :size] = torch.tensor(row_labels, dtype=torch.long)
            weight = float(row["sample_weight"])
            is_padding = bool(row["is_padding"])
            if weight not in (0.0, 1.0) or is_padding != (weight == 0.0):
                raise ValueError("Task98 collator found inconsistent padding weight")
            if not any(action_mask):
                raise ValueError("Task98 collator cannot accept a row without Action targets")
            weights[index] = weight
            padding_flags[index] = is_padding
            example_ids.append(str(row["example_id"]))

        if len(example_ids) != len(set(example_ids)):
            raise ValueError("Task98 collator received duplicate example IDs in one batch")
        return {
            "input_ids": input_ids,
            "attention_mask": attention_mask,
            "labels": labels,
            "task98_sample_weight": weights,
            "task98_is_padding": padding_flags,
            "task98_example_ids": example_ids,
        }


def task98_action_only_loss(
    logits: Any,
    labels: Any,
    sample_weights: Any,
    global_active_examples: int,
    world_size: int,
) -> Any:
    """Task86's frozen per-example action-token mean, with explicit row weights."""
    import torch
    import torch.nn.functional as F

    if logits.ndim != 3 or labels.ndim != 2 or logits.shape[:2] != labels.shape:
        raise ValueError("Task98 expected [batch, sequence, vocab] logits and aligned labels")
    if sample_weights.ndim != 1 or sample_weights.shape[0] != labels.shape[0]:
        raise ValueError("Task98 row weights do not align with the Trainer batch")
    if not torch.isfinite(sample_weights).all() or torch.any(sample_weights < 0):
        raise ValueError("Task98 row weights must be finite and nonnegative")
    if int(global_active_examples) <= 0 or int(world_size) <= 0:
        raise ValueError("Task98 global active-example denominator must be positive")

    shift_logits = logits[..., :-1, :].contiguous().float()
    shift_labels = labels[..., 1:].contiguous()
    token_loss = F.cross_entropy(
        shift_logits.view(-1, shift_logits.shape[-1]),
        shift_labels.view(-1), ignore_index=-100, reduction="none",
    ).view(shift_labels.shape)
    token_mask = shift_labels.ne(-100)
    counts = token_mask.sum(dim=1)
    if torch.any(counts == 0):
        raise ValueError("Task98 batch contains a row with no Action target")
    per_example = (token_loss * token_mask).sum(dim=1) / counts
    weights = sample_weights.to(device=logits.device, dtype=per_example.dtype)
    loss = (per_example * weights).sum() * (int(world_size) / float(global_active_examples))
    if not torch.isfinite(loss):
        raise ValueError("Task98 action-only loss is non-finite")
    return loss


def make_task98_trainer(base_trainer: type, dist_module: Any | None = None,
                        batch_audit_sink: Any | None = None) -> type:
    """Build the actual Trainer subclass; no Trainer/model is created here."""
    class Task98Trainer(base_trainer):
        def compute_loss(self, model, inputs, return_outputs=False,
                         num_items_in_batch=None):
            import torch
            import torch.distributed as torch_dist

            batch = dict(inputs)
            weights = batch.pop("task98_sample_weight").to(dtype=torch.float32)
            padding_flags = batch.pop("task98_is_padding")
            example_ids = batch.pop("task98_example_ids")
            labels = batch.pop("labels")
            if len(example_ids) != labels.shape[0] or padding_flags.shape[0] != labels.shape[0]:
                raise ValueError("Task98 loss metadata does not align with batch rows")
            if not torch.equal(padding_flags.to(dtype=torch.bool), weights.eq(0)):
                raise ValueError("Task98 padding metadata was lost or changed before loss")
            if batch_audit_sink is not None:
                action_counts = labels.ne(-100).sum(dim=1).detach().cpu().tolist()
                batch_audit_sink({
                    "example_ids": [str(value) for value in example_ids],
                    "sample_weights": [float(value) for value in weights.detach().cpu().tolist()],
                    "padding_flags": [bool(value) for value in padding_flags.detach().cpu().tolist()],
                    "action_token_counts": [int(value) for value in action_counts],
                })

            outputs = model(**batch, use_cache=False)
            local_active = weights.sum().detach()
            global_active = local_active.clone()
            active_dist = dist_module or torch_dist
            if active_dist.is_available() and active_dist.is_initialized():
                active_dist.all_reduce(global_active, op=active_dist.ReduceOp.SUM)
                world = active_dist.get_world_size()
            else:
                world = 1
            loss = task98_action_only_loss(
                outputs.logits, labels, weights,
                int(global_active.item()), world,
            )
            return (loss, outputs) if return_outputs else loss

    Task98Trainer.__name__ = "Task98Trainer"
    Task98Trainer.__qualname__ = "Task98Trainer"
    return Task98Trainer


def make_resolved_training_plan(trainer: Any, train_dataloader: Any) -> dict[str, Any]:
    """Ask the installed HF Trainer to resolve its real epoch/update accounting."""
    if not hasattr(trainer, "set_initial_training_values"):
        raise TypeError("installed Trainer lacks set_initial_training_values")
    if len(train_dataloader) <= 0:
        raise ValueError("Task98 training dataloader is empty")
    args = trainer.args
    total_batch = trainer.get_total_train_batch_size(args)
    resolved = trainer.set_initial_training_values(args, train_dataloader, total_batch)
    if len(resolved) != 7:
        raise RuntimeError("unexpected Transformers set_initial_training_values contract")
    (epochs, updates_per_epoch, examples, samples, epoch_based,
     dataloader_steps, max_steps) = resolved
    if not epoch_based:
        raise RuntimeError("Task98 one-epoch plan unexpectedly resolved as step-based")
    if int(dataloader_steps) != len(train_dataloader):
        raise RuntimeError("Trainer-resolved dataloader steps differ from actual loader length")
    accumulation = int(args.gradient_accumulation_steps)
    if accumulation <= 0:
        raise RuntimeError("Trainer resolved an invalid gradient-accumulation value")
    if int(updates_per_epoch) != (int(dataloader_steps) + accumulation - 1) // accumulation:
        raise RuntimeError("Trainer optimizer-update resolution disagrees with its loader/accumulation")
    if int(max_steps) != int(updates_per_epoch):
        raise RuntimeError("one-epoch Task98 max_steps differs from resolved optimizer updates")
    return {
        "trainer_class": f"{type(trainer).__module__}.{type(trainer).__qualname__}",
        "train_dataloader_steps": int(dataloader_steps),
        "gradient_accumulation_steps": int(args.gradient_accumulation_steps),
        "optimizer_updates_per_epoch": int(updates_per_epoch),
        "scheduler_steps": int(max_steps),
        "num_train_epochs": float(epochs),
        "updates_per_epoch": int(updates_per_epoch),
        "max_steps": int(max_steps),
        "num_examples": int(examples),
        "num_train_samples": int(samples),
        "epoch_based": bool(epoch_based),
        "update_count_source": "installed Transformers Trainer.set_initial_training_values",
    }

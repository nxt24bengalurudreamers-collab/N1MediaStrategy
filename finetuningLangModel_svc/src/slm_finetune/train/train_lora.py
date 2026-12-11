"""S8 — QLoRA fine-tune of the selected base model on an approved dataset version.

Version 1: written, not run. Needs requirements-train.txt and one CUDA GPU of 16 to 24 GB.
Gates (doc/flowDetails/slm_learning_extraction_flow.md steps 9 to 11):
  APPROVAL_MISSING / APPROVAL_MISMATCH, DATASET_TOO_SMALL, MODEL_LOAD_FAILED.
"""
from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from ..config import PipelineError, Settings
from ..pipeline import dataset_dir


def check_gates(settings: Settings, dataset_version: str) -> tuple[Path, dict]:
    ds = dataset_dir(settings, dataset_version)
    manifest = json.loads((ds / "manifest.json").read_text(encoding="utf-8"))

    if settings.require_approval:
        approval_file = ds / "approval.json"
        if not approval_file.exists():
            raise PipelineError("APPROVAL_MISSING", f"{approval_file} not found; a reviewer must approve the dataset first")
        approval = json.loads(approval_file.read_text(encoding="utf-8"))
        on_disk = hashlib.sha256(((ds / "train.jsonl").read_text(encoding="utf-8")
                                  + (ds / "val.jsonl").read_text(encoding="utf-8")).encode("utf-8")).hexdigest()
        if approval.get("dataset_sha256") != on_disk or on_disk != manifest["dataset_sha256"]:
            raise PipelineError("APPROVAL_MISMATCH", "approval.json does not match the dataset files on disk")

    n_train = manifest["counts"]["train"]
    if n_train < settings.min_train_records:
        raise PipelineError("DATASET_TOO_SMALL", f"{n_train} training records; FT_MIN_TRAIN_RECORDS is {settings.min_train_records}")
    return ds, manifest


def model_version_for(settings: Settings, dataset_version: str) -> str:
    return f"slm-{settings.base_model_key}-{dataset_version}"


def train(settings: Settings, dataset_version: str, resume: bool = False) -> dict:
    ds, manifest = check_gates(settings, dataset_version)
    base = settings.base_model()
    cfg = settings.training_config()
    model_version = model_version_for(settings, dataset_version)
    out_dir = settings.models_root / model_version
    out_dir.mkdir(parents=True, exist_ok=True)

    # Heavy imports only here, so the dataset stage runs without a GPU stack.
    import torch
    from datasets import load_dataset
    from peft import LoraConfig, prepare_model_for_kbit_training
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig, TrainerCallback
    from trl import SFTConfig, SFTTrainer

    q = cfg["quantisation"]
    try:
        tokenizer = AutoTokenizer.from_pretrained(base["hf_model_id"])
        model = AutoModelForCausalLM.from_pretrained(
            base["hf_model_id"],
            quantization_config=BitsAndBytesConfig(
                load_in_4bit=q["load_in_4bit"], bnb_4bit_quant_type=q["bnb_4bit_quant_type"],
                bnb_4bit_compute_dtype=getattr(torch, q["bnb_4bit_compute_dtype"]),
                bnb_4bit_use_double_quant=q["bnb_4bit_use_double_quant"]),
            device_map="auto",
        )
    except Exception as exc:  # download, auth or memory failure
        raise PipelineError("MODEL_LOAD_FAILED", f"{base['hf_model_id']}: {exc}") from exc
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=cfg["trainer"].get("gradient_checkpointing", True))

    lora = LoraConfig(target_modules=base["lora_target_modules"], **cfg["lora"])
    data = load_dataset("json", data_files={"train": str(ds / "train.jsonl"), "validation": str(ds / "val.jsonl")})
    data = data.remove_columns(["meta"])

    trainer_args = dict(cfg["trainer"])
    trainer_args["max_length"] = trainer_args.pop("max_seq_length", 2048)  # TRL >= 0.20 name
    sft_config = SFTConfig(output_dir=str(out_dir / "checkpoints"), seed=settings.seed, **trainer_args)

    max_seconds = float(cfg.get("max_train_hours", 6)) * 3600
    started = time.monotonic()

    class TimeLimit(TrainerCallback):
        """Stops training at max_train_hours; the last checkpoint is kept (save_strategy)."""

        def on_step_end(self, args, state, control, **kwargs):
            if time.monotonic() - started > max_seconds:
                control.should_training_stop = True
                control.should_save = True
            return control

    trainer = SFTTrainer(model=model, args=sft_config, train_dataset=data["train"],
                         eval_dataset=data["validation"] if len(data["validation"]) else None,
                         processing_class=tokenizer, peft_config=lora, callbacks=[TimeLimit()])
    result = trainer.train(resume_from_checkpoint=True if resume else None)

    adapter_dir = out_dir / "adapter"
    trainer.model.save_pretrained(str(adapter_dir))
    tokenizer.save_pretrained(str(adapter_dir))
    summary = {
        "model_version": model_version,
        "base_model": {"key": base["key"], "hf_model_id": base["hf_model_id"], "licence": base["licence"]},
        "dataset_version": dataset_version,
        "dataset_sha256": manifest["dataset_sha256"],
        "train_loss": float(result.training_loss),
        "steps": int(result.global_step),
        "stopped_by_time_limit": time.monotonic() - started > max_seconds,
        "finished_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "training_config": cfg,
    }
    (out_dir / "training_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return {"status": "succeeded", "stage": "train", "model_version": model_version, "adapter_dir": str(adapter_dir)}

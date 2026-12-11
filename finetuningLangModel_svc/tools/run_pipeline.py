"""Command line for the domain SLM pipeline (doc/flowDetails/slm_learning_extraction_flow.md).

    python finetuningLangModel_svc/tools/run_pipeline.py --stage dataset [--dry-run]
    python finetuningLangModel_svc/tools/run_pipeline.py --stage train --dataset-version ds-YYYYMMDD-xxxxxxxx [--resume]
    python finetuningLangModel_svc/tools/run_pipeline.py --stage evaluate --model-version slm-<key>-<ds>

Prints one JSON line. Exit 0 = succeeded, 2 = a gate stopped the run (error_code), 1 = unexpected error.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from slm_finetune.config import PipelineError, load_settings  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Domain SLM fine-tuning pipeline")
    parser.add_argument("--stage", required=True, choices=["dataset", "train", "evaluate"])
    parser.add_argument("--dataset-version")
    parser.add_argument("--model-version")
    parser.add_argument("--resume", action="store_true", help="train: resume from the last checkpoint")
    parser.add_argument("--dry-run", action="store_true", help="dataset: run every gate, write nothing")
    args = parser.parse_args(argv)
    settings = load_settings()

    try:
        if args.stage == "dataset":
            from slm_finetune.pipeline import build_dataset
            result = build_dataset(settings, write=not args.dry_run)
        elif args.stage == "train":
            if not args.dataset_version:
                parser.error("--dataset-version is required for --stage train")
            from slm_finetune.train.train_lora import train
            result = train(settings, args.dataset_version, resume=args.resume)
        else:
            if not args.model_version:
                parser.error("--model-version is required for --stage evaluate")
            from slm_finetune.evaluate.eval_harness import evaluate
            from slm_finetune.registry.model_card import write_model_card
            evaluate(settings, args.model_version)
            result = write_model_card(settings, args.model_version)
    except PipelineError as exc:
        print(json.dumps({"status": "failed", "stage": args.stage, "error_code": exc.code, "message": exc.message,
                          "dataset_version": args.dataset_version}))
        return 2
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"status": "failed", "stage": args.stage, "error_code": "UNEXPECTED", "message": str(exc)}))
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())

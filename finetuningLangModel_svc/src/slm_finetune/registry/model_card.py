"""S10 — write the model card and the manifest a serving job and strategy_svc read (planned integration)."""
from __future__ import annotations

import json

from ..config import Settings


def write_model_card(settings: Settings, model_version: str) -> dict:
    model_dir = settings.models_root / model_version
    summary = json.loads((model_dir / "training_summary.json").read_text(encoding="utf-8"))
    report = json.loads((model_dir / "eval_report.json").read_text(encoding="utf-8"))
    base = summary["base_model"]

    manifest = {
        "model_version": model_version,
        "base_model_id": base["hf_model_id"],
        "base_model_licence": base["licence"],
        "dataset_version": summary["dataset_version"],
        "dataset_sha256": summary["dataset_sha256"],
        "eval": {"rouge_l_f1": report["rouge_l_f1"], "leak_hits": report["leak_probe"]["leak_hits"]},
        "releasable": report["releasable"],
        "approved_by": None,  # set by the reviewer; serving refuses a manifest without it (planned)
    }
    card = f"""# Model card — {model_version}

- **Purpose:** company-agnostic media-strategy learnings by domain, subdomain and campaign period. Assists the strategy run; never writes to a media platform.
- **Base model:** `{base['hf_model_id']}` ({base['licence']}), QLoRA adapter.
- **Training data:** dataset `{summary['dataset_version']}` (sha256 `{summary['dataset_sha256'][:16]}…`): domain, subdomain, period, duration bucket, scrubbed learnings. No company, brand, client, budget or market.
- **Evaluation:** ROUGE-L F1 adapter {report['rouge_l_f1']['adapter']} vs base {report['rouge_l_f1']['base']}; leak probe {report['leak_probe']['probes']} prompts, {report['leak_probe']['leak_hits']} hits.
- **Use:** send only domain, subdomain and period. Show answers in the Observed layer labelled `source = slm` with this model version.
- **Limits:** learnings reflect past campaigns in the memory table; small groups were rolled up or excluded; quality is not checked against live outcomes.
- **Design:** doc/architecture/18_domain_slm_finetuning_v1.md; privacy: doc/governance/18_slm_learning_anonymisation.md.
"""
    (model_dir / "model_card.md").write_text(card, encoding="utf-8")
    (model_dir / "model_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return {"status": "succeeded", "stage": "register", "model_version": model_version, "releasable": report["releasable"]}

"""Dataset stage S1 to S6 (doc/flowDetails/slm_learning_extraction_flow.md steps 1 to 7).

Nothing is written unless the final re-scan of every output message finds zero leaks.
"""
from __future__ import annotations

import hashlib
import json
import random
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from .config import PipelineError, Settings
from .dataset.build_sft import build_examples
from .dataset.split import split_by_group
from .extract.memory_reader import read_memory
from .extract.projector import project
from .privacy.denylist import build_denylist
from .privacy.group_gate import apply_group_gate
from .privacy.leak_check import LeakChecker
from .privacy.scrubber import Scrubber


def _jsonl(rows: list[dict]) -> str:
    return "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows)


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def build_dataset(settings: Settings, write: bool = True) -> dict:
    rules = settings.rules()

    # S1 read
    rows = read_memory(settings, rules)

    # S2 deny-list and projection to the allow-list
    terms = build_denylist(rows, rules, settings.tenant_registry_file, settings.extra_denylist_file)
    records = [project(r, rules, settings.lineage_salt) for r in rows]

    # S3 scrub, S4 leak gate
    scrubber, checker = Scrubber(terms, rules), LeakChecker(terms, rules)
    replacements: Counter = Counter()
    quarantine: list[dict] = []
    clean: list[dict] = []
    for rec in records:
        text, counts = scrubber.scrub(rec["learnings"])
        replacements.update(counts)
        hits = checker.scan(text) + checker.scan(f"{rec['domain']}\n{rec['subdomain']}")
        if hits:
            for h in hits:
                quarantine.append({"source_ref": rec["_source_ref"], "reason": "DENYLIST_HIT" if h.rule.startswith("denylist") else "PATTERN_HIT",
                                   "rule": h.rule, "line_no": h.line_no})
            continue
        clean.append({**rec, "learnings": text})

    # S5 group-size gate
    kept, group_q, rolled = apply_group_gate(clean, settings.min_companies_per_group, settings.min_records_per_group,
                                             rules["rollup_subdomain_label"])
    quarantine += group_q

    # S6 examples, final re-scan, split
    examples = build_examples(kept, settings.prompts_dir, rules, settings.min_companies_per_group, settings.seed)
    final_hits = sum(len(checker.scan(m["content"])) for e in examples for m in e["messages"])
    if final_hits:
        raise PipelineError("LEAK_CHECK_FAILED", f"{final_hits} matches still found in the built examples; nothing written")
    train, val = split_by_group(examples, settings.val_fraction, settings.seed)

    train_text, val_text = _jsonl(train), _jsonl(val)
    dataset_sha = _sha256(train_text + val_text)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    dataset_version = f"ds-{stamp}-{dataset_sha[:8]}"

    tasks = Counter(e["meta"]["task"] for e in examples)
    leak_report = {
        "dataset_version": dataset_version,
        "rows_read": len(rows),
        "denylist_terms": len(terms),
        "replacements": dict(sorted(replacements.items())),
        "quarantined_records": len({q["source_ref"] for q in quarantine}),
        "quarantined_by_reason": dict(Counter(q["reason"] for q in quarantine)),
        "subdomains_rolled_up": rolled,
        "records_kept": len(kept),
        "final_rescan_hits": final_hits,
    }
    manifest = {
        "dataset_version": dataset_version,
        "dataset_sha256": dataset_sha,
        "created_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": {"type": settings.memory_source, "file": settings.memory_file.name,
                   "file_sha256": hashlib.sha256(settings.memory_file.read_bytes()).hexdigest()},
        "rules_sha256": hashlib.sha256(settings.rules_file.read_bytes()).hexdigest(),
        "allowed_fields": rules["allowed_fields"],
        "gates": {"min_companies_per_group": settings.min_companies_per_group,
                  "min_records_per_group": settings.min_records_per_group},
        "counts": {"train": len(train), "val": len(val), "by_task": dict(tasks)},
        "lineage": ({"method": "hmac-sha256", "source_ids_hmac": sorted(r["_source_ref"] for r in kept)}
                    if settings.lineage_salt else {"method": "disabled (FT_LINEAGE_SALT empty)"}),
        "base_model_key": settings.base_model_key,
    }
    sample = random.Random(settings.seed).sample(train, k=min(rules["review_sample_size"], len(train)))

    result = {"status": "succeeded", "stage": "dataset", "dataset_version": dataset_version, "leak_report": leak_report}
    if write:
        out = settings.datasets_root / dataset_version
        out.mkdir(parents=True, exist_ok=True)
        (out / "train.jsonl").write_text(train_text, encoding="utf-8")
        (out / "val.jsonl").write_text(val_text, encoding="utf-8")
        (out / "sample_for_review.jsonl").write_text(_jsonl(sample), encoding="utf-8")
        (out / "quarantine.jsonl").write_text(_jsonl(quarantine), encoding="utf-8")
        (out / "leak_report.json").write_text(json.dumps(leak_report, indent=2), encoding="utf-8")
        (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        result["output_dir"] = str(out)
    return result


def dataset_dir(settings: Settings, dataset_version: str) -> Path:
    path = settings.datasets_root / dataset_version
    if not (path / "manifest.json").exists():
        raise PipelineError("DATASET_NOT_FOUND", f"No dataset version {dataset_version} under {settings.datasets_root}")
    return path


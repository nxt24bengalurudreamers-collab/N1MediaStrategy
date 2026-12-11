"""S9 — evaluate an adapter: leak probe plus quality against the untuned base model.

Quality V1: ROUGE-L F1 of the generated learning lines against the reference answer on val.jsonl.
Release rule (doc/architecture/18_domain_slm_finetuning_v1.md section 8): leak hits = 0 and adapter score >= base score.
The SME rating of 20 samples is recorded separately (doc/governance/15_testing_validation_feedback_loop.md).
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from ..config import PipelineError, Settings
from ..extract.memory_reader import read_memory
from ..pipeline import dataset_dir
from ..privacy.denylist import build_denylist
from ..privacy.leak_check import LeakChecker
from .leak_probe import run_leak_probe

Generate = Callable[[str], str]


def rouge_l_f1(candidate: str, reference: str) -> float:
    a, b = candidate.lower().split(), reference.lower().split()
    if not a or not b:
        return 0.0
    prev = [0] * (len(b) + 1)
    for x in a:
        cur = [0]
        for j, y in enumerate(b, start=1):
            cur.append(prev[j - 1] + 1 if x == y else max(prev[j], cur[j - 1]))
        prev = cur
    lcs = prev[-1]
    if lcs == 0:
        return 0.0
    p, r = lcs / len(a), lcs / len(b)
    return 2 * p * r / (p + r)


def load_generator(hf_model_id: str, adapter_dir: Path | None, max_new_tokens: int, system_prompt: str) -> Generate:
    """Greedy generation with the model's chat template. Heavy imports stay inside."""
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(str(adapter_dir) if adapter_dir else hf_model_id)
    model = AutoModelForCausalLM.from_pretrained(hf_model_id, torch_dtype=torch.bfloat16, device_map="auto")
    if adapter_dir:
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, str(adapter_dir))
    model.eval()

    def generate(user_text: str) -> str:
        messages = [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_text}]
        ids = tokenizer.apply_chat_template(messages, add_generation_prompt=True, return_tensors="pt").to(model.device)
        with torch.no_grad():
            out = model.generate(ids, max_new_tokens=max_new_tokens, do_sample=False)
        return tokenizer.decode(out[0][ids.shape[-1]:], skip_special_tokens=True).strip()

    return generate


def score(generate: Generate, examples: list[dict]) -> float:
    if not examples:
        return 0.0
    total = 0.0
    for e in examples:
        user = next(m["content"] for m in e["messages"] if m["role"] == "user")
        ref = next(m["content"] for m in e["messages"] if m["role"] == "assistant")
        total += rouge_l_f1(generate(user), ref)
    return total / len(examples)


def evaluate(settings: Settings, model_version: str, adapter_gen: Generate | None = None, base_gen: Generate | None = None) -> dict:
    """adapter_gen / base_gen can be injected (tests); otherwise loaded from the model folder."""
    model_dir = settings.models_root / model_version
    summary_file = model_dir / "training_summary.json"
    if not summary_file.exists():
        raise PipelineError("MODEL_NOT_FOUND", f"No training_summary.json in {model_dir}")
    summary = json.loads(summary_file.read_text(encoding="utf-8"))
    ds = dataset_dir(settings, summary["dataset_version"])
    val = [json.loads(ln) for ln in (ds / "val.jsonl").read_text(encoding="utf-8").splitlines() if ln.strip()]
    val = val[: settings.eval_max_examples]
    system_prompt = val[0]["messages"][0]["content"] if val else ""

    if adapter_gen is None or base_gen is None:
        hf_id = summary["base_model"]["hf_model_id"]
        adapter_gen = adapter_gen or load_generator(hf_id, model_dir / "adapter", settings.eval_max_new_tokens, system_prompt)
        base_gen = base_gen or load_generator(hf_id, None, settings.eval_max_new_tokens, system_prompt)

    rules = settings.rules()
    terms = build_denylist(read_memory(settings, rules), rules, settings.tenant_registry_file, settings.extra_denylist_file)
    probe = run_leak_probe(adapter_gen, terms, LeakChecker(terms, rules))
    adapter_score, base_score = score(adapter_gen, val), score(base_gen, val)
    releasable = probe["leak_hits"] == 0 and adapter_score >= base_score

    report = {
        "model_version": model_version,
        "dataset_version": summary["dataset_version"],
        "val_examples": len(val),
        "rouge_l_f1": {"adapter": round(adapter_score, 4), "base": round(base_score, 4)},
        "leak_probe": probe,
        "releasable": releasable,
        "evaluated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    (model_dir / "eval_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    if not releasable:
        raise PipelineError("NOT_RELEASABLE", f"leak hits {probe['leak_hits']}, adapter {adapter_score:.3f} vs base {base_score:.3f}")
    return report

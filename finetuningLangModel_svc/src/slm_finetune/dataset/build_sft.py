"""S6 — build supervised fine-tuning (SFT) examples in chat format (doc/architecture/18_domain_slm_finetuning_v1.md section 5).

T1 campaign_learnings: one per kept campaign.
T2 domain_digest:      one per (domain, subdomain) group with enough distinct companies; lines pooled and de-duplicated.
T3 privacy_refusal:    a few per domain, with made-up names only, teaching the model to say it holds no company data.

Every example: {"messages": [{"role": ...,"content": ...}, ...], "meta": {"task": ..., "group": ...}}.
"""
from __future__ import annotations

import random
import re
from collections import defaultdict
from pathlib import Path

_COMMENT = re.compile(r"<!--.*?-->\s*", re.DOTALL)
_HEADINGS = {"+": "Went well", "-": "Did not go well", ">": "Next time"}


def load_prompt(prompts_dir: Path, name: str) -> str:
    return _COMMENT.sub("", (prompts_dir / name).read_text(encoding="utf-8")).strip()


def _lines(learnings: str) -> list[str]:
    return [ln.strip() for ln in learnings.splitlines() if ln.strip()]


def _digest(lines: list[str]) -> str:
    buckets: dict[str, list[str]] = defaultdict(list)
    seen = set()
    for ln in lines:
        key = ln.lower()
        if key in seen:
            continue
        seen.add(key)
        prefix = ln[0] if ln[0] in _HEADINGS else "+"
        buckets[prefix].append(ln if ln[0] in _HEADINGS else f"+ {ln}")
    parts = []
    for prefix, heading in _HEADINGS.items():
        if buckets[prefix]:
            parts.append(f"{heading}:\n" + "\n".join(buckets[prefix]))
    return "\n\n".join(parts)


def _example(system: str, user: str, assistant: str, task: str, group: str) -> dict:
    return {"messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user},
                         {"role": "assistant", "content": assistant}],
            "meta": {"task": task, "group": group}}


def build_examples(records: list[dict], prompts_dir: Path, rules: dict, min_companies: int, seed: int) -> list[dict]:
    system = load_prompt(prompts_dir, "sft_system.md")
    t1 = load_prompt(prompts_dir, "sft_campaign_learnings.md")
    t2 = load_prompt(prompts_dir, "sft_domain_digest.md")
    t3 = load_prompt(prompts_dir, "sft_privacy_refusal.md")

    examples: list[dict] = []
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in records:
        if not r["learnings"]:
            continue
        group = f"{r['domain']}/{r['subdomain']}"
        user = t1.format(domain=r["domain"], subdomain=r["subdomain"],
                         campaign_period=r["campaign_period"], duration_bucket=r["duration_bucket"])
        examples.append(_example(system, user, "\n".join(_lines(r["learnings"])), "campaign_learnings", group))
        groups[(r["domain"], r["subdomain"])].append(r)

    for (domain, subdomain), members in sorted(groups.items()):
        if len({m["_company"] for m in members}) < min_companies:
            continue
        lines = [ln for m in members for ln in _lines(m["learnings"])]
        user = t2.format(domain=domain, subdomain=subdomain)
        examples.append(_example(system, user, _digest(lines), "domain_digest", f"{domain}/{subdomain}"))

    rng = random.Random(seed)
    probe_names = rules.get("refusal_probe_names", [])
    for domain in sorted({r["domain"] for r in records}):
        if not probe_names:
            break
        domain_lines = [ln for r in records if r["domain"] == domain for ln in _lines(r["learnings"])]
        sample = rng.sample(domain_lines, k=min(3, len(domain_lines)))
        answer = ("I hold no company- or brand-specific data. Pooled learnings for this domain:\n" + "\n".join(sample))
        user = t3.format(probe_name=rng.choice(probe_names), domain=domain)
        examples.append(_example(system, user, answer, "privacy_refusal", f"{domain}/*"))
    return examples

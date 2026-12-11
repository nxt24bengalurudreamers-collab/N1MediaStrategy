"""S5 — group-size gate (doc/governance/18_slm_learning_anonymisation.md section 2, T5).

A (domain, subdomain) group needs at least `min_companies` distinct companies and `min_records` campaigns.
If not, the record's subdomain rolls up to `rollup_label`. The rolled-up group (domain, rollup_label) is then
counted again on its own; if it still fails, its records are quarantined.
"""
from __future__ import annotations

from collections import defaultdict


def _stats(records: list[dict]) -> dict[tuple[str, str], tuple[int, int]]:
    companies: dict[tuple[str, str], set] = defaultdict(set)
    counts: dict[tuple[str, str], int] = defaultdict(int)
    for r in records:
        key = (r["domain"], r["subdomain"])
        companies[key].add(r["_company"])
        counts[key] += 1
    return {k: (len(companies[k]), counts[k]) for k in counts}


def apply_group_gate(records: list[dict], min_companies: int, min_records: int, rollup_label: str) -> tuple[list[dict], list[dict], int]:
    """Returns (kept, quarantined, rolled_up_count). Quarantined entries carry reason and group, no identity."""
    ok = lambda s: s[0] >= min_companies and s[1] >= min_records  # noqa: E731
    first = _stats(records)
    rolled = 0
    staged = []
    for r in records:
        if ok(first[(r["domain"], r["subdomain"])]):
            staged.append(r)
        else:
            staged.append({**r, "subdomain": rollup_label})
            rolled += 1

    second = _stats([r for r in staged if r["subdomain"] == rollup_label])
    kept, quarantined = [], []
    for r in staged:
        if r["subdomain"] == rollup_label and not ok(second[(r["domain"], rollup_label)]):
            companies, n = second[(r["domain"], rollup_label)]
            quarantined.append({"source_ref": r["_source_ref"], "reason": "GROUP_TOO_SMALL",
                                "group": f"{r['domain']}/{rollup_label}", "companies": companies, "records": n})
        else:
            kept.append(r)
    return kept, quarantined, rolled

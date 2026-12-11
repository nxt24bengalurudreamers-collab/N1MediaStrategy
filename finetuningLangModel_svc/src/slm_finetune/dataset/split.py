"""Train / validation split by group (domain, subdomain), so validation measures groups not seen in training."""
from __future__ import annotations

import random


def split_by_group(examples: list[dict], val_fraction: float, seed: int) -> tuple[list[dict], list[dict]]:
    groups = sorted({e["meta"]["group"] for e in examples if e["meta"]["task"] != "privacy_refusal"})
    rng = random.Random(seed)
    rng.shuffle(groups)
    n_val = max(1, round(len(groups) * val_fraction)) if len(groups) > 1 else 0
    val_groups = set(groups[:n_val])
    train = [e for e in examples if e["meta"]["group"] not in val_groups]
    val = [e for e in examples if e["meta"]["group"] in val_groups]
    rng.shuffle(train)
    return train, val

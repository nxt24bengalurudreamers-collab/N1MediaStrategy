"""Playbook text for the prompt (decision D-062). The whole playbook is given to the model.

The reader is shared with the optimization service (platform_svc.services.playbook).
"""
from __future__ import annotations

from platform_svc.common.helpers import ApiError
from platform_svc.services.playbook import read_playbook

from .config import resolve


def load_playbook(playbook_file: str) -> dict:
    path = resolve(playbook_file)
    if not path.exists():
        raise ApiError(500, "PLAYBOOK_MISSING", "the playbook file set in STRATEGY_PLAYBOOK_FILE was not found")
    return read_playbook(path)

"""Strategy settings read from environment variables (doc/data/strategy_brief_refinement_v1.md section 9).

Shared settings (LLM, store, database) come from platform_svc.common.settings. Only strategy-specific values are here.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from platform_svc.common.settings import PROJECT_ROOT


def _env(name: str, default: str) -> str:
    value = os.environ.get(name)
    return value if value not in (None, "") else default


def _list(name: str, default: str) -> tuple[str, ...]:
    return tuple(x.strip().lower() for x in _env(name, default).split(",") if x.strip())


def resolve(path: str) -> Path:
    p = Path(path)
    return p if p.is_absolute() else PROJECT_ROOT / p


@dataclass(frozen=True)
class StrategyConfig:
    playbook_file: str = field(default_factory=lambda: _env(
        "STRATEGY_PLAYBOOK_FILE", "platform_svc/doc/Media_Strategy_and_Optimization_Playbook_v2.pptx"))
    memory_file: str = field(default_factory=lambda: _env(
        "STRATEGY_MEMORY_FILE", "strategy_svc/data/historical_memory_v1.xlsx"))
    memory_max_rows: int = field(default_factory=lambda: int(_env("STRATEGY_MEMORY_MAX_ROWS", "15")))
    channels: tuple[str, ...] = field(default_factory=lambda: _list("STRATEGY_CHANNELS", "search,social,programmatic"))
    stages: tuple[str, ...] = field(default_factory=lambda: _list(
        "STRATEGY_FUNNEL_STAGES", "awareness,consideration,conversion"))
    lines_per_io: int = field(default_factory=lambda: int(_env("STRATEGY_LINES_PER_IO", "2")))

    @property
    def io_keys(self) -> list[str]:
        return [f"{c}_{s}" for c in self.channels for s in self.stages]

    @property
    def total_keys(self) -> list[str]:
        return [f"total_{c}" for c in self.channels] + [f"total_{s}" for s in self.stages]


def strategy_config() -> StrategyConfig:
    """Read fresh each run, so a changed .env value applies after a restart and tests can set variables."""
    return StrategyConfig()

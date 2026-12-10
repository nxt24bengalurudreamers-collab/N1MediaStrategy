"""Optimization v1 settings read from environment variables (doc/data/optimization_v1_pipeline.md section 9).

Shared settings (LLM, store, database, pacing band, KPI good index) come from platform_svc.common.settings. Only the
optimization-specific values are here. Read fresh each run, so tests can set variables and a restart applies changes.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from platform_svc.common.settings import PROJECT_ROOT


def _env(name: str, default: str) -> str:
    value = os.environ.get(name)
    return value if value not in (None, "") else default


def resolve(path: str) -> Path:
    p = Path(path)
    return p if p.is_absolute() else PROJECT_ROOT / p


def _pairs(name: str, default: str) -> dict[str, str]:
    """'creative=*Creative*.csv,device=*Device*.csv' -> {'creative': '*Creative*.csv', ...} (order kept)."""
    out: dict[str, str] = {}
    for part in _env(name, default).split(","):
        if "=" in part:
            key, value = part.split("=", 1)
            if key.strip() and value.strip():
                out[key.strip().lower()] = value.strip()
    return out


def _keywords(name: str, default: str) -> dict[str, tuple[str, ...]]:
    """'awareness=uf|upper|reach;consideration=mf|consid' -> {'awareness': ('uf', 'upper', 'reach'), ...}."""
    out: dict[str, tuple[str, ...]] = {}
    for part in _env(name, default).split(";"):
        if "=" in part:
            key, words = part.split("=", 1)
            out[key.strip().lower()] = tuple(w.strip().lower() for w in words.split("|") if w.strip())
    return out


@dataclass(frozen=True)
class OptimizationConfig:
    # One flat CSV per dimension. V1: creative, device, geography (no cross-dimension merge, decision D-070).
    dimension_files: dict[str, str] = field(default_factory=lambda: _pairs(
        "OPTIMIZATION_DIMENSION_FILES",
        "creative=*Creative*.csv,device=*Device*.csv,geography=*Geography*.csv"))
    # The dimension columns of each file. The pivot groups by these columns only.
    dimension_columns: dict[str, str] = field(default_factory=lambda: _pairs(
        "OPTIMIZATION_DIMENSION_COLUMNS",
        "creative=Creative|Creative Size|Creative Type,device=Device Type|Environment,geography=Country|Region"))
    # The file whose rows carry IO and line item ids and every delivery metric: line item pacing and KPIs come from it.
    line_item_source: str = field(default_factory=lambda: _env("OPTIMIZATION_LINE_ITEM_SOURCE", "creative"))
    sdf_io_pattern: str = field(default_factory=lambda: _env("OPTIMIZATION_SDF_IO_FILE", "*SDF-InsertionOrders*.csv"))
    sdf_li_pattern: str = field(default_factory=lambda: _env("OPTIMIZATION_SDF_LI_FILE", "*SDF-LineItems*.csv"))
    pivot_kpis_file: str = field(default_factory=lambda: _env(
        "OPTIMIZATION_PIVOT_KPIS_FILE", "optimization_svc/config/pivot_kpis_v1.json"))
    trailing_days: int = field(default_factory=lambda: int(_env("OPTIMIZATION_TRAILING_DAYS", "3")))
    # Funnel stage of an insertion order, by keywords in its name. No hit: the campaign objective decides.
    stage_keywords: dict[str, tuple[str, ...]] = field(default_factory=lambda: _keywords(
        "OPTIMIZATION_STAGE_KEYWORDS",
        "awareness=_uf_|upper|reach|awareness|brand;consideration=_mf_|consideration|engage|mid;"
        "conversion=_lf_|conversion|retarget|perform|lower|leadgen|install"))
    playbook_file: str = field(default_factory=lambda: _env(
        "OPTIMIZATION_PLAYBOOK_FILE", "platform_svc/doc/Media_Strategy_and_Optimization_Playbook_v2.pptx"))
    playbook_max_chars: int = field(default_factory=lambda: int(_env("OPTIMIZATION_PLAYBOOK_MAX_CHARS", "60000")))
    memory_seed_file: str = field(default_factory=lambda: _env(
        "OPTIMIZATION_MEMORY_SEED_FILE", "optimization_svc/data/optimization_memory_seed_v1.csv"))
    memory_max_rows: int = field(default_factory=lambda: int(_env("OPTIMIZATION_MEMORY_MAX_ROWS", "8")))
    # Share of the remaining budget a model allocation may differ by before code rescales it with a warning.
    rescale_warn_pct: float = field(default_factory=lambda: float(_env("OPTIMIZATION_RESCALE_WARN_PCT", "1")))
    # KPI index below this, or pacing this many points outside the band, makes the code signal 'very_necessary'.
    severe_kpi_index: float = field(default_factory=lambda: float(_env("OPTIMIZATION_SEVERE_KPI_INDEX", "0.85")))
    severe_pacing_points: float = field(default_factory=lambda: float(_env("OPTIMIZATION_SEVERE_PACING_POINTS", "15")))
    reasoning_min_lines: int = field(default_factory=lambda: int(_env("OPTIMIZATION_REASONING_MIN_LINES", "5")))
    reasoning_max_lines: int = field(default_factory=lambda: int(_env("OPTIMIZATION_REASONING_MAX_LINES", "10")))


VERDICTS = ("very_necessary", "can_optimize", "no_need")
VERDICT_LABELS = {"very_necessary": "Very necessary", "can_optimize": "Can optimize", "no_need": "No need to optimize"}


def optimization_config() -> OptimizationConfig:
    return OptimizationConfig()

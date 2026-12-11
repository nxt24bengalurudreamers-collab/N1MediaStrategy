"""Settings for the domain SLM pipeline, read from environment variables (doc/architecture/18_domain_slm_finetuning_v1.md section 7).

Nothing here is a business default that code depends on silently: every value can be overridden by an env var,
and `finetuningLangModel_svc/.env` (git-ignored) is loaded first if it exists.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SVC_ROOT = REPO_ROOT / "finetuningLangModel_svc"


class PipelineError(Exception):
    """A gate failure. `code` is the caller-visible error code (doc/flowDetails/slm_learning_extraction_flow.md)."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def _path(value: str) -> Path:
    p = Path(value)
    return p if p.is_absolute() else REPO_ROOT / p


def _env(name: str, default: str) -> str:
    value = os.environ.get(name, "")
    return value if value != "" else default


@dataclass(frozen=True)
class Settings:
    memory_source: str
    memory_file: Path
    memory_sheet: str
    rules_file: Path
    tenant_registry_file: Path
    extra_denylist_file: Path
    min_companies_per_group: int
    min_records_per_group: int
    lineage_salt: str
    output_root: Path
    prompts_dir: Path
    seed: int
    val_fraction: float
    require_approval: bool
    min_train_records: int
    base_model_key: str
    base_models_file: Path
    training_config_file: Path
    eval_max_new_tokens: int
    eval_max_examples: int

    @property
    def datasets_root(self) -> Path:
        return self.output_root / "datasets"

    @property
    def models_root(self) -> Path:
        return self.output_root / "models"

    def rules(self) -> dict:
        return json.loads(self.rules_file.read_text(encoding="utf-8"))

    def base_model(self) -> dict:
        catalogue = json.loads(self.base_models_file.read_text(encoding="utf-8"))
        model = catalogue["models"].get(self.base_model_key)
        if model is None:
            raise PipelineError("MODEL_LOAD_FAILED", f"FT_BASE_MODEL_KEY '{self.base_model_key}' is not in {self.base_models_file.name}")
        return {"key": self.base_model_key, **model}

    def training_config(self) -> dict:
        return json.loads(self.training_config_file.read_text(encoding="utf-8"))


def load_settings(env_file: Path | None = None) -> Settings:
    _load_dotenv(env_file or SVC_ROOT / ".env")
    return Settings(
        memory_source=_env("FT_MEMORY_SOURCE", "xlsx"),
        memory_file=_path(_env("FT_MEMORY_FILE", "strategy_svc/data/historical_memory_v1.xlsx")),
        memory_sheet=_env("FT_MEMORY_SHEET", "historical_memory"),
        rules_file=_path(_env("FT_ANONYMISATION_RULES", "finetuningLangModel_svc/config/anonymisation_rules.json")),
        tenant_registry_file=_path(_env("FT_TENANT_REGISTRY_FILE", "platform_svc/config/environments.json")),
        extra_denylist_file=_path(_env("FT_EXTRA_DENYLIST_FILE", "finetuningLangModel_svc/config/extra_denylist.txt")),
        min_companies_per_group=int(_env("FT_MIN_COMPANIES_PER_GROUP", "2")),
        min_records_per_group=int(_env("FT_MIN_RECORDS_PER_GROUP", "2")),
        lineage_salt=os.environ.get("FT_LINEAGE_SALT", ""),
        output_root=_path(_env("FT_OUTPUT_ROOT", "localOnly/finetuningLangModel_svc/output")),
        prompts_dir=_path(_env("FT_PROMPTS_DIR", "finetuningLangModel_svc/prompts")),
        seed=int(_env("FT_SEED", "20261211")),
        val_fraction=float(_env("FT_VAL_FRACTION", "0.15")),
        require_approval=_env("FT_REQUIRE_APPROVAL", "true").lower() == "true",
        min_train_records=int(_env("FT_MIN_TRAIN_RECORDS", "200")),
        base_model_key=_env("FT_BASE_MODEL_KEY", "qwen3_4b_instruct"),
        base_models_file=_path(_env("FT_BASE_MODELS_FILE", "finetuningLangModel_svc/config/base_models.json")),
        training_config_file=_path(_env("FT_TRAINING_CONFIG", "finetuningLangModel_svc/config/training_lora.json")),
        eval_max_new_tokens=int(_env("FT_EVAL_MAX_NEW_TOKENS", "400")),
        eval_max_examples=int(_env("FT_EVAL_MAX_EXAMPLES", "50")),
    )

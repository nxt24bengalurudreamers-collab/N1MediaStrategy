"""Test setup for finetuningLangModel_svc: the slm_finetune package on the path, output in a temp folder.

Run from the repository root (no GPU, no model download):
    venv_medstrtgoptmztn\\Scripts\\python.exe -m pytest finetuningLangModel_svc/tests -q
"""
import json
import sys
from pathlib import Path

import pytest

SVC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SVC / "src"))


@pytest.fixture
def rules() -> dict:
    return json.loads((SVC / "config" / "anonymisation_rules.json").read_text(encoding="utf-8"))


@pytest.fixture
def small_rows() -> list[dict]:
    return [
        {"company_name": "Northbay Foods Inc.", "brand_name": "Crunchline Chips"},
        {"company_name": "Halston & Reed Ltd", "brand_name": "Halston & Reed Holiday"},
        {"company_name": "Bluecrest Beverages", "brand_name": "Fizzwell Soda"},
    ]


@pytest.fixture
def tenant_file(tmp_path) -> Path:
    path = tmp_path / "environments.json"
    path.write_text(json.dumps([{"environment_id": "target", "display_name": "Target", "client_name": "Target"}]), encoding="utf-8")
    return path


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("FT_OUTPUT_ROOT", str(tmp_path / "out"))
    monkeypatch.setenv("FT_LINEAGE_SALT", "test-salt")
    from slm_finetune.config import load_settings
    return load_settings(env_file=tmp_path / "none.env")

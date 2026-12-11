"""End to end on the synthetic memory table (50 campaigns): no company or brand reaches any output file."""
import json

import pandas as pd
import pytest

from slm_finetune.config import PipelineError
from slm_finetune.pipeline import build_dataset


def test_dataset_has_no_company_or_brand_and_only_allowed_fields(settings):
    result = build_dataset(settings, write=True)
    out = settings.datasets_root / result["dataset_version"]
    names = pd.read_excel(settings.memory_file, sheet_name=settings.memory_sheet)
    blob = "\n".join(p.read_text(encoding="utf-8") for p in out.iterdir()).lower()
    for col in ("company_name", "brand_name"):
        for name in names[col].dropna().unique():
            assert str(name).lower() not in blob, f"{col} leaked"
    for cid in names["campaign_id"]:
        assert str(cid).lower() not in blob
    assert "company_name" not in blob and "brand_name" not in blob and "total_budget" not in blob

    report = json.loads((out / "leak_report.json").read_text(encoding="utf-8"))
    assert report["final_rescan_hits"] == 0
    assert report["records_kept"] > 0
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["counts"]["train"] > 0
    assert manifest["lineage"]["method"] == "hmac-sha256"

    first = json.loads((out / "train.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert [m["role"] for m in first["messages"]] == ["system", "user", "assistant"]


def test_planted_brand_in_learnings_is_scrubbed(settings, tmp_path, monkeypatch):
    df = pd.read_excel(settings.memory_file, sheet_name=settings.memory_sheet)
    df.loc[0, "learnings"] = df.loc[0, "learnings"] + f"\n+ {df.loc[3, 'brand_name']} creator videos beat plan; ask jane@x.com."
    planted = tmp_path / "planted.xlsx"
    df.to_excel(planted, sheet_name=settings.memory_sheet, index=False)
    monkeypatch.setenv("FT_MEMORY_FILE", str(planted))
    from slm_finetune.config import load_settings
    s = load_settings(env_file=tmp_path / "none.env")
    result = build_dataset(s, write=True)
    blob = "\n".join(p.read_text(encoding="utf-8") for p in (s.datasets_root / result["dataset_version"]).iterdir())
    assert str(df.loc[3, "brand_name"]) not in blob and "jane@x.com" not in blob


def test_training_refuses_small_or_unapproved_dataset(settings):
    from slm_finetune.train.train_lora import check_gates
    result = build_dataset(settings, write=True)
    with pytest.raises(PipelineError) as exc:
        check_gates(settings, result["dataset_version"])
    assert exc.value.code == "APPROVAL_MISSING"

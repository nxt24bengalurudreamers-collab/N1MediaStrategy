from slm_finetune.privacy.denylist import build_denylist
from slm_finetune.privacy.scrubber import Scrubber


def _scrubber(small_rows, rules, tenant_file, tmp_path):
    terms = build_denylist(small_rows, rules, tenant_file, tmp_path / "missing.txt")
    return Scrubber(terms, rules), terms


def test_denylist_has_full_names_and_distinctive_words_only(small_rows, rules, tenant_file, tmp_path):
    _, terms = _scrubber(small_rows, rules, tenant_file, tmp_path)
    texts = {t.text.lower() for t in terms}
    assert {"northbay foods inc.", "crunchline chips", "crunchline", "northbay", "fizzwell", "target"} <= texts
    assert "foods" not in texts and "chips" not in texts and "beverages" not in texts


def test_names_and_possessives_are_replaced(small_rows, rules, tenant_file, tmp_path):
    s, _ = _scrubber(small_rows, rules, tenant_file, tmp_path)
    text, counts = s.scrub("+ CRUNCHLINE's creator videos beat Northbay Foods Inc. plans and Fizzwell-Soda bumpers.")
    low = text.lower()
    assert "crunchline" not in low and "northbay" not in low and "fizzwell" not in low
    assert "the brand's creator videos" in text and "beat the advertiser" in text
    assert counts["name:brand"] >= 2


def test_common_word_tenant_matches_only_capitalised(small_rows, rules, tenant_file, tmp_path):
    s, _ = _scrubber(small_rows, rules, tenant_file, tmp_path)
    text, _ = s.scrub("- Missed target on Reach. Target asked for more video.")
    assert "Missed target on Reach" in text
    assert "Target asked" not in text and "the client asked" in text


def test_patterns_replace_identifiers_and_keep_percentages(small_rows, rules, tenant_file, tmp_path):
    s, _ = _scrubber(small_rows, rules, tenant_file, tmp_path)
    text, _ = s.scrub("Mail jane.doe@crunchline.com, see https://x.example/a, budget USD 412,300 and $1.2m, "
                      "id 509195892, HM-2025-014, launched 2025-09-25. Search at 9% was efficient.")
    for leaked in ("jane.doe", "crunchline", "https://", "412,300", "1.2m", "509195892", "HM-2025-014", "2025-09-25"):
        assert leaked not in text
    assert "[email]" in text and "[amount]" in text and "[id]" in text and "[date]" in text
    assert "9%" in text

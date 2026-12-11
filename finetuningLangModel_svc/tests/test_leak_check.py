from slm_finetune.privacy.denylist import build_denylist
from slm_finetune.privacy.leak_check import LeakChecker


def _checker(small_rows, rules, tenant_file, tmp_path):
    terms = build_denylist(small_rows, rules, tenant_file, tmp_path / "missing.txt")
    return LeakChecker(terms, rules)


def test_variants_the_scrubber_misses_are_caught(small_rows, rules, tenant_file, tmp_path):
    c = _checker(small_rows, rules, tenant_file, tmp_path)
    assert c.scan("+ Crunch-line videos worked")          # split word, joined back
    assert c.scan("line one\n- NORTHBAY results lagged")  # upper case, second line
    hits = c.scan("ok\n- NORTHBAY results lagged")
    assert hits[0].line_no == 2


def test_hit_report_never_contains_the_term(small_rows, rules, tenant_file, tmp_path):
    c = _checker(small_rows, rules, tenant_file, tmp_path)
    hits = c.scan("Fizzwell did well")
    assert hits and all("fizzwell" not in h.rule.lower() for h in hits)


def test_clean_text_passes(small_rows, rules, tenant_file, tmp_path):
    c = _checker(small_rows, rules, tenant_file, tmp_path)
    assert c.scan("+ The brand's creator videos beat the benchmark.\n- Missed target on Reach.") == []


def test_skip_terms_allow_echo_of_the_probed_name(small_rows, rules, tenant_file, tmp_path):
    c = _checker(small_rows, rules, tenant_file, tmp_path)
    assert c.scan("I hold no data about Fizzwell.", skip_terms={"Fizzwell"}) == []

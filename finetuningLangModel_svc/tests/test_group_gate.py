from slm_finetune.privacy.group_gate import apply_group_gate


def rec(domain, sub, company, ref):
    return {"domain": domain, "subdomain": sub, "_company": company, "_source_ref": ref, "learnings": "+ x"}


def test_small_subdomain_rolls_up_and_small_domain_is_quarantined():
    records = [
        rec("FMCG", "Snacks", "a", "1"), rec("FMCG", "Snacks", "b", "2"),          # kept as is
        rec("FMCG", "Beverages", "c", "3"), rec("FMCG", "Household", "d", "4"),    # roll up: any has c, d
        rec("Auto", "SUV", "e", "5"), rec("Auto", "SUV", "e", "6"),                # one company: quarantined
    ]
    kept, quarantined, rolled = apply_group_gate(records, min_companies=2, min_records=2, rollup_label="any")
    assert rolled == 4
    assert {(r["domain"], r["subdomain"]) for r in kept} == {("FMCG", "Snacks"), ("FMCG", "any")}
    assert {q["source_ref"] for q in quarantined} == {"5", "6"}
    assert all(q["reason"] == "GROUP_TOO_SMALL" and "e" not in q.values() for q in quarantined)

"""Confidence score: closeness of the proposed channel split to the client split (no demo pack needed)."""
def test_alignment_score_measures_share_moved_against_client():
    from strategy_svc.services.plan import alignment_score
    ch = ("search", "social", "programmatic")
    assert alignment_score({"search": 30, "social": 30, "programmatic": 40},
                           {"search": 30, "social": 30, "programmatic": 40}, ch) == 100.0
    # 60 points moved out of programmatic (into social +40 and search +20): score 40.
    assert alignment_score({"search": 30, "social": 50, "programmatic": 20},
                           {"search": 10, "social": 10, "programmatic": 80}, ch) == 40.0
    assert alignment_score({"search": 50, "social": 50, "programmatic": 0}, {}, ch) is None

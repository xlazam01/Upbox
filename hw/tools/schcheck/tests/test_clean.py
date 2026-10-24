def test_clean_design_passes_every_rule(design, check):
    ids, found = check(design)
    assert found == [], "\n".join(map(str, found))

from src.resolve import score_pairs, build_map


def test_spelling_variant_merges_automatically():
    auto, _ = score_pairs({"fresenius kabi": 50, "fresenius kabbi": 2})
    assert len(auto) == 1


def test_contained_name_goes_to_review_as_merge():
    _, review = score_pairs({"zydus": 600, "zydus lifesciences": 640})
    assert len(review) == 1
    assert review.iloc[0]["decision"] == "merge"


def test_different_companies_with_same_first_word_stay_apart():
    auto, review = score_pairs({"american regent": 100, "american health packaging": 600})
    assert auto == []
    assert review.empty or (review["decision"] != "merge").all()


def test_build_map_picks_most_common_spelling():
    counts = {"fresenius kabi": 50, "fresenius kabbi": 2}
    auto, _ = score_pairs(counts)
    m = build_map(counts, auto).set_index("name")["canonical"]
    assert m["fresenius kabbi"] == "fresenius kabi"

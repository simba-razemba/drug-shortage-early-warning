import pandas as pd
from src.features import product_counts, recall_counts, price_trend


def test_product_counts_ignore_products_after_cutoff():
    makers = pd.DataFrame({
        "drug_group": ["a | tablet"] * 3,
        "product_ndc": ["1", "2", "3"],
        "start": pd.to_datetime(["2015-01-01", "2022-12-31", "2024-05-01"]),
    })
    assert product_counts(makers)["a | tablet"] == 2      # the 2024 product doesn't count


def test_recall_counts_use_window_and_class():
    links = pd.DataFrame({
        "drug_group": ["a | tablet"] * 4,
        "recall_number": ["r1", "r2", "r3", "r4"],
        "init_date": pd.to_datetime(["2021-06-01", "2022-06-01", "2020-06-01", "2023-06-01"]),
        "classification": ["Class II", "Class III", "Class I", "Class I"],
    })
    # r1 counts; r2 is Class III; r3 is before 2021; r4 is after the cutoff
    assert recall_counts(links)["a | tablet"] == 1


def test_price_trend_per_unit():
    gen = pd.DataFrame({
        "moiety": ["a", "a"],
        "Tot_Spndng_2020": [100, 100], "Tot_Dsg_Unts_2020": [100, 100],   # $1.00 per unit
        "Tot_Spndng_2021": [150, 150], "Tot_Dsg_Unts_2021": [100, 200],   # $300 / 300 = $1.00
    })
    assert abs(price_trend(gen)["a"]) < 1e-9                              # no change

"""Rebuild every interim and processed file from data/raw/ in the right order.

Usage (from the project folder):  python -m src.pipeline

Inputs:  data/raw/*.json, data/raw/partd_spending.csv
         data/reference/company_map.csv (hand-reviewed; see notebooks/05)
Outputs: data/interim/*.parquet, data/processed/features.parquet
"""
import json
from pathlib import Path

import pandas as pd

from src.clean import clean_shortages, clean_ndc, clean_company, CUTOFF
from src.features import build_features
from src.recalls import link_recalls
from src.resolve import apply_map

RAW, INTERIM, PROCESSED, REF = Path("data/raw"), Path("data/interim"), Path("data/processed"), Path("data/reference")


def load(name):
    with open(RAW / name) as f:
        return json.load(f)


def build_makers(ndc_products, company_map):
    """Original manufacturers' products, with merged company names."""
    makers = ndc_products[~ndc_products["is_repackager"]].copy()
    makers["company"] = apply_map(makers["labeler"], company_map)
    return makers


def build_labels(makers, shortages, company_map):
    """One row per drug group in the model universe, with both labels."""
    mfr_now = makers.groupby("drug_group")["company"].nunique()

    # Universe: drug groups with at least one generic product on the market before the cutoff
    pre_cutoff = makers[makers["start"] < CUTOFF]
    universe = set(pre_cutoff["drug_group"].dropna())

    # Risky exits: discontinuations from 2023 on that leave 2 or fewer manufacturers
    tbd = shortages[(shortages["status"] == "To Be Discontinued") & (shortages["posted"] >= CUTOFF)].copy()
    tbd["leaver"] = apply_map(tbd["company_name"].map(clean_company), company_map)
    risky_exit = set()
    for group, g in tbd.groupby("drug_group"):
        current = set(makers.loc[makers["drug_group"] == group, "company"])
        if current and len(current - set(g["leaver"])) <= 2:
            risky_exit.add(group)

    short = shortages[shortages["status"].isin(["Current", "Resolved"])]
    first = short.groupby("drug_group")["posted"].min()
    already_short = set(first[first < CUTOFF].index)
    new_shortage = set(first[first >= CUTOFF].index) & universe

    labels = pd.DataFrame({"drug_group": sorted(universe - already_short)})
    labels["label_shortage"] = labels["drug_group"].isin(new_shortage).astype(int)
    labels["label_disruption"] = labels["drug_group"].isin(new_shortage | risky_exit).astype(int)
    labels["n_mfr_2026_LABEL_ONLY"] = labels["drug_group"].map(mfr_now)   # NOT a feature
    return labels


def main():
    INTERIM.mkdir(parents=True, exist_ok=True)
    PROCESSED.mkdir(parents=True, exist_ok=True)
    company_map = pd.read_csv(REF / "company_map.csv")

    print("1/5 shortages ...")
    shortages = clean_shortages(load("shortages.json"))
    shortages.to_parquet(INTERIM / "shortages.parquet", index=False)

    print("2/5 NDC manufacturers ...")
    ndc_products = clean_ndc(load("ndc.json"))
    makers = build_makers(ndc_products, company_map)
    makers.to_parquet(INTERIM / "ndc_makers.parquet", index=False)

    print("3/5 labels ...")
    labels = build_labels(makers, shortages, company_map)
    labels.to_parquet(INTERIM / "labels.parquet", index=False)

    print("4/5 recall links ...")
    links = link_recalls(load("recalls.json"), ndc_products, company_map)
    links.to_parquet(INTERIM / "recall_links.parquet", index=False)

    print("5/5 features ...")
    partd = pd.read_csv(RAW / "partd_spending.csv", low_memory=False)
    features = build_features(labels, makers, links, partd)
    features.to_parquet(PROCESSED / "features.parquet", index=False)

    # Summary: compare against NOTES.md to catch unexpected changes
    linked = links[links["drug_group"].notna()]
    print("\n--- summary ---")
    print(f"manufacturer companies:   {makers['company'].nunique():,}")
    print(f"model universe:           {len(labels):,}")
    print(f"label_shortage:           {labels['label_shortage'].sum()}")
    print(f"label_disruption:         {labels['label_disruption'].sum()} "
          f"({labels['label_disruption'].mean():.1%})")
    print(f"linked recalls:           {linked['recall_number'].nunique():,}")
    print(f"features:                 {features.shape[1]} columns, "
          f"{features['has_partd'].mean():.0%} of drug groups have Part D data")


if __name__ == "__main__":
    main()

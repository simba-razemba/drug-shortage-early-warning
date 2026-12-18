"""Export dashboard tables to powerbi/data/.

Usage (after pipeline, graph_load and graph_gds; Neo4j running):
    python -m src.export_dashboard
"""
from pathlib import Path

import pandas as pd

from src.graph import get_driver

ROOT = Path(__file__).resolve().parents[1]
INTERIM, PROCESSED = ROOT / "data" / "interim", ROOT / "data" / "processed"
REPORTS, OUT = ROOT / "reports", ROOT / "powerbi" / "data"

DISPLAY_NAMES = {
    "1 rule: injectables first": "Injectables first (rule)",
    "2 logreg: 3 core features": "Logistic regression",
    "3 logreg: core + price": "Logistic regression + price",
}
LABEL_NAMES = {"disruption": "Disruption", "shortage only": "Shortage only"}


def graph_props():
    """Supplier cluster and supply degree for every drug group, from Neo4j."""
    with get_driver() as driver:
        records, _, _ = driver.execute_query(
            "MATCH (d:DrugGroup) RETURN d.key AS drug_group, "
            "d.supply_community AS community, d.supply_degree AS supply_degree")
    return pd.DataFrame([dict(r) for r in records])


def shortage_status(shortages):
    """Plain-words status per drug group, most serious first."""
    def status(s):
        if (s == "Current").any():
            return "In shortage now"
        if (s == "To Be Discontinued").any():
            return "Discontinuation notice"
        if (s == "Resolved").any():
            return "Resolved shortage"
        return ""
    return shortages.groupby("drug_group")["status"].agg(status)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    features = pd.read_parquet(PROCESSED / "features.parquet")
    makers = pd.read_parquet(INTERIM / "ndc_makers.parquet")
    links = pd.read_parquet(INTERIM / "recall_links.parquet")
    shortages = pd.read_parquet(INTERIM / "shortages.parquet")
    g = graph_props()

    # Clusters, named by their three biggest companies (IDs change between rebuilds)
    clustered = makers.merge(g.dropna(subset=["community"]), on="drug_group")
    top = (clustered.groupby(["community", "company"])["drug_group"].nunique()
           .reset_index(name="n").sort_values(["community", "n"], ascending=[True, False]))
    names = top.groupby("community")["company"].apply(lambda c: " / ".join(c.head(3).str.title()))
    g["cluster"] = g["community"].map(names)

    ever_short = set(shortages.loc[shortages["status"].isin(["Current", "Resolved"]), "drug_group"])
    clusters = (g.dropna(subset=["community"])
                 .assign(ever_short=lambda d: d["drug_group"].isin(ever_short))
                 .groupby("cluster")
                 .agg(drug_groups=("drug_group", "size"), ever_short=("ever_short", "sum")))
    clusters["pct_ever_short"] = (100 * clusters["ever_short"] / clusters["drug_groups"]).round(1)
    clusters.sort_values("drug_groups", ascending=False).to_csv(OUT / "clusters.csv")

    # Drug groups: features + labels + suppliers today + cluster + status
    companies = makers.groupby("drug_group")["company"].agg(
        companies_today="nunique", company_list=lambda s: ", ".join(sorted(set(s))))
    dg = (features.merge(companies, left_on="drug_group", right_index=True, how="left")
                  .merge(g[["drug_group", "cluster", "supply_degree"]], on="drug_group", how="left"))
    dg["form"] = dg["drug_group"].str.split(" | ", n=1, regex=False).str[1]
    dg["any_recall_21_22"] = (dg["recalls_I_II_21_22"] > 0).astype(int)
    dg["shortage_status"] = dg["drug_group"].map(shortage_status(shortages)).fillna("")
    dg.to_csv(OUT / "drug_groups.csv", index=False)

    # Companies: injectable drug groups made, and sole-source drug groups (all forms and injectables only)
    inj = makers[makers["drug_group"].str.endswith("| injection", na=False)]
    single = dg[dg["companies_today"] == 1]
    comp = pd.DataFrame({
        "injectable_drug_groups": inj.groupby("company")["drug_group"].nunique(),
        "sole_source_drug_groups": single["company_list"].value_counts(),
        "sole_source_injectables": single.loc[single["is_injectable"] == 1, "company_list"].value_counts(),
    }).fillna(0).astype(int)
    comp.index = comp.index.str.title()          # "fresenius kabi" -> "Fresenius Kabi" for display
    comp.index.name = "company"
    comp.sort_values("injectable_drug_groups", ascending=False).to_csv(OUT / "companies.csv")

    # Recalls linked to drug groups
    (links[links["drug_group"].notna()][["recall_number", "drug_group", "init_date", "classification", "company"]]
        .to_csv(OUT / "recalls.csv", index=False))

    # Model results, with readable names for the dashboard
    results = pd.read_csv(REPORTS / "cv_summary.csv")
    results["model"] = results["model"].str.strip().replace(DISPLAY_NAMES)
    results["label"] = results["label"].str.strip().replace(LABEL_NAMES)
    results.to_csv(OUT / "model_results.csv", index=False)

    for f in sorted(OUT.glob("*.csv")):
        print(f"  {f.name:20} {sum(1 for _ in open(f, encoding='utf-8')) - 1:>6,} rows")


if __name__ == "__main__":
    main()

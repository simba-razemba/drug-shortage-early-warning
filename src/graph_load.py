"""Export cleaned data to CSV and load it into Neo4j.

Usage (from the project folder, Neo4j running):  python -m src.graph_load
"""
from pathlib import Path

import pandas as pd

from src.clean import clean_company, CUTOFF
from src.graph import get_driver
from src.resolve import apply_map

INTERIM, REF, OUT = Path("data/interim"), Path("data/reference"), Path("neo4j/import")


def iso(dates):
    """Dates as YYYY-MM-DD text (blank when missing), which Cypher's date() reads."""
    return pd.to_datetime(dates, errors="coerce").dt.strftime("%Y-%m-%d").fillna("")


def export_csvs():
    OUT.mkdir(parents=True, exist_ok=True)
    makers = pd.read_parquet(INTERIM / "ndc_makers.parquet")
    labels = pd.read_parquet(INTERIM / "labels.parquet")
    shortages = pd.read_parquet(INTERIM / "shortages.parquet")
    links = pd.read_parquet(INTERIM / "recall_links.parquet")
    company_map = pd.read_csv(REF / "company_map.csv")

    # Drug groups: everything that appears anywhere, flagged by whether it's in the model
    groups = (set(makers["drug_group"].dropna()) | set(shortages["drug_group"].dropna())
              | set(links["drug_group"].dropna()))
    dg = pd.DataFrame({"drug_group": sorted(groups)})
    dg[["moiety", "form"]] = dg["drug_group"].str.split(" | ", n=1, expand=True, regex=False)
    dg = dg.merge(labels.drop(columns="n_mfr_2026_LABEL_ONLY"), on="drug_group", how="left")
    dg["in_model"] = dg["label_shortage"].notna().astype(int)
    dg[["label_shortage", "label_disruption"]] = dg[["label_shortage", "label_disruption"]].fillna(0).astype(int)
    dg.to_csv(OUT / "drug_groups.csv", index=False)

    # Labelers and the company each belongs to
    makers[["labeler", "company"]].drop_duplicates().to_csv(OUT / "labelers.csv", index=False)

    # Products
    p = makers[makers["drug_group"].notna()][["product_ndc", "drug_group", "labeler", "is_controlled"]].copy()
    p["start"] = iso(makers["start"])
    p["is_controlled"] = p["is_controlled"].astype(int)
    p.drop_duplicates("product_ndc").to_csv(OUT / "products.csv", index=False)

    # Recalls: only those linked to a drug group
    r = links[links["drug_group"].notna()][["recall_number", "classification", "company",
                                              "link_method", "drug_group"]].copy()
    r["date"] = iso(links.loc[r.index, "init_date"])
    r.to_csv(OUT / "recalls.csv", index=False)

    # Shortages: one per drug group, with the first report date
    sh = shortages[shortages["status"].isin(["Current", "Resolved"]) & shortages["drug_group"].notna()]
    sh = (sh.groupby("drug_group")
            .agg(first_posted=("posted", "min"), n_records=("status", "size"),
                 any_current=("status", lambda s: int((s == "Current").any())))
            .reset_index())
    sh["first_posted"] = iso(sh["first_posted"])
    sh.to_csv(OUT / "shortages.csv", index=False)

    # Discontinuation notices, with the leaving company resolved
    tbd = shortages[(shortages["status"] == "To Be Discontinued") & shortages["drug_group"].notna()].copy()
    tbd["company"] = apply_map(tbd["company_name"].map(clean_company), company_map)
    tbd["posted"] = iso(tbd["posted"])
    tbd = tbd[["drug_group", "company", "posted"]].dropna().drop_duplicates()
    tbd.to_csv(OUT / "discontinuations.csv", index=False)

    print("exported:", ", ".join(f.name for f in sorted(OUT.glob("*.csv"))))


NULLDATE = "CASE WHEN {x} IS NULL OR {x} = '' THEN null ELSE date({x}) END"

STATEMENTS = [
    "MATCH (n) DETACH DELETE n",
    "CREATE CONSTRAINT dg IF NOT EXISTS FOR (d:DrugGroup) REQUIRE d.key IS UNIQUE",
    "CREATE CONSTRAINT prod IF NOT EXISTS FOR (p:Product) REQUIRE p.ndc IS UNIQUE",
    "CREATE CONSTRAINT lab IF NOT EXISTS FOR (l:Labeler) REQUIRE l.name IS UNIQUE",
    "CREATE CONSTRAINT comp IF NOT EXISTS FOR (c:Company) REQUIRE c.name IS UNIQUE",
    "CREATE CONSTRAINT rec IF NOT EXISTS FOR (r:Recall) REQUIRE r.id IS UNIQUE",
    "CREATE CONSTRAINT sh IF NOT EXISTS FOR (s:Shortage) REQUIRE s.key IS UNIQUE",

    """LOAD CSV WITH HEADERS FROM 'file:///drug_groups.csv' AS row
       MERGE (d:DrugGroup {key: row.drug_group})
       SET d.moiety = row.moiety, d.form = row.form,
           d.in_model = toInteger(row.in_model),
           d.label_shortage = toInteger(row.label_shortage),
           d.label_disruption = toInteger(row.label_disruption)""",

    """LOAD CSV WITH HEADERS FROM 'file:///labelers.csv' AS row
       MERGE (l:Labeler {name: row.labeler})
       MERGE (c:Company {name: row.company})
       MERGE (l)-[:PART_OF]->(c)""",

    f"""LOAD CSV WITH HEADERS FROM 'file:///products.csv' AS row
       MATCH (d:DrugGroup {{key: row.drug_group}})
       MATCH (l:Labeler {{name: row.labeler}})
       MERGE (p:Product {{ndc: row.product_ndc}})
       SET p.start = {NULLDATE.format(x='row.start')}, p.is_controlled = toInteger(row.is_controlled)
       MERGE (p)-[:IN_GROUP]->(d)
       MERGE (p)-[:LABELED_BY]->(l)""",

    f"""LOAD CSV WITH HEADERS FROM 'file:///recalls.csv' AS row
       MATCH (d:DrugGroup {{key: row.drug_group}})
       MERGE (r:Recall {{id: row.recall_number}})
       SET r.class = row.classification, r.date = {NULLDATE.format(x='row.date')}, r.link_method = row.link_method
       MERGE (c:Company {{name: coalesce(row.company, 'unknown')}})
       MERGE (r)-[:ISSUED_BY]->(c)
       MERGE (r)-[:AFFECTS]->(d)""",

    f"""LOAD CSV WITH HEADERS FROM 'file:///shortages.csv' AS row
       MATCH (d:DrugGroup {{key: row.drug_group}})
       MERGE (s:Shortage {{key: row.drug_group}})
       SET s.first_posted = {NULLDATE.format(x='row.first_posted')},
           s.n_records = toInteger(row.n_records), s.current = toInteger(row.any_current)
       MERGE (s)-[:OF]->(d)""",

    f"""LOAD CSV WITH HEADERS FROM 'file:///discontinuations.csv' AS row
       MATCH (d:DrugGroup {{key: row.drug_group}})
       MERGE (c:Company {{name: row.company}})
       CREATE (n:Discontinuation {{posted: {NULLDATE.format(x='row.posted')}}})
       CREATE (n)-[:OF]->(d)
       CREATE (n)-[:BY]->(c)""",
]


def load_graph():
    with get_driver() as driver:
        for stmt in STATEMENTS:
            summary = driver.execute_query(stmt).summary
            c = summary.counters
            print(f"  {stmt.split()[0]:6} nodes+{c.nodes_created:<6} rels+{c.relationships_created:<6}"
                  f" {stmt.strip().splitlines()[0][:60]}")
        records, _, _ = driver.execute_query(
            "MATCH (n) RETURN labels(n)[0] AS label, count(*) AS n ORDER BY n DESC")
        print("\nnode counts:")
        for rec in records:
            print(f"  {rec['label']:16} {rec['n']:,}")


if __name__ == "__main__":
    export_csvs()
    load_graph()

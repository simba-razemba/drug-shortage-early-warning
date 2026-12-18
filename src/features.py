"""Model features. Everything here uses only data dated before CUTOFF (Jan 1, 2023)."""
import numpy as np
import pandas as pd

from src.clean import CUTOFF, moiety_name

RECALL_WINDOW_START = pd.Timestamp("2021-01-01")


def moiety_of(drug_group):
    """'clindamycin | injection' -> 'clindamycin'"""
    return drug_group.split(" | ")[0]


def product_counts(makers):
    """Original-maker products on the market before the cutoff, per drug group."""
    pre = makers[makers["start"] < CUTOFF]
    return pre.groupby("drug_group")["product_ndc"].nunique()


def recall_counts(links):
    """Class I/II recalls started in 2021-2022, per drug group."""
    r = links[links["drug_group"].notna()
              & (links["init_date"] >= RECALL_WINDOW_START)
              & (links["init_date"] < CUTOFF)
              & links["classification"].isin(["Class I", "Class II"])]
    return r.groupby("drug_group")["recall_number"].nunique()


def partd_generic(partd):
    """Part D manufacturer rows for generic products only, tagged with their ingredient."""
    rows = partd[partd["Mftr_Name"] != "Overall"].copy()
    brand = rows["Brnd_Name"].str.strip().str.rstrip("*").str.strip().str.lower()
    rows = rows[brand == rows["Gnrc_Name"].str.strip().str.lower()].copy()
    rows["moiety"] = rows["Gnrc_Name"].map(moiety_name)
    return rows


def price_trend(gen):
    """% change in average spending per dosage unit, 2020 -> 2021, per ingredient (generics only)."""
    cols = ["Tot_Spndng_2020", "Tot_Dsg_Unts_2020", "Tot_Spndng_2021", "Tot_Dsg_Unts_2021"]
    g = gen.groupby("moiety")[cols].sum(min_count=1)
    p20 = g["Tot_Spndng_2020"] / g["Tot_Dsg_Unts_2020"]
    p21 = g["Tot_Spndng_2021"] / g["Tot_Dsg_Unts_2021"]
    change = (p21 / p20 - 1).replace([np.inf, -np.inf], np.nan)
    return change.clip(-0.9, 3.0)      # cap extreme values from tiny volumes


def effective_suppliers(gen):
    """1 / HHI of 2021 generic claims share, per ingredient."""
    g = gen[gen["Tot_Clms_2021"].fillna(0) > 0]
    claims = g.groupby(["moiety", "Mftr_Name"])["Tot_Clms_2021"].sum()
    share = claims / claims.groupby(level="moiety").transform("sum")
    return 1 / (share ** 2).groupby(level="moiety").sum()


def build_features(labels, makers, links, partd):
    """One row per drug group in the model universe: labels + features."""
    f = labels.drop(columns="n_mfr_2026_LABEL_ONLY").copy()
    f["moiety"] = f["drug_group"].map(moiety_of)

    f["is_injectable"] = f["drug_group"].str.endswith("| injection").astype(int)
    f["log_products"] = np.log1p(f["drug_group"].map(product_counts(makers)).fillna(0))
    f["recalls_I_II_21_22"] = f["drug_group"].map(recall_counts(links)).fillna(0).astype(int)

    gen = partd_generic(partd)
    f["price_change_20_21"] = f["moiety"].map(price_trend(gen))
    f["eff_suppliers_21"] = f["moiety"].map(effective_suppliers(gen))
    f["has_partd"] = f["price_change_20_21"].notna().astype(int)
    return f

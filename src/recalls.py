"""Link FDA recalls to drug groups via NDCs, with a name fallback for discontinued products."""
import re
import pandas as pd
from src.clean import clean_company, drug_group_name
from src.resolve import apply_map

NDC_PATTERN = re.compile(r"\b(\d{4,5})-(\d{3,4})-(\d{1,2})\b")
NDC_DIGITS = re.compile(r"NDC[#:\s]*(\d{10,11})\b")


def product_key(ndc):
    """Labeler + product part of an NDC, zero-padded to 5+4 digits."""
    if not isinstance(ndc, str):
        return None
    parts = ndc.strip().split("-")
    if len(parts) < 2 or not (parts[0].isdigit() and parts[1].isdigit()):
        return None
    return parts[0].zfill(5) + parts[1].zfill(4)


def text_keys(description):
    """Product keys for every hyphenated NDC in a recall description."""
    if not isinstance(description, str):
        return []
    return sorted({a.zfill(5) + b.zfill(4) for a, b, _ in NDC_PATTERN.findall(description)})


def digit_keys(description, known_keys):
    """Product keys for NDCs written without hyphens; 10-digit ones are tried all three ways."""
    if not isinstance(description, str):
        return []
    keys = set()
    for d in NDC_DIGITS.findall(description):
        if len(d) == 11:
            keys.add(d[:9])
        else:
            for a, b in ((4, 4), (5, 3), (5, 4)):          # 4-4-2, 5-3-2, 5-4-1
                k = d[:a].zfill(5) + d[a:a + b].zfill(4)
                if k in known_keys:
                    keys.add(k)
    return sorted(keys)


def openfda_keys(ndcs):
    """Product keys from openFDA's product_ndc list (may be missing)."""
    try:
        items = list(ndcs)
    except TypeError:
        return []
    return sorted({k for k in (product_key(x) for x in items) if k})


def name_part(description):
    """The drug name at the start of a description: text before the first comma, 'NDC' or digit."""
    if not isinstance(description, str):
        return ""
    return re.split(r",|\bNDC\b|\d", description, maxsplit=1)[0].strip()


def link_recalls(records, ndc_products, company_map):
    """One row per (recall, drug group). Unlinked recalls appear once with no drug group."""
    rec = pd.json_normalize(records)
    rec["company"] = apply_map(rec["recalling_firm"].map(clean_company), company_map)
    rec["init_date"] = pd.to_datetime(rec["recall_initiation_date"], format="%Y%m%d", errors="coerce")

    all_keys = set(ndc_products["product_ndc"].map(product_key))
    originals = ndc_products[~ndc_products["is_repackager"]].copy()
    originals["product_key"] = originals["product_ndc"].map(product_key)
    key_to_group = dict(zip(originals["product_key"], originals["drug_group"]))
    maker_labelers = {k[:5] for k in key_to_group if k}
    known_groups = set(key_to_group.values())

    desc = rec["product_description"]
    rec["text_keys"] = desc.map(text_keys)
    rec["digit_keys"] = desc.map(lambda d: digit_keys(d, all_keys))
    col = "openfda.product_ndc"
    rec["openfda_keys"] = rec[col].map(openfda_keys) if col in rec else [[] for _ in range(len(rec))]

    def link(row):
        id_keys = (("text_ndc", row["text_keys"]), ("digit_ndc", row["digit_keys"]),
                   ("openfda", row["openfda_keys"]))
        for method, keys in id_keys:
            groups = {key_to_group[k] for k in keys if k in key_to_group}
            if groups:
                return method, sorted(groups)
        # Fallback: product is gone, but its labeler code belongs to a known manufacturer
        all_found = row["text_keys"] + row["digit_keys"] + row["openfda_keys"]
        if any(k[:5] in maker_labelers for k in all_found):
            group = drug_group_name(name_part(row["product_description"]), row["product_description"])
            if group in known_groups:
                return "name_fallback", [group]
        return "unlinked", []

    linked = rec.apply(link, axis=1)
    rec["link_method"] = [m for m, _ in linked]
    rec["drug_group"] = [g for _, g in linked]

    out = rec.explode("drug_group")
    keep = ["recall_number", "company", "classification", "init_date", "reason_for_recall",
            "product_description", "link_method", "drug_group"]
    return out[keep].reset_index(drop=True)

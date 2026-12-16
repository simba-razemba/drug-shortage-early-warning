"""Cleaning helpers: name normalization, NDC formatting, drug groups."""
import re
import pandas as pd

# Abbreviations seen in Part D and FDA data, mapped to one standard spelling.
ABBREVIATIONS = {
    "hcl": "hydrochloride",
    "hbr": "hydrobromide",
    "na": "sodium",
    "er": "extended release",
    "xr": "extended release",
    "sr": "extended release",
    "dr": "delayed release",
    "inj": "injection",
    "soln": "solution",
    "susp": "suspension",
    "tab": "tablet",
    "cap": "capsule",
}


def norm_text(s, expand=True):
    """Lowercase, strip punctuation, and (for drug names) expand abbreviations."""
    if not isinstance(s, str):        # None, NaN, numbers: treat as empty
        return ""
    s = s.lower().replace("'", "").replace("\u2019", "")   # Reddy's -> reddys
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    words = s.split()
    if expand:
        words = [ABBREVIATIONS.get(w, w) for w in words]
    return " ".join(words)


def coarse_form(dosage_form):
    """Collapse detailed dosage forms into a few groups that matter for supply."""
    f = norm_text(dosage_form)
    if not f:
        return "unknown"
    rules = [
        ("inject", "injection"),
        ("ophthalmic", "ophthalmic"),
        ("tablet", "tablet"),
        ("capsule", "capsule"),
        ("suspension", "oral liquid"),
        ("solution", "solution"),
        ("cream", "topical"),
        ("ointment", "topical"),
        ("patch", "topical"),
    ]
    for keyword, group in rules:
        if keyword in f:
            return group
    return f.split()[0]


def ndc11(ndc):
    """Convert a hyphenated NDC (4-4-2, 5-3-2 or 5-4-1) to the 11-digit 5-4-2 standard."""
    if not isinstance(ndc, str) or ndc.count("-") != 2:
        return None
    a, b, c = ndc.split("-")
    return a.zfill(5) + b.zfill(4) + c.zfill(2)


def unii_key(uniis):
    """Turn one UNII or a list of UNIIs into a stable key (sorted, joined with '+')."""
    if isinstance(uniis, str):
        uniis = [uniis]
    try:
        items = list(uniis)
    except TypeError:                 # None, NaN, numbers: nothing to key on
        return None
    clean = sorted({u.strip().upper() for u in items if isinstance(u, str) and u.strip()})
    return "+".join(clean) if clean else None


def drug_group(uniis, dosage_form):
    """The unit of analysis: active ingredient(s) + coarse dosage form."""
    key = unii_key(uniis)
    return f"{key} | {coarse_form(dosage_form)}" if key else None


CUTOFF = pd.Timestamp("2023-01-01")


def clean_shortages(records):
    """Flatten raw shortage records and give each one a drug group.

    Records without openFDA UNIIs borrow them from records with the same
    generic_name (this recovered 102 of 186 missing records in profiling).
    """
    df = pd.json_normalize(records)

    df["unii"] = df["openfda.unii"]
    linked = df[df["unii"].notna()][["generic_name", "unii"]].explode("unii")
    lookup = linked.groupby("generic_name")["unii"].agg(lambda s: sorted(set(s))).to_dict()

    borrowed = df["generic_name"].map(lookup)
    df["unii_source"] = "openfda"
    df.loc[df["unii"].isna() & borrowed.notna(), "unii_source"] = "borrowed"
    df.loc[df["unii"].isna() & borrowed.isna(), "unii_source"] = "missing"
    df["unii"] = df["unii"].where(df["unii"].notna(), borrowed)

    df["form"] = df["dosage_form"].map(coarse_form)
    df["unii_group"] = [drug_group(u, f) for u, f in zip(df["unii"], df["dosage_form"])]
    df["drug_group"] = [drug_group_name(n, f) for n, f in zip(df["generic_name"], df["dosage_form"])]
    df["posted"] = pd.to_datetime(df["initial_posting_date"], format="mixed", errors="coerce")

    keep = ["generic_name", "company_name", "status", "dosage_form", "form",
            "unii", "unii_source", "drug_group", "posted", "therapeutic_category", "unii_group"]
    return df[keep]
# Salt and hydrate words: same supply chain whether it's the phosphate or hydrochloride form.
SALT_WORDS = {
    "hydrochloride", "hydrobromide", "phosphate", "sulfate", "sodium", "potassium",
    "calcium", "magnesium", "citrate", "acetate", "tartrate", "bitartrate", "maleate",
    "mesylate", "dimesylate", "succinate", "palmitate", "fumarate", "besylate",
    "aspartate", "saccharate", "chloride", "bromide", "lactate", "gluconate",
    "monohydrate", "dihydrate", "trihydrate", "anhydrous", "disodium",
}
# Form and filler words: the form is captured separately by coarse_form().
FORM_WORDS = {
    "injection", "injectable", "tablet", "tablets", "capsule", "capsules", "solution",
    "suspension", "oral", "extended", "release", "delayed", "chewable", "film", "coated",
    "ophthalmic", "topical", "cream", "ointment", "concentrate", "irrigant", "spray",
    "powder", "lyophilized", "for", "and", "in", "with", "of", "usp", "sterile",
}


def moiety_name(generic_name):
    """Active ingredient name(s) without salts, forms or strengths.

    'Clindamycin Phosphate Injection' -> 'clindamycin'
    Combination products keep every ingredient, sorted: 'lopinavir ritonavir'.
    If stripping salts leaves nothing ('Sodium Chloride'), the salt words are the drug, so keep them.
    """
    words = [w for w in norm_text(generic_name).split()
             if w not in FORM_WORDS and not any(ch.isdigit() for ch in w)]
    core = [w for w in words if w not in SALT_WORDS]
    return " ".join(sorted(set(core or words))) or None


def drug_group_name(generic_name, dosage_form):
    """The unit of analysis: active ingredient name(s) + coarse dosage form."""
    m = moiety_name(generic_name)
    return f"{m} | {coarse_form(dosage_form)}" if m else None

# Legal suffixes and filler that don't distinguish companies.
COMPANY_FILLER = {
    "inc", "llc", "ltd", "limited", "corp", "corporation", "co", "company", "usa", "us",
    "lp", "plc", "pharmaceuticals", "pharmaceutical", "pharma", "laboratories",
    "laboratory", "labs", "the",
}


def clean_company(name):
    """Rule-based company cleaning (step 1 of entity resolution; fuzzy matching comes later)."""
    words = [w for w in norm_text(name, expand=False).split() if w not in COMPANY_FILLER]
    return " ".join(words) or None


def _first(v):
    """openFDA wraps many values in lists; take the first item, or None."""
    if isinstance(v, (list, tuple)) and v:
        return v[0]
    return v if isinstance(v, (str, bool)) else None


def clean_ndc(records):
    """Generic prescription products from the NDC directory, one row per product."""
    df = pd.json_normalize(records)
    df = df[(df["marketing_category"] == "ANDA")
            & (df["product_type"] == "HUMAN PRESCRIPTION DRUG")].copy()

    df["drug_group"] = [drug_group_name(n, f) for n, f in zip(df["generic_name"], df["dosage_form"])]
    df["labeler"] = df["labeler_name"].map(clean_company)
    df["start"] = pd.to_datetime(df["marketing_start_date"], format="%Y%m%d", errors="coerce")
    df["is_controlled"] = df["dea_schedule"].notna() if "dea_schedule" in df else False

    col = "openfda.is_original_packager"
    df["original_packager"] = df[col].map(_first) if col in df else None

    df["is_repackager"] = df["original_packager"] != True    # openFDA marks originals True; repackagers are blank

    keep = ["product_ndc", "generic_name", "dosage_form", "drug_group", "labeler_name",
            "labeler", "start", "is_controlled", "original_packager", "is_repackager"]
    return df[keep]
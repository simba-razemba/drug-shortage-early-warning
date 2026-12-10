"""Cleaning helpers: name normalization, NDC formatting, drug groups."""
import re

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


def norm_text(s):
    """Lowercase, strip punctuation, and expand common abbreviations."""
    if s is None:
        return ""
    s = re.sub(r"[^a-z0-9 ]", " ", str(s).lower())
    words = [ABBREVIATIONS.get(w, w) for w in s.split()]
    return " ".join(words)


def coarse_form(dosage_form):
    """Collapse detailed dosage forms into a few groups that matter for supply.

    'INJECTION, SOLUTION' and 'INJECTION, POWDER, LYOPHILIZED' are both just
    injectables for supply purposes, since they share sterile manufacturing.
    """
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
    if not ndc or str(ndc).count("-") != 2:
        return None
    a, b, c = str(ndc).split("-")
    return a.zfill(5) + b.zfill(4) + c.zfill(2)


def unii_key(uniis):
    """Turn one UNII or a list of UNIIs into a stable key (sorted, joined with '+')."""
    if uniis is None:
        return None
    if isinstance(uniis, str):
        uniis = [uniis]
    clean = sorted({u.strip().upper() for u in uniis if u})
    return "+".join(clean) if clean else None


def drug_group(uniis, dosage_form):
    """The unit of analysis: active ingredient(s) + coarse dosage form."""
    key = unii_key(uniis)
    return f"{key} | {coarse_form(dosage_form)}" if key else None
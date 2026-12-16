"""Entity resolution: decide which company names refer to the same company."""
import pandas as pd
from rapidfuzz import fuzz

AUTO = 92      # score at or above: spelling variant, merge automatically
REVIEW = 85    # 85-91, or one name contained in the other: a human decides

# First words too common to suggest a merge on their own.
GENERIC_FIRST = {"american", "global", "national", "medical", "international", "united",
                 "general", "new", "north", "south", "east", "west", "health", "care"}


class Clusters:
    """Union-find: keeps track of which names have been merged together."""

    def __init__(self, names):
        self.parent = {n: n for n in names}

    def find(self, n):
        while self.parent[n] != n:
            self.parent[n] = self.parent[self.parent[n]]
            n = self.parent[n]
        return n

    def union(self, a, b):
        self.parent[self.find(b)] = self.find(a)


def candidate_pairs(names):
    """Only compare names that share a first word (blocking)."""
    blocks = {}
    for n in names:
        blocks.setdefault(n.split()[0], []).append(n)
    for group in blocks.values():
        for i, a in enumerate(group):
            for b in group[i + 1:]:
                yield a, b


def score_pairs(counts):
    """Score candidate pairs. Returns (auto_merges, review_rows)."""
    auto, review = [], []
    for a, b in candidate_pairs(sorted(counts)):
        score = fuzz.token_sort_ratio(a, b)
        short, long_ = sorted([a, b], key=len)
        contained = long_.startswith(short)
        if score >= AUTO:
            auto.append((a, b, score))
        elif contained or score >= REVIEW:
            sensible = len(short) >= 5 and short.split()[0] not in GENERIC_FIRST
            review.append({"name_a": a, "name_b": b, "score": score,
                           "count_a": counts[a], "count_b": counts[b],
                           "decision": "merge" if (contained and sensible) else "check"})
    return auto, pd.DataFrame(review)


def build_map(counts, auto, decisions=None):
    """Combine automatic merges with reviewed decisions into a name -> canonical map."""
    clusters = Clusters(counts)
    for a, b, _ in auto:
        clusters.union(a, b)
    if decisions is not None:
        for row in decisions[decisions["decision"] == "merge"].itertuples():
            clusters.union(row.name_a, row.name_b)

    groups = {}
    for n in counts:
        groups.setdefault(clusters.find(n), []).append(n)

    rows = []
    for members in groups.values():
        canonical = max(members, key=lambda m: counts[m])   # most common spelling wins
        for m in members:
            rows.append({"name": m, "canonical": canonical, "count": counts[m]})
    return pd.DataFrame(rows).sort_values(["canonical", "count"], ascending=[True, False])


def apply_map(names, company_map):
    """Map cleaned names to canonical companies; names not in the map stay as they are."""
    lookup = dict(zip(company_map["name"], company_map["canonical"]))
    return names.map(lambda n: lookup.get(n, n))
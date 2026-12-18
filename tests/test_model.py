import numpy as np
from src.model import metrics


def test_metrics_perfect_ranking():
    y = np.array([0] * 98 + [1] * 2)
    scores = np.arange(100, dtype=float)          # the two positives score highest
    m = metrics(y, scores, k=50)
    assert m["hits@50"] == 2
    assert m["recall@50"] == 1.0
    assert abs(m["lift@50"] - (2 / 50) / 0.02) < 1e-9   # precision 4% vs base 2% = 2x

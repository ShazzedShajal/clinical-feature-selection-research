import numpy as np, pytest
from src.explainability.stability import jaccard, nogueira_stability, pairwise_jaccard
from src.evaluation.stats import corrected_resampled_ttest, holm
from src.feature_selection.mi import top_k_mask, k_grid

def test_jaccard():
    assert jaccard([], []) == 1.0
    assert jaccard(["a"], []) == 0.0
    assert jaccard("ab", "bc") == pytest.approx(1/3)
    assert len(pairwise_jaccard([{1}, {1}, {2}])) == 3

def test_nogueira_identical_is_one():
    s = [{"a", "b"}] * 5
    assert nogueira_stability(s, list("abcd")) == pytest.approx(1.0)

def test_corrected_t_wider_than_naive():
    d = np.array([0.02, 0.01, 0.03, -0.01, 0.02, 0.0, 0.04, 0.01, 0.02, 0.01])
    r = corrected_resampled_ttest(d, n_train=240, n_test=60)
    naive_se = d.std(ddof=1) / np.sqrt(10)
    assert (r["ci_high"] - r["mean_diff"]) > 2.26 * naive_se * 0.99
    assert 0 <= r["p"] <= 1

def test_holm():
    adj = holm([0.01, 0.04, 0.03])
    np.testing.assert_allclose(adj, [0.03, 0.06, 0.06])

def test_topk_ties_stable():
    s = np.array([0.5, 0.9, 0.5, 0.1])
    assert np.flatnonzero(top_k_mask(s, 2)).tolist() == [0, 1]
    assert k_grid(24) == [6, 12, 18] and k_grid(13) == [4, 7, 10]

import numpy as np
import pytest

from tcc_irrigation import metrics


def test_perfect_agreement():
    x = [1.0, 2.0, 3.0, 4.0]
    m = metrics.all_metrics(x, x)
    assert m["rmse"] == 0 and m["mae"] == 0 and m["mbe"] == 0 and m["pbias"] == 0
    assert m["r2"] == pytest.approx(1.0) and m["willmott_d"] == pytest.approx(1.0)


def test_known_values():
    pred, obs = [2.0, 4.0, 6.0], [1.0, 3.0, 8.0]
    assert metrics.mbe(pred, obs) == pytest.approx(0.0)
    assert metrics.mae(pred, obs) == pytest.approx(4 / 3)
    assert metrics.rmse(pred, obs) == pytest.approx(np.sqrt(6 / 3))
    assert metrics.pbias([2.0, 2.0], [1.0, 1.0]) == pytest.approx(100.0)
    # d = 1 − Σ(p−o)² / Σ(|p−ō|+|o−ō|)²; ō = 4 → (2+3)² + (0+1)² + (2+4)² = 62
    assert metrics.willmott_d(pred, obs) == pytest.approx(1 - 6 / 62)


def test_nan_pairs_are_dropped():
    m = metrics.all_metrics([1.0, np.nan, 3.0], [1.0, 2.0, np.nan])
    assert m["n"] == 1
    assert np.isnan(m["r2"]) and np.isnan(m["willmott_d"])   # indefinidos com n < 2


def test_shape_mismatch():
    with pytest.raises(ValueError):
        metrics.rmse([1, 2], [1, 2, 3])

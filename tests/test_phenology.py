import numpy as np
import pandas as pd
import pytest

from tcc_irrigation import phenology


def _synthetic_season():
    """NDVI trapezoidal: solo 0,15 → pico 0,85 → senescência 0,25."""
    idx = pd.date_range("2024-05-01", "2024-09-30")
    x = np.arange(len(idx), dtype=float)
    up = np.clip((x - 20) / 50, 0, 1)                    # sobe entre os dias 20 e 70
    down = np.clip((x - 110) / 30, 0, 1)                 # desce entre os dias 110 e 140
    ndvi = 0.15 + 0.70 * up - 0.60 * down
    return pd.Series(ndvi, index=idx)


def test_fc_quadratic_scaling():
    assert phenology.fc_from_ndvi([0.15, 0.50, 0.85], 0.15, 0.85) == pytest.approx([0.0, 0.25, 1.0])


def test_detect_stages_on_synthetic_curve():
    ndvi = _synthetic_season()
    st = phenology.detect_stages(ndvi, 0.15, 0.85, l_ini_days=20)
    day = lambda i: ndvi.index[0] + pd.Timedelta(days=i)
    # f_c = N*² = 0,10 → N* = 0,316 → dia 20 + 0,316·50 ≈ 35,8
    assert st.dev_start == day(36)
    assert st.planting == day(16)
    # f_c = 0,75 → N* = 0,866 → dia 20 + 0,866·50 ≈ 63,3
    assert st.mid_start == day(64)
    # descida: N* = 1 − (6/7)·(x − 110)/30 cruza 0,866 em x ≈ 114,7 e 0,316 em x ≈ 133,9
    assert st.late_start == day(115)
    assert st.harvest == day(134)
    assert sum(st.lengths().values()) == (st.harvest - st.planting).days


def test_detect_stages_without_senescence_ends_at_series_end():
    ndvi = _synthetic_season()[:100]
    st = phenology.detect_stages(ndvi, 0.15, 0.85, l_ini_days=20)
    assert st.harvest == ndvi.index[-1]


def test_detect_stages_rejects_flat_series():
    flat = pd.Series(0.2, index=pd.date_range("2024-05-01", periods=60))
    with pytest.raises(ValueError):
        phenology.detect_stages(flat, 0.15, 0.85, l_ini_days=20)

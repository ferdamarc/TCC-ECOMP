import pandas as pd
import pytest

from tcc_irrigation import kc_ndvi


def test_kc_scaled_endpoints_and_linearity():
    kc = kc_ndvi.kc_scaled([0.10, 0.15, 0.50, 0.85, 0.95], 0.15, 0.85, 0.30, 1.20)
    assert kc == pytest.approx([0.30, 0.30, 0.75, 1.20, 1.20])
    with pytest.raises(ValueError):
        kc_ndvi.ndvi_scaled(0.5, 0.8, 0.2)


def test_interpolate_daily_linear_and_edges():
    obs = pd.Series([0.4, 0.8], index=pd.to_datetime(["2025-03-03", "2025-03-07"]))
    idx = pd.date_range("2025-03-01", "2025-03-09")
    out = kc_ndvi.interpolate_daily(obs, idx)
    assert out["2025-03-05"] == pytest.approx(0.6)
    assert out["2025-03-01"] == pytest.approx(0.4)  # borda: repete o mais próximo
    assert out["2025-03-09"] == pytest.approx(0.8)


def test_interpolate_daily_empty():
    out = kc_ndvi.interpolate_daily(pd.Series(dtype=float), pd.date_range("2025-03-01", periods=3))
    assert out.isna().all()


def test_filter_valid():
    obs = pd.DataFrame({"ndvi": [0.3, 0.5], "valid_frac": [0.5, 0.9]})
    assert kc_ndvi.filter_valid(obs, 0.7)["ndvi"].tolist() == [0.5]


def test_climate_adjustment_eq62():
    # sem ajuste nas condições de referência (u2 = 2 m/s, RHmin = 45%)
    assert kc_ndvi.adjust_kc_for_climate(1.20, 2.0, 45.0, 2.0) == pytest.approx(1.20)
    # clima seco e ventoso aumenta o Kc_mid do milho (h = 2 m)
    adj = kc_ndvi.adjust_kc_for_climate(1.20, 3.0, 25.0, 2.0)
    assert adj == pytest.approx(1.20 + (0.04 * 1 - 0.004 * -20) * (2 / 3) ** 0.3)
    # limites de validade: RHmin < 20% é tratado como 20%
    assert kc_ndvi.adjust_kc_for_climate(1.2, 2.0, 5.0, 2.0) == \
        kc_ndvi.adjust_kc_for_climate(1.2, 2.0, 20.0, 2.0)

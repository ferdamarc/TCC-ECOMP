import pandas as pd
import pytest

from tcc_irrigation import water_balance as wb
from tcc_irrigation.phenology import Stages

IRR = {"efficiency": 0.85}


def _df(n, eto=5.0, kc=1.2, precip=0.0, zr=0.8):
    idx = pd.date_range("2024-06-01", periods=n)
    df = pd.DataFrame({"eto": eto, "kc": kc, "precip": precip, "zr": zr}, index=idx)
    df["etc"] = df["eto"] * df["kc"]
    return df


def _mass_residual(out):
    """ΣP_ef + ΣI − ΣETc_adj − ΣDP − (D_inicial − D_final): deve ser zero."""
    d0 = out.attrs["initial_depletion_mm"]
    return (out["p_ef"].sum() + out["irr_net"].sum() - out["etc_adj"].sum()
            - out["dp"].sum() - (d0 - out["depletion"].iloc[-1]))


def test_taw_raw_fao56_example_36():
    # FAO-56 Ex. 36: milho, Zr = 1,2 m, p = 0,55
    for fc, wp, taw, raw in [(0.15, 0.06, 108, 59), (0.32, 0.15, 204, 112), (0.35, 0.23, 144, 79)]:
        t = wb.total_available_water(fc, wp, 1.2)
        assert t == pytest.approx(taw, abs=0.5)
        assert 0.55 * t == pytest.approx(raw, abs=0.5)


def test_water_stress_fao56_example_37():
    # FAO-56 Ex. 37: tomate, Zr = 0,8 m, p = 0,40, θCC = 0,32, θPMP = 0,12, D0 = 55 mm,
    # ETo = 5, Kc = 1,2, sem chuva nem irrigação por 10 dias.
    df = _df(10)
    out = wb.soil_water_balance(df, {"theta_fc": 0.32, "theta_wp": 0.12}, {"p": 0.40}, IRR,
                                policy="none", initial_depletion_fraction=55 / 160, adjust_p=False)
    assert out["ks"].round(2).tolist() == pytest.approx(
        [1.00, 1.00, 0.97, 0.91, 0.85, 0.80, 0.75, 0.70, 0.66, 0.62], abs=0.01)
    assert out["depletion"].tolist() == pytest.approx(
        [61.0, 67.0, 72.8, 78.3, 83.4, 88.2, 92.6, 96.9, 100.8, 104.5], abs=0.15)


def test_depletion_fraction_adjustment_and_limits():
    assert wb.depletion_fraction(0.55, 5.0) == pytest.approx(0.55)
    assert wb.depletion_fraction(0.55, 7.0) == pytest.approx(0.47)
    assert wb.depletion_fraction(0.10, 9.0) == pytest.approx(0.10)   # limite inferior
    assert wb.depletion_fraction(0.80, 0.0) == pytest.approx(0.80)   # limite superior


def test_effective_precipitation_ignores_small_rain():
    pe = wb.effective_precipitation([0.5, 1.0, 12.0], [5.0, 5.0, 5.0])
    assert pe.tolist() == pytest.approx([0.0, 1.0, 12.0])


def test_optimal_policy_refills_when_raw_is_reached():
    df = _df(40)
    soil, crop = {"theta_fc": 0.30, "theta_wp": 0.15}, {"p": 0.55}
    out = wb.soil_water_balance(df, soil, crop, IRR)
    irrigated = out[out["irr_net"] > 0]
    assert len(irrigated) > 0
    # toda rega acontece com D' ≥ RAW e devolve o solo à capacidade de campo antes da ET do dia
    assert (irrigated["irr_net"] >= irrigated["raw"] - 1e-9).all()
    assert (out["ks"] == 1).all()                      # manejo ótimo nunca impõe estresse
    assert out["irr_gross"].sum() == pytest.approx(out["irr_net"].sum() / 0.85)
    assert _mass_residual(out) == pytest.approx(0.0, abs=1e-9)


def test_heavy_rain_percolates_and_mass_is_conserved():
    df = _df(15, precip=0.0)
    df.iloc[5, df.columns.get_loc("precip")] = 150.0
    out = wb.soil_water_balance(df, {"theta_fc": 0.30, "theta_wp": 0.15}, {"p": 0.55}, IRR,
                                initial_depletion_fraction=0.3)
    # Eq. 88: após chuva forte o solo fecha o dia na capacidade de campo e o excesso percola
    d_prev = out["depletion"].iloc[4]
    assert out["depletion"].iloc[5] == 0
    assert out["dp"].iloc[5] == pytest.approx(150.0 - d_prev - out["etc_adj"].iloc[5])
    assert _mass_residual(out) == pytest.approx(0.0, abs=1e-9)


def test_root_depth_linear_until_full_cover():
    stages = Stages(*pd.to_datetime(["2024-05-01", "2024-05-21", "2024-06-20",
                                     "2024-08-01", "2024-09-01"]))
    idx = pd.date_range("2024-05-01", "2024-09-01")
    zr = wb.root_depth(idx, stages, 0.2, 1.2)
    assert zr.iloc[0] == pytest.approx(0.2)
    assert zr["2024-06-20"] == pytest.approx(1.2)
    assert zr["2024-05-26"] == pytest.approx(0.2 + (25 / 50) * 1.0)
    assert (zr["2024-06-20":] == 1.2).all()


def test_season_summary_and_volume():
    out = wb.soil_water_balance(_df(20), {"theta_fc": 0.30, "theta_wp": 0.15}, {"p": 0.55}, IRR)
    s = wb.season_summary(out, area_m2=1_000_000)
    assert s["volume_gross_m3"] == pytest.approx(s["irr_gross"] * 1000)
    assert s["n_irrigations"] == int((out["irr_net"] > 0).sum())


def test_invalid_inputs():
    with pytest.raises(ValueError):
        wb.gross_irrigation(9.0, 0.0)
    with pytest.raises(ValueError):
        wb.total_available_water(0.1, 0.2, 1.0)
    with pytest.raises(ValueError):
        wb.soil_water_balance(_df(3), {"theta_fc": 0.3, "theta_wp": 0.1}, {"p": 0.5}, IRR, policy="x")

"""Pipeline local de ponta a ponta sobre um cache sintético (sem GEE)."""
import json

import numpy as np
import pandas as pd
import pytest

from tcc_irrigation import pipeline, settings


def _write_cache(root, pivot_id="1", with_sebal=True):
    pdir = root / pivot_id
    pdir.mkdir(parents=True)
    idx = pd.date_range("2024-04-01", "2024-10-31")
    rng = np.random.default_rng(0)
    met = pd.DataFrame({
        "tmax": 31.0, "tmin": 15.0, "td": 8.0, "u10": 3.0, "v10": 0.0, "rs": 21.0,
        "precip": np.where(rng.random(len(idx)) < 0.03, 15.0, 0.0),
    }, index=idx)
    met.to_csv(pdir / "era5_daily.csv", index_label="date")

    x = np.arange(len(idx), dtype=float)
    ndvi = 0.18 + 0.67 * np.clip((x - 40) / 45, 0, 1) - 0.55 * np.clip((x - 140) / 30, 0, 1)
    obs_idx = idx[::5]
    obs = pd.DataFrame({"ndvi": ndvi[::5], "valid_frac": 1.0}, index=obs_idx)
    obs.iloc[[10, 20], obs.columns.get_loc("valid_frac")] = 0.3     # cenas nubladas
    obs.iloc[[10, 20], obs.columns.get_loc("ndvi")] = 0.05
    obs.to_csv(pdir / "ndvi_obs.csv", index_label="date")

    meta = {"pivot_id": pivot_id, "area_m2": 1_000_000.0, "lat": -12.15, "lon": -45.8,
            "elevation_m": 750.0, "usda_texture": "sandy loam"}
    (pdir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")

    if with_sebal:
        dates = idx[::16]
        eta = pd.DataFrame({"date": dates, "eta": 1.0 + 4.5 * np.interp(np.arange(0, len(idx), 16), x, (ndvi - 0.18) / 0.67),
                            "valid_frac": 0.95, "image_id": "x"})
        eta.to_csv(pdir / "geesebal_eta.csv", index=False)
    return root


@pytest.fixture
def cfg():
    return settings.load_config()


@pytest.fixture
def study(tmp_path):
    return pipeline.load_study(_write_cache(tmp_path))


def test_pipeline_runs_and_conserves_mass(study, cfg):
    summary, dailies, pairs = pipeline.run_all(study, cfg)
    daily = dailies["1"]
    resid = (daily["p_ef"].sum() + daily["irr_net"].sum() - daily["etc_adj"].sum()
             - daily["dp"].sum() - (daily.attrs["initial_depletion_mm"] - daily["depletion"].iloc[-1]))
    assert resid == pytest.approx(0.0, abs=1e-6)
    s = summary.set_index("pivot_id").loc["1"]
    assert s["stress_days"] == 0                 # manejo por depleção nunca impõe estresse
    assert s["irr_gross"] > 0
    assert s["volume_gross_m3"] == pytest.approx(s["irr_gross"] * 1000)   # área de 1 km²
    assert len(pairs) > 0 and {"eta_geesebal", "etc"} <= set(pairs.columns)
    # ETa do ciclo = soma da ETa diária interpolada entre as passagens
    assert 0 < s["eta_geesebal"] < daily["eto"].sum() * 1.5


def test_cloudy_scenes_are_filtered(study, cfg):
    p = study["1"]
    rec = pipeline.daily_ndvi(p, 0.7)
    assert rec.min() > 0.1        # as cenas nubladas (NDVI 0,05) foram descartadas


def test_ndvi_bounds_from_series(study, cfg):
    lo, hi = pipeline.ndvi_bounds(study, cfg)
    assert lo == pytest.approx(0.18, abs=0.03) and hi == pytest.approx(0.85, abs=0.03)


def test_kc_mid_adjusted_for_dry_climate(study, cfg):
    bounds = pipeline.ndvi_bounds(study, cfg)
    d = pipeline.run_pivot(study["1"], cfg, bounds)
    # RHmin ≈ 100·e°(8)/e°(31) ≈ 24% e u2 ≈ 2,2 m/s → Kc_mid ajustado > 1,20
    assert d.attrs["kc_mid_adj"] > 1.2
    assert d["kc"].max() == pytest.approx(d.attrs["kc_mid_adj"], abs=1e-6)


def test_missing_sebal_is_explicit(tmp_path, cfg):
    study = pipeline.load_study(_write_cache(tmp_path, with_sebal=False))
    with pytest.raises(ValueError, match="geesebal"):
        pipeline.sebal_obs(study["1"], 0.7)
    summary, _, pairs = pipeline.run_all(study, cfg)
    assert "eta_geesebal" not in summary and pairs.empty


def test_closest_scene_per_date_drops_overlapping_rows():
    from tcc_irrigation import sebal
    ids = ["C/LC08_220068_20240704", "C/LC08_220069_20240704", "C/LC09_220069_20240712", "C/LC09_220068_20240712"]
    assert sebal.closest_scene_per_date(ids, [90.0, 10.0, 80.0, 20.0]) == ["C/LC08_220069_20240704",
                                                                          "C/LC09_220068_20240712"]

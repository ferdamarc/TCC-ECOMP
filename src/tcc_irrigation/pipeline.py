"""Modelagem local sobre o cache: NDVI → estágios → Kc → ETc → balanço hídrico → lâminas,
e comparação da ETc com a ETa do geeSEBAL."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from . import kc_ndvi, sebal, soil, water_balance, weather
from .phenology import detect_stages


@dataclass
class PivotData:
    pivot_id: str
    ndvi_obs: pd.DataFrame
    met: pd.DataFrame           # ERA5-Land diário + eto, u2, rh_min
    meta: dict
    eta_obs: pd.DataFrame | None


def load_pivot(pdir: Path) -> PivotData:
    meta = json.loads((pdir / "meta.json").read_text(encoding="utf-8"))
    obs = pd.read_csv(pdir / "ndvi_obs.csv", index_col="date", parse_dates=True)
    met = pd.read_csv(pdir / "era5_daily.csv", index_col="date", parse_dates=True)
    met["eto"] = weather.compute_eto(met, meta["lat"], meta["elevation_m"])
    met["u2"] = weather.wind_2m(met)
    met["rh_min"] = weather.rh_min(met)
    eta_path = pdir / "geesebal_eta.csv"
    eta = pd.read_csv(eta_path, parse_dates=["date"]) if eta_path.exists() else None
    return PivotData(meta["pivot_id"], obs, met, meta, eta)


def load_study(cache: Path, ids: list[str] | None = None) -> dict[str, PivotData]:
    dirs = sorted(p for p in cache.iterdir() if (p / "meta.json").exists())
    data = {d.name: load_pivot(d) for d in dirs}
    return {i: data[str(i)] for i in ids} if ids else data


def daily_ndvi(p: PivotData, min_valid_fraction: float) -> pd.Series:
    """NDVI diário: só as passagens limpas (fração de pixels válidos após a máscara Cloud Score+
    ≥ mínimo), interpoladas linearmente entre as datas de passagem."""
    obs = kc_ndvi.filter_valid(p.ndvi_obs, min_valid_fraction)["ndvi"]
    return kc_ndvi.interpolate_daily(obs, p.met.index)


def ndvi_bounds(study: dict[str, PivotData], cfg: dict) -> tuple[float, float]:
    """NDVI_solo/NDVI_veg: valores do config ou extremos da série diária de NDVI de todos os
    pivôs (Carlson & Ripley, 1997 — extremos da própria cena/série)."""
    sc = cfg["ndvi_scaling"]
    if sc["ndvi_soil"] is not None and sc["ndvi_veg"] is not None:
        return float(sc["ndvi_soil"]), float(sc["ndvi_veg"])
    mvf = cfg["sentinel2"]["min_valid_fraction"]
    series = pd.concat([daily_ndvi(p, mvf) for p in study.values()])
    lo = sc["ndvi_soil"] if sc["ndvi_soil"] is not None else series.min()
    hi = sc["ndvi_veg"] if sc["ndvi_veg"] is not None else series.max()
    return float(lo), float(hi)


def soil_params(p: PivotData, cfg: dict) -> dict:
    """θCC/θPMP do config, ou da classe textural do pivô (FAO-56 Tab. 19; HYBRAS Tab. 3 nas ausentes)."""
    s = cfg["soil"]
    if s["theta_fc"] is not None and s["theta_wp"] is not None:
        return {"theta_fc": s["theta_fc"], "theta_wp": s["theta_wp"]}
    return soil.soil_water_for_texture(p.meta["usda_texture"])


def sebal_obs(p: PivotData, min_valid_fraction: float) -> pd.Series:
    """ETa geeSEBAL (mm/dia) nas datas de passagem Landsat com fração de pixels válidos ≥ mínimo."""
    if p.eta_obs is None or p.eta_obs.empty:
        raise ValueError(f"pivô {p.pivot_id}: sem geesebal_eta.csv no cache")
    e = p.eta_obs[p.eta_obs["valid_frac"] >= min_valid_fraction].dropna(subset=["eta"])
    return e.groupby("date")["eta"].mean()


def run_pivot(p: PivotData, cfg: dict, bounds: tuple[float, float]) -> pd.DataFrame:
    """Balanço hídrico diário de um pivô no ciclo detectado. attrs: estágios, Kc_mid ajustado."""
    crop = cfg["crops"][cfg["study"]["crop"]]
    mvf = cfg["sentinel2"]["min_valid_fraction"]
    ndvi = daily_ndvi(p, mvf)
    soil_ndvi, veg_ndvi = bounds
    stages = detect_stages(ndvi, soil_ndvi, veg_ndvi, crop["l_ini_days"],
                           cfg["phenology"]["fc_initial"], cfg["phenology"]["fc_full"])
    if stages.planting < p.met.index[0]:
        raise ValueError(f"pivô {p.pivot_id}: plantio estimado ({stages.planting.date()}) antes do "
                         f"início dos dados — antecipe study.start")
    cycle = pd.date_range(stages.planting, stages.harvest)
    met = p.met.loc[cycle]

    mid = met.loc[stages.mid_start:stages.late_start]
    kc_mid = kc_ndvi.adjust_kc_for_climate(crop["kc_mid"], mid["u2"].mean(), mid["rh_min"].mean(),
                                           crop["height_m"])
    kc = kc_ndvi.kc_scaled(ndvi[cycle], soil_ndvi, veg_ndvi, crop["kc_ini"], kc_mid)

    df = pd.DataFrame({"eto": met["eto"], "kc": kc, "precip": met["precip"],
                       "zr": water_balance.root_depth(cycle, stages, cfg["soil"]["zr_ini_m"], crop["zr_max_m"])})
    df["etc"] = df["kc"] * df["eto"]
    out = water_balance.soil_water_balance(
        df, soil_params(p, cfg), {"p": crop["p"]}, {"efficiency": cfg["irrigation"]["efficiency"]},
        initial_depletion_fraction=cfg["soil"]["initial_depletion_fraction"])
    out.attrs.update(pivot_id=p.pivot_id, stages=stages, kc_mid_adj=kc_mid, ndvi_bounds=bounds)
    return out


def sebal_comparison(p: PivotData, cfg: dict, daily: pd.DataFrame) -> tuple[pd.DataFrame, float]:
    """ETc × ETa geeSEBAL no ciclo: pares nas datas de passagem Landsat e ETa total do ciclo
    (soma da ETa diária obtida pela interpolação de ETa/ETo, ver `sebal.daily_eta`)."""
    obs = sebal_obs(p, cfg["sentinel2"]["min_valid_fraction"])
    eta_cycle = sebal.daily_eta(obs, p.met["eto"])[daily.index]
    obs = obs[(obs.index >= daily.index[0]) & (obs.index <= daily.index[-1])]
    pairs = pd.DataFrame({"pivot_id": p.pivot_id, "eta_geesebal": obs, "etc": daily["etc"].reindex(obs.index)})
    return pairs, float(eta_cycle.sum())


def run_all(study: dict[str, PivotData], cfg: dict):
    """Todos os pivôs. Retorna (resumo do ciclo por pivô, balanços diários, pares ETc × ETa)."""
    bounds = ndvi_bounds(study, cfg)
    rows, dailies, pairs = [], {}, []
    for pid, p in study.items():
        d = run_pivot(p, cfg, bounds)
        dailies[pid] = d
        st = d.attrs["stages"]
        row = {"pivot_id": pid, "planting": st.planting.date(), "harvest": st.harvest.date(),
               "kc_mid_adj": d.attrs["kc_mid_adj"], **water_balance.season_summary(d, p.meta["area_m2"])}
        if p.eta_obs is not None:
            pp, row["eta_geesebal"] = sebal_comparison(p, cfg, d)
            pairs.append(pp)
        rows.append(row)
    pairs_df = pd.concat(pairs) if pairs else pd.DataFrame()
    return pd.DataFrame(rows), dailies, pairs_df

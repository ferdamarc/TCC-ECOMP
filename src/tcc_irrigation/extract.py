"""Extração no Google Earth Engine → cache em CSV/JSON por pivô.

Toda a modelagem (balanço hídrico e validação) roda localmente sobre este
cache, sem novas chamadas ao GEE. Estrutura: data/interim/<estudo>/<pivot_id>/
  ndvi_obs.csv       estatísticas do NDVI por passagem Sentinel-2 (sem filtro de fração válida)
  era5_daily.csv     meteorologia diária ERA5-Land no centroide do pivô
  geesebal_eta.csv   ETa diária geeSEBAL por passagem Landsat 8/9
  meta.json          área, coordenadas, elevação, textura do solo
"""
from __future__ import annotations

import json
import logging
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from . import kc_ndvi, sebal, soil, weather
from .settings import ROOT

log = logging.getLogger(__name__)

NDVI_PAD_DAYS = 15  # busca NDVI além das bordas para interpolar as extremidades do período


def _shift(day: str, days: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


def cache_dir(cfg: dict) -> Path:
    return ROOT / "data" / "interim" / cfg["study"]["name"]


def extract_pivot(pivot_id: str, feature: dict, cfg: dict, out_dir: Path) -> Path:
    """NDVI, ERA5-Land, elevação e textura de um pivô."""
    start, end = cfg["study"]["start"], cfg["study"]["end"]
    crop = cfg["crops"][cfg["study"]["crop"]]
    aoi = weather.aoi_from_feature(feature)
    pdir = out_dir / str(pivot_id)
    pdir.mkdir(parents=True, exist_ok=True)

    obs = kc_ndvi.ndvi_time_series(aoi, _shift(start, -NDVI_PAD_DAYS), _shift(end, NDVI_PAD_DAYS), cfg)
    obs.to_csv(pdir / "ndvi_obs.csv", index_label="date")

    met = weather.era5_daily(aoi, start, end)
    met.to_csv(pdir / "era5_daily.csv", index_label="date")

    lon, lat = aoi.centroid(1).coordinates().getInfo()
    texture = soil.soilgrids_texture(aoi, 100 * crop["zr_max_m"])
    meta = {
        "pivot_id": str(pivot_id),
        "area_m2": aoi.area(1).getInfo(),
        "lat": lat,
        "lon": lon,
        "elevation_m": weather.mean_elevation(aoi),
        "soil_texture_pct": texture,
        "usda_texture": soil.usda_texture_class(texture["sand"], texture["silt"], texture["clay"]),
        "properties": feature.get("properties", {}),
    }
    (pdir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return pdir


def extract_geesebal(pivots: dict[str, dict], cfg: dict, out_dir: Path) -> pd.DataFrame:
    """geeSEBAL nas cenas Landsat do período, para todos os pivôs de uma vez. Grava a cada cena e
    retoma de onde parou: uma cena só é refeita se faltar no cache de algum pivô."""
    geoms = {pid: weather.aoi_from_feature(f) for pid, f in pivots.items()}
    paths = {pid: out_dir / str(pid) / "geesebal_eta.csv" for pid in pivots}
    cached = [set(pd.read_csv(p)["image_id"]) if p.exists() else set() for p in paths.values()]

    def save(rows: list[dict]) -> None:
        for row in rows:
            path = paths[row["pivot_id"]]
            path.parent.mkdir(parents=True, exist_ok=True)
            pd.DataFrame([row]).drop(columns="pivot_id").to_csv(path, mode="a", header=not path.exists(), index=False)

    return sebal.eta_time_series(geoms, cfg["study"]["start"], cfg["study"]["end"],
                                 cfg["landsat"]["max_cloud_cover"], cfg["sentinel2"]["min_valid_fraction"],
                                 done=set.intersection(*cached), on_scene=save)


def extract_study(pivots: dict[str, dict], cfg: dict, with_geesebal: bool = True) -> Path:
    out_dir = cache_dir(cfg)
    for pid, feature in pivots.items():
        log.info("extraindo pivô %s", pid)
        extract_pivot(pid, feature, cfg, out_dir)
    if with_geesebal:
        log.info("rodando geeSEBAL")
        extract_geesebal(pivots, cfg, out_dir)
    return out_dir

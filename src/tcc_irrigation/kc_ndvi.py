"""Kc a partir de NDVI (Sentinel-2): série temporal das cenas limpas, Kc escalonado e ajuste
do Kc_mid ao clima local."""
from __future__ import annotations

import ee
import numpy as np
import pandas as pd


def ndvi_scaled(ndvi, ndvi_soil: float, ndvi_veg: float):
    """NDVI escalonado N* = (NDVI − NDVI_solo)/(NDVI_veg − NDVI_solo) em [0, 1].

    Carlson & Ripley (1997); Gutman & Ignatov (1998).
    """
    if ndvi_veg <= ndvi_soil:
        raise ValueError("ndvi_veg deve ser maior que ndvi_soil")
    n = (np.asarray(ndvi, dtype=float) - ndvi_soil) / (ndvi_veg - ndvi_soil)
    return np.clip(n, 0.0, 1.0)


def kc_scaled(ndvi, ndvi_soil: float, ndvi_veg: float, kc_ini: float, kc_mid: float):
    """Kc = Kc_ini + (Kc_mid − Kc_ini)·N* — relação linear VI–Kc (Bausch & Neale, 1987;
    revisão de Pôças et al., 2020), com extremos da FAO-56 Tab. 12."""
    return kc_ini + (kc_mid - kc_ini) * ndvi_scaled(ndvi, ndvi_soil, ndvi_veg)


def adjust_kc_for_climate(kc_tab: float, u2: float, rh_min: float, height_m: float) -> float:
    """FAO-56 Eq. 62 — ajusta o Kc_mid tabelado para u2 ≠ 2 m/s e RHmin ≠ 45%.

    Os limites de validade da equação (1 ≤ u2 ≤ 6 m/s; 20 ≤ RHmin ≤ 80%; 0,1 < h < 10 m)
    são impostos antes do cálculo.
    """
    u2 = float(np.clip(u2, 1.0, 6.0))
    rh_min = float(np.clip(rh_min, 20.0, 80.0))
    h = float(np.clip(height_m, 0.1, 10.0))
    return kc_tab + (0.04 * (u2 - 2) - 0.004 * (rh_min - 45)) * (h / 3) ** 0.3


def interpolate_daily(obs: pd.Series, index: pd.DatetimeIndex) -> pd.Series:
    """Interpola linearmente observações esparsas (datas de passagem) para todos os dias.

    Fora do intervalo observado, repete o valor mais próximo.
    """
    if obs.empty:
        return pd.Series(np.nan, index=index)
    s = obs.reindex(obs.index.union(index)).sort_index()
    s = s.interpolate(method="time", limit_direction="both")
    return s.reindex(index)


# --------------------------------------------------------------------------- GEE

def sentinel2_ndvi_collection(aoi: ee.Geometry, start: str, end: str, cfg: dict) -> ee.ImageCollection:
    """Sentinel-2 SR com máscara Cloud Score+ (Pasquarella et al., 2023) e banda NDVI. `end` é exclusivo."""
    s2cfg = cfg["sentinel2"]
    cs_plus = ee.ImageCollection(s2cfg["cloud_score_collection"])
    band = s2cfg["cloud_score_band"]
    threshold = s2cfg["cloud_score_min"]

    def add_ndvi(img):
        ndvi = img.normalizedDifference(["B8", "B4"]).rename("NDVI")
        return img.addBands(ndvi)

    return (
        ee.ImageCollection(s2cfg["collection"])
        .filterBounds(aoi)
        .filterDate(start, end)
        .linkCollection(cs_plus, [band])
        .map(lambda img: img.updateMask(img.select(band).gte(threshold)))
        .map(add_ndvi)
    )


def ndvi_time_series(aoi: ee.Geometry, start: str, end: str, cfg: dict) -> pd.DataFrame:
    """NDVI médio na AOI e fração de pixels válidos por data de passagem.

    Colunas: ndvi, valid_frac. Não filtra por `valid_frac`; o filtro é aplicado na modelagem
    local (ver `filter_valid`).
    """
    scale = cfg["sentinel2"]["scale_m"]
    col = sentinel2_ndvi_collection(aoi, start, end, cfg)

    def stats(img):
        ndvi = img.select("NDVI")
        mean = ndvi.reduceRegion(ee.Reducer.mean(), aoi, scale, maxPixels=1e9).get("NDVI")
        # fração de pixels válidos = média da máscara
        valid = ndvi.mask().reduceRegion(ee.Reducer.mean(), aoi, scale, maxPixels=1e9).get("NDVI")
        return ee.Feature(None, {"date": img.date().format("YYYY-MM-dd"), "ndvi": mean, "valid_frac": valid})

    cols = ["ndvi", "valid_frac"]
    feats = col.map(stats).filter(ee.Filter.notNull(["ndvi"])).getInfo()["features"]
    rows = [f["properties"] for f in feats]
    if not rows:
        return pd.DataFrame(columns=cols, index=pd.DatetimeIndex([], name="date"))
    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df["date"])
    # mais de uma cena no mesmo dia (tiles vizinhos): média
    return df.groupby("date")[cols].mean()


def filter_valid(obs: pd.DataFrame, min_valid_fraction: float) -> pd.DataFrame:
    """Descarta passagens com fração de pixels válidos abaixo do mínimo."""
    return obs[obs["valid_frac"] >= min_valid_fraction]


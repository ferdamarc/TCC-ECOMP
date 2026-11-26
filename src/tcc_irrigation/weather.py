"""Área de estudo, elevação e série meteorológica diária (ERA5-Land) para a ETo."""
from __future__ import annotations

import ee
import numpy as np
import pandas as pd

from . import eto

ERA5_DAILY = "ECMWF/ERA5_LAND/DAILY_AGGR"
ERA5_SCALE_M = 11132
ERA5_BANDS = [
    "temperature_2m_max",
    "temperature_2m_min",
    "dewpoint_temperature_2m",
    "u_component_of_wind_10m",
    "v_component_of_wind_10m",
    "surface_solar_radiation_downwards_sum",
    "total_precipitation_sum",
]


def aoi_from_feature(feature: dict) -> ee.Geometry:
    """Geometria de uma feição GeoJSON (ex.: pivô do levantamento ANA)."""
    return ee.Geometry(feature["geometry"])


def mean_elevation(aoi: ee.Geometry) -> float:
    """Elevação média (m) na AOI, via SRTM 30 m."""
    value = (
        ee.Image("USGS/SRTMGL1_003")
        .reduceRegion(ee.Reducer.mean(), aoi, 30, maxPixels=1e9)
        .get("elevation")
        .getInfo()
    )
    return float(value)


def era5_daily(aoi: ee.Geometry, start: str, end: str) -> pd.DataFrame:
    """Meteorologia diária no centroide da AOI (pixel ERA5-Land de ~11 km). `end` é exclusivo.

    Colunas: tmax, tmin (°C), td (°C), u10, v10 (m/s), rs (MJ m-2 dia-1), precip (mm).
    """
    point = aoi.centroid(1)

    def extract(img):
        vals = img.select(ERA5_BANDS).reduceRegion(ee.Reducer.first(), point, ERA5_SCALE_M)
        return ee.Feature(None, vals).set("date", img.date().format("YYYY-MM-dd"))

    col = ee.ImageCollection(ERA5_DAILY).filterDate(start, end)
    feats = col.map(extract).getInfo()["features"]
    if not feats:
        raise RuntimeError(f"ERA5-Land sem dados entre {start} e {end} (latência de alguns dias).")
    raw = pd.DataFrame([f["properties"] for f in feats])
    raw["date"] = pd.to_datetime(raw["date"])
    raw = raw.set_index("date").sort_index()

    return pd.DataFrame({
        "tmax": raw["temperature_2m_max"] - 273.15,
        "tmin": raw["temperature_2m_min"] - 273.15,
        "td": raw["dewpoint_temperature_2m"] - 273.15,
        "u10": raw["u_component_of_wind_10m"],
        "v10": raw["v_component_of_wind_10m"],
        "rs": raw["surface_solar_radiation_downwards_sum"] / 1e6,
        "precip": raw["total_precipitation_sum"] * 1000.0,
    })


def wind_2m(met: pd.DataFrame) -> pd.Series:
    """Velocidade do vento a 2 m (m/s) a partir das componentes u/v a 10 m (Eq. 47)."""
    return pd.Series(eto.wind_10m_to_2m(np.hypot(met["u10"], met["v10"])), index=met.index, name="u2")


def rh_min(met: pd.DataFrame) -> pd.Series:
    """UR mínima diária (%) pela Eq. 63 (Tdew média e Tmáx)."""
    return pd.Series(eto.rh_min_from_dewpoint(met["td"], met["tmax"]), index=met.index, name="rh_min")


def compute_eto(met: pd.DataFrame, lat_deg: float, elevation_m: float) -> pd.Series:
    """ETo diária (mm/dia) a partir do DataFrame retornado por `era5_daily`."""
    values = eto.eto_fao56(
        tmax_c=met["tmax"],
        tmin_c=met["tmin"],
        ea_kpa=eto.actual_vapour_pressure_from_dewpoint(met["td"]),
        u2=wind_2m(met),
        rs=met["rs"],
        lat_deg=lat_deg,
        doy=met.index.dayofyear,
        elevation_m=elevation_m,
    )
    return pd.Series(values, index=met.index, name="eto")

"""ETa por geeSEBAL (Landsat 8/9 C2) nos pivôs e interpolação diária pela fração ETa/ETo.

Entre passagens, a fração de evapotranspiração (ETa/ETo) é interpolada linearmente e
multiplicada pela ETo diária — procedimento de integração temporal do METRIC
(Allen et al., 2007), também usado pelo geeSEBAL (Laipelt et al., 2021).
"""
from __future__ import annotations

import logging
import time
from typing import Callable

import ee
import pandas as pd

from . import geesebal
from .geesebal.masks import f_cloudMaskL89_C2
from .kc_ndvi import interpolate_daily

log = logging.getLogger(__name__)

LANDSAT_C2_L2 = ["LANDSAT/LC08/C02/T1_L2", "LANDSAT/LC09/C02/T1_L2"]


def landsat_scenes(aoi: ee.Geometry, start: str, end: str, max_cloud_cover: float) -> list[str]:
    """IDs das cenas Landsat 8/9 C2 L2 sobre a AOI, ordenadas no tempo. `end` é exclusivo."""
    col = ee.ImageCollection(LANDSAT_C2_L2[0]).merge(ee.ImageCollection(LANDSAT_C2_L2[1]))
    col = (col.filterBounds(aoi).filterDate(start, end)
           .filter(ee.Filter.lt("CLOUD_COVER", max_cloud_cover))
           .sort("system:time_start"))
    return col.aggregate_array("system:id").getInfo()


def closest_scene_per_date(image_ids: list[str], distances: list[float]) -> list[str]:
    """Uma cena por data de passagem: a de centro mais próximo da AOI. Cenas de linhas WRS vizinhas
    se sobrepõem e têm a mesma data; o modelo custa minutos por cena e seleciona pixels-âncora nela."""
    best: dict[str, tuple[float, str]] = {}
    for image_id, dist in zip(image_ids, distances):
        date = image_id.rsplit("_", 1)[-1]
        if date not in best or dist < best[date][0]:
            best[date] = (dist, image_id)
    return [best[d][1] for d in sorted(best)]


def scene_per_date(aoi: ee.Geometry, start: str, end: str, max_cloud_cover: float) -> list[str]:
    ids = landsat_scenes(aoi, start, end, max_cloud_cover)
    center = aoi.centroid(100)
    # lista montada no cliente: ee.Image() não carrega um ID que seja ee.String (dentro de ee.List.map)
    dist = ee.List([ee.Image(i).geometry().centroid(1000).distance(center, 1000) for i in ids]).getInfo()
    return closest_scene_per_date(ids, dist)


def clear_fraction(image_id: str, fc: ee.FeatureCollection) -> dict[str, float]:
    """Fração de pixels sem nuvem por pivô, pela mesma máscara usada no geeSEBAL."""
    qa = ee.Image(image_id).select("QA_PIXEL").rename("pixel_qa")
    # em imagem de banda única, reduceRegions nomeia a saída pelo redutor ("mean"), não pela banda
    stats = f_cloudMaskL89_C2(qa).mask().reduceRegions(fc, ee.Reducer.mean().setOutputs(["clear_frac"]), 30)
    return {f["properties"]["pivot_id"]: f["properties"].get("clear_frac") or 0.0
            for f in stats.getInfo()["features"]}


def eta_for_scene(image_id: str, pivots: dict[str, ee.Geometry], scale: int = 30) -> list[dict]:
    """ETa diária média (mm/dia) e fração de pixels válidos em cada pivô para uma cena."""
    model = geesebal.Image(ee.Image(image_id))
    et = model.image.select("ET_24h")
    stack = et.rename("eta").addBands(et.mask().rename("valid_frac"))
    fc = ee.FeatureCollection([ee.Feature(g, {"pivot_id": pid}) for pid, g in pivots.items()])
    stats = stack.reduceRegions(fc, ee.Reducer.mean(), scale).getInfo()["features"]
    return [{
        "date": pd.Timestamp(model.date_string),
        "pivot_id": f["properties"]["pivot_id"],
        "eta": f["properties"].get("eta"),
        "valid_frac": f["properties"].get("valid_frac"),
        "image_id": image_id,
    } for f in stats]


def eta_time_series(pivots: dict[str, ee.Geometry], start: str, end: str, max_cloud_cover: float,
                    min_clear_fraction: float, done: set[str] = frozenset(),
                    on_scene: Callable[[list[dict]], None] | None = None) -> pd.DataFrame:
    """Roda o geeSEBAL em uma cena por data, pulando as já feitas (`done`) e aquelas sem céu limpo
    em nenhum pivô. Cenas em que o modelo falha (ex.: sem pixels-âncora válidos) são registradas
    no log e ignoradas. `on_scene` recebe as linhas de cada cena, para gravação incremental."""
    fc = ee.FeatureCollection([ee.Feature(g, {"pivot_id": pid}) for pid, g in pivots.items()])
    scenes = scene_per_date(fc.geometry(), start, end, max_cloud_cover)
    todo = [s for s in scenes if s not in done]
    log.info("geeSEBAL: %d datas de passagem, %d já no cache", len(scenes), len(scenes) - len(todo))
    rows = []
    for n, image_id in enumerate(todo, 1):
        name = image_id.rsplit("/", 1)[-1]
        if max(clear_fraction(image_id, fc).values()) < min_clear_fraction:
            log.info("[%d/%d] %s: sem céu limpo nos pivôs, ignorada", n, len(todo), name)
            continue
        t0 = time.time()
        try:
            scene_rows = eta_for_scene(image_id, pivots)
        except ee.EEException as exc:
            log.warning("[%d/%d] geeSEBAL falhou em %s: %s", n, len(todo), name, exc)
            continue
        log.info("[%d/%d] %s: %.0f s", n, len(todo), name, time.time() - t0)
        rows.extend(scene_rows)
        if on_scene:
            on_scene(scene_rows)
    cols = ["date", "pivot_id", "eta", "valid_frac", "image_id"]
    return pd.DataFrame(rows, columns=cols)


def daily_eta(eta_obs: pd.Series, eto_daily: pd.Series) -> pd.Series:
    """ETa diária = ETf interpolada · ETo, com ETf = ETa/ETo nas datas de passagem."""
    etf = (eta_obs / eto_daily.reindex(eta_obs.index)).dropna()
    return (interpolate_daily(etf, eto_daily.index) * eto_daily).rename("eta")

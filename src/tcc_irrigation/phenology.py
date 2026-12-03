"""Datas dos estágios da cultura detectadas na série de NDVI.

A fração de cobertura f_c vem do NDVI escalonado, e as datas são os cruzamentos dos limiares
de f_c nos ramos ascendente e descendente da curva. O plantio, que não aparece no NDVI, é
estimado recuando L_ini a partir do fim do estágio inicial.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .kc_ndvi import ndvi_scaled


@dataclass(frozen=True)
class Stages:
    planting: pd.Timestamp
    dev_start: pd.Timestamp     # fim do estágio inicial
    mid_start: pd.Timestamp     # cobertura efetiva
    late_start: pd.Timestamp    # início da maturação
    harvest: pd.Timestamp

    def lengths(self) -> dict:
        """Duração de cada estágio em dias (L_ini, L_dev, L_mid, L_late)."""
        bounds = [self.planting, self.dev_start, self.mid_start, self.late_start, self.harvest]
        names = ["ini", "dev", "mid", "late"]
        return {n: (b - a).days for n, a, b in zip(names, bounds[:-1], bounds[1:])}


def fc_from_ndvi(ndvi, ndvi_soil: float, ndvi_veg: float):
    """Fração de cobertura do solo f_c = N*²."""
    return ndvi_scaled(ndvi, ndvi_soil, ndvi_veg) ** 2


def _first_crossing(values: np.ndarray, threshold: float, rising: bool) -> int | None:
    above = values >= threshold
    idx = np.flatnonzero(above if rising else ~above)
    return int(idx[0]) if idx.size else None


def detect_stages(ndvi: pd.Series, ndvi_soil: float, ndvi_veg: float, l_ini_days: int,
                  fc_initial: float = 0.10, fc_full: float = 0.75) -> Stages:
    """Detecta as datas dos estágios em uma série diária de NDVI.

    """
    fc = fc_from_ndvi(ndvi.to_numpy(dtype=float), ndvi_soil, ndvi_veg)
    dates = ndvi.index
    peak = int(np.nanargmax(fc))

    rise = fc[: peak + 1]
    i_dev = _first_crossing(rise, fc_initial, rising=True)
    i_mid = _first_crossing(rise, fc_full, rising=True)
    if i_dev is None or i_mid is None:
        raise ValueError("a série não atinge a cobertura inicial/efetiva — verifique NDVI_solo/NDVI_veg")

    fall = fc[peak:]
    j_late = _first_crossing(fall, fc_full, rising=False)
    j_end = _first_crossing(fall, fc_initial, rising=False)
    i_late = peak + j_late if j_late is not None else len(fc) - 1
    i_end = peak + j_end if j_end is not None else len(fc) - 1

    dev_start = dates[i_dev]
    return Stages(
        planting=dev_start - pd.Timedelta(days=int(l_ini_days)),
        dev_start=dev_start,
        mid_start=dates[i_mid],
        late_start=dates[max(i_late, i_mid)],
        harvest=dates[max(i_end, i_late, i_mid)],
    )

"""Métricas de concordância modelo × referência.

RMSE, MAE e MBE (Willmott, 1981; Legates & McCabe, 1999), R² de Pearson, PBIAS
(Moriasi et al., 2007) e índice de concordância d de Willmott (1981).
"""
from __future__ import annotations

import numpy as np


def _pair(pred, obs):
    pred, obs = np.asarray(pred, dtype=float), np.asarray(obs, dtype=float)
    if pred.shape != obs.shape:
        raise ValueError("pred e obs devem ter o mesmo tamanho")
    ok = ~(np.isnan(pred) | np.isnan(obs))
    return pred[ok], obs[ok]


def rmse(pred, obs) -> float:
    p, o = _pair(pred, obs)
    return float(np.sqrt(np.mean((p - o) ** 2)))


def mae(pred, obs) -> float:
    p, o = _pair(pred, obs)
    return float(np.mean(np.abs(p - o)))


def mbe(pred, obs) -> float:
    """Viés médio (pred − obs): positivo = superestimativa."""
    p, o = _pair(pred, obs)
    return float(np.mean(p - o))


def r2(pred, obs) -> float:
    """Coeficiente de determinação de Pearson (r²); NaN com menos de 2 pares."""
    p, o = _pair(pred, obs)
    if p.size < 2:
        return float("nan")
    return float(np.corrcoef(p, o)[0, 1] ** 2)


def pbias(pred, obs) -> float:
    """Viés percentual, 100·Σ(pred − obs)/Σobs: positivo = superestimativa.

    Moriasi et al. (2007) usam o sinal oposto (obs − pred); aqui segue-se o sinal do MBE.
    """
    p, o = _pair(pred, obs)
    return float(100 * np.sum(p - o) / np.sum(o))


def willmott_d(pred, obs) -> float:
    """Índice de concordância d (Willmott, 1981), em [0, 1]; NaN com menos de 2 pares."""
    p, o = _pair(pred, obs)
    if p.size < 2:
        return float("nan")
    om = o.mean()
    return float(1 - np.sum((p - o) ** 2) / np.sum((np.abs(p - om) + np.abs(o - om)) ** 2))


def all_metrics(pred, obs) -> dict:
    p, o = _pair(pred, obs)
    return {
        "n": int(p.size),
        "rmse": rmse(p, o),
        "mae": mae(p, o),
        "mbe": mbe(p, o),
        "r2": r2(p, o),
        "pbias": pbias(p, o),
        "willmott_d": willmott_d(p, o),
    }

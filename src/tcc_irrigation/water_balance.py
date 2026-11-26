"""Balanço hídrico diário da zona radicular (FAO-56, cap. 8) → lâmina líquida e bruta."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .phenology import Stages

POLICIES = ("optimal", "none")


def effective_precipitation(precip_mm, eto_mm, ignore_ratio: float = 0.2):
    """Chuva que entra no balanço: P − RO, com RO = 0 e chuva < 0,2·ETo ignorada
    (evaporada) — FAO-56 cap. 7 e 8."""
    p = np.asarray(precip_mm, dtype=float)
    return np.where(p >= ignore_ratio * np.asarray(eto_mm, dtype=float), p, 0.0)


def depletion_fraction(p_tab: float, etc_mm):
    """p ajustado à ETc (nota da Tab. 22): p = p_tab + 0,04(5 − ETc), limitado a [0,1; 0,8]."""
    return np.clip(p_tab + 0.04 * (5 - np.asarray(etc_mm, dtype=float)), 0.1, 0.8)


def total_available_water(theta_fc: float, theta_wp: float, zr_m):
    """Eq. 82 — TAW = 1000(θCC − θPMP)·Zr (mm)."""
    if theta_fc <= theta_wp:
        raise ValueError("theta_fc deve ser maior que theta_wp")
    return 1000 * (theta_fc - theta_wp) * np.asarray(zr_m, dtype=float)


def root_depth(index: pd.DatetimeIndex, stages: Stages, zr_ini: float, zr_max: float) -> pd.Series:
    """Zr crescendo linearmente do plantio até a cobertura efetiva e constante depois.

    Crescimento linear como no Ex. 38 da FAO-56, que assume o subsolo na capacidade de campo
    (a depleção não muda quando Zr aumenta).
    """
    x = (index - stages.planting).days.to_numpy(dtype=float)
    x_full = max((stages.mid_start - stages.planting).days, 1)
    return pd.Series(np.interp(x, [0, x_full], [zr_ini, zr_max]), index=index, name="zr")


def gross_irrigation(net_mm, efficiency: float):
    """Lâmina bruta = lâmina líquida / eficiência de aplicação."""
    if not 0 < efficiency <= 1:
        raise ValueError("efficiency deve estar em (0, 1]")
    return np.asarray(net_mm, dtype=float) / efficiency


def to_volume_m3(depth_mm, area_m2: float):
    """Volume (m³) = lâmina (mm) · área (m²) / 1000."""
    return np.asarray(depth_mm, dtype=float) * area_m2 / 1000


def soil_water_balance(df: pd.DataFrame, soil: dict, crop: dict, irrigation: dict,
                       policy: str = "optimal", initial_depletion_fraction: float = 0.0,
                       adjust_p: bool = True) -> pd.DataFrame:
    """Balanço diário da zona radicular (Eqs. 82–88) ao longo do ciclo da cultura.

    `df` deve cobrir apenas o ciclo (plantio → colheita), com colunas eto, kc, etc, precip
    e zr (mm/dia; m). Chuva e irrigação ocorrem no início do dia (Ex. 38 da FAO-56):
      D' = D_{i-1} − P_ef,i − I_i;  Ks pela Eq. 84 com D';  D_i = D' + Ks·ETc_i;
      se D_i < 0, o excesso vira percolação profunda (Eq. 88) e D_i = 0.

    policy="optimal": irriga quando D' ≥ RAW, repondo até a capacidade de campo (Ex. 38).
    policy="none" (sem irrigação) e adjust_p=False (p tabelado, sem o ajuste pela ETc) existem
    só para reproduzir os Ex. 36–37 da FAO-56 nos testes.
    """
    if policy not in POLICIES:
        raise ValueError(f"policy deve ser uma de {POLICIES}")

    eff = irrigation["efficiency"]
    taw = total_available_water(soil["theta_fc"], soil["theta_wp"], df["zr"])
    p = depletion_fraction(crop["p"], df["etc"]) if adjust_p else np.full(len(df), float(crop["p"]))
    raw = p * taw
    p_ef = effective_precipitation(df["precip"], df["eto"])
    etc = df["etc"].to_numpy(dtype=float)

    n = len(df)
    out = {k: np.zeros(n) for k in ("ks", "etc_adj", "dp", "depletion", "irr_net")}
    d = initial_depletion_fraction * taw[0]
    for i in range(n):
        d -= p_ef[i]
        irr = max(d, 0.0) if policy == "optimal" and d >= raw[i] else 0.0
        d -= irr

        ks = 1.0 if d <= raw[i] else max(0.0, (taw[i] - d) / ((1 - p[i]) * taw[i]))
        et_adj = min(ks * etc[i], max(taw[i] - max(d, 0.0), 0.0))
        d += et_adj
        dp = max(-d, 0.0)
        d = max(d, 0.0)

        out["ks"][i], out["etc_adj"][i], out["dp"][i] = ks, et_adj, dp
        out["depletion"][i], out["irr_net"][i] = d, irr

    res = df.copy()
    res["p"], res["taw"], res["raw"], res["p_ef"] = p, taw, raw, p_ef
    for k, v in out.items():
        res[k] = v
    res["irr_gross"] = gross_irrigation(res["irr_net"], eff)
    res.attrs["initial_depletion_mm"] = float(initial_depletion_fraction * taw[0])
    return res


def season_summary(daily: pd.DataFrame, area_m2: float | None = None) -> dict:
    """Totais sazonais do balanço (mm, salvo indicação)."""
    s = {
        "eto": daily["eto"].sum(),
        "etc": daily["etc"].sum(),
        "etc_adj": daily["etc_adj"].sum(),
        "precip": daily["precip"].sum(),
        "p_ef": daily["p_ef"].sum(),
        "irr_net": daily["irr_net"].sum(),
        "irr_gross": daily["irr_gross"].sum(),
        "n_irrigations": int((daily["irr_net"] > 0).sum()),
        "deep_percolation": daily["dp"].sum(),
        "stress_days": int((daily["ks"] < 1).sum()),
        "final_depletion": float(daily["depletion"].iloc[-1]),
        "season_days": len(daily),
    }
    if area_m2 is not None:
        s["volume_gross_m3"] = float(to_volume_m3(s["irr_gross"], area_m2))
    return s


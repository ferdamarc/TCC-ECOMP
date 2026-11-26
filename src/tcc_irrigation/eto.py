"""Evapotranspiração de referência (ETo) — Penman-Monteith FAO-56 (Allen et al., 1998).

Funções vetorizadas (numpy/pandas), sem dependência do GEE, para poderem ser
validadas contra os exemplos numéricos do próprio boletim FAO-56.
"""
from __future__ import annotations

import numpy as np

GSC = 0.0820          # constante solar, MJ m-2 min-1
SIGMA = 4.903e-9      # Stefan-Boltzmann, MJ K-4 m-2 dia-1
ALBEDO_GRAMA = 0.23


def sat_vapour_pressure(t_c):
    """Eq. 11 — pressão de saturação de vapor (kPa) a T (°C)."""
    t_c = np.asarray(t_c, dtype=float)
    return 0.6108 * np.exp(17.27 * t_c / (t_c + 237.3))


def actual_vapour_pressure_from_dewpoint(td_c):
    """Eq. 14 — pressão real de vapor (kPa) a partir da temperatura do ponto de orvalho."""
    return sat_vapour_pressure(td_c)


def rh_min_from_dewpoint(td_c, tmax_c):
    """Eq. 63 — UR mínima diária (%) a partir de Tdew e Tmáx (°C)."""
    return 100 * sat_vapour_pressure(td_c) / sat_vapour_pressure(tmax_c)


def wind_10m_to_2m(u10):
    """Eq. 47 — ajusta velocidade do vento de 10 m para 2 m."""
    return np.asarray(u10, dtype=float) * 4.87 / np.log(67.8 * 10 - 5.42)


def pressure_from_elevation(z_m):
    """Eq. 7 — pressão atmosférica (kPa)."""
    return 101.3 * ((293.0 - 0.0065 * np.asarray(z_m, dtype=float)) / 293.0) ** 5.26


def extraterrestrial_radiation(lat_deg, doy):
    """Eqs. 21–25 — radiação extraterrestre diária Ra (MJ m-2 dia-1)."""
    phi = np.deg2rad(lat_deg)
    doy = np.asarray(doy, dtype=float)
    dr = 1 + 0.033 * np.cos(2 * np.pi / 365 * doy)
    delta = 0.409 * np.sin(2 * np.pi / 365 * doy - 1.39)
    ws = np.arccos(np.clip(-np.tan(phi) * np.tan(delta), -1.0, 1.0))
    return (24 * 60 / np.pi) * GSC * dr * (
        ws * np.sin(phi) * np.sin(delta) + np.cos(phi) * np.cos(delta) * np.sin(ws)
    )


def eto_fao56(tmax_c, tmin_c, ea_kpa, u2, rs, lat_deg, doy, elevation_m):
    """ETo diária (mm/dia) por Penman-Monteith FAO-56 (Eq. 6, G = 0).

    tmax_c, tmin_c : temperatura máx/mín do ar a 2 m (°C)
    ea_kpa         : pressão real de vapor (kPa)
    u2             : velocidade do vento a 2 m (m/s)
    rs             : radiação solar incidente (MJ m-2 dia-1)
    """
    tmax_c, tmin_c, ea_kpa, u2, rs = (
        np.asarray(v, dtype=float) for v in (tmax_c, tmin_c, ea_kpa, u2, rs)
    )
    tmean = (tmax_c + tmin_c) / 2
    pressure = pressure_from_elevation(elevation_m)
    gamma = 0.000665 * pressure
    delta = 4098 * sat_vapour_pressure(tmean) / (tmean + 237.3) ** 2

    es = (sat_vapour_pressure(tmax_c) + sat_vapour_pressure(tmin_c)) / 2

    ra = extraterrestrial_radiation(lat_deg, doy)
    rso = (0.75 + 2e-5 * elevation_m) * ra
    rs_rso = np.clip(rs / np.where(rso > 0, rso, np.nan), 0.3, 1.0)  # limites da Eq. 39
    rns = (1 - ALBEDO_GRAMA) * rs
    rnl = SIGMA * ((tmax_c + 273.16) ** 4 + (tmin_c + 273.16) ** 4) / 2 * (
        0.34 - 0.14 * np.sqrt(ea_kpa)
    ) * (1.35 * rs_rso - 0.35)
    rn = rns - rnl

    num = 0.408 * delta * rn + gamma * 900 / (tmean + 273) * u2 * (es - ea_kpa)
    den = delta + gamma * (1 + 0.34 * u2)
    return np.maximum(num / den, 0.0)

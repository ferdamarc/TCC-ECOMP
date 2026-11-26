"""Propriedades hídricas do solo: textura (SoilGrids 2.0) → classe USDA → FAO-56 Tab. 19."""
from __future__ import annotations

import ee

# FAO-56 Tab. 19: (θCC mín, θCC máx), (θPMP mín, θPMP máx) em m³/m³.
# A tabela não cobre franco-argilo-arenoso, franco-argiloso e argilo-arenoso (ver HYBRAS_TABLE3).
FAO56_TABLE19 = {
    "sand":            ((0.07, 0.17), (0.02, 0.07)),
    "loamy sand":      ((0.11, 0.19), (0.03, 0.10)),
    "sandy loam":      ((0.18, 0.28), (0.06, 0.16)),
    "loam":            ((0.20, 0.30), (0.07, 0.17)),
    "silt loam":       ((0.22, 0.36), (0.09, 0.21)),
    "silt":            ((0.28, 0.36), (0.12, 0.22)),
    "silty clay loam": ((0.30, 0.37), (0.17, 0.24)),
    "silty clay":      ((0.30, 0.42), (0.17, 0.29)),
    "clay":            ((0.32, 0.40), (0.20, 0.24)),
}

# Ottoni et al. (2018, HYBRAS), Tab. 3: médias medidas em solos brasileiros de (θ a 330 cm, θ a
# 15 000 cm) em m³/m³, sucções que os autores adotam como capacidade de campo e ponto de murcha.
# Só para as classes ausentes da FAO-56 Tab. 19.
HYBRAS_TABLE3 = {
    "sandy clay loam": (0.22, 0.16),
    "clay loam":       (0.35, 0.27),
    "sandy clay":      (0.28, 0.20),
}

# Camadas do SoilGrids 2.0 (cm) usadas na média ponderada pela espessura
SOILGRIDS_LAYERS = [(0, 5), (5, 15), (15, 30), (30, 60), (60, 100), (100, 200)]


def usda_texture_class(sand: float, silt: float, clay: float) -> str:
    """Classe textural do triângulo USDA (Soil Science Division Staff, 2017); frações em %."""
    total = sand + silt + clay
    if abs(total - 100) > 1.0:
        raise ValueError(f"areia + silte + argila = {total:.1f}% (esperado 100%)")
    if silt + 1.5 * clay < 15:
        return "sand"
    if silt + 2 * clay < 30:
        return "loamy sand"
    if (7 <= clay < 20 and sand > 52) or (clay < 7 and silt < 50):
        return "sandy loam"
    if 7 <= clay < 27 and 28 <= silt < 50 and sand <= 52:
        return "loam"
    if (silt >= 50 and 12 <= clay < 27) or (50 <= silt < 80 and clay < 12):
        return "silt loam"
    if silt >= 80 and clay < 12:
        return "silt"
    if 20 <= clay < 35 and silt < 28 and sand > 45:
        return "sandy clay loam"
    if 27 <= clay < 40 and 20 < sand <= 45:
        return "clay loam"
    if 27 <= clay < 40 and sand <= 20:
        return "silty clay loam"
    if clay >= 35 and sand > 45:
        return "sandy clay"
    if clay >= 40 and silt >= 40:
        return "silty clay"
    return "clay"


def fao56_soil_water(texture: str) -> dict:
    """θCC e θPMP no ponto médio das faixas da Tab. 19."""
    if texture not in FAO56_TABLE19:
        raise KeyError(
            f"a FAO-56 Tab. 19 não cobre a classe '{texture}': informe theta_fc/theta_wp no "
            "config a partir de uma fonte para solos brasileiros (ex.: HYBRAS, Ottoni et al., 2018)")
    (fc_lo, fc_hi), (wp_lo, wp_hi) = FAO56_TABLE19[texture]
    return {
        "texture": texture,
        "theta_fc": (fc_lo + fc_hi) / 2,
        "theta_wp": (wp_lo + wp_hi) / 2,
    }


def soil_water_for_texture(texture: str) -> dict:
    """θCC e θPMP da classe: FAO-56 Tab. 19 e, para as classes que ela não cobre, HYBRAS Tab. 3."""
    if texture in HYBRAS_TABLE3:
        theta_fc, theta_wp = HYBRAS_TABLE3[texture]
        return {"texture": texture, "theta_fc": theta_fc, "theta_wp": theta_wp}
    return fao56_soil_water(texture)


def soilgrids_texture(aoi: ee.Geometry, max_depth_cm: float) -> dict:
    """Areia, silte e argila (%) médios na AOI, ponderados pela espessura das camadas do
    SoilGrids 2.0 (Poggio et al., 2021) até `max_depth_cm` (ex.: Zr máximo)."""
    weights = {}
    for top, bottom in SOILGRIDS_LAYERS:
        thick = min(bottom, max_depth_cm) - top
        if thick > 0:
            weights[f"{top}-{bottom}cm"] = thick
    total = sum(weights.values())
    out = {}
    for prop in ("sand", "silt", "clay"):
        img = ee.Image(f"projects/soilgrids-isric/{prop}_mean")
        bands = [f"{prop}_{layer}_mean" for layer in weights]
        means = img.select(bands).reduceRegion(ee.Reducer.mean(), aoi, 250).getInfo()
        # g/kg → %
        out[prop] = sum(means[b] * w for b, w in zip(bands, weights.values())) / total / 10
    return out

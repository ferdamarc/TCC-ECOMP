# Adaptado de et-brasil/geeSEBAL v0.1.1 (MIT, ver LICENSE) para Landsat Collection 2.
# https://github.com/et-brasil/geeSEBAL/blob/master/etbrasil/geesebal/masks.py
"""Máscara de nuvens e albedo para Landsat 8/9 Collection 2 Level 2.

Original (Collection 1, `pixel_qa`): aceitava apenas os valores 322 (claro, baixa confiança
de nuvem), 324 (água, baixa confiança de nuvem) e 1346 (terreno claro). Equivalente na
Collection 2 (`QA_PIXEL`; Crawford et al., 2023): bits 0–5 (preenchimento, nuvem dilatada,
cirro, nuvem, sombra, neve) zerados; bit 6 (claro) ou 7 (água) ligado; confiança de nuvem
(bits 8–9) e de cirro (bits 14–15) no máximo "baixa" (01).
"""
import ee


def _bits(qa, start, n):
    return qa.rightShift(start).bitwiseAnd((1 << n) - 1)


def f_cloudMaskL89_C2(image):
    qa = image.select('pixel_qa')
    no_flags = _bits(qa, 0, 6).eq(0)
    clear_or_water = _bits(qa, 6, 1).eq(1).Or(_bits(qa, 7, 1).eq(1))
    low_cloud_conf = _bits(qa, 8, 2).lte(1)
    low_cirrus_conf = _bits(qa, 14, 2).lte(1)
    mask = no_flags.And(clear_or_water).And(low_cloud_conf).And(low_cirrus_conf)
    return image.updateMask(mask)


# ALBEDO — TASUMI ET AL. (2008) COM COEFICIENTES DE KE ET AL. (2016) PARA O OLI.
# O mesmo conjunto é usado para o OLI-2 (Landsat 9) pela versão Collection 2 dos próprios
# autores (et-brasil/openet-geesebal, função albedo_l89).
def f_albedoL8(image):
    alfa = image.expression(
      '(0.130*B1) + (0.115*B2) + (0.143*B3) + (0.180*B4) + (0.281*B5) + (0.108*B6) + (0.042*B7)', {
        'B1': image.select(['UB']).divide(10000),
        'B2': image.select(['B']).divide(10000),
        'B3': image.select(['GR']).divide(10000),
        'B4': image.select(['R']).divide(10000),
        'B5': image.select(['NIR']).divide(10000),
        'B6': image.select(['SWIR_1']).divide(10000),
        'B7': image.select(['SWIR_2']).divide(10000)
      }).rename('ALFA')
    return image.addBands(alfa)

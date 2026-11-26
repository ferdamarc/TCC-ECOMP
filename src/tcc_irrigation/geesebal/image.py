# Adaptado de et-brasil/geeSEBAL v0.1.1 (MIT, ver LICENSE) para Landsat Collection 2.
# https://github.com/et-brasil/geeSEBAL/blob/master/etbrasil/geesebal/image.py
"""geeSEBAL (Laipelt et al., 2021) para uma cena Landsat 8/9 Collection 2 Level 2.

Somente a preparação da entrada foi alterada; a sequência de cálculo do balanço de energia
(índices, LST, pixels-âncora, Rn, G, H iterativo, ET diária) é a do original:
  - reflectância: SR_B1–SR_B7 · 2,75e-5 − 0,2 (fator da C2), reescalada ×10 000 para manter a
    convenção inteira da C1 esperada pelas funções originais (que dividem por 10 000);
  - temperatura de brilho: banda B10 da cena C2 TOA correspondente (K), ×10 como a banda
    `BRT` da C1 SR. O original também parte da temperatura de brilho e aplica a emissividade
    via LAI (não usa a ST_B10 da C2, para preservar o método validado);
  - máscara: QA_PIXEL (ver masks.py);
  - elevação solar: propriedade SUN_ELEVATION (a C1 SR fornecia SOLAR_ZENITH_ANGLE);
  - Landsat 5/7 não são suportados (o estudo usa 2024, Landsat 8/9).
"""
import ee

from .masks import f_cloudMaskL89_C2, f_albedoL8
from .meteorology import get_meteorology
from .tools import (fexp_spec_ind, LST_DEM_correction, fexp_radlong_up, fexp_radshort_down,
                    fexp_radlong_down, fexp_radbalance, fexp_soil_heat, fexp_sensible_heat_flux)
from .endmembers import fexp_cold_pixel, fexp_hot_pixel
from .evapotranspiration import fexp_et

SR_BANDS = ['SR_B1', 'SR_B2', 'SR_B3', 'SR_B4', 'SR_B5', 'SR_B6', 'SR_B7']
SR_NAMES = ["UB", "B", "GR", "R", "NIR", "SWIR_1", "SWIR_2"]
TOA_COLLECTION = {'LANDSAT_8': 'LANDSAT/LC08/C02/T1_TOA', 'LANDSAT_9': 'LANDSAT/LC09/C02/T1_TOA'}


class Image():

    # ENDMEMBERS DEFAULT — ALLEN ET AL. (2013), COMO NO ORIGINAL
    def __init__(self,
                 image,
                 NDVI_cold=5,
                 Ts_cold=20,
                 NDVI_hot=10,
                 Ts_hot=20):

        self.image = ee.Image(image)
        self._index = self.image.get('system:index')
        self.cloud_cover = self.image.get('CLOUD_COVER')
        self.LANDSAT_ID = self.image.get('LANDSAT_PRODUCT_ID').getInfo()
        self.landsat_version = self.image.get('SPACECRAFT_ID').getInfo()
        if self.landsat_version not in TOA_COLLECTION:
            raise ValueError(f"satélite não suportado: {self.landsat_version}")
        self.time_start = self.image.get('system:time_start')
        self._date = ee.Date(self.time_start)
        self._year = ee.Number(self._date.get('year'))
        self._month = ee.Number(self._date.get('month'))
        self._day = ee.Number(self._date.get('day'))
        self._hour = ee.Number(self._date.get('hour'))
        self._minuts = ee.Number(self._date.get('minutes'))
        self.crs = self.image.projection().crs()
        self.date_string = self._date.format('YYYY-MM-dd').getInfo()

        # ENDMEMBERS
        self.p_top_NDVI = ee.Number(NDVI_cold)
        self.p_coldest_Ts = ee.Number(Ts_cold)
        self.p_lowest_NDVI = ee.Number(NDVI_hot)
        self.p_hottest_Ts = ee.Number(Ts_hot)

        # ENTRADA COLLECTION 2 → CONVENÇÃO DA COLLECTION 1
        sr = (self.image.select(SR_BANDS).multiply(0.0000275).add(-0.2)
              .multiply(10000).rename(SR_NAMES))
        toa = ee.Image(TOA_COLLECTION[self.landsat_version] + '/' + self._index.getInfo())
        brt = toa.select('B10').multiply(10).rename('BRT')
        qa = self.image.select('QA_PIXEL').rename('pixel_qa')
        prepared = (sr.addBands([brt, qa])
                    .copyProperties(self.image, ['system:time_start', 'system:index'])
                    .set('system:time_start', self.time_start))

        # CLOUD REMOVAL
        self.image = ee.ImageCollection([ee.Image(prepared)]).map(f_cloudMaskL89_C2)

        # ALBEDO TASUMI ET AL. (2008) METHOD WITH KE ET AL. (2016) COEFFICIENTS
        self.image = self.image.map(f_albedoL8)

        # GEOMETRY
        self.geometryReducer = self.image.geometry().bounds().getInfo()
        self.geometry_download = self.geometryReducer['coordinates']

        self.sun_elevation = ee.Number(ee.Image(image).get('SUN_ELEVATION'))

        # METEOROLOGY PARAMETERS (ERA5-LAND HORÁRIO)
        col_meteorology = get_meteorology(self.image, self.time_start)
        self.T_air = col_meteorology.select('AirT_G')
        self.ux = col_meteorology.select('ux_G')
        self.UR = col_meteorology.select('RH_G')
        self.Rn24hobs = col_meteorology.select('Rn24h_G')

        # SRTM DATA ELEVATION
        self.srtm = ee.Image('USGS/SRTMGL1_003').clip(self.geometryReducer)
        self.z_alt = self.srtm.select('elevation')

        # GET IMAGE
        self.image = self.image.first()

        # SPECTRAL IMAGES (NDVI, EVI, SAVI, LAI, T_LST, e_0, e_NB, long, lat)
        self.image = fexp_spec_ind(self.image)

        # LAND SURFACE TEMPERATURE
        self.image = LST_DEM_correction(self.image, self.z_alt, self.T_air, self.UR,
                                        self.sun_elevation, self._hour, self._minuts)

        # COLD PIXEL
        self.d_cold_pixel = fexp_cold_pixel(self.image, self.geometryReducer, self.p_top_NDVI, self.p_coldest_Ts)
        self.n_Ts_cold = ee.Number(self.d_cold_pixel.get('temp').getInfo())

        # INSTANTANEOUS RADIATION BALANCE AND SOIL HEAT FLUX
        self.image = fexp_radlong_up(self.image)
        self.image = fexp_radshort_down(self.image, self.z_alt, self.T_air, self.UR, self.sun_elevation)
        self.image = fexp_radlong_down(self.image, self.n_Ts_cold)
        self.image = fexp_radbalance(self.image)
        self.image = fexp_soil_heat(self.image)

        # HOT PIXEL
        self.d_hot_pixel = fexp_hot_pixel(self.image, self.geometryReducer, self.p_lowest_NDVI, self.p_hottest_Ts)

        # SENSIBLE HEAT FLUX (H) [W M-2]
        self.image = fexp_sensible_heat_flux(self.image, self.ux, self.UR, self.Rn24hobs, self.n_Ts_cold,
                                             self.d_hot_pixel, self.date_string, self.geometryReducer)

        # DAILY EVAPOTRANSPIRATION (ET_24H) [MM DAY-1]
        self.image = fexp_et(self.image, self.Rn24hobs)

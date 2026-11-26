"""Portagem do geeSEBAL (et-brasil, Laipelt et al., 2021) para Landsat 8/9 Collection 2.

O original (github.com/et-brasil/geeSEBAL, v0.1.1, licença MIT) lê a Landsat Collection 1,
que foi descontinuada no Earth Engine. A versão OpenET (openet-geesebal) já lê a
Collection 2, mas depende de dados restritos aos EUA (NLDAS, GRIDMET, USDA CDL).
Esta portagem mantém o algoritmo e a meteorologia ERA5-Land do original e altera somente
a preparação da entrada — ver docstrings de image.py, masks.py e meteorology.py.
"""
from .image import Image

__all__ = ["Image"]

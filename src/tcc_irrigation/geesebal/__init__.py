"""Portagem do geeSEBAL para Landsat 8/9 Collection 2.

O original (github.com/et-brasil/geeSEBAL, v0.1.1, licença MIT) lê a Landsat Collection 1,
descontinuada no Earth Engine. Esta portagem mantém o algoritmo e a meteorologia ERA5-Land do
original e altera só a preparação da entrada (image.py, masks.py e meteorology.py).
"""
from .image import Image

__all__ = ["Image"]

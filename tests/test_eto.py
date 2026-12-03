import numpy as np
import pytest

from tcc_irrigation import eto


def test_sat_vapour_pressure_fao56_table():
    # FAO-56 Tabela 2.3: es(24.5 °C) = 3.075 kPa
    assert eto.sat_vapour_pressure(24.5) == pytest.approx(3.075, abs=0.005)


def test_pressure_from_elevation():
    # FAO-56 Exemplo 2: z = 1800 m -> P = 81.8 kPa
    assert eto.pressure_from_elevation(1800) == pytest.approx(81.8, abs=0.1)


def test_extraterrestrial_radiation_example_8():
    # FAO-56 Exemplo 8: 3 set, lat -20° -> Ra = 32.2 MJ m-2 dia-1 (doy 246)
    assert eto.extraterrestrial_radiation(-20, 246) == pytest.approx(32.2, abs=0.2)


def test_eto_fao56_example_uccle():
    # FAO-56 Exemplo 18: Uccle (Bélgica), 6 julho, ETo = 3.88 mm/dia.
    ea = 1.409  # kPa (calculado a partir de RHmax/RHmin no exemplo)
    u2 = 10 / 3.6 * 4.87 / np.log(67.8 * 10 - 5.42)  # 10 km/h a 10 m -> 2 m
    value = eto.eto_fao56(
        tmax_c=21.5, tmin_c=12.3, ea_kpa=ea, u2=u2, rs=22.07,  # Rs de n = 9.25 h
        lat_deg=50.80, doy=187, elevation_m=100,
    )
    assert float(value) == pytest.approx(3.88, abs=0.05)


def test_eto_never_negative():
    value = eto.eto_fao56(5.0, 4.0, 0.8, 0.5, 1.0, -23.0, 180, 500)
    assert float(value) >= 0.0


def test_eto_vectorised():
    doy = np.array([10, 100, 200])
    out = eto.eto_fao56(np.full(3, 30.0), np.full(3, 18.0), np.full(3, 1.6),
                        np.full(3, 2.0), np.full(3, 20.0), -12.0, doy, 800)
    assert out.shape == (3,)
    assert np.all(out > 0)

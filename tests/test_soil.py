import pytest

from tcc_irrigation import soil


@pytest.mark.parametrize("sand,silt,clay,expected", [
    (92, 5, 3, "sand"),
    (82, 12, 6, "loamy sand"),
    (65, 20, 15, "sandy loam"),
    (40, 40, 20, "loam"),
    (20, 65, 15, "silt loam"),
    (5, 88, 7, "silt"),
    (60, 15, 25, "sandy clay loam"),
    (30, 35, 35, "clay loam"),
    (10, 55, 35, "silty clay loam"),
    (50, 5, 45, "sandy clay"),
    (5, 45, 50, "silty clay"),
    (20, 20, 60, "clay"),
])
def test_usda_texture_classes(sand, silt, clay, expected):
    assert soil.usda_texture_class(sand, silt, clay) == expected


def test_texture_requires_100_percent():
    with pytest.raises(ValueError):
        soil.usda_texture_class(50, 20, 10)


def test_fao56_table19_midpoints():
    s = soil.fao56_soil_water("sandy loam")
    assert s["theta_fc"] == pytest.approx(0.23)
    assert s["theta_wp"] == pytest.approx(0.11)


def test_class_missing_from_table19_is_explicit():
    with pytest.raises(KeyError, match="HYBRAS"):
        soil.fao56_soil_water("sandy clay loam")


@pytest.mark.parametrize("texture, fc, wp", [("clay loam", 0.35, 0.27), ("sandy clay loam", 0.22, 0.16),
                                             ("sandy clay", 0.28, 0.20)])
def test_classes_missing_from_table19_use_hybras(texture, fc, wp):
    s = soil.soil_water_for_texture(texture)
    assert (s["theta_fc"], s["theta_wp"]) == (fc, wp)


def test_every_usda_class_has_soil_water_values():
    classes = {"sand", "loamy sand", "sandy loam", "loam", "silt loam", "silt", "sandy clay loam", "clay loam",
               "silty clay loam", "sandy clay", "silty clay", "clay"}
    assert classes == set(soil.FAO56_TABLE19) | set(soil.HYBRAS_TABLE3)
    for texture in classes:
        s = soil.soil_water_for_texture(texture)
        assert 0 < s["theta_wp"] < s["theta_fc"]

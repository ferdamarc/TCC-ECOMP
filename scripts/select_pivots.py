"""Seleção dos pivôs de estudo (Fase 1).

1. Baixa do SNIRH os pivôs do levantamento ANA & Embrapa (2019) dentro de `pivots.bbox`.
2. Para uma amostra de candidatos, extrai no GEE a série de NDVI (Sentinel-2) da janela do
   estudo e conta as passagens Landsat 8/9 com céu limpo sobre cada pivô.
3. Grava uma tabela de triagem e as curvas de NDVI em data/interim/selecao/<estudo>/ para a escolha
   dos 3–5 pivôs (ciclo de inverno nítido, >= 6 passagens Landsat limpas). A escolha final é
   manual e vai para `pivots.ids` no config.yaml.

A carga no GEE cresce com o número de candidatos; restringir o município não reduz o número
de imagens quando os pivôs caem nas mesmas cenas.

Exemplo:
    python scripts/select_pivots.py --municipio "Luis Eduardo Magalhaes" --max-candidates 10
"""
from __future__ import annotations

import argparse
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import ee  # noqa: E402
import pandas as pd  # noqa: E402

from tcc_irrigation import kc_ndvi, pivots, sebal, settings  # noqa: E402
from tcc_irrigation.gee_auth import initialize_gee  # noqa: E402


def normalize_name(name: str) -> str:
    """Nome sem acentos e sem distinção de caixa, para comparar municípios digitados no terminal."""
    return unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().casefold().strip()


def ndvi_by_pivot(fc: ee.FeatureCollection, start: str, end: str, cfg: dict) -> pd.DataFrame:
    col = kc_ndvi.sentinel2_ndvi_collection(fc.geometry(), start, end, cfg).select("NDVI")

    def per_image(img):
        stack = img.addBands(img.mask().rename("valid_frac"))
        stats = stack.reduceRegions(fc, ee.Reducer.mean(), cfg["sentinel2"]["scale_m"])
        return stats.map(lambda f: f.set("date", img.date().format("YYYY-MM-dd")))

    feats = col.map(per_image).flatten().filter(ee.Filter.notNull(["NDVI"])).getInfo()["features"]
    df = pd.DataFrame([f["properties"] for f in feats])
    df["date"] = pd.to_datetime(df["date"])
    return df.rename(columns={"NDVI": "ndvi"})[["pivot_id", "date", "ndvi", "valid_frac"]]


def clear_landsat_by_pivot(fc: ee.FeatureCollection, start: str, end: str, cfg: dict) -> pd.DataFrame:
    """Fração de céu limpo por pivô em uma cena por data de passagem (linhas WRS vizinhas se sobrepõem)."""
    rows = []
    for image_id in sebal.scene_per_date(fc.geometry(), start, end, cfg["landsat"]["max_cloud_cover"]):
        rows += [{"pivot_id": pid, "image_id": image_id, "clear_frac": frac}
                 for pid, frac in sebal.clear_fraction(image_id, fc).items()]
    return pd.DataFrame(rows)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default=None)
    p.add_argument("--max-candidates", type=int, default=30)
    p.add_argument("--min-ha", type=float, default=50.0, help="área mínima do pivô (ha)")
    p.add_argument("--municipio", default=None, help="restringe a um município do levantamento (acentos opcionais)")
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args()

    cfg = settings.load_config(args.config)
    out_dir = ROOT / "data" / "interim" / "selecao" / cfg["study"]["name"]
    out_dir.mkdir(parents=True, exist_ok=True)

    gj_path = settings.resolve_path(cfg["pivots"]["geojson"])
    if not gj_path.exists():
        print(f"baixando pivôs ANA/Embrapa em {cfg['pivots']['bbox']} ...")
        pivots.save_geojson(pivots.fetch_pivots(tuple(cfg["pivots"]["bbox"])), gj_path)
    candidates = pivots.load_pivots(gj_path)
    props = pd.DataFrame([f["properties"] for f in candidates.values()])
    props = props[props["HECTARES"] >= args.min_ha]
    if args.municipio:
        names = sorted(props["NM_MUNICIP"].unique())
        props = props[props["NM_MUNICIP"].map(normalize_name) == normalize_name(args.municipio)]
        if props.empty:
            sys.exit(f"município {args.municipio!r} não encontrado no recorte; disponíveis: {names}")
    sample = props.sample(min(args.max_candidates, len(props)), random_state=args.seed)
    print(f"{len(candidates)} pivôs no recorte; {len(props)} com >= {args.min_ha} ha; "
          f"triando {len(sample)}")

    initialize_gee()
    fc = ee.FeatureCollection([ee.Feature(ee.Geometry(candidates[i]["geometry"]), {"pivot_id": i})
                               for i in sample["pivot_id"]])
    start, end = cfg["study"]["start"], cfg["study"]["end"]
    mvf = cfg["sentinel2"]["min_valid_fraction"]

    ndvi = ndvi_by_pivot(fc, start, end, cfg)
    ndvi.to_csv(out_dir / "ndvi_candidatos.csv", index=False)
    landsat = clear_landsat_by_pivot(fc, start, end, cfg)
    landsat.to_csv(out_dir / "landsat_candidatos.csv", index=False)

    good = ndvi[ndvi["valid_frac"] >= mvf]
    g = good.groupby("pivot_id")
    table = pd.DataFrame({
        "ndvi_min": g["ndvi"].min(),
        "ndvi_max": g["ndvi"].max(),
        "peak_date": g.apply(lambda d: d.loc[d["ndvi"].idxmax(), "date"].date(), include_groups=False),
        "n_s2_valid": g.size(),
    })
    table["amplitude"] = table["ndvi_max"] - table["ndvi_min"]
    table["n_landsat_clear"] = (landsat[landsat["clear_frac"] >= mvf].groupby("pivot_id").size()
                                .reindex(table.index, fill_value=0))
    table = table.join(sample.set_index("pivot_id")[["HECTARES", "NM_MUNICIP"]])
    table = table.sort_values(["n_landsat_clear", "amplitude"], ascending=False)
    table.to_csv(out_dir / "triagem_pivos.csv")
    pd.set_option("display.width", 200)
    print(table.round(3).to_string())
    print(f"\nTabela e séries em {out_dir}. Escolha 3–5 pivôs com pico no inverno, amplitude alta e "
          f">= 6 passagens Landsat limpas; preencha pivots.ids no config.yaml.")


if __name__ == "__main__":
    main()

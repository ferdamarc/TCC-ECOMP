"""Experimento completo: lâminas de irrigação por pivô e validação da ETc contra o geeSEBAL.

Etapas:
  --extract     extrai do GEE para o cache (NDVI, ERA5-Land, solo, geeSEBAL); sem a flag,
                usa o cache existente em data/interim/<estudo>/
  (sempre)      balanço hídrico local por pivô e métricas ETc × ETa geeSEBAL

Exemplo:
    python scripts/run_study.py --extract
    python scripts/run_study.py            # reprocessa só a parte local
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd  # noqa: E402

from tcc_irrigation import extract, metrics, pipeline, pivots, settings  # noqa: E402


def sebal_metrics(pairs: pd.DataFrame, summary: pd.DataFrame) -> pd.DataFrame:
    """Concordância ETc × ETa geeSEBAL: diária (datas Landsat, todos os pivôs) e total do ciclo por pivô."""
    rows = [{"escala": "diaria_datas_landsat", **metrics.all_metrics(pairs["etc"], pairs["eta_geesebal"])}]
    if summary["eta_geesebal"].notna().sum() > 1:
        rows.append({"escala": "total_ciclo_por_pivo",
                     **metrics.all_metrics(summary["etc"], summary["eta_geesebal"])})
    return pd.DataFrame(rows)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default=None)
    p.add_argument("--extract", action="store_true", help="extrai do GEE antes de modelar")
    p.add_argument("--no-geesebal", action="store_true", help="na extração, pula o geeSEBAL")
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    cfg = settings.load_config(args.config)
    ids = [str(i) for i in cfg["pivots"]["ids"]]
    if not ids:
        sys.exit("pivots.ids está vazio no config.yaml — rode scripts/select_pivots.py e escolha os pivôs")
    name = cfg["study"]["name"]

    if args.extract:
        from tcc_irrigation.gee_auth import initialize_gee
        initialize_gee()
        features = pivots.load_pivots(settings.resolve_path(cfg["pivots"]["geojson"]), ids)
        extract.extract_study(features, cfg, with_geesebal=not args.no_geesebal)

    study = pipeline.load_study(extract.cache_dir(cfg), ids)
    summary, dailies, pairs = pipeline.run_all(study, cfg)

    metrics_dir = ROOT / "results" / "metrics"
    proc_dir = ROOT / "data" / "processed" / name
    metrics_dir.mkdir(parents=True, exist_ok=True)
    proc_dir.mkdir(parents=True, exist_ok=True)
    summary.round(3).to_csv(metrics_dir / f"resumo_{name}.csv", index=False)
    for pid, daily in dailies.items():
        daily.round(4).to_csv(proc_dir / f"{pid}_balanco.csv", index_label="date")
        sched = daily.query("irr_net > 0")[["irr_net", "irr_gross"]]
        sched.round(2).to_csv(proc_dir / f"{pid}_regas.csv", index_label="date")

    pd.set_option("display.width", 220)
    cols = ["pivot_id", "planting", "harvest", "etc", "p_ef", "irr_gross", "n_irrigations",
            "deep_percolation", "stress_days", "volume_gross_m3"]
    print(summary[cols].round(1).to_string(index=False))

    if not pairs.empty:
        pairs.round(3).to_csv(metrics_dir / f"pares_etc_eta_{name}.csv", index_label="date")
        m = sebal_metrics(pairs, summary)
        m.round(3).to_csv(metrics_dir / f"validacao_geesebal_{name}.csv", index=False)
        print("\nETc × ETa geeSEBAL (referência: geeSEBAL × torre de fluxo, RMSE 0,46 mm/dia — "
              "Gonçalves et al., 2022):")
        print(m.round(2).to_string(index=False))


if __name__ == "__main__":
    main()

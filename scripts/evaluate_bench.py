"""Avaliação da bancada a partir dos registros brutos do envio (sistema embarcado, etapa E6).

Lê os run_<NN>.jsonl de uma pasta de registros e grava em <out-dir> duas tabelas:
bancada_repeticoes_<rótulo>.csv (uma linha por rega) e bancada_resumo_<rótulo>.csv (métricas),
com rótulo <estudo>_<pivô>[_event_<KK>].

Exemplo:
    python scripts/evaluate_bench.py --logs data/raw/replay/oeste_baiano_inverno_2024/32439/event_13
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd  # noqa: E402

from tcc_bench import evaluation  # noqa: E402


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--logs", required=True, type=Path, help="pasta com os run_<NN>.jsonl")
    p.add_argument("--out-dir", type=Path, default=ROOT / "results" / "metrics")
    args = p.parse_args()

    paths = list(args.logs.glob("run_*.jsonl"))
    if not paths:
        p.error(f"nenhum run_*.jsonl em {args.logs}")
    pivot_dir = args.logs.parent if args.logs.name.startswith("event_") else args.logs
    label = f"{pivot_dir.parent.name}_{pivot_dir.name}"
    if args.logs.name.startswith("event_"):
        label += f"_{args.logs.name}"

    per_run, summary = evaluation.evaluate(paths)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    per_run.to_csv(args.out_dir / f"bancada_repeticoes_{label}.csv", index=False, float_format="%.10g")
    summary.to_csv(args.out_dir / f"bancada_resumo_{label}.csv", index=False, float_format="%.10g")
    with pd.option_context("display.width", 200, "display.max_columns", None):
        print(summary.round(4).to_string(index=False))
    print(f"\ntabelas em {args.out_dir} ({label})")


if __name__ == "__main__":
    main()
